"""Where a model's family comes from, and whether its structure agrees.

The order is the profile,
LoRA Manager's `base_model`, the preset, then `unknown`; a folder or a file
name never decides. A family is looked up in the registry by name or alias;
its `structure` (a ComfyUI class name, or none = not checked) is compared with
the class ComfyUI reads from the header.

LoRA Manager's value is matched against the registry the same way. One that
names no family is registered automatically, with no structure check - but
only on a load the browser asked for (`register_root`); a node run only reads.

The load route and the Selector's run share this, so the window and the info
panel agree about where a value came from.
"""

import json
import os

from . import model_structure
from . import model_variants
from .model_family import UNKNOWN, compare_key, find_family

# LoRA Manager writes the CivitAI record beside the model. The real ones reach
# about 620KB; anything over this is not read.
LORA_MANAGER_METADATA_LIMIT = 4 * 1024 * 1024

SOURCE_LABELS = {
    "profile": "profile",
    "lora_manager": "LoRA Manager",
    "preset": "preset",
    "none": "no family source",
}


def _family_value(document):
    value = document.get("model_family") if isinstance(document, dict) else None
    text = value.strip() if isinstance(value, str) else ""
    return text or UNKNOWN


def check(family, detected, entries):
    """`structure` for a declared family: `not_checked` for an unknown or unregistered family or one with
    no structure, `unverified` when the header cannot tell, otherwise `verified` or `mismatch`."""
    if compare_key(family) in (None, "", UNKNOWN):
        return "not_checked"
    entry = find_family(entries, family)
    if entry is None or entry.get("structure") is None:
        return "not_checked"
    architecture = detected.get("architecture")
    if architecture is None:
        return "unverified"
    return "verified" if architecture == entry["structure"] else "mismatch"


def _same_family(entries, first, second):
    a, b = find_family(entries, first), find_family(entries, second)
    if a is None and b is None:
        return compare_key(first) == compare_key(second)
    return a is b


def lora_manager_value(model_path):
    """`(base_model or None, note or None)` from `<model without extension>.metadata.json`."""
    if not model_path:
        return None, None
    path = os.path.splitext(model_path)[0] + ".metadata.json"
    if not os.path.isfile(path):
        return None, None
    try:
        if os.path.getsize(path) > LORA_MANAGER_METADATA_LIMIT:
            return None, "lora_manager_unreadable"
        with open(path, "r", encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError, UnicodeDecodeError):
        return None, "lora_manager_unreadable"
    if not isinstance(document, dict):
        return None, "lora_manager_unreadable"
    base_model = document.get("base_model")
    if base_model is not None and not isinstance(base_model, str):
        return None, "lora_manager_unreadable"
    if compare_key(base_model) in (None, "", UNKNOWN):
        return None, None
    return base_model.strip(), None


class Resolution(object):
    """The outcome of resolving one model.

    status: `success` (the profile applies), `fallback_success` (the preset
    applies), `not_found` (no document applies; the family may still come from
    LoRA Manager) or `structure_mismatch` (the profile disagrees with the
    model). `document` is what to apply, with `model_family` already set to
    the resolved family; None for `structure_mismatch`.
    """

    def __init__(self, status, document, family, source, structure, detected, notes,
                 variant_source=None, notices=None):
        self.status = status
        self.document = document
        self.family = family
        self.source = source
        self.structure = structure
        self.detected = detected
        self.notes = notes
        self.variant_source = variant_source
        self.notices = notices or []

    def family_source(self):
        return {"source": self.source, "structure": self.structure, "detected": dict(self.detected),
                "variant_source": self.variant_source, "notes": list(self.notes),
                "notices": [dict(n) for n in self.notices]}


def detection_load_type(model_path, profile=None, preset=None):
    """The load type a browser load reads the structure in. The window's `load_type` field
    still holds the previous model's value when a model is chosen, so it is not used: a profile gives
    its own (the default when it has none), a matched preset its own, otherwise the file decides - a
    `.gguf` file is `gguf_unet` (read as gguf in the diffusion model order), anything else is read as a
    checkpoint."""
    from .profile_config import SELECTOR_DEFAULTS
    if isinstance(profile, dict):
        return profile.get("load_type") or SELECTOR_DEFAULTS["load_type"]
    if isinstance(preset, dict) and preset.get("load_type"):
        return preset["load_type"]
    if model_path and str(model_path).lower().endswith(".gguf"):
        return "gguf_unet"
    return "checkpoint"


def detection(model_path, load_type, variant_root=None):
    """`(detected, variant_source)`: the header's class, the detected variant, fingerprint and reason."""
    found = model_structure.detect(model_path, load_type)
    named = model_variants.lookup(found.get("architecture"), found.get("fingerprint"), variant_root)
    detected = {"architecture": found.get("architecture"), "variant": named[0] if named else None,
                "fingerprint": found.get("fingerprint"), "reason": found.get("reason")}
    return detected, (named[1] if named else None)


def resolve(model_path, profile=None, preset=None, entries=(), load_type="checkpoint",
            register_root=None, variant_root=None, language=None):
    """Resolve a model's stored values and family.

    `profile` is the sidecar document or None. `preset` is the matched preset
    document or None (only looked at when there is no profile). `entries` is
    the family registry. `register_root` (a browser request) allows the
    automatic registration of a LoRA Manager value and records the
    fingerprint as seen; `variant_root` is where registered variants are read.
    """
    from ..shared import messages
    from . import profile_config
    entries = list(entries)
    variant_root = variant_root or register_root
    detected, variant_source = detection(model_path, load_type, variant_root)
    notices = []

    def notice(code, **params):
        notices.append({"code": code, "message": messages.notice(code, language, **params)})

    def finish(resolution):
        family = resolution.family
        if compare_key(family) not in (None, "", UNKNOWN) and find_family(entries, family) is None:
            notice("family_unregistered", family=family)
        if detected.get("reason"):
            notice("structure_undetectable", reason=detected["reason"])
        if register_root is not None and detected.get("architecture") and detected.get("fingerprint") is not None:
            if model_variants.note_seen(register_root, detected["architecture"], detected["fingerprint"]):
                notice("variant_new_derivative", cls=detected["architecture"])
        resolution.notices = notices + resolution.notices
        return resolution

    def parts_notice(document):
        # A stored checkpoint whose file lacks a part is told on load, with the
        # sentence the run stops with (English only, no code).
        values = profile_config.complete_profile_data(document)
        if not model_path or values.get("load_type") != "checkpoint":
            return
        sentence = profile_config.checkpoint_parts_missing(values, model_structure.parts(model_path, "checkpoint"))
        if sentence:
            notices.append({"code": profile_config.CHECKPOINT_PARTS_MISSING, "message": sentence + "."})

    def decided_load_type():
        # Without a profile or a preset, load_type comes from the file's contents
        # (a VAE and a text encoder in it), never from its name, folder or the previous model.
        # A .gguf file holds only the diffusion model; its header is not read.
        if model_path and str(model_path).lower().endswith(".gguf"):
            notice("load_type_gguf")
            return "gguf_unet"
        unsupported = load_type in model_structure.PARTS_UNDETECTED_LOAD_TYPES
        found = model_structure.parts(model_path, load_type if unsupported else "checkpoint") if model_path \
            else {"reason": "missing"}
        if found.get("reason"):
            notice("load_type_undetectable", reason=found["reason"])
            return "checkpoint"
        if found.get("vae") and found.get("text_encoder"):
            return "checkpoint"
        notice("load_type_diffusion_model")
        return "diffusion_model"

    if profile is not None:
        family = _family_value(profile)
        structure = check(family, detected, entries)
        if structure == "mismatch":
            return finish(Resolution("structure_mismatch", None, UNKNOWN, "profile", structure, detected, [],
                                     variant_source))
        parts_notice(profile)
        return finish(Resolution("success", dict(profile), family, "profile", structure, detected, [],
                                 variant_source))

    notes = []
    family, source, structure = UNKNOWN, "none", "not_checked"
    seen_unverified = seen_mismatch = False
    extra = []

    value, lm_note = lora_manager_value(model_path)
    if lm_note:
        notes.append(lm_note)
    if value is not None:
        entry = find_family(entries, value)
        lm_family = entry["name"] if entry else value
        if entry is None and register_root is not None:
            from .model_family import auto_register
            entry, created = auto_register(register_root, value)
            if created:
                entries.append(entry)
            lm_family = entry["name"]
            if created:
                extra.append({"code": "family_auto_registered",
                              "message": messages.notice("family_auto_registered", language, family=lm_family)})
        lm_structure = check(lm_family, detected, entries)
        if lm_structure in ("verified", "not_checked"):
            family, source, structure = lm_family, "lora_manager", lm_structure
        elif lm_structure == "mismatch":
            notes.append("lora_manager_structure_mismatch")
            seen_mismatch = True
        else:
            notes.append("lora_manager_structure_unverified")
            seen_unverified = True

    document = None
    if preset is not None:
        preset_family = _family_value(preset)
        p_structure = check(preset_family, detected, entries)
        if p_structure == "mismatch":
            notes.append("preset_structure_mismatch")
            seen_mismatch = True
        else:
            document = dict(preset)
            if p_structure == "unverified":
                notes.append("preset_family_unverified")
                seen_unverified = True
            elif preset_family != UNKNOWN:
                if source == "lora_manager":
                    if not _same_family(entries, preset_family, family):
                        notes.append("preset_family_differs")
                else:
                    family, source, structure = preset_family, "preset", p_structure

    if source == "none":
        structure = "unverified" if seen_unverified else "mismatch" if seen_mismatch else "not_checked"

    status = "fallback_success" if document is not None else "not_found"
    applied = dict(document or {})
    applied["model_family"] = family
    if document is not None:
        parts_notice(applied)
    else:
        applied["load_type"] = decided_load_type()
    return finish(Resolution(status, applied, family, source, structure, detected, notes, variant_source, extra))
