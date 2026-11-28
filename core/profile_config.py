"""AYAORI_PROFILE_CONFIG construction, validation and legacy migration.

The Ayaori Profile Selector owns the model profile: it reads the
sidecar (falling back to `presets.json`), the values land in its widgets, and
at run time the current widget values are the single source of truth. This
module turns those widget values into the config the Manager consumes, and
turns a legacy profile document into the same shape.

Two rules shape the code here.

* Identifiers are not validated against a fixed enum. `architecture`,
  `model_family` and the keys inside `capabilities` have to be able to carry a
  future value nobody has written down yet, so anything non-empty travels. That
  a value can travel is not a claim that a prompt consumer understands it - the
  registry check happens where the value is used, not here.
* Nothing is guessed. A legacy profile has no classification, so it migrates to
  `unknown` and stays there. The read succeeds; only a consumer that actually
  needs a real classification stops, and it stops with the model name and what
  to do about it rather than picking a plausible default.

`capabilities` is JSON typed into a text widget, so it gets the strict
treatment: a parse failure or a non-object is an error rather than a silent
empty dict, and `NaN` / `Infinity` are rejected even though `json.loads`
accepts them by default.
"""

import json
import math

# Version 2 adds `model.load`. Workflows are rebuilt for this change, so
# a version 1 config is refused rather than adapted.
# Version 3 adds `model.detected` and
# derives `model.architecture` from the family. Versions 1 and 2 are refused.
# Version 4 reshapes `model.detected` (class name, variant, fingerprint,
# reason) and adds the required `prompt.delimiter`. Versions 1 to 3 are refused.
SCHEMA_VERSION = 4
# promptの区切りの既定値は shared/text.py の1か所で持つ（既存の参照のため名前は残す）
from ..shared.text import DEFAULT_DELIMITER  # noqa: E402
DELIMITER_EMPTY = ('Ayaori Profile Selector: the delimiter is empty. Enter a delimiter, for example ", ". '
                   '(delimiter_empty)')

UNKNOWN_CLASSIFICATION = "unknown"

# How the model is loaded. The values
# are the future Universal Loader's vocabulary; diffusers is deliberately not
# one of them.
LOAD_TYPES = ("checkpoint", "diffusion_model", "gguf_unet", "nunchaku")
# Kinds that carry no text encoder or VAE of their own.
LOAD_TYPES_WITHOUT_BUILTINS = ("diffusion_model", "gguf_unet", "nunchaku")
# ComfyUI's UNETLoader values.
WEIGHT_DTYPES = ("default", "fp8_e4m3fn", "fp8_e4m3fn_fast", "fp8_e5m2")
# The combo value that means "nothing selected - use what the model carries".
NONE_CHOICE = "None"
TEXT_ENCODER_SLOTS = ("text_encoder_1", "text_encoder_2", "text_encoder_3", "text_encoder_4")
# Loader node that accepts each external text encoder count, and so supplies the
# type list that count is checked against. Three and four
# encoders load through nodes that take no type.
TYPE_LOADER_FOR_COUNT = {1: "CLIPLoader", 2: "DualCLIPLoader"}

# The Selector's widgets other than `ckpt_name` and `preset_set`, with their
# defaults. A loaded profile or preset is completed from this, so a field the
# document lacks shows its default instead of the previous model's value.
# Must match the Selector's INPUT_TYPES defaults.
SELECTOR_DEFAULTS = {
    "clip_skip": -2, "steps": 20, "cfg": 7.0, "denoise": 1.0,
    "sampler_name": "euler", "scheduler": "normal",
    "opt_steps": 20, "opt_cfg": 7.0, "opt_denoise": 1.0,
    "opt_sampler_name": "euler", "opt_scheduler": "normal",
    "model_sampling_method": "eps", "zsnr": False,
    # One `shift` for every flow and cascade model; the model kind decides, not an override.
    "shift": 3.0, "flux_max_shift": 1.15, "flux_base_shift": 0.5,
    "target_resolutions": "1024x1024",
    "positive_quality_tag": "", "negative_quality_tag": "",
    "lora_text": "", "lora_trigger_words": "", "memo": "",
    # No `architecture` - it is derived from the family, not a widget.
    "model_family": UNKNOWN_CLASSIFICATION,
    # No `variant` - it is detected from the file; the prompt delimiter is the profile's.
    "delimiter": DEFAULT_DELIMITER, "capabilities": "{}",
    "load_type": "checkpoint", "weight_dtype": "default",
    "text_encoder_1": NONE_CHOICE, "text_encoder_2": NONE_CHOICE,
    "text_encoder_3": NONE_CHOICE, "text_encoder_4": NONE_CHOICE,
    "text_encoder_type": NONE_CHOICE, "vae_name": NONE_CHOICE,
}

# The four namespaces a caller may hand to `require_known_classification` to
# name what it was about to do. Kept as data so the error text stays uniform.
BASE_PRESET_KEYS = ("steps", "cfg", "denoise", "sampler_name", "scheduler")


class ProfileConfigError(Exception):
    """A AYAORI_PROFILE_CONFIG could not be built, parsed or trusted.

    `kind` is a stable code the caller can branch on. `detail` names the
    offending value or the model it belongs to, so a node can put something
    actionable in front of the person who typed it.
    """

    def __init__(self, kind, detail=None):
        message = kind if detail is None else f"{kind}: {detail}"
        super().__init__(message)
        self.kind = kind
        self.detail = detail


def _text(value):
    """A widget value as a stripped string. `None` and non-strings become ''."""
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    return value.strip()


def normalize_classification(value):
    """`architecture` / `model_family`: empty and whitespace-only mean unknown.

    The value is otherwise taken as typed. No enum, no case folding - an
    unrecognised architecture is a value this project has not met yet, not an
    input error.
    """
    text = _text(value)
    return text if text else UNKNOWN_CLASSIFICATION


def normalize_variant(value):
    """`variant`: empty means absent, which the spec spells `None`."""
    text = _text(value)
    return text if text else None


def _reject_non_finite(value, path="capabilities"):
    """Walk a parsed JSON value and refuse `NaN`, `Infinity` and `-Infinity`.

    `json.loads` accepts all three by default, so a widget holding
    `{"x": NaN}` would otherwise reach the checksum, which cannot canonicalise
    it. Catching it here names the widget instead of failing much later.
    """
    if isinstance(value, float) and not math.isfinite(value):
        raise ProfileConfigError("capabilities_non_finite", path)
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_non_finite(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _reject_non_finite(item, f"{path}[{index}]")


def parse_capabilities(value):
    """`capabilities`: a JSON object typed into a multiline widget.

    Empty, whitespace-only and `{}` all mean "no exceptions declared". Anything
    else must parse as a JSON object; a parse failure, a non-object or a
    non-finite number stops with an explicit error rather than collapsing to an
    empty dict, because silently discarding a declaration the user wrote is
    worse than refusing to run.
    """
    if isinstance(value, dict):
        _reject_non_finite(value)
        return dict(value)

    text = _text(value)
    if not text or text == "{}":
        return {}

    try:
        parsed = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise ProfileConfigError("capabilities_not_json", str(exc)) from exc

    if not isinstance(parsed, dict):
        raise ProfileConfigError("capabilities_not_object", type(parsed).__name__)

    _reject_non_finite(parsed)
    return parsed


def parse_target_resolutions(value):
    """The newline-separated `target_resolutions` widget as a list.

    This is the only place the string form is split. Blank lines are dropped
    and each entry keeps whatever label the frontend attached, because the
    stored `resolution_select` refers to entries by their 1-based index.
    """
    if isinstance(value, (list, tuple)):
        return [str(line).strip() for line in value if str(line).strip()]
    text = value if isinstance(value, str) else _text(value)
    return [line.strip() for line in text.splitlines() if line.strip()]


def _preset(steps, cfg, denoise, sampler_name, scheduler):
    return {
        "steps": int(steps),
        "cfg": float(cfg),
        "denoise": float(denoise),
        "sampler_name": str(sampler_name),
        "scheduler": str(scheduler),
    }


def _choice(value):
    """A combo value, with `None` (nothing selected) as Python None."""
    text = _text(value)
    return None if not text or text == NONE_CHOICE else text


def external_text_encoders(values):
    """The selected text encoders in slot order, with the empty slots closed up."""
    names = []
    for slot in TEXT_ENCODER_SLOTS:
        name = _choice(values.get(slot))
        if name is not None:
            names.append(name)
    return names


def _load_section(values):
    get = values.get
    return {
        "type": _text(get("load_type", SELECTOR_DEFAULTS["load_type"])),
        "weight_dtype": _text(get("weight_dtype", SELECTOR_DEFAULTS["weight_dtype"])),
        "text_encoders": {
            "type": _choice(get("text_encoder_type")),
            "names": external_text_encoders(values),
        },
        "vae": _choice(get("vae_name")),
    }


def _type_list(node_class_name):
    """The `type` choices of one ComfyUI loader node, or None when they cannot
    be read. Read from the running ComfyUI's own node table at call time, so
    the list follows ComfyUI rather than a copy kept here."""
    import sys
    nodes = sys.modules.get("nodes")
    mapping = getattr(nodes, "NODE_CLASS_MAPPINGS", None) if nodes is not None else None
    node_class = mapping.get(node_class_name) if isinstance(mapping, dict) else None
    if node_class is None:
        return None
    try:
        spec = node_class.INPUT_TYPES()["required"]["type"]
        choices = spec[0]
    except Exception:  # noqa: BLE001 - an unreadable definition is "no list"
        return None
    if not isinstance(choices, (list, tuple)) or not all(isinstance(c, str) for c in choices):
        return None
    return list(choices)


def text_encoder_type_choices():
    """`None` plus every type ComfyUI's one- and two-encoder loaders accept,
    without repeats. A loader whose list cannot be read contributes nothing."""
    choices = [NONE_CHOICE]
    for node_class_name in TYPE_LOADER_FOR_COUNT.values():
        for choice in _type_list(node_class_name) or []:
            if choice not in choices:
                choices.append(choice)
    return choices


CHECKPOINT_PARTS_MISSING = "checkpoint_parts_missing"
_PARTS_PHRASES = {(True, False): "no VAE", (False, True): "no text encoder", (True, True): "no VAE and no text encoder"}


def checkpoint_parts_missing(values, found):
    """The sentence for a `checkpoint` whose file lacks a VAE or a text encoder that
    is not chosen here either, or None. `found` is `model_structure.parts`; a file that cannot be told
    is not reported. English only, without the code and the final period (the run's stop and the
    load's status use the same sentence)."""
    load_type = _text(values.get("load_type", SELECTOR_DEFAULTS["load_type"]))
    if load_type != "checkpoint" or not isinstance(found, dict) or found.get("reason"):
        return None
    no_vae = found.get("vae") is False and _choice(values.get("vae_name")) is None
    no_text_encoder = found.get("text_encoder") is False and not external_text_encoders(values)
    if not (no_vae or no_text_encoder):
        return None
    return (f"load_type is checkpoint, but this model file has {_PARTS_PHRASES[(no_vae, no_text_encoder)]}. "
            f"Set load_type to diffusion_model and choose the text encoder and VAE, or choose them here")


def check_load_settings(values, extra_problems=()):
    """Stop on load settings that cannot work.

    Every problem is collected and reported in one stop, each with its code,
    the field to change and how. Nothing is corrected silently.

    `extra_problems` are the structure check's findings for the same run
    (`structure_mismatch`, `variant_mismatch`), reported in the same stop.
    """
    load_type = _text(values.get("load_type", SELECTOR_DEFAULTS["load_type"]))
    weight_dtype = _text(values.get("weight_dtype", SELECTOR_DEFAULTS["weight_dtype"]))
    names = external_text_encoders(values)
    type_value = _choice(values.get("text_encoder_type"))
    problems = []

    if load_type not in LOAD_TYPES:
        problems.append(
            f"load_type_invalid: load_type is {load_type!r}; choose one of {', '.join(LOAD_TYPES)}")
    if weight_dtype not in WEIGHT_DTYPES:
        problems.append(
            f"weight_dtype_invalid: weight_dtype is {weight_dtype!r}; "
            f"choose one of {', '.join(WEIGHT_DTYPES)}")

    if load_type in LOAD_TYPES_WITHOUT_BUILTINS:
        if not names:
            problems.append(
                f"text_encoder_missing: load_type {load_type} has no built-in text encoder; "
                f"set at least one of {', '.join(TEXT_ENCODER_SLOTS)}")
        if _choice(values.get("vae_name")) is None:
            problems.append(
                f"vae_missing: load_type {load_type} has no built-in VAE; set vae_name")

    loader = TYPE_LOADER_FOR_COUNT.get(len(names))
    if loader is not None:
        if type_value is None:
            problems.append(
                f"text_encoder_type_missing: {len(names)} external text encoder(s) need "
                f"text_encoder_type; choose the type for {loader}")
        else:
            accepted = _type_list(loader)
            if accepted is None:
                problems.append(
                    f"text_encoder_type_list_unavailable: the type list of ComfyUI's {loader} "
                    f"could not be read, so text_encoder_type {type_value!r} for "
                    f"{len(names)} text encoder(s) cannot be checked")
            elif type_value not in accepted:
                problems.append(
                    f"text_encoder_type_mismatch: text_encoder_type {type_value!r} is not "
                    f"accepted by {loader} for {len(names)} text encoder(s); "
                    f"choose one of {', '.join(accepted)}")

    # An empty prompt delimiter stops the run in the same stop. A
    # caller that passes no delimiter at all (an old call) gets the default.
    delimiter = values.get("delimiter", DEFAULT_DELIMITER)
    if not isinstance(delimiter, str) or delimiter == "":
        problems.append(DELIMITER_EMPTY)

    problems.extend(extra_problems)
    if problems:
        raise ProfileConfigError(
            "load_settings_invalid",
            f"load_type {load_type}: " + " | ".join(problems)
            + ". Fix these in Ayaori Profile Selector.")


# The Selector's "Model sampling" section, in its order. A load fills these from
# the profile, else from the model's defaults (`model_structure.detect_sampling`); a preset neither
# gives nor stores them.
from .sampling_kind import MODEL_SAMPLING_FIELDS  # noqa: E402
from .sampling_kind import DISCRETE_METHODS as MODEL_SAMPLING_METHODS  # noqa: E402

# The keys of a Config's `sampling.model`, in their order.
MODEL_SAMPLING_KEYS = ("method", "clip_skip", "zsnr", "shift", "flux_max_shift", "flux_base_shift")
# What each model sampling value may be: the Selector's ranges, and the flux
# size of ComfyUI's own ModelSamplingFlux (Ayaori Universal Loader's fields).
_MODEL_SAMPLING_RULES = (
    ("method", ("choice", MODEL_SAMPLING_METHODS)),
    ("clip_skip", ("int", -24, 0)),
    ("zsnr", ("bool",)),
    ("shift", ("float", 0.0, 100.0)),
    ("flux_max_shift", ("float", 0.0, 100.0)),
    ("flux_base_shift", ("float", 0.0, 100.0)),
    ("flux_width", ("int", 16, 8192)),
    ("flux_height", ("int", 16, 8192)),
)


def _sampling_value_ok(value, rule):
    kind = rule[0]
    if kind == "choice":
        return isinstance(value, str) and value in rule[1]
    if kind == "bool":
        return isinstance(value, bool)
    # bool is an int in Python; True is not a clip_skip or a shift.
    if isinstance(value, bool):
        return False
    if kind == "int":
        return isinstance(value, int) and rule[1] <= value <= rule[2]
    return isinstance(value, (int, float)) and math.isfinite(value) and rule[1] <= value <= rule[2]


def _sampling_allowed(rule):
    if rule[0] == "choice":
        return ", ".join(rule[1])
    if rule[0] == "bool":
        return "true / false"
    return f"[{rule[1]}, {rule[2]}]"


def check_model_sampling(values, required=(), names=None):
    """The model sampling values that cannot be applied, as `(field, value,
    allowed)` in the rules' order. A key in `required` that is absent counts,
    with the value `(none)`; a key that is absent and not required is not
    checked. `names` renames a key for the message (Ayaori Universal Loader's
    field for `method` is `sampling`)."""
    names = names or {}
    problems = []
    for key, rule in _MODEL_SAMPLING_RULES:
        if key not in values:
            if key in required:
                problems.append((names.get(key, key), "(none)", _sampling_allowed(rule)))
            continue
        if not _sampling_value_ok(values[key], rule):
            problems.append((names.get(key, key), str(values[key]), _sampling_allowed(rule)))
    return problems


# Each OPT field and the base field it falls back on.
OPT_BASE_FIELDS = (("opt_steps", "steps"), ("opt_cfg", "cfg"), ("opt_denoise", "denoise"),
                   ("opt_sampler_name", "sampler_name"), ("opt_scheduler", "scheduler"))


def complete_profile_data(document):
    """A stored profile or preset as the Selector's full field set.

    Fields the document lacks take their default; `ckpt_name`, `preset_set` and
    keys the Selector does not have are left out. An OPT field the document
    lacks takes the completed base value instead of a fixed default: a new
    model tried in an existing workflow then runs its OPT pass with the base
    settings until someone sets OPT values. Only a missing key counts; a stored
    value (0 included) is kept.
    """
    data = dict(SELECTOR_DEFAULTS)
    if isinstance(document, dict):
        for key in SELECTOR_DEFAULTS:
            if key in document:
                data[key] = document[key]
    stored = document if isinstance(document, dict) else {}
    for opt, base in OPT_BASE_FIELDS:
        if opt not in stored:
            data[opt] = data[base]
    return data


def prompt_delimiter(ayaori_profile_config):
    """The prompt delimiter a Server uses: the Config's, or `", "` without one."""
    if ayaori_profile_config is None:
        return DEFAULT_DELIMITER
    return ayaori_profile_config["prompt"]["delimiter"]


def _detected(detected):
    """`model.detected`: the structure, and the kind of sampling (`sampling`) when the
    Selector read it."""
    out = {"architecture": detected.get("architecture"), "variant": detected.get("variant"),
           "fingerprint": detected.get("fingerprint"), "reason": detected.get("reason")}
    if isinstance(detected.get("sampling"), dict):
        out["sampling"] = detected["sampling"]
    return out


def build_config(values, selected_path="", detected=None, entries=None):
    """Build a AYAORI_PROFILE_CONFIG from the Selector's current widget values.

    `values` is a mapping of widget name to widget value - the Selector's own
    `kwargs`. Everything that varies per profile comes from there; nothing is
    re-read from disk, which is the whole point of moving the read to the
    Selector.

    `model.architecture` is derived from the family (a stray
    `architecture` value from an old workflow is ignored), and `detected` is
    what the header showed, kept apart from the declaration.

    The architecture is the family's registered structure (a ComfyUI
    class name, `unknown` when the family is unregistered or not checked);
    `entries` is the registry. The variant is the detected one (a stray
    `variant` value is ignored). The prompt delimiter is the `delimiter` widget.
    """
    from .model_family import BUNDLED_FAMILIES, structure_of
    get = values.get
    family = normalize_classification(get("model_family"))
    detected = detected or {}
    structure = structure_of(entries if entries is not None else BUNDLED_FAMILIES, family)
    delimiter = get("delimiter", DEFAULT_DELIMITER)

    config = {
        "_ayaori_profile": {"schema_version": SCHEMA_VERSION},
        "model": {
            "selected_path": str(selected_path or get("ckpt_name", "") or ""),
            "architecture": structure if (structure and family != UNKNOWN_CLASSIFICATION) else UNKNOWN_CLASSIFICATION,
            "model_family": family,
            "variant": detected.get("variant"),
            "capabilities": parse_capabilities(get("capabilities")),
            "load": _load_section(values),
            "detected": _detected(detected),
        },
        "sampling": {
            "presets": {
                "base": _preset(
                    get("steps", 20), get("cfg", 7.0), get("denoise", 1.0),
                    get("sampler_name", "euler"), get("scheduler", "normal")),
                "options": {
                    # Without OPT values the base ones, as complete_profile_data does.
                    "opt_1": _preset(
                        get("opt_steps", get("steps", 20)), get("opt_cfg", get("cfg", 7.0)),
                        get("opt_denoise", get("denoise", 1.0)),
                        get("opt_sampler_name", get("sampler_name", "euler")),
                        get("opt_scheduler", get("scheduler", "normal"))),
                },
            },
            "model": {
                "method": str(get("model_sampling_method", "eps")),
                "clip_skip": int(get("clip_skip", -2)),
                "zsnr": bool(get("zsnr", False)),
                "shift": float(get("shift", 3.0)),
                "flux_max_shift": float(get("flux_max_shift", 1.15)),
                "flux_base_shift": float(get("flux_base_shift", 0.5)),
            },
        },
        "resolutions": {
            "targets": parse_target_resolutions(get("target_resolutions", "")),
        },
        "prompt": {
            "positive_quality_tag": str(get("positive_quality_tag", "") or ""),
            "negative_quality_tag": str(get("negative_quality_tag", "") or ""),
            "delimiter": delimiter if isinstance(delimiter, str) else DEFAULT_DELIMITER,
        },
        "loras": {
            "definition_text": str(get("lora_text", "") or ""),
            "trigger_words": str(get("lora_trigger_words", "") or ""),
        },
        "metadata": {
            "memo": str(get("memo", "") or ""),
        },
    }
    return config


def config_from_legacy_profile(data, selected_path=""):
    """Normalise a stored profile document into a AYAORI_PROFILE_CONFIG.

    The document is never written back. `upscale_factor` is dropped - scaling
    belongs to Ayaori Scale Calc now - the old flat `opt_*` fields become
    `sampling.presets.options.opt_1`, and a missing classification stays
    `unknown` instead of being inferred from the file name or the loaded model.
    """
    if not isinstance(data, dict):
        raise ProfileConfigError("legacy_profile_not_object", type(data).__name__)

    values = dict(data)
    values.setdefault("architecture", "")
    values.setdefault("model_family", "")
    values.setdefault("capabilities", "{}")
    if not isinstance(values.get("delimiter"), str) or values.get("delimiter") == "":
        values["delimiter"] = DEFAULT_DELIMITER

    config = build_config(values, selected_path=selected_path or values.get("ckpt_name", ""))
    return config


def has_known_classification(config):
    """True when both required classifications carry a real value."""
    model = (config or {}).get("model", {})
    return (model.get("architecture") != UNKNOWN_CLASSIFICATION
            and model.get("model_family") != UNKNOWN_CLASSIFICATION)


def require_known_classification(config, purpose):
    """Stop a consumer that genuinely needs the classification.

    The error names the model and what to do, because the person reading it has
    to open that profile and choose a value; a generic "unsupported" would send
    them looking in the wrong place.
    """
    if has_known_classification(config):
        return
    model = (config or {}).get("model", {})
    name = model.get("selected_path") or "(unknown model)"
    raise ProfileConfigError(
        "unknown_classification",
        f"{name}: {purpose} needs architecture and model_family. "
        f"Open the profile in Ayaori Profile Selector, set both, and save it.")


def _is_file_choice(value):
    return isinstance(value, str) and value != "" and value != NONE_CHOICE


def _validate_load(load):
    """`model.load`: shape is `config_field_type`, value range is
    `config_field_value`, and the detail is the field's path."""
    if not isinstance(load, dict):
        raise ProfileConfigError("config_field_type", "model.load")
    if load.get("type") not in LOAD_TYPES:
        raise ProfileConfigError("config_field_value", "model.load.type")
    if load.get("weight_dtype") not in WEIGHT_DTYPES:
        raise ProfileConfigError("config_field_value", "model.load.weight_dtype")

    encoders = load.get("text_encoders")
    if not isinstance(encoders, dict):
        raise ProfileConfigError("config_field_type", "model.load.text_encoders")
    type_value = encoders.get("type")
    if type_value is not None and not isinstance(type_value, str):
        raise ProfileConfigError("config_field_type", "model.load.text_encoders.type")
    if type_value is not None and not _is_file_choice(type_value):
        raise ProfileConfigError("config_field_value", "model.load.text_encoders.type")
    names = encoders.get("names")
    if not isinstance(names, list):
        raise ProfileConfigError("config_field_type", "model.load.text_encoders.names")
    if len(names) > len(TEXT_ENCODER_SLOTS):
        raise ProfileConfigError("config_field_value", "model.load.text_encoders.names")
    for index, name in enumerate(names):
        if not _is_file_choice(name):
            raise ProfileConfigError("config_field_value",
                                     f"model.load.text_encoders.names[{index}]")

    vae = load.get("vae")
    if vae is not None and not isinstance(vae, str):
        raise ProfileConfigError("config_field_type", "model.load.vae")
    if vae is not None and not _is_file_choice(vae):
        raise ProfileConfigError("config_field_value", "model.load.vae")


def _validate_detected(detected):
    """`model.detected`: class name, variant and reason are strings or null, the fingerprint
    an object or null."""
    if not isinstance(detected, dict):
        raise ProfileConfigError("config_field_type", "model.detected")
    for key in ("architecture", "variant", "fingerprint", "reason"):
        value = detected.get(key)
        expected = dict if key == "fingerprint" else str
        if value is not None and not isinstance(value, expected):
            raise ProfileConfigError("config_field_type", f"model.detected.{key}")
    sampling = detected.get("sampling")
    if sampling is not None and not isinstance(sampling, dict):
        raise ProfileConfigError("config_field_type", "model.detected.sampling")


def validate_config(config):
    """Structural check for a AYAORI_PROFILE_CONFIG arriving over a wire."""
    if not isinstance(config, dict):
        raise ProfileConfigError("config_not_object", type(config).__name__)

    header = config.get("_ayaori_profile")
    if not isinstance(header, dict):
        raise ProfileConfigError("config_missing_header")
    if header.get("schema_version") != SCHEMA_VERSION:
        raise ProfileConfigError("config_schema_version",
                                 str(header.get("schema_version")))

    model = config.get("model")
    if not isinstance(model, dict):
        raise ProfileConfigError("config_missing_model")
    for key in ("selected_path", "architecture", "model_family"):
        if not isinstance(model.get(key), str):
            raise ProfileConfigError("config_field_type", f"model.{key}")
    variant = model.get("variant")
    if variant is not None and not isinstance(variant, str):
        raise ProfileConfigError("config_field_type", "model.variant")
    if not isinstance(model.get("capabilities"), dict):
        raise ProfileConfigError("config_field_type", "model.capabilities")
    _validate_load(model.get("load"))
    _validate_detected(model.get("detected"))

    sampling = config.get("sampling")
    if not isinstance(sampling, dict):
        raise ProfileConfigError("config_missing_sampling")
    presets = sampling.get("presets")
    if not isinstance(presets, dict):
        raise ProfileConfigError("config_missing_presets")
    base = presets.get("base")
    if not isinstance(base, dict):
        raise ProfileConfigError("config_missing_base_preset")
    for key in BASE_PRESET_KEYS:
        if key not in base:
            raise ProfileConfigError("config_field_missing", f"sampling.presets.base.{key}")
    options = presets.get("options")
    if not isinstance(options, dict):
        raise ProfileConfigError("config_missing_options")

    resolutions = config.get("resolutions")
    if not isinstance(resolutions, dict) or not isinstance(resolutions.get("targets"), list):
        raise ProfileConfigError("config_field_type", "resolutions.targets")

    # The prompt delimiter is required and never filled in silently.
    prompt = config.get("prompt")
    delimiter = prompt.get("delimiter") if isinstance(prompt, dict) else None
    if not isinstance(delimiter, str) or delimiter == "":
        raise ProfileConfigError("config_field_type", "prompt.delimiter")

    return config
