"""The namespaced AYAORI_PIPE: construction and integrity.

The pipe stops being a flat bag of keys and becomes a set of owned
namespaces. Ayaori Control Center creates it, each official updater writes one
namespace, and every official node validates before it reads a single field.

What the pipe carries is limited to two things: values fixed when the Manager
runs (the profile's settings, the original prompt, the size candidates) and
the result Ayaori Size Selector adds to its own namespace (`size`). Nothing
else is added along the way. Things that are processed along the way (MODEL,
CLIP, VAE, conditioning, images) travel on ComfyUI's own wires: a model put in
the pipe after a LoRA or another patch would get that patch again further down,
so the pipe is never a way to carry a loaded model.

The integrity check is for accidental corruption, not security. It catches a
namespace that was mutated in place through a shared reference, a value that is
not JSON-compatible, and a required field that went missing. It is not a
defence against a hostile node - anything running in the same process can
recompute the checksum - and it deliberately does not try to be one.

Two things follow from that and are worth stating, because each one is a
place an implementation would drift without meaning to.

* Updates are copy-on-write. An updater copies the namespaces before it
  changes its own, so a pipe that was branched to two nodes cannot have one
  branch silently rewrite the other.
* `pipe_id` is fixed at creation from the Manager's node id and never changes.
  Two branches of the same pipe share it; that is the point.
"""

import copy
import hashlib
import json

# 3: the cargo slots, the loaded models holder, sampling.applied and the scale
# namespace were removed (Universal Loader retake). A pipe of version 2 is refused.
SCHEMA_VERSION = 3

MANAGEMENT_KEY = "_ayaori_pipe"

# The namespaces an official node may read. Ownership is one namespace per
# updater; see `update_namespace`.
NAMESPACES = (
    "profile",
    "models",
    "sampling",
    "size",
    "manager_prompt",
    "loras",
)

# The one digest this schema uses. `integrity.algorithm` is pinned to it.
CHECKSUM_ALGORITHM = "sha256"

# Everything the checksum is computed over, besides the management metadata.
CHECKSUM_NAMESPACES = NAMESPACES


class PipeIntegrityError(Exception):
    """A AYAORI_PIPE failed validation and the node must stop.

    The message carries what the spec requires an operator to see: which node
    noticed, the `pipe_id`, the schema version, the kind of mismatch and, when
    it is available, who wrote last. No automatic repair is attempted and the
    old flat form is never consulted as a fallback.
    """

    def __init__(self, kind, node=None, pipe=None, detail=None):
        self.kind = kind
        self.node = node
        self.detail = detail
        management = {}
        if isinstance(pipe, dict):
            candidate = pipe.get(MANAGEMENT_KEY)
            if isinstance(candidate, dict):
                management = candidate
        self.pipe_id = management.get("pipe_id")
        self.schema_version = management.get("schema_version")
        self.last_writer = _last_writer(management)
        super().__init__(self._describe())

    def _describe(self):
        parts = [f"AYAORI_PIPE {self.kind}"]
        if self.node:
            parts.append(f"detected by {self.node}")
        parts.append(f"pipe_id={self.pipe_id!r}")
        parts.append(f"schema_version={self.schema_version!r}")
        if self.last_writer:
            parts.append(f"last_writer={self.last_writer}")
        if self.detail:
            parts.append(str(self.detail))
        return "; ".join(parts)


def _last_writer(management):
    """The writer entry with the highest revision, for the error message."""
    writers = management.get("writers")
    if not isinstance(writers, dict) or not writers:
        return None
    best = None
    for namespace, entry in writers.items():
        if not isinstance(entry, dict):
            continue
        revision = entry.get("revision")
        revision = revision if isinstance(revision, int) else -1
        if best is None or revision > best[0]:
            best = (revision, f"{namespace}={entry.get('component')}"
                              f"#{entry.get('node_id')}@{entry.get('revision')}")
    return best[1] if best else None


def canonical_json(value):
    """Key-order independent JSON for hashing. Non-finite floats are refused."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def checksum(pipe, node=None):
    """SHA-256 over the owned namespaces plus the management metadata.

    The checksum value itself is excluded; `algorithm`, `schema_version`,
    `pipe_id`, `revision` and `writers` are included, so every official update
    (which bumps the revision and records a writer) changes the hash.
    """
    management = dict(pipe.get(MANAGEMENT_KEY) or {})
    integrity = dict(management.get("integrity") or {})
    integrity.pop("checksum", None)
    management["integrity"] = integrity

    material = {name: pipe.get(name) for name in CHECKSUM_NAMESPACES}
    material[MANAGEMENT_KEY] = management

    try:
        encoded = canonical_json(material)
    except (ValueError, TypeError) as exc:
        # The pipe is passed through so the error still names the pipe_id, the
        # schema version and the last writer. A management value that cannot be
        # canonicalised is exactly the case where an operator needs to know
        # which pipe and which node, and dropping that made this failure the
        # least identifiable of the three.
        raise PipeIntegrityError("non_json_value", node=node, pipe=pipe,
                                 detail=str(exc)) from exc
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _reseal(pipe, node=None):
    """Recompute and store the checksum in place. Callers own the copy."""
    management = pipe[MANAGEMENT_KEY]
    management.setdefault("integrity", {})["algorithm"] = CHECKSUM_ALGORITHM
    management["integrity"]["checksum"] = checksum(pipe, node=node)
    return pipe


# ── Required shape ───────────────────────────────────────────────────────
#
# Structure alone is not enough. A namespace can be a dict and still be missing
# the field the next node is about to read, and the checksum cannot notice:
# re-sealing a pipe after dropping a key produces a perfectly valid hash over
# damaged content. So the fields consumers actually rely on are checked by name
# and type, before the checksum is compared.
#
# `size` is the exception. Empty means "not calculated yet" (no Ayaori Size
# Selector on the way), which is a legitimate state, so it is only checked once
# it holds something.

_DEFAULT_PROFILE = {"resolutions": {"targets": []}}
_DEFAULT_MODELS = {"primary": {
    "selected_path": "", "display_name": "",
    "architecture": "unknown", "model_family": "unknown",
    "variant": None, "capabilities": {},
}}
_DEFAULT_SAMPLING = {
    "presets": {
        "base": {"steps": 20, "cfg": 7.0, "denoise": 1.0,
                 "sampler_name": "euler", "scheduler": "normal"},
        # opt_1 is part of the contract, so the default carries one. opt_2 and
        # beyond are the extensible part and stay absent until something adds
        # them.
        "options": {"opt_1": {"steps": 20, "cfg": 7.0, "denoise": 1.0,
                              "sampler_name": "euler", "scheduler": "normal"}},
    },
    "model": {
        "method": "eps", "clip_skip": -2, "zsnr": False,
        "shift": 3.0, "flux_max_shift": 1.15, "flux_base_shift": 0.5,
    },
}
_DEFAULT_MANAGER_PROMPT = {"positive": "", "negative": ""}
_DEFAULT_LORAS = {"stack": [], "trigger_words": [], "entries": []}

PRESET_FIELDS = {
    "steps": int, "cfg": (int, float), "denoise": (int, float),
    "sampler_name": str, "scheduler": str,
}
SIZE_FIELDS = {
    "width": int, "height": int, "batch_size": int,
    "latent_type": str, "source": str, "swapped": bool,
}
# The model kind decides which of these apply, so there is no
# override any more and the shifts are flat: one `shift` for flow and cascade.
MODEL_SAMPLING_FIELDS = {
    "method": str, "clip_skip": int, "zsnr": bool,
    "shift": (int, float), "flux_max_shift": (int, float),
    "flux_base_shift": (int, float),
}
WRITER_FIELDS = {"component": str, "node_id": str, "revision": int}


def _complete(defaults, supplied):
    """Fill a namespace out of the defaults without discarding what was given."""
    out = copy.deepcopy(defaults)
    if not isinstance(supplied, dict):
        return out
    for key, value in supplied.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _complete(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _require(condition, path, node, pipe):
    if not condition:
        raise PipeIntegrityError("required_field_invalid", node=node, pipe=pipe,
                                 detail=path)


def _type_ok(value, types):
    """`isinstance`, except that bool only satisfies an explicit bool.

    bool is a subclass of int in Python, so `isinstance(True, (int, float))`
    is true and a `cfg` of `True` would sail through a numeric check. Every
    numeric field in this schema means a number, so bool is admitted only
    where the spec actually asks for one.
    """
    expected = types if isinstance(types, tuple) else (types,)
    if isinstance(value, bool) and bool not in expected:
        return False
    return isinstance(value, expected)


def _require_fields(container, spec, path, node, pipe):
    for name, types in spec.items():
        _require(name in container, f"{path}.{name}", node, pipe)
        _require(_type_ok(container[name], types), f"{path}.{name}", node, pipe)


def _validate_required(pipe, node):
    """The fields consumers read, checked by name and type."""
    profile = pipe["profile"]
    resolutions = profile.get("resolutions")
    _require(isinstance(resolutions, dict), "profile.resolutions", node, pipe)
    _require(isinstance(resolutions.get("targets"), list),
             "profile.resolutions.targets", node, pipe)

    primary = pipe["models"].get("primary")
    _require(isinstance(primary, dict), "models.primary", node, pipe)
    for name in ("selected_path", "display_name", "architecture", "model_family"):
        _require(isinstance(primary.get(name), str), f"models.primary.{name}",
                 node, pipe)
    # variant may be None, but it has to be present: a dropped key and a
    # declared absence are different things, and only the second is valid.
    _require("variant" in primary, "models.primary.variant", node, pipe)
    _require(primary["variant"] is None or isinstance(primary["variant"], str),
             "models.primary.variant", node, pipe)
    _require(isinstance(primary.get("capabilities"), dict),
             "models.primary.capabilities", node, pipe)
    # The Selector's detection, when the Manager carried it.
    detected = primary.get("detected")
    if detected is not None:
        _require(isinstance(detected, dict) and all(
            detected.get(key) is None or isinstance(detected.get(key), str) for key in ("architecture", "variant")),
            "models.primary.detected", node, pipe)
        # The kind of sampling the Selector read, when there is one.
        detected_sampling = detected.get("sampling")
        if detected_sampling is not None:
            from .sampling_kind import KINDS
            _require(isinstance(detected_sampling, dict) and detected_sampling.get("kind") in KINDS
                     and isinstance(detected_sampling.get("defaults"), dict),
                     "models.primary.detected.sampling", node, pipe)

    sampling = pipe["sampling"]
    presets = sampling.get("presets")
    _require(isinstance(presets, dict), "sampling.presets", node, pipe)
    base = presets.get("base")
    _require(isinstance(base, dict), "sampling.presets.base", node, pipe)
    _require_fields(base, PRESET_FIELDS, "sampling.presets.base", node, pipe)
    options = presets.get("options")
    _require(isinstance(options, dict), "sampling.presets.options", node, pipe)
    # opt_1 is the slot the existing OPT settings migrate into, and the OPT
    # Receiver reads it, so a Manager-produced pipe always carries it. opt_2
    # and beyond stay optional by design.
    _require("opt_1" in options, "sampling.presets.options.opt_1", node, pipe)
    for key, preset in options.items():
        _require(isinstance(preset, dict), f"sampling.presets.options.{key}",
                 node, pipe)
        _require_fields(preset, PRESET_FIELDS,
                        f"sampling.presets.options.{key}", node, pipe)
    # sampling.model carries the profile's model-sampling settings, which Ayaori
    # Settings Receiver hands out, so it is required, not optional.
    model_ns = sampling.get("model")
    _require(isinstance(model_ns, dict), "sampling.model", node, pipe)
    _require_fields(model_ns, MODEL_SAMPLING_FIELDS, "sampling.model", node, pipe)

    prompt = pipe["manager_prompt"]
    for name in ("positive", "negative"):
        _require(isinstance(prompt.get(name), str), f"manager_prompt.{name}",
                 node, pipe)

    loras = pipe["loras"]
    for name in ("stack", "trigger_words", "entries"):
        _require(isinstance(loras.get(name), list), f"loras.{name}", node, pipe)

    size = pipe["size"]
    if size:
        _require_fields(size, SIZE_FIELDS, "size", node, pipe)
        _require("denoise_override" in size, "size.denoise_override", node, pipe)
        override = size["denoise_override"]
        _require(override is None or (isinstance(override, (int, float))
                                      and not isinstance(override, bool)),
                 "size.denoise_override", node, pipe)


def new_pipe(pipe_id, profile=None, models=None, sampling=None,
             manager_prompt=None, loras=None):
    """Create the pipe. Only Ayaori Control Center calls this.

    `size` starts empty because nothing has produced it yet; the namespace
    exists so a consumer can tell "not calculated" from "missing".
    """
    pipe = {
        MANAGEMENT_KEY: {
            "schema_version": SCHEMA_VERSION,
            "pipe_id": str(pipe_id),
            "revision": 0,
            "writers": {},
            "integrity": {"algorithm": CHECKSUM_ALGORITHM, "checksum": ""},
        },
        # Each namespace is completed from the defaults, so a caller that
        # supplies only part of one still produces a pipe that satisfies
        # `validate`. Without this, a partially built pipe would pass
        # construction and fail at the first consumer instead.
        "profile": _complete(_DEFAULT_PROFILE, profile),
        "models": _complete(_DEFAULT_MODELS, models),
        "sampling": _complete(_DEFAULT_SAMPLING, sampling),
        "size": {},
        "manager_prompt": _complete(_DEFAULT_MANAGER_PROMPT, manager_prompt),
        "loras": _complete(_DEFAULT_LORAS, loras),
    }
    return _reseal(pipe)


def copy_for_update(pipe):
    """Deep-copy the management side and every namespace.

    This is the copy-on-write step. Every namespace an official node may write
    is copied so nested dicts are not shared with the input pipe.
    """
    out = {}
    out[MANAGEMENT_KEY] = copy.deepcopy(pipe.get(MANAGEMENT_KEY) or {})
    for name in NAMESPACES:
        out[name] = copy.deepcopy(pipe.get(name))
    return out


def pipe_id(pipe):
    """The id of the run that made `pipe`, or None when it has none. Read
    after `validate`."""
    management = pipe.get(MANAGEMENT_KEY) if isinstance(pipe, dict) else None
    return management.get("pipe_id") if isinstance(management, dict) else None


def validate(pipe, node):
    """Full check before any field of `pipe` is read. Returns the pipe.

    `node` is the display name of whoever is asking, so the error says who
    noticed. A missing input is a different failure from a corrupt one and is
    reported as such - `None` reaching a consumer means a wire was not
    connected, not that the data was damaged.
    """
    if pipe is None:
        raise PipeIntegrityError("missing_input", node=node,
                                 detail="AYAORI_PIPE is not connected")
    if not isinstance(pipe, dict):
        raise PipeIntegrityError("not_a_dict", node=node,
                                 detail=type(pipe).__name__)

    management = pipe.get(MANAGEMENT_KEY)
    if not isinstance(management, dict):
        raise PipeIntegrityError("missing_management", node=node, pipe=pipe)
    if management.get("schema_version") != SCHEMA_VERSION:
        raise PipeIntegrityError(
            "schema_version_mismatch", node=node, pipe=pipe,
            detail=f"expected {SCHEMA_VERSION}")
    if not isinstance(management.get("pipe_id"), str) or not management["pipe_id"]:
        raise PipeIntegrityError("missing_pipe_id", node=node, pipe=pipe)
    # _type_ok rather than isinstance: a revision of True would otherwise pass,
    # since bool is a subclass of int.
    if not _type_ok(management.get("revision"), int):
        raise PipeIntegrityError("bad_revision", node=node, pipe=pipe)
    if not isinstance(management.get("writers"), dict):
        raise PipeIntegrityError("bad_writers", node=node, pipe=pipe)

    integrity = management.get("integrity")
    if not isinstance(integrity, dict) or not isinstance(integrity.get("checksum"), str):
        raise PipeIntegrityError("missing_checksum", node=node, pipe=pipe)
    # The algorithm is part of the management block the checksum is computed
    # over, so it is as much a required field as the digest itself - and it is
    # pinned to the one algorithm this schema uses. Accepting any string would
    # let a pipe claim md5 while the digest beside it is SHA-256, which reads
    # as a description of the data and is not one.
    _require(integrity.get("algorithm") == CHECKSUM_ALGORITHM,
             "_ayaori_pipe.integrity.algorithm", node, pipe)

    # Each recorded writer is what an error message reads to say who touched
    # the pipe last, so a malformed entry is a defect, not a curiosity.
    for namespace, entry in management["writers"].items():
        path = f"_ayaori_pipe.writers.{namespace}"
        _require(isinstance(entry, dict), path, node, pipe)
        _require_fields(entry, WRITER_FIELDS, path, node, pipe)

    for name in NAMESPACES:
        if not isinstance(pipe.get(name), dict):
            raise PipeIntegrityError("missing_namespace", node=node, pipe=pipe,
                                     detail=name)

    # Before the checksum, because a re-sealed pipe with a dropped field hashes
    # correctly and would otherwise reach the consumer that needs the field.
    _validate_required(pipe, node)

    expected = checksum(pipe, node=node)
    if expected != integrity["checksum"]:
        raise PipeIntegrityError("checksum_mismatch", node=node, pipe=pipe,
                                 detail="the pipe was modified outside an "
                                        "official update")
    return pipe


def update_namespace(pipe, namespace, value, component, node_id, node=None):
    """Copy-on-write, replace one owned namespace, re-seal, re-validate.

    The caller has already validated the incoming pipe; this validates again
    afterwards, which is what catches an updater that wrote a value the
    checksum cannot canonicalise.
    """
    if namespace not in NAMESPACES:
        raise PipeIntegrityError("unknown_namespace", node=node, pipe=pipe,
                                 detail=namespace)

    out = copy_for_update(pipe)
    out[namespace] = copy.deepcopy(value)

    management = out[MANAGEMENT_KEY]
    management["revision"] = int(management.get("revision", 0)) + 1
    management["writers"][namespace] = {
        "component": str(component),
        "node_id": str(node_id),
        "revision": management["revision"],
    }
    _reseal(out)
    return validate(out, node or component)
