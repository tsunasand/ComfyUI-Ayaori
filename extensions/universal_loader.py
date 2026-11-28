"""Ayaori Universal Loader: loads the MODEL, CLIP and VAE an Ayaori Profile Config describes.

The Config is the only input. What to read comes from `model.load` (the type,
the weight dtype, the external text encoders and VAE), checked first with the
same rules Ayaori Profile Selector uses, so a Config that never went through a
Selector cannot load something the Selector would have refused.

Every ComfyUI part (comfy.sd, comfy.utils, folder_paths, nodes) is looked up
when it is used, not at import, so the loader follows the running ComfyUI.

gguf files are read through an installed gguf custom node, found from the node
classes ComfyUI actually registered: `UnetLoaderGGUF` for the city96 family
(including forks such as Rebel) and `LoaderGGUF` for calcuis. Nothing about
those packs is copied here; their accepted model types are read from their own
modules on every run.

The node keeps the last set it loaded and the key it was loaded with. A run
with the same key returns that set without touching the files.

The model sampling settings are applied here, right after the load, so the
MODEL and CLIP that leave this node are already set up and can go straight to
a sampler. The values come from the Config (`Profile`) or from this node's own
fields (`Local`), are checked before any weights are read, and are applied by
ComfyUI's own ModelSampling nodes to a copy of the held set every run (the held
set itself is never patched, so changing only the sampling does not reload).
Which settings apply is decided by the kind of the loaded MODEL's own
`model_sampling` part, never by a name. A patch that fails stops the run: a
MODEL without the settings it was promised must not reach a sampler.
"""
import contextlib
import importlib
import inspect
import os
import sys

from ..core import model_structure
from ..core import profile_config
from ..core import sampling_kind
from ..shared import messages
from ..shared import safe_paths

NODE = "Ayaori Universal Loader"
CLIP_DEVICES = ["default", "cpu"]
GGUF_DTYPES = ["default", "target", "float32", "float16", "bfloat16"]
SAMPLING_SOURCES = ["Profile", "Local"]

# A flow or cascade shift this close to the part's own is not applied.
SHIFT_TOLERANCE = 0.000001
# The sampling fields of this node, in the order the info lists them. The
# Config calls the method `method`; this node's field is `sampling`.
SAMPLING_FIELDS = ("sampling", "clip_skip", "zsnr", "shift", "flux_max_shift", "flux_base_shift",
                   "flux_width", "flux_height")
# The fields each kind of sampling uses (clip_skip is decided by the CLIP, not the kind).
_USED_BY_KIND = {
    "discrete": ("sampling", "zsnr"),
    "flow": ("shift",),
    "cascade": ("shift",),
    "flux": ("flux_max_shift", "flux_base_shift", "flux_width", "flux_height"),
    "other": (),
}

# The weight dtype choices of ComfyUI's own UNETLoader, mapped the same way.
_WEIGHT_DTYPE_OPTIONS = {
    "default": (),
    "fp8_e4m3fn": (("dtype", "float8_e4m3fn"),),
    "fp8_e4m3fn_fast": (("dtype", "float8_e4m3fn"), ("fp8_optimizations", True)),
    "fp8_e5m2": (("dtype", "float8_e5m2"),),
}

# The city96 family reads these without an architecture of its own list: no
# key at all, or the two names calcuis writes into files it converted.
_COMPATIBILITY_ARCHS = (None, "pig", "cow")
# `general.type` values of a vision part. One chosen as a text encoder is not
# something this node handles (an mmproj a backend finds next to its text
# encoder on its own is a different thing and is left to the backend).
_VISION_TYPES = ("clip-vision", "mmproj")
# Packs that can read model types the city96 releases do not list, named in
# the stop so the person knows what to install.
_EXTRA_ARCH_PACKS = "ComfyUI-GGUF-Rebel, gguf (calcuis)"

_SETTINGS_SUFFIX = ". Fix these in Ayaori Profile Selector."


class _Stop(ValueError):
    """A stop this node decided on, with its message already written. Kept
    apart from the ValueErrors the gguf packs raise, so wrapping a pack's
    failure never rewraps one of these."""


def _stop(key, **params):
    raise _Stop(messages.text(key, **params))


@contextlib.contextmanager
def _assembling(backend, name):
    """Any failure while a gguf pack reads a file or the part is put
    together stops with the pack, the file and the original error, and no
    other pack is tried."""
    try:
        yield
    except _Stop:
        raise
    except Exception as exc:  # noqa: BLE001
        _stop("gguf_load_failed", backend=backend.label, name=name, error=f"{type(exc).__name__}: {exc}")


def _module(name):
    module = sys.modules.get(name)
    return module if module is not None else importlib.import_module(name)


def _torch():
    return _module("torch")


def _embeddings():
    return _module("folder_paths").get_folder_paths("embeddings")


def _file_state(path):
    """Path, size and modification time: what tells a reload is needed. A
    rewrite that keeps all three cannot be seen, as with ComfyUI's own loaders.
    The path is the one links resolve to, so pointing a link (or a linked
    folder) at another file reads again even when the name stays the same."""
    stat = os.stat(path)
    return (os.path.normcase(os.path.realpath(path)), stat.st_size, stat.st_mtime_ns)


def _is_gguf(path):
    return path.lower().endswith(".gguf")


# ── gguf backends ───────────────────────────────────────────────────────────

class _Backend(object):
    """One installed gguf pack, with the parts this node uses. The accepted
    model types are read from the pack's module each time they are asked for."""

    def __init__(self, kind, name, origin, read_model, read_text, ops, patcher, archs, label):
        self.kind = kind
        self.name = name
        self.origin = origin
        # What the record line and the stops show: the pack's folder name.
        # ComfyUI names a custom node's module after its full path, which is
        # exact but hard to read.
        self.label = label
        self.read_model = read_model
        self.read_text = read_text
        self.ops = ops
        self.patcher = patcher
        self._archs = archs

    @property
    def identity(self):
        return (self.kind, self.name, self.origin)

    def model_archs(self):
        return self._archs()[0]

    def text_archs(self):
        return self._archs()[1]

    def accepts_model(self, arch):
        if self.kind == "city96":
            return arch in _COMPATIBILITY_ARCHS or arch in self.model_archs()
        return arch in _COMPATIBILITY_ARCHS or arch in self.model_archs() or arch in self.text_archs()

    def accepts_text(self, arch):
        if self.kind == "city96":
            # The city96 family refuses text encoders without a real
            # architecture (it treats those files as incompatible).
            return arch is not None and arch in self.text_archs()
        return arch is None or arch in self.model_archs() or arch in self.text_archs()


def _registered(node_class_name):
    nodes = sys.modules.get("nodes")
    mapping = getattr(nodes, "NODE_CLASS_MAPPINGS", None)
    if not isinstance(mapping, dict):
        return None
    return mapping.get(node_class_name)


def _origin(module, fallback):
    return os.path.normcase(os.path.abspath(module.__file__)) if getattr(module, "__file__", None) else fallback


def _folder_label(module, fallback):
    """The name of the folder the pack's module lives in (`ComfyUI-GGUF`,
    `gguf`); without a file, the last part of the module name."""
    path = getattr(module, "__file__", None)
    if path:
        folder = os.path.basename(os.path.dirname(os.path.abspath(path)))
        if folder:
            return folder
    return fallback.replace("\\", "/").rstrip("/").split("/")[-1].split(".")[-1] or fallback


def _city96_backend():
    node_class = _registered("UnetLoaderGGUF")
    if node_class is None:
        return None
    try:
        nodes_module = _module(node_class.__module__)
        package = nodes_module.__package__ or node_class.__module__.rpartition(".")[0]
        loader = _module(f"{package}.loader")
        ops = _module(f"{package}.ops")
    except Exception:  # noqa: BLE001 - a pack that cannot be imported is not a candidate
        return None
    parts = (getattr(loader, "gguf_sd_loader", None), getattr(loader, "gguf_clip_loader", None),
             getattr(ops, "GGMLOps", None), getattr(nodes_module, "GGUFModelPatcher", None))
    if any(part is None for part in parts) or not hasattr(loader, "IMG_ARCH_LIST") or not hasattr(loader, "TXT_ARCH_LIST"):
        return None
    return _Backend("city96", package, _origin(nodes_module, package), parts[0], parts[1], parts[2], parts[3],
                    lambda: (set(loader.IMG_ARCH_LIST), set(loader.TXT_ARCH_LIST)), _folder_label(nodes_module, package))


def _calcuis_backend():
    node_class = _registered("LoaderGGUF")
    if node_class is None:
        return None
    try:
        module = _module(node_class.__module__)
    except Exception:  # noqa: BLE001
        return None
    parts = (getattr(module, "load_gguf_sd", None), getattr(module, "load_gguf_clip", None),
             getattr(module, "GGMLOps", None), getattr(module, "GGUFModelPatcher", None))
    arrays = getattr(module, "arrays", None)
    if any(part is None for part in parts) or not isinstance(arrays, dict) \
            or "PIG_ARCH_LIST" not in arrays or "TXT_ARCH_LIST" not in arrays:
        return None
    return _Backend("calcuis", node_class.__module__, _origin(module, node_class.__module__),
                    parts[0], parts[1], parts[2], parts[3],
                    lambda: (set(module.arrays["PIG_ARCH_LIST"]), set(module.arrays["TXT_ARCH_LIST"])),
                    _folder_label(module, node_class.__module__))


def _backends():
    """The usable packs in the order they are tried: the city96 family first."""
    return [backend for backend in (_city96_backend(), _calcuis_backend()) if backend is not None]


def _gguf_fields(path):
    """`general.architecture` and `general.type` of a gguf file (None when the key is absent).
    A file whose header cannot be read, or whose values are not strings, stops the node."""
    name = os.path.basename(path)
    try:
        _tensors, metadata = model_structure.read_gguf(path)
    except Exception as exc:  # noqa: BLE001
        _stop("gguf_file_unreadable", name=name, reason=getattr(exc, "reason", None) or str(exc) or type(exc).__name__)
    values = []
    for key in ("general.architecture", "general.type"):
        value = metadata.get(key)
        if value is not None and not isinstance(value, str):
            _stop("gguf_file_unreadable", name=name, reason=f"{key} is not a string")
        values.append(value)
    return values[0], values[1]


def _aux_files(path):
    """The files next to a gguf text encoder that a backend may read with it:
    an mmproj (`.gguf`) or a tokenizer (`.safetensors`). Both packs take the
    first match in the folder's listing order, so the order is kept as listed:
    the same files in another order can change which one a pack picks."""
    folder = os.path.dirname(path)
    found = []
    try:
        names = os.listdir(folder)
    except OSError:
        return ()
    for name in names:
        lower = name.lower()
        if (lower.endswith(".gguf") and "mmproj" in lower) or (lower.endswith(".safetensors") and "tokenizer" in lower):
            try:
                found.append(_file_state(os.path.join(folder, name)))
            except OSError:
                continue
    return tuple(found)


# ── the node ────────────────────────────────────────────────────────────────

class AyaoriUniversalLoader:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "ayaori_profile_config": ("AYAORI_PROFILE_CONFIG",),
                # Where the text encoders are placed, on every path that reads
                # one (external, gguf and the one inside a checkpoint).
                "clip_device": (CLIP_DEVICES, {"default": "default"}),
                # The three gguf settings apply only when the MODEL is a gguf
                # file. They stay visible: the Config arrives only at run time.
                "dequant_dtype": (GGUF_DTYPES, {"default": "default"}),
                "patch_dtype": (GGUF_DTYPES, {"default": "default"}),
                "patch_on_device": ("BOOLEAN", {"default": False}),
                # Where the model sampling values come from: the profile (the
                # Config) or the fields below. The frontend greys out the
                # fields that do not apply.
                "sampling_source": (SAMPLING_SOURCES, {"default": "Profile"}),
                "sampling": (list(profile_config.MODEL_SAMPLING_METHODS), {"default": "eps"}),
                "clip_skip": ("INT", {"default": -2, "min": -24, "max": 0, "step": 1}),
                "zsnr": ("BOOLEAN", {"default": False}),
                "shift": ("FLOAT", {"default": 3.0, "min": 0.0, "max": 100.0, "step": 0.01}),
                "flux_max_shift": ("FLOAT", {"default": 1.15, "min": 0.0, "max": 100.0, "step": 0.01}),
                "flux_base_shift": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 100.0, "step": 0.01}),
                # Not in a profile: always this node's, as with ComfyUI's ModelSamplingFlux.
                "flux_width": ("INT", {"default": 1024, "min": 16, "max": 8192, "step": 8}),
                "flux_height": ("INT", {"default": 1024, "min": 16, "max": 8192, "step": 8}),
            },
        }

    RETURN_TYPES = ("MODEL", "CLIP", "VAE", "STRING")
    RETURN_NAMES = ("model", "clip", "vae", "info")
    FUNCTION = "load"
    CATEGORY = "Ayaori/Loader"

    def __init__(self):
        # The last set this instance loaded, as (key, (model, clip, vae)),
        # before any sampling: the sampling is applied to it on every run.
        self._held = None

    def load(self, ayaori_profile_config, clip_device="default", dequant_dtype="default", patch_dtype="default",
             patch_on_device=False, sampling_source="Profile", sampling="eps", clip_skip=-2, zsnr=False, shift=3.0,
             flux_max_shift=1.15, flux_base_shift=0.5, flux_width=1024, flux_height=1024):
        plan = _plan(ayaori_profile_config, clip_device, dequant_dtype, patch_dtype, patch_on_device)
        # Checked before any weights are read, so a wrong value costs no load.
        values = _sampling_values(ayaori_profile_config, sampling_source, {
            "sampling": sampling, "clip_skip": clip_skip, "zsnr": zsnr, "shift": shift,
            "flux_max_shift": flux_max_shift, "flux_base_shift": flux_base_shift,
            "flux_width": flux_width, "flux_height": flux_height})
        if self._held is not None and self._held[0] == plan["key"]:
            print("[AyaoriUniversalLoader] reused the held models (no file read)", flush=True)
            loaded = self._held[1]
        else:
            # Dropped before reading, so a failure part way never leaves the
            # previous set to be returned for a key it does not belong to.
            self._held = None
            loaded = _load(plan)
            self._held = (plan["key"], loaded)
            # One line per read, like ComfyUI's own loaders: which files were read
            # and through which gguf pack, so a reload (or its absence) is visible.
            print(f"[AyaoriUniversalLoader] loaded: {_describe(plan)}", flush=True)
        model, clip, vae = loaded
        model, clip, info = _apply_sampling(model, clip, values, ayaori_profile_config,
                                            os.path.basename(plan["model_path"]))
        print(f"[AyaoriUniversalLoader] sampling: {' | '.join(info)}", flush=True)
        return (model, clip, vae, "\n".join(info))


def _plan(config, clip_device, dequant_dtype, patch_dtype, patch_on_device):
    """Everything the load needs, resolved and checked without reading any weights,
    and the key the result is held under."""
    if config is None:
        _stop("loader_config_missing")
    try:
        profile_config.validate_config(config)
    except profile_config.ProfileConfigError as exc:
        _stop("loader_config_invalid", detail=exc.detail or exc.kind)

    load = config["model"]["load"]
    load_type = load["type"]
    names = list(load["text_encoders"]["names"])
    te_type = load["text_encoders"]["type"]
    _check_settings(config, load, names, te_type)
    if load_type == "nunchaku":
        _stop("loader_type_unsupported", load_type=load_type)

    selected = config["model"]["selected_path"]
    model_path = safe_paths.resolve_registered_model(selected)
    if not model_path:
        _stop("loader_model_not_found", name=selected)
    if (load_type == "gguf_unet") != _is_gguf(model_path):
        _stop("loader_extension_mismatch", load_type=load_type, name=os.path.basename(model_path))

    te_paths = [_resolve_part("text_encoders", name, f"text_encoder_{index}") for index, name in enumerate(names, 1)]
    vae_path = _resolve_part("vae", load["vae"], "vae_name") if load["vae"] else None

    plan = {
        "load_type": load_type, "model_path": model_path, "weight_dtype": load["weight_dtype"],
        "te_paths": te_paths, "te_type": te_type, "vae_path": vae_path, "clip_device": clip_device,
        "gguf": (dequant_dtype, patch_dtype, bool(patch_on_device)),
        "model_backend": None, "te_backend": None, "vae_backend": None,
    }
    if load_type == "gguf_unet":
        plan["model_backend"] = _model_backend(model_path)
    if any(_is_gguf(path) for path in te_paths):
        plan["te_backend"] = _text_backend(te_paths)
    if vae_path and _is_gguf(vae_path):
        plan["vae_backend"] = _vae_backend(vae_path)
    plan["key"] = _key(plan)
    return plan


def _check_settings(config, load, names, te_type):
    """The Selector's own rules for load settings, over what the Config carries."""
    values = {
        "load_type": load["type"],
        "weight_dtype": load["weight_dtype"],
        "text_encoder_type": te_type or profile_config.NONE_CHOICE,
        "vae_name": load["vae"] or profile_config.NONE_CHOICE,
        "delimiter": (config.get("prompt") or {}).get("delimiter", profile_config.DEFAULT_DELIMITER),
    }
    for slot, name in zip(profile_config.TEXT_ENCODER_SLOTS, names):
        values[slot] = name
    try:
        profile_config.check_load_settings(values)
    except profile_config.ProfileConfigError as exc:
        details = str(exc.detail or exc.kind)
        if details.endswith(_SETTINGS_SUFFIX):
            details = details[:-len(_SETTINGS_SUFFIX)]
        _stop("loader_load_settings_invalid", details=details)


def _resolve_part(category, name, field):
    """A text encoder or VAE by the name the Selector lists it under."""
    try:
        path = _module("folder_paths").get_full_path(category, name)
    except Exception:  # noqa: BLE001 - an unknown name resolves to nothing
        path = None
    if not path or not os.path.isfile(path):
        _stop("loader_part_not_found", name=name, field=field)
    return path


def _model_backend(path):
    arch, _kind = _gguf_fields(path)
    backends = _backends()
    if not backends:
        _stop("gguf_backend_missing", name=os.path.basename(path))
    for backend in backends:
        if backend.accepts_model(arch):
            return backend
    _stop("gguf_arch_unsupported", name=os.path.basename(path), arch=arch, packs=_EXTRA_ARCH_PACKS)


def _text_backend(paths):
    """One backend that takes the whole set of text encoders."""
    archs = []
    for path in paths:
        if not _is_gguf(path):
            continue
        arch, kind = _gguf_fields(path)
        if kind in _VISION_TYPES:
            _stop("gguf_vision_part_unsupported", name=os.path.basename(path), kind=kind)
        archs.append((path, arch))
    backends = _backends()
    if not backends:
        _stop("gguf_backend_missing", name=os.path.basename(archs[0][0]))
    for backend in backends:
        if all(backend.accepts_text(arch) for _path, arch in archs):
            return backend
    details = ", ".join(f"{os.path.basename(path)} ({arch if arch is not None else 'no architecture'})"
                        for path, arch in archs)
    _stop("gguf_text_encoder_unsupported", details=details)


def _vae_backend(path):
    calcuis = next((backend for backend in _backends() if backend.kind == "calcuis"), None)
    if calcuis is None:
        _stop("gguf_vae_backend_missing", name=os.path.basename(path))
    _gguf_fields(path)
    return calcuis


def _key(plan):
    model_gguf = plan["load_type"] == "gguf_unet"
    parts = [
        ("model", _file_state(plan["model_path"])),
        ("text_encoders", tuple(_file_state(path) for path in plan["te_paths"])),
        ("vae", _file_state(plan["vae_path"]) if plan["vae_path"] else None),
        ("load_type", plan["load_type"]),
        ("weight_dtype", plan["weight_dtype"] if plan["load_type"] == "diffusion_model" else None),
        ("text_encoder_type", plan["te_type"]),
        ("clip_device", plan["clip_device"]),
        ("gguf", plan["gguf"] if model_gguf else None),
        ("backends", tuple(backend.identity if backend else None
                           for backend in (plan["model_backend"], plan["te_backend"], plan["vae_backend"]))),
        ("aux", tuple(_aux_files(path) for path in plan["te_paths"] if _is_gguf(path))),
    ]
    return tuple(parts)


def _describe(plan):
    def named(path, backend):
        return f"{path} ({backend.label})" if backend is not None else path

    # The resolved paths keep the separator of the name the Selector listed
    # (`folder/file`); normalised here so the line reads as one path.
    te_paths = [os.path.normpath(path) for path in plan["te_paths"]]
    vae_path = os.path.normpath(plan["vae_path"]) if plan["vae_path"] else None
    if plan["load_type"] == "checkpoint":
        text_encoders = ", ".join(te_paths) or "built-in"
        vae = vae_path or "built-in"
    else:
        text_encoders = ", ".join(te_paths)
        vae = vae_path
    te_backend = f" ({plan['te_backend'].label})" if plan["te_backend"] is not None else ""
    return (f"model {named(os.path.normpath(plan['model_path']), plan['model_backend'])}, "
            f"text encoders {text_encoders}{te_backend}, "
            f"vae {named(vae, plan['vae_backend'])}")


# ── model sampling ──────────────────────────────────────────────────────────

def _sampling_values(config, source, fields):
    """The eight values to apply, by this node's field names, checked. `Profile`
    takes the six the Config carries in `sampling.model` (the method as
    `method`) and the flux size from the fields; `Local` takes all eight from
    the fields. A value outside what the Selector or this node allows stops
    with where to fix it."""
    if source == "Local":
        problems = profile_config.check_model_sampling(dict(fields, method=fields["sampling"]),
                                                       names={"method": "sampling"})
        if problems:
            field, value, allowed = problems[0]
            _stop("loader_sampling_invalid_local", field=field, value=value, allowed=allowed)
        return dict(fields)
    stored = (config.get("sampling") or {}).get("model")
    stored = stored if isinstance(stored, dict) else {}
    values = {name: stored[name] for name in profile_config.MODEL_SAMPLING_KEYS if name in stored}
    values.update(flux_width=fields["flux_width"], flux_height=fields["flux_height"])
    problems = profile_config.check_model_sampling(values, required=profile_config.MODEL_SAMPLING_KEYS)
    if problems:
        field, value, allowed = problems[0]
        key = "loader_sampling_invalid_local" if field in ("flux_width", "flux_height") else "loader_sampling_invalid"
        _stop(key, field=field, value=value, allowed=allowed)
    values["sampling"] = values.pop("method")
    return values


def _patch(name, call, model_name, kind):
    """One ComfyUI ModelSampling node's patch; its failure stops the run with
    the model, the kind and the original error."""
    try:
        return call()
    except Exception as exc:  # noqa: BLE001
        _stop("loader_sampling_failed", name=model_name, kind=kind, error=f"{type(exc).__name__}: {exc}")


def _apply_sampling(model, clip, values, config, model_name):
    """`(model, clip, info lines)`: the sampling applied to copies of the loaded
    MODEL and CLIP. The loaded ones are left as they are."""
    advanced = _module("comfy_extras.nodes_model_advanced")
    measured = sampling_kind.model_kind(model)
    kind = measured["kind"]
    detected = (config.get("model") or {}).get("detected") or {}
    detected_kind = (detected.get("sampling") or {}).get("kind")
    # The fields the screen let the person edit follow the Selector's
    # detection; a MODEL of another kind would get values nobody chose for it.
    if detected_kind not in (None, "unknown") and detected_kind != kind:
        _stop("loader_sampling_kind_mismatch", detected=detected_kind, kind=kind, name=model_name)
    info = []
    detected_class = detected.get("architecture")
    config_class = getattr(getattr(getattr(model, "model", None), "model_config", None), "__class__", None)
    model_class = config_class.__name__ if config_class is not None else None
    if detected_class and model_class and detected_class != model_class:
        warning = messages.text("loader_architecture_mismatch", model=model_class, detected=detected_class)
        print(warning, flush=True)
        from ..shared.notice import send_notice
        send_notice(NODE, warning)
        info.append(warning)

    method, zsnr = values["sampling"], bool(values["zsnr"])
    out_model = model
    if kind == "discrete":
        if sampling_kind.discrete_current(model) == (method, zsnr):
            info.append(f"No change: sampling (the model already uses {method}, zsnr={zsnr})")
        else:
            out_model = _patch("Discrete", lambda: advanced.ModelSamplingDiscrete().patch(
                model, sampling=method, zsnr=zsnr)[0], model_name, kind)
            info.append(f"Applied Discrete Sampling (sampling={method}, zsnr={zsnr})")
    elif kind in ("flow", "cascade"):
        shift = values["shift"]
        own = measured["default_shift"]
        if abs(float(shift) - float(own)) <= SHIFT_TOLERANCE:
            info.append(f"No change: shift (the model already uses {own})")
        elif kind == "flow":
            # The multiplier is the part's own: 1000 for SD3-style models, 1.0 for AuraFlow-style ones.
            out_model = _patch("SD3", lambda: advanced.ModelSamplingSD3().patch(
                model, shift=shift, multiplier=measured["multiplier"])[0], model_name, kind)
            info.append(f"Applied Flow Sampling (shift={shift})")
        else:
            out_model = _patch("StableCascade", lambda: advanced.ModelSamplingStableCascade().patch(
                model, shift=shift)[0], model_name, kind)
            info.append(f"Applied Stable Cascade Sampling (shift={shift})")
    elif kind == "flux":
        # Never skipped: ComfyUI computes the shift from the size and
        # extrapolates outside its range, so two shifts close to the part's
        # can still give another result at a large size.
        a, b, w, h = values["flux_max_shift"], values["flux_base_shift"], values["flux_width"], values["flux_height"]
        out_model = _patch("Flux", lambda: advanced.ModelSamplingFlux().patch(
            model, max_shift=a, base_shift=b, width=w, height=h)[0], model_name, kind)
        info.append(f"Applied Flux Sampling (max_shift={a}, base_shift={b}, width={w}, height={h})")

    # clip_skip follows the real CLIP, whatever the kind.
    clip_skip = values["clip_skip"]
    out_clip = clip
    clip_skip_unused = False
    if clip_skip == 0:
        info.append("No change: clip_skip=0")
    elif clip is not None and sampling_kind.is_clip_only(clip):
        def layered():
            copy = clip.clone()
            copy.clip_layer(clip_skip)
            return copy
        out_clip = _patch("clip_skip", layered, model_name, kind)
        info.append(f"Applied Clip Skip: {clip_skip}")
    else:
        clip_skip_unused = True
    used = _USED_BY_KIND.get(kind, ())
    unused = [name for name in SAMPLING_FIELDS
              if (name == "clip_skip" and clip_skip_unused) or (name != "clip_skip" and name not in used)]
    if unused:
        info.append("Not used by this model: " + ", ".join(unused))
    return out_model, out_clip, info


# ── reading ─────────────────────────────────────────────────────────────────

def _load(plan):
    load_type = plan["load_type"]
    external_te = bool(plan["te_paths"])
    external_vae = plan["vae_path"] is not None
    clip = vae = None
    if load_type == "checkpoint":
        model, clip, vae = _load_checkpoint(plan, not external_te, not external_vae)
    elif load_type == "diffusion_model":
        model = _load_diffusion_model(plan)
    else:
        model = _load_gguf_model(plan)
    if external_te:
        clip = _load_text_encoders(plan)
    if external_vae:
        vae = _load_vae(plan)
    return (model, clip, vae)


def _te_options(clip_device):
    if clip_device != "cpu":
        return {}
    cpu = _torch().device("cpu")
    return {"load_device": cpu, "offload_device": cpu}


def _load_checkpoint(plan, builtin_clip, builtin_vae):
    sd = _module("comfy.sd")
    path = plan["model_path"]
    # A part chosen outside is not built from the checkpoint at all: building
    # it only to throw it away costs memory and time.
    out = sd.load_checkpoint_guess_config(
        path, output_vae=builtin_vae, output_clip=builtin_clip, embedding_directory=_embeddings(),
        output_model=True, te_model_options=_te_options(plan["clip_device"]))
    model, clip, vae = out[:3]
    if builtin_clip and clip is None:
        _stop("loader_part_missing", name=os.path.basename(path), part="text encoder")
    if builtin_vae and vae is None:
        _stop("loader_part_missing", name=os.path.basename(path), part="VAE")
    return model, clip, vae


def _load_diffusion_model(plan):
    torch = _torch()
    options = {key: (getattr(torch, value) if key == "dtype" else value)
               for key, value in _WEIGHT_DTYPE_OPTIONS.get(plan["weight_dtype"], ())}
    return _module("comfy.sd").load_diffusion_model(plan["model_path"], model_options=options)


def _gguf_dtype(value):
    if value in (None, "default"):
        return None
    if value == "target":
        return "target"
    return getattr(_torch(), value)


def _gguf_ops(backend, dequant_dtype, patch_dtype):
    """A subclass of the backend's GGMLOps (and of its Linear) for this load.
    The backend's own node writes the dtypes onto `GGMLOps.Linear`, a class
    attribute, which would carry them into every later load; a subclass per
    load keeps each load's settings to itself."""
    base = backend.ops
    linear = type("Linear", (base.Linear,), {"dequant_dtype": _gguf_dtype(dequant_dtype),
                                               "patch_dtype": _gguf_dtype(patch_dtype)})
    return type(base.__name__, (base,), {"Linear": linear})


def _load_gguf_model(plan):
    backend = plan["model_backend"]
    path = plan["model_path"]
    name = os.path.basename(path)
    dequant_dtype, patch_dtype, patch_on_device = plan["gguf"]
    with _assembling(backend, name):
        # An instance, as the backend's own node passes it.
        ops = _gguf_ops(backend, dequant_dtype, patch_dtype)()
        build = _module("comfy.sd").load_diffusion_model_state_dict
        sd, extra = backend.read_model(path)
        kwargs = {"model_options": {"custom_operations": ops}}
        # Older ComfyUI has no metadata parameter; the backend's node checks
        # the same way and leaves it out.
        if "metadata" in inspect.signature(build).parameters:
            kwargs["metadata"] = (extra or {}).get("metadata", {}) if isinstance(extra, dict) else {}
        model = build(sd, **kwargs)
        if model is None:
            _stop("gguf_load_failed", backend=backend.label, name=name, error="ComfyUI could not detect the model type")
        model = backend.patcher.clone(model)
        model.patch_on_device = patch_on_device
    return model


def _clip_type(plan):
    clip_types = _module("comfy.sd").CLIPType
    if len(plan["te_paths"]) > 2 or not plan["te_type"]:
        return clip_types.STABLE_DIFFUSION
    return getattr(clip_types, plan["te_type"].upper(), clip_types.STABLE_DIFFUSION)


def _load_text_encoders(plan):
    sd = _module("comfy.sd")
    if plan["te_backend"] is None:
        return sd.load_clip(ckpt_paths=list(plan["te_paths"]), embedding_directory=_embeddings(),
                            clip_type=_clip_type(plan), model_options=_te_options(plan["clip_device"]))
    return _load_gguf_text_encoders(plan)


def _load_gguf_text_encoders(plan):
    backend = plan["te_backend"]
    utils = _module("comfy.utils")
    state_dicts = []
    for path in plan["te_paths"]:
        name = os.path.basename(path)
        with _assembling(backend, name):
            state = backend.read_text(path) if _is_gguf(path) else utils.load_torch_file(path, safe_load=True)
        if backend.kind == "city96" and not _is_gguf(path) and "scaled_fp8" in state:
            # The city96 family refuses this mix; stopped here the same way
            # rather than handed to a pack nobody checked it with.
            _stop("gguf_text_encoder_unsupported",
                  details=f"{name}: scaled_fp8 cannot be mixed with gguf; use only standard text encoders, "
                          f"or choose another file")
        state_dicts.append(state)
    options = {"custom_operations": backend.ops}
    if plan["clip_device"] == "cpu":
        cpu = _torch().device("cpu")
        options.update(initial_device=cpu, load_device=cpu, offload_device=cpu)
    else:
        options["initial_device"] = _module("comfy.model_management").text_encoder_offload_device()
    with _assembling(backend, ", ".join(os.path.basename(path) for path in plan["te_paths"])):
        clip = _module("comfy.sd").load_text_encoder_state_dicts(
            state_dicts=state_dicts, embedding_directory=_embeddings(), clip_type=_clip_type(plan),
            model_options=options)
        clip.patcher = backend.patcher.clone(clip.patcher)
    return clip


def _load_vae(plan):
    sd_module = _module("comfy.sd")
    path = plan["vae_path"]
    if plan["vae_backend"] is not None:
        backend = plan["vae_backend"]
        with _assembling(backend, os.path.basename(path)):
            state = backend.read_text(path)
            vae = sd_module.VAE(sd=state)
            # The calcuis node skips this check; a VAE that is not one should
            # stop here instead of failing later in decoding.
            vae.throw_exception_if_invalid()
        return vae
    state, metadata = _module("comfy.utils").load_torch_file(path, return_metadata=True)
    vae = sd_module.VAE(sd=state, metadata=metadata)
    vae.throw_exception_if_invalid()
    # The reload factory ComfyUI's own VAE loader registers.
    vae.patcher.cached_patcher_init = (sd_module.load_vae_patcher, (path, metadata, None))
    return vae
