"""The model's structure and its kind of sampling, read from the file without its weights.

The structure is used to
confirm what a family declares - never to choose a family. ComfyUI itself decides what the weights are:
the file's tensor names and shapes are handed to ComfyUI's own functions as shape-only tensors, in the
same order ComfyUI loads the file (`comfy/sd.py`), so no weight is read and the result follows ComfyUI's
own model support, quantised formats included.

- `checkpoint`: prefix -> convert_old_quants(sd, prefix, metadata) ->
  model_config_from_unet(sd, prefix, metadata); when that finds nothing, the
  diffusion model order (ComfyUI's own fallback)
- `diffusion_model`, `unet`, `gguf_unet`: convert_old_quants(sd, "", metadata) -> prefix, removed
  (and converted again) when keys carry it -> model_config_from_unet(sd, ""), then the diffusers
  MMDiT conversion when nothing was found
- `nunchaku`: not detected

The file format follows the extension: a safetensors header (`.safetensors`, `.sft`), a gguf
file read up to its tensor infos (`.gguf`, the rules of the gguf custom node's `load_gguf_sd`), or a zip
pickle opened with `torch.load(mmap=True, weights_only=True)` (`.ckpt`, `.pt`, `.pth`, `.bin`).

The class name ComfyUI returns is the structure; there is no table of our own.
The fingerprint (variant detection) is the JSON-able part of its unet config.

The config ComfyUI returns builds the model on `meta` (`get_model(sd, prefix,
device="meta")`), and the built model's `model_sampling` part gives the kind of sampling and the profile
defaults (`detect_sampling`). Only three small tensors that ComfyUI reads the value of are read from the
file: SD20's `output_blocks.11.1.transformer_blocks.0.norm1.bias` and SDXL's `edm_vpred.sigma_max` and
`edm_vpred.sigma_min`. A checkpoint's CLIP is built on `meta` too, for its default layer (`clip_skip`).
`detect` and `detect_sampling` share one cache: a file is read once per load type, size and mtime.

Every way this can fail is reported as "undetectable" with a reason; nothing here raises.

`parts` tells whether the file carries a VAE and a text encoder, from the
same config ComfyUI returns (the profile-less load_type and the checkpoint check).
"""

import json
import os
import struct
import threading

from . import sampling_kind

# The same sanity limit as paths.get_model_internal_name.
HEADER_LIMIT = 10 * 1024 * 1024
UNDETECTED_LOAD_TYPES = ("nunchaku",)
# The parts check still leaves gguf alone.
PARTS_UNDETECTED_LOAD_TYPES = ("gguf_unet", "nunchaku")
SAFETENSORS_EXTENSIONS = (".safetensors", ".sft")
GGUF_EXTENSIONS = (".gguf",)
PICKLE_EXTENSIONS = (".ckpt", ".pt", ".pth", ".bin")
GGUF_PREFIX = "model.diffusion_model."
SD20_VALUE_KEY = "output_blocks.11.1.transformer_blocks.0.norm1.bias"
EDM_VALUE_KEYS = ("edm_vpred.sigma_max", "edm_vpred.sigma_min")

_CACHE = {}
_CACHE_LOCK = threading.Lock()

# safetensors dtype names to torch dtype attribute names. Detection only looks
# at shapes, so an unlisted dtype falls back to float16.
_DTYPES = {
    "F64": "float64", "F32": "float32", "F16": "float16", "BF16": "bfloat16",
    "F8_E4M3": "float8_e4m3fn", "F8_E5M2": "float8_e5m2",
    "I64": "int64", "I32": "int32", "I16": "int16", "I8": "int8", "U8": "uint8", "BOOL": "bool",
}


def _result(architecture=None, fingerprint=None, reason=None):
    return {"architecture": architecture, "fingerprint": fingerprint, "reason": reason}


def _sampling(kind, clip_only=False, defaults=None, undetermined=(), reason=None):
    return {"kind": kind, "clip_only": clip_only, "defaults": dict(defaults or {}),
            "undetermined": list(undetermined), "reason": reason}


def _unknown(reason):
    return _sampling("unknown", None, {}, sampling_kind.MODEL_SAMPLING_FIELDS, reason)


def clear_cache():
    with _CACHE_LOCK:
        _CACHE.clear()


class _Undetectable(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def read_header(path):
    """`(tensors, metadata)`: the header's tensor entries and its `__metadata__` (or None)."""
    try:
        with open(path, "rb") as handle:
            raw_size = handle.read(8)
            if len(raw_size) != 8:
                raise _Undetectable("header_unreadable")
            size = struct.unpack("<Q", raw_size)[0]
            if size > HEADER_LIMIT:
                raise _Undetectable("header_too_large")
            raw = handle.read(size)
    except OSError:
        raise _Undetectable("header_unreadable")
    if len(raw) != size:
        raise _Undetectable("header_unreadable")
    try:
        header = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise _Undetectable("header_unreadable")
    if not isinstance(header, dict):
        raise _Undetectable("header_unreadable")
    metadata = header.pop("__metadata__", None)
    return header, (dict(metadata) if isinstance(metadata, dict) else None)


def _header_entries(header):
    return {name: (_DTYPES.get(entry.get("dtype"), "float16"), entry.get("shape") or [])
            for name, entry in header.items() if isinstance(entry, dict)}


# ── gguf ────────────────────────────────────────────────────────────────────

# GGUF value types: their struct format, or None for a string and an array.
_GGUF_SCALARS = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q",
                 12: "<d"}
_GGUF_STRING, _GGUF_ARRAY = 8, 9
# Far above any real file; a corrupt count would otherwise read the whole file.
_GGUF_COUNT_LIMIT = 10_000_000


class _GgufReader(object):
    def __init__(self, handle):
        self.handle = handle

    def take(self, size):
        raw = self.handle.read(size)
        if len(raw) != size:
            raise _Undetectable("header_unreadable")
        return raw

    def unpack(self, fmt):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))[0]

    def count(self, fmt):
        value = self.unpack(fmt)
        if value > _GGUF_COUNT_LIMIT:
            raise _Undetectable("header_unreadable")
        return value

    def string(self, fmt):
        size = self.count(fmt)
        try:
            return self.take(size).decode("utf-8")
        except UnicodeDecodeError:
            raise _Undetectable("header_unreadable")

    def value(self, kind, fmt):
        if kind in _GGUF_SCALARS:
            return self.unpack(_GGUF_SCALARS[kind])
        if kind == _GGUF_STRING:
            return self.string(fmt)
        if kind == _GGUF_ARRAY:
            item = self.unpack("<I")
            return [self.value(item, fmt) for _ in range(self.count(fmt))]
        raise _Undetectable("header_unreadable")


def read_gguf(path):
    """`(tensors, metadata)` of a gguf file, read up to its tensor infos (the data is never read):
    `tensors` maps the tensor name to its dims (gguf order), `metadata` the key-value pairs."""
    try:
        with open(path, "rb") as handle:
            reader = _GgufReader(handle)
            if reader.take(4) != b"GGUF":
                raise _Undetectable("header_unreadable")
            version = reader.unpack("<I")
            fmt = "<I" if version == 1 else "<Q"
            tensor_count = reader.count(fmt)
            kv_count = reader.count(fmt)
            metadata = {}
            for _ in range(kv_count):
                key = reader.string(fmt)
                metadata[key] = reader.value(reader.unpack("<I"), fmt)
            tensors = {}
            for _ in range(tensor_count):
                name = reader.string(fmt)
                dims = [reader.unpack(fmt) for _ in range(reader.count("<I"))]
                reader.unpack("<I")  # type
                reader.unpack("<Q")  # offset
                tensors[name] = dims
    except (OSError, struct.error):
        raise _Undetectable("header_unreadable")
    return tensors, metadata


def _gguf_entries(tensors, metadata):
    """The tensors as the gguf custom node's `load_gguf_sd` gives them: only those under
    `model.diffusion_model.` (without it) when there are any; the shape is `comfy.gguf.orig_shape.{the
    name in the file}` when present, else the reversed dims, and for an `sdxl` architecture a
    `.proj_in.weight` or `.proj_out.weight` loses its trailing 1s while it has more than 2 dims."""
    has_prefix = any(name.startswith(GGUF_PREFIX) for name in tensors)
    architecture = metadata.get("general.architecture")
    entries = {}
    for name, dims in tensors.items():
        key = name
        if has_prefix:
            if not name.startswith(GGUF_PREFIX):
                continue
            key = name[len(GGUF_PREFIX):]
        orig = metadata.get("comfy.gguf.orig_shape." + name)
        if isinstance(orig, list) and all(isinstance(v, int) for v in orig):
            shape = [int(v) for v in orig]
        else:
            shape = [int(v) for v in reversed(dims)]
            if architecture == "sdxl" and name.endswith((".proj_in.weight", ".proj_out.weight")):
                while len(shape) > 2 and shape[-1] == 1:
                    shape = shape[:-1]
        entries[key] = ("float16", shape)
    return entries


# ── reading a file ──────────────────────────────────────────────────────────

class _Source(object):
    """What was read from a file: `entries` maps a tensor name to `(dtype, shape)` (a torch dtype
    attribute name, or a dtype object for a pickle), `metadata` is the safetensors metadata (or None),
    `fmt` is `safetensors`, `gguf` or `pickle`, `pickled` the loaded tensors of a pickle."""

    def __init__(self, path, fmt, entries, metadata=None, pickled=None):
        self.path = path
        self.fmt = fmt
        self.entries = entries
        self.metadata = metadata
        self.pickled = pickled or {}


def _read_pickle(path):
    try:
        with open(path, "rb") as handle:
            magic = handle.read(4)
    except OSError:
        raise _Undetectable("header_unreadable")
    if magic != b"PK\x03\x04":
        # Not a zip: an old pickle, which torch.load cannot open without running it.
        raise _Undetectable("header_unreadable")
    import torch
    try:
        document = torch.load(path, map_location="cpu", mmap=True, weights_only=True)
    except Exception:  # noqa: BLE001 - whatever torch cannot open is unreadable
        raise _Undetectable("header_unreadable")
    if isinstance(document, dict) and isinstance(document.get("state_dict"), dict):
        document = document["state_dict"]
    if not isinstance(document, dict):
        raise _Undetectable("header_unreadable")
    pickled = {k: v for k, v in document.items() if isinstance(k, str) and hasattr(v, "shape")}
    entries = {k: (getattr(v, "dtype", None), list(v.shape)) for k, v in pickled.items()}
    return _Source(path, "pickle", entries, None, pickled)


def read_source(path):
    """The file's tensors by its extension. Raises `_Undetectable`."""
    lower = str(path).lower()
    if lower.endswith(SAFETENSORS_EXTENSIONS):
        header, metadata = read_header(path)
        return _Source(path, "safetensors", _header_entries(header), metadata)
    if lower.endswith(GGUF_EXTENSIONS):
        tensors, metadata = read_gguf(path)
        return _Source(path, "gguf", _gguf_entries(tensors, metadata))
    if lower.endswith(PICKLE_EXTENSIONS):
        return _read_pickle(path)
    raise _Undetectable("unsupported_format")


def _state_dict(torch, source):
    """Shape-only tensors. A `.scale_input` scalar is read by ComfyUI's conversion
    (`.item()`), so it is a real zero instead of a meta tensor."""
    state_dict = {}
    for name, (dtype, shape) in source.entries.items():
        if dtype is None or isinstance(dtype, str):
            dtype = getattr(torch, dtype or "float16", torch.float16)
        if name.endswith(".scale_input"):
            state_dict[name] = torch.zeros(shape, dtype=torch.float32)
        else:
            state_dict[name] = torch.empty(shape, dtype=dtype, device="meta")
    return state_dict


def _metadata(source):
    return dict(source.metadata) if source.metadata is not None else None


class _Found(object):
    """ComfyUI's verdict: the config, the state dict and prefix it builds the model from, and the prefix
    the diffusion model order removed (to find a tensor in the file again)."""

    def __init__(self, config, state_dict, prefix, removed):
        self.config = config
        self.state_dict = state_dict
        self.prefix = prefix
        self.removed = removed


def _diffusion_order(torch, model_detection, comfy_utils, source):
    """`load_diffusion_model_state_dict`'s order. A `_Found`, or None."""
    state_dict, metadata = comfy_utils.convert_old_quants(_state_dict(torch, source), "", metadata=_metadata(source))
    prefix = model_detection.unet_prefix_from_state_dict(state_dict)
    stripped = {k[len(prefix):]: v for k, v in state_dict.items() if k.startswith(prefix)} if prefix else {}
    removed = ""
    if stripped:
        state_dict = stripped
        removed = prefix
        state_dict, metadata = comfy_utils.convert_old_quants(state_dict, "", metadata=metadata)
    config = model_detection.model_config_from_unet(state_dict, "", metadata=metadata)
    if config is None:
        converted = model_detection.convert_diffusers_mmdit(state_dict, "")
        if converted is not None:
            config = model_detection.model_config_from_unet(converted, "", metadata=metadata)
            state_dict = converted
    return _Found(config, state_dict, "", removed) if config is not None else None


def _comfy_found(source, load_type):
    """ComfyUI's verdict for the file, or None.

    Imported at call time so that loading this module never pulls in torch or
    ComfyUI's model code (and a test can stand in for them).
    """
    import torch
    import comfy.model_detection as model_detection
    import comfy.utils as comfy_utils

    if load_type == "checkpoint":
        state_dict = _state_dict(torch, source)
        prefix = model_detection.unet_prefix_from_state_dict(state_dict)
        converted, converted_metadata = comfy_utils.convert_old_quants(state_dict, prefix, metadata=_metadata(source))
        config = model_detection.model_config_from_unet(converted, prefix, metadata=converted_metadata)
        if config is not None:
            return _Found(config, converted, prefix, "")
    return _diffusion_order(torch, model_detection, comfy_utils, source)


def _comfy_config(header, metadata, load_type):
    """The model config ComfyUI returns for a safetensors header, or None."""
    found = _comfy_found(_Source(None, "safetensors", _header_entries(header), metadata), load_type)
    return found.config if found is not None else None


def comfy_detect(header, metadata, load_type):
    """ComfyUI's verdict: `(class name or None, unet config or None)`."""
    config = _comfy_config(header, metadata, load_type)
    if config is None:
        return None, None
    return type(config).__name__, dict(getattr(config, "unet_config", {}) or {})


def comfy_parts(header, metadata, load_type):
    """`(vae, text_encoder)` as ComfyUI's checkpoint loader (`comfy/sd.py`) would find them, or None
    when ComfyUI does not detect the header.

    VAE: a header key starts with one of the config's `vae_key_prefix`. Text encoder: the config's
    `clip_target` is not None and its `process_clip_state_dict` picks something (SDXL's weights sit
    under `conditioner.embedders.`, not under its `text_encoder_key_prefix`). Each call gets its own
    dict, because ComfyUI's processing pops keys from the dict it is given.
    """
    import torch

    config = _comfy_config(header, metadata, load_type)
    if config is None:
        return None
    names = [name for name, entry in header.items() if isinstance(entry, dict)]
    source = _Source(None, "safetensors", _header_entries(header))
    vae_prefixes = tuple(getattr(config, "vae_key_prefix", None) or ())
    vae = bool(vae_prefixes) and any(name.startswith(vae_prefixes) for name in names)
    text_encoder = False
    if config.clip_target(state_dict=_state_dict(torch, source)) is not None:
        text_encoder = bool(config.process_clip_state_dict(_state_dict(torch, source)))
    return vae, text_encoder


# ── the kind of sampling ────────────────────────────────────────────────────

def _is_config_of(config, name):
    """The config is ComfyUI's `supported_models.<name>` or a subclass of it."""
    import comfy.supported_models as supported
    cls = getattr(supported, name, None)
    return isinstance(cls, type) and isinstance(config, cls)


def _value_keys(found):
    """The tensors in the state dict whose value ComfyUI reads while building the model."""
    keys = []
    if _is_config_of(found.config, "SD20"):
        keys.append(found.prefix + SD20_VALUE_KEY)
    if _is_config_of(found.config, "SDXL"):
        keys.extend(k for k in EDM_VALUE_KEYS if k in found.state_dict)
    return keys


def _needs_value(found):
    """A gguf file's values are not read: SD20 always reads one, SDXL when it has `edm_vpred`."""
    if _is_config_of(found.config, "SD20"):
        return True
    return _is_config_of(found.config, "SDXL") and any(k in found.state_dict for k in EDM_VALUE_KEYS)


def _read_values(source, names):
    """`{name in the file: tensor}` for the given names that the file has."""
    if source.fmt == "pickle":
        return {name: source.pickled[name] for name in names if name in source.pickled}
    wanted = [name for name in names if name in source.entries]
    if not wanted:
        return {}
    from safetensors import safe_open
    with safe_open(source.path, framework="pt", device="cpu") as handle:
        return {name: handle.get_tensor(name) for name in wanted}


def _build_part(source, found):
    """The `model_sampling` part of the model built on `meta`. Raises on a failed build."""
    state_dict = found.state_dict
    keys = _value_keys(found)
    if keys:
        values = _read_values(source, [found.removed + key for key in keys])
        state_dict = dict(state_dict)
        for key in keys:
            if found.removed + key in values:
                state_dict[key] = values[found.removed + key]
    model = found.config.get_model(state_dict, found.prefix, device="meta")
    return getattr(model, "model_sampling", None)


_NO_LAYER = object()


def _clip_layer(part):
    layer = getattr(part, "layer", _NO_LAYER)
    if layer == "last":
        return -1
    if layer == "hidden":
        return int(part.layer_idx)
    return _NO_LAYER


def _clip_default(found):
    """`(clip_only, clip_skip or None, reason or None)` for a checkpoint: the config's CLIP is
    built on `meta` and the layer of it and its direct parts read; parts that differ leave clip_skip
    undetermined."""
    target = found.config.clip_target(state_dict=found.state_dict)
    if target is None:
        return False, None, None
    clip_class = getattr(target, "clip", None)
    if getattr(clip_class, "__module__", None) not in sampling_kind.CLIP_ONLY_MODULES:
        return False, None, None
    try:
        clip = clip_class(**dict(getattr(target, "params", None) or {}, device="meta"))
    except Exception:  # noqa: BLE001 - any failure to build is "undetermined"
        return True, None, "build_failed"
    children = getattr(clip, "named_children", None)
    parts = [part for _name, part in children()] if callable(children) else list(vars(clip).values())
    layers = {layer for layer in (_clip_layer(p) for p in [clip] + parts) if layer is not _NO_LAYER}
    if len(layers) > 1:
        return True, None, "clip_layers_differ"
    if not layers:
        return True, None, "build_failed"
    return True, layers.pop(), None


def _sampling_of(source, found, load_type):
    """The kind and the profile defaults of the found model."""
    if source.fmt == "gguf" and _needs_value(found):
        return _unknown("gguf_value_needed")
    try:
        part = _build_part(source, found)
    except Exception:  # noqa: BLE001 - get_model failing on meta is "undetermined" (D-g)
        return _unknown("build_failed")
    kind, defaults = sampling_kind.defaults_of(part)
    undetermined = []
    reason = None
    clip_only = False
    if load_type == "checkpoint":
        try:
            clip_only, clip_skip, clip_reason = _clip_default(found)
        except Exception:  # noqa: BLE001 - the config's own clip_target failing is "undetermined" too
            clip_only, clip_skip, clip_reason = True, None, "build_failed"
        if clip_only and clip_skip is None:
            undetermined.append("clip_skip")
            reason = clip_reason
        elif clip_only:
            defaults["clip_skip"] = clip_skip
    if (kind == "discrete" and defaults.get("model_sampling_method") == "eps"
            and sampling_kind.has_vpred_mark(source.path)):
        defaults.pop("model_sampling_method", None)
        defaults.pop("zsnr", None)
        undetermined.extend(["model_sampling_method", "zsnr"])
        reason = reason or "vpred_filename"
    undetermined.sort(key=sampling_kind.MODEL_SAMPLING_FIELDS.index)
    return _sampling(kind, clip_only, defaults, undetermined, reason)


def _analyze(path, load_type, with_sampling=True):
    """`(structure, sampling)` of the file read as `load_type`. Without `with_sampling` the model is not
    built and `sampling` is None when ComfyUI found the model (the Selector's run detects the structure
    only)."""
    try:
        source = read_source(path)
    except _Undetectable as exc:
        return _result(reason=exc.reason), _unknown(exc.reason)
    try:
        found = _comfy_found(source, load_type)
    except Exception:  # noqa: BLE001 - any failure inside ComfyUI is "undetectable"
        return _result(reason="detection_failed"), _unknown("detection_failed")
    if found is None:
        return _result(reason="detection_none"), _unknown("detection_none")
    from .model_variants import fingerprint
    structure = _result(type(found.config).__name__,
                        fingerprint(dict(getattr(found.config, "unet_config", {}) or {})))
    return structure, (_sampling_of(source, found, load_type) if with_sampling else None)


def _remembered(path, load_type, with_sampling=True):
    """`{"structure", "sampling"}`, from the cache unless the file's size or mtime changed. Keyed by
    path and load type, so a file read another way is read again. Without `with_sampling` only the
    structure is needed: an entry whose sampling is not known yet (None) answers it, and a new entry is
    made without building the model; the sampling is added when it is asked for."""
    if load_type in UNDETECTED_LOAD_TYPES:
        return {"structure": _result(reason="load_type_unsupported"), "sampling": _unknown("load_type_unsupported")}
    if not path or not os.path.isfile(path):
        return {"structure": _result(reason="missing"), "sampling": _unknown("missing")}
    try:
        stat = os.stat(path)
    except OSError:
        return {"structure": _result(reason="missing"), "sampling": _unknown("missing")}
    key = (os.path.normcase(os.path.abspath(path)), load_type)
    stamp = (stat.st_size, stat.st_mtime_ns)
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
    if cached and cached[0] == stamp and (not with_sampling or cached[1]["sampling"] is not None):
        return json.loads(json.dumps(cached[1]))
    structure, sampling = _analyze(path, load_type, with_sampling)
    result = {"structure": structure, "sampling": sampling}
    with _CACHE_LOCK:
        _CACHE[key] = (stamp, result)
    return json.loads(json.dumps(result))


def detect(path, load_type="checkpoint"):
    """The structure of the model at `path` read as `load_type`: `{"architecture", "fingerprint",
    "reason"}`. Remembered by path, load type, size and mtime (shared with `detect_sampling`). The model
    is never built here."""
    return _remembered(path, load_type, with_sampling=False)["structure"]


def detect_sampling(path, load_type="checkpoint"):
    """The kind of sampling of the model at `path` read as `load_type`: `{"kind", "clip_only",
    "defaults", "undetermined", "reason"}`. Shares `detect`'s cache. Only the Selector's load calls it."""
    return _remembered(path, load_type)["sampling"]


# ── the parts ───────────────────────────────────────────────────────────────

def _parts_result(vae=None, text_encoder=None, reason=None):
    return {"vae": vae, "text_encoder": text_encoder, "reason": reason}


def _parts_uncached(path, load_type):
    if not path.lower().endswith(".safetensors"):
        return _parts_result(reason="unsupported_format")
    try:
        header, metadata = read_header(path)
    except _Undetectable as exc:
        return _parts_result(reason=exc.reason)
    try:
        found = comfy_parts(header, metadata, load_type)
    except Exception:  # noqa: BLE001 - any failure inside ComfyUI is "undetectable"
        return _parts_result(reason="detection_failed")
    if found is None:
        return _parts_result(reason="detection_none")
    return _parts_result(found[0], found[1])


def parts(path, load_type="checkpoint"):
    """Whether the model at `path` carries a VAE and a text encoder: `{"vae", "text_encoder",
    "reason"}`, both None with the same reason codes as `detect` when it cannot tell. Remembered like
    `detect`. A gguf file is not checked."""
    if load_type in PARTS_UNDETECTED_LOAD_TYPES:
        return _parts_result(reason="load_type_unsupported")
    if not path or not os.path.isfile(path):
        return _parts_result(reason="missing")
    try:
        stat = os.stat(path)
    except OSError:
        return _parts_result(reason="missing")
    key = (os.path.normcase(os.path.abspath(path)), load_type, "parts")
    stamp = (stat.st_size, stat.st_mtime_ns)
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
    if cached and cached[0] == stamp:
        return dict(cached[1])
    result = _parts_uncached(path, load_type)
    with _CACHE_LOCK:
        _CACHE[key] = (stamp, result)
    return dict(result)
