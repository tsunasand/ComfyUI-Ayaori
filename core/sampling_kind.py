"""The kind of sampling a model uses.

The sampling settings that apply depend on the class of the
`model_sampling` part ComfyUI builds for the model, never on its name:

- discrete (`ModelSamplingDiscrete` with an EPS, V_PREDICTION, LCM or X0 prediction):
  `model_sampling_method`, `zsnr`
- flow (`ModelSamplingDiscreteFlow`) and cascade (`StableCascadeSampling`): `shift`
- flux (`ModelSamplingFlux`): `flux_max_shift`, `flux_base_shift`
- other (anything else, a discrete part with another prediction included): none
- unknown (not determined): all of them

`clip_only` (the text encoder is CLIP only: SD1, SD2, SDXL) decides `clip_skip`.

Ayaori Profile Selector reads the part from a model built on `meta` when a model is loaded in its window
(`model_structure.detect_sampling`); Ayaori Universal Loader reads it from the MODEL it loaded. Nothing is
remembered between runs.
"""

KINDS = ("discrete", "flow", "cascade", "flux", "other", "unknown")
# The Selector's "Model sampling" section, in its order.
MODEL_SAMPLING_FIELDS = ("clip_skip", "model_sampling_method", "zsnr", "shift", "flux_max_shift",
                         "flux_base_shift")
# The modules ComfyUI defines the CLIP-only text encoders in. SD2's lives under
# comfy.text_encoders; a subclass defined elsewhere (another model's encoder) does not count.
CLIP_ONLY_MODULES = ("comfy.sd1_clip", "comfy.text_encoders.sd2_clip", "comfy.sdxl_clip")
# A file name with one of these, lower-cased, says v-pred.
VPRED_MARKS = ("vpred", "v_pred", "v-pred")
# The methods a discrete model can have in the Selector (other predictions are `other`).
DISCRETE_METHODS = ("eps", "v_prediction", "lcm", "x0")


def _part(model):
    # Through get_model_object, which sees an earlier patch node's object patch;
    # model.model.model_sampling can still be the part from before that patch.
    getter = getattr(model, "get_model_object", None)
    return getter("model_sampling") if callable(getter) else None


LCM_MODULE = "nodes_model_advanced"


def _is_lcm(part, eps):
    """LCM is defined in ComfyUI's `comfy_extras/nodes_model_advanced.py`. ComfyUI registers that file under
    its full path (`nodes.load_custom_node`), not as `comfy_extras.nodes_model_advanced`, so the class is
    found in the part's MRO by its name and the last part of its module's name, never through
    `sys.modules`. Not importing the module keeps a load from pulling in ComfyUI's
    node modules."""
    import re
    for cls in type(part).__mro__:
        module = str(getattr(cls, "__module__", "") or "")
        if (cls.__name__ == "LCM" and re.split(r"[./\\]", module)[-1] == LCM_MODULE
                and isinstance(eps, type) and issubclass(cls, eps)):
            return True
    return False


def discrete_method(part):
    """The method name of a part's prediction type, checked from the child up (IMG_TO_IMG is an
    X0, X0 and LCM are EPS, EDM is a V_PREDICTION). A type outside the list gives None."""
    import comfy.model_sampling as ms
    for cls, name in ((ms.IMG_TO_IMG, "img_to_img"), (ms.X0, "x0")):
        if isinstance(cls, type) and isinstance(part, cls):
            return name
    if part is not None and _is_lcm(part, ms.EPS):
        return "lcm"
    for cls, name in ((ms.V_PREDICTION, "v_prediction"), (ms.EPS, "eps")):
        if isinstance(cls, type) and isinstance(part, cls):
            return name
    return None


def part_kind(part):
    """The kind of a `model_sampling` part. StableCascadeSampling is a ModelSamplingDiscrete, so it
    is checked first. A discrete part whose prediction is not one of DISCRETE_METHODS is `other`."""
    if part is None:
        return "other"
    import comfy.model_sampling as ms
    if isinstance(part, ms.StableCascadeSampling):
        return "cascade"
    if isinstance(part, ms.ModelSamplingDiscreteFlow):
        return "flow"
    if isinstance(part, ms.ModelSamplingFlux):
        return "flux"
    if isinstance(part, ms.ModelSamplingDiscrete):
        return "discrete" if discrete_method(part) in DISCRETE_METHODS else "other"
    return "other"


def part_summary(part):
    """`{"kind", "default_shift", "multiplier"}` of a part: the shift of a flow or cascade part, the
    multiplier of a flow part."""
    kind = part_kind(part)
    return {"kind": kind,
            "default_shift": float(part.shift) if kind in ("flow", "cascade") else None,
            "multiplier": float(part.multiplier) if kind == "flow" else None}


def model_kind(model):
    """`{"kind", "default_shift", "multiplier"}` from the MODEL's part."""
    return part_summary(_part(model))


def discrete_current(model):
    """`(method, zsnr)` a discrete part has now."""
    part = _part(model)
    return discrete_method(part), bool(getattr(part, "zsnr", False))


def is_clip_only(clip):
    """The CLIP's text encoder is defined in one of CLIP_ONLY_MODULES."""
    encoder = getattr(clip, "cond_stage_model", None)
    return encoder is not None and type(encoder).__module__ in CLIP_ONLY_MODULES


def defaults_of(part):
    """The profile values a built model's part gives, for the fields its kind uses."""
    kind = part_kind(part)
    if kind == "discrete":
        return kind, {"model_sampling_method": discrete_method(part), "zsnr": bool(getattr(part, "zsnr", False))}
    if kind in ("flow", "cascade"):
        return kind, {"shift": float(part.shift)}
    if kind == "flux":
        # Both start at the model's mu, so an untouched profile patches nothing.
        return kind, {"flux_max_shift": float(part.shift), "flux_base_shift": float(part.shift)}
    return kind, {}


def has_vpred_mark(path):
    """The file name (not the folder) says v-pred."""
    import os
    name = os.path.basename(str(path or "")).lower()
    return any(mark in name for mark in VPRED_MARKS)
