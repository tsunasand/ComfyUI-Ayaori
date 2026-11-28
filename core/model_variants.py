"""Variant detection: telling derivatives of one structure apart by their fingerprint.

A variant is never declared: it is the name
registered for a fingerprint, the JSON-able part of the unet config ComfyUI
reads from the header. Variants belong to a structure (a ComfyUI class), not
to a family. The bundled ones (Anima's three) live in code and cannot be
changed; a person's own live in the user area (`model_variants.json`), next to
the fingerprints seen so far per structure, which let a new derivative be
pointed out. Only a browser request writes; a node run reads.
"""

import copy
import json
import os

VARIANTS_FILE = "model_variants.json"
SCHEMA_VERSION = 1
SEEN_LIMIT = 50


def fingerprint(unet_config):
    """The JSON-able values of a unet config, keys in name order, in their JSON form (tuples become lists)."""
    out = {}
    for key in sorted(unet_config or {}, key=str):
        try:
            value = json.loads(json.dumps(unet_config[key]))
        except (TypeError, ValueError):
            continue
        out[str(key)] = value
    return out


# The Anima unet config ComfyUI reads (measured 2026-10-25 on the local models).
# The three sizes differ only in num_blocks.
_ANIMA_BASE = {
    "adaln_lora_dim": 256, "concat_padding_mask": True, "crossattn_emb_channels": 1024,
    "extra_h_extrapolation_ratio": 1.0, "extra_per_block_abs_pos_emb": False, "extra_t_extrapolation_ratio": 1.0,
    "extra_w_extrapolation_ratio": 1.0, "image_model": "anima", "in_channels": 16, "max_fps": 30,
    "max_frames": 128, "max_img_h": 240, "max_img_w": 240, "min_fps": 1, "model_channels": 2048,
    "num_blocks": 28, "num_heads": 16, "out_channels": 16, "patch_spatial": 2, "patch_temporal": 1,
    "pos_emb_cls": "rope3d", "pos_emb_interpolation": "crop", "pos_emb_learnable": True,
    "rope_enable_fps_modulation": False, "rope_h_extrapolation_ratio": 4.0, "rope_t_extrapolation_ratio": 1.0,
    "rope_w_extrapolation_ratio": 4.0, "use_adaln_lora": True,
}

BUNDLED_VARIANTS = {
    "Anima": [
        {"name": "base", "fingerprint": fingerprint(dict(_ANIMA_BASE, num_blocks=28))},
        {"name": "2.9B", "fingerprint": fingerprint(dict(_ANIMA_BASE, num_blocks=40))},
        {"name": "3.8B", "fingerprint": fingerprint(dict(_ANIMA_BASE, num_blocks=52))},
    ],
}


class VariantError(Exception):
    def __init__(self, kind, message=None, status=400):
        super().__init__(message or kind)
        self.kind = kind
        self.message = message or kind
        self.status = status


def _path(user_root):
    return os.path.join(user_root, VARIANTS_FILE)


def _empty():
    return {"schema_version": SCHEMA_VERSION, "variants": {}, "seen": {}}


def _check(document):
    if (not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION
            or not isinstance(document.get("variants"), dict) or not isinstance(document.get("seen"), dict)):
        raise VariantError("variant_registry_invalid",
                           f"The variant registry {VARIANTS_FILE} cannot be used. Fix the file, or move it away.",
                           status=500)
    for items in document["variants"].values():
        if not isinstance(items, list) or not all(
                isinstance(i, dict) and isinstance(i.get("name"), str) and isinstance(i.get("fingerprint"), dict)
                for i in items):
            raise VariantError("variant_registry_invalid", f"The variant registry {VARIANTS_FILE} cannot be used.",
                               status=500)
    for prints in document["seen"].values():
        if not isinstance(prints, list) or not all(isinstance(p, dict) for p in prints):
            raise VariantError("variant_registry_invalid", f"The variant registry {VARIANTS_FILE} cannot be used.",
                               status=500)


def load(user_root):
    """The user's document (an empty one when there is no file). Never writes."""
    if user_root is None:
        return _empty()
    from ..shared import safe_json
    try:
        found, document = safe_json.read_json_document(_path(user_root), validator=safe_json.accept_any)
    except safe_json.JsonStoreError:
        raise VariantError("variant_registry_unreadable",
                           f"The variant registry {VARIANTS_FILE} cannot be read. Fix the file, or move it away.",
                           status=500)
    if not found:
        return _empty()
    _check(document)
    return document


def _save(user_root, document):
    from ..shared import safe_json
    _check(document)
    try:
        safe_json.write_json_atomic(_path(user_root), document, validator=safe_json.accept_any)
    except safe_json.JsonStoreError:
        raise VariantError("variant_registry_write_failed",
                           f"The variant registry {VARIANTS_FILE} could not be written.", status=500)


def _all(class_name, document):
    return list(BUNDLED_VARIANTS.get(class_name, [])) + list(document["variants"].get(class_name, []))


def identify(class_name, fingerprint_value, user_root=None):
    """The variant's name for a fingerprint, or None. Without `user_root` only the bundled ones count."""
    named = lookup(class_name, fingerprint_value, user_root)
    return named[0] if named else None


def lookup(class_name, fingerprint_value, user_root=None):
    """`(name, "bundled" | "user")` for a fingerprint, or None."""
    if not class_name or fingerprint_value is None:
        return None
    for item in BUNDLED_VARIANTS.get(class_name, []):
        if item["fingerprint"] == fingerprint_value:
            return item["name"], "bundled"
    if user_root is not None:
        for item in load(user_root)["variants"].get(class_name, []):
            if item["fingerprint"] == fingerprint_value:
                return item["name"], "user"
    return None


def note_seen(user_root, class_name, fingerprint_value):
    """Record a fingerprint as seen (browser requests only). Returns True when it is a derivative the
    person may want to register: the class had another fingerprint already (or bundled variants) and this
    one has no variant."""
    if not class_name or fingerprint_value is None:
        return False
    document = load(user_root)
    seen = list(document["seen"].get(class_name, []))
    named = lookup(class_name, fingerprint_value, user_root) is not None
    others = [p for p in seen if p != fingerprint_value]
    new_derivative = not named and (bool(others) or bool(BUNDLED_VARIANTS.get(class_name)))
    if fingerprint_value not in seen:
        seen.append(fingerprint_value)
        seen = seen[-SEEN_LIMIT:]
        document = copy.deepcopy(document)
        document["seen"][class_name] = seen
        _save(user_root, document)
    return new_derivative


def register(user_root, class_name, fingerprint_value, name):
    if not isinstance(name, str) or not name.strip():
        raise VariantError("variant_name_invalid", "A variant name must not be empty.")
    name = name.strip()
    if not class_name or fingerprint_value is None:
        raise VariantError("variant_undetectable", "The model's structure could not be detected.")
    document = copy.deepcopy(load(user_root))
    known = _all(class_name, document)
    if any(item["name"] == name for item in known):
        raise VariantError("variant_name_taken", f"The structure {class_name} already has a variant {name!r}.")
    if any(item["fingerprint"] == fingerprint_value for item in BUNDLED_VARIANTS.get(class_name, [])):
        raise VariantError("variant_fingerprint_bundled", "This fingerprint is a bundled variant.")
    if any(item["fingerprint"] == fingerprint_value for item in document["variants"].get(class_name, [])):
        raise VariantError("variant_fingerprint_taken", "This fingerprint already has a variant.")
    document["variants"].setdefault(class_name, []).append({"name": name, "fingerprint": fingerprint_value})
    _save(user_root, document)


def delete(user_root, class_name, name):
    if any(item["name"] == name for item in BUNDLED_VARIANTS.get(class_name, [])):
        raise VariantError("variant_bundled_protected", "A bundled variant cannot be deleted.")
    document = copy.deepcopy(load(user_root))
    items = document["variants"].get(class_name, [])
    kept = [item for item in items if item["name"] != name]
    if len(kept) == len(items):
        raise VariantError("variant_not_found", f"No variant {name!r} is registered for {class_name}.")
    document["variants"][class_name] = kept
    _save(user_root, document)
