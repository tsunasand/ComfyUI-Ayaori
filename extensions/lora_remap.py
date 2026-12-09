"""Block remapping of LoRAs for models whose derivatives insert layers.

Some model lines grow by inserting new transformer blocks between the blocks
of the previous generation (Anima: 28 -> 40 -> 52 blocks). A LoRA trained on
the smaller layout then names block numbers that, in the larger model, belong
to other layers: ComfyUI applies it without a warning (every old number still
exists) and the image breaks. Rewriting the block numbers of the LoRA before
it is applied puts each delta back on the layer it was trained for.

What is rewritten is described by data, per structure (the ComfyUI class name
of the model): the name of the block list, and for each expansion step the
block counts before and after and where the new blocks were inserted. A model
whose structure has no table is never touched. The tables of Anima are
bundled and cannot be changed; a person can add tables for other structures in
the user area (`lora_remaps.json`) without a new version of this package.

Only expansions that insert whole blocks can be described this way. A
derivative that renames or resizes layers needs code, not a table.

Inserted blocks get nothing from the LoRA: it was trained without them.

The Anima expansion data comes from ComfyUI-Anima-Remap (MIT License, see
THIRD_PARTY_NOTICES.md).
"""

import os
import re

REMAPS_FILE = "lora_remaps.json"
SCHEMA_VERSION = 1

# Anima 28 -> 40 is the official expansion record; 40 -> 52 was measured by
# comparing the two published checkpoints block by block.
BUNDLED_REMAPS = {
    "Anima": {
        "blocks": "blocks",
        # The LLM adapter has its own small block list, numbered apart from
        # the main blocks; its keys must never be rewritten.
        "skip": ["llm_adapter"],
        "steps": [
            {
                "from": 28, "to": 40,
                "inserted": [2, 5, 8, 11, 14, 17, 21, 24, 27, 30, 33, 36],
            },
            {
                "from": 40, "to": 52,
                "inserted": [3, 7, 11, 15, 19, 23, 27, 31, 35, 39, 43, 47],
            },
        ],
    },
}

# Keys of the text encoder are never part of the diffusion model's blocks.
_TEXT_ENCODER_PREFIXES = ("lora_te_", "lora_te1_", "lora_te2_", "text_encoder.", "text_encoders.",
                          "text_conditioner.", "clip_")


class RemapError(Exception):
    """A table that cannot be used, or a LoRA that cannot be remapped. `kind`
    is the message key; `values` fill it."""

    def __init__(self, kind, **values):
        super().__init__(kind)
        self.kind = kind
        self.values = values


def _is_int(value):
    # bool is an int in Python; a hand-written true must not pass as 1.
    return isinstance(value, int) and not isinstance(value, bool)


def _check_step(step):
    # The values are checked as they are written: converting first would
    # turn 10.5 or "12" into a valid count and remap onto the wrong blocks.
    if not isinstance(step, dict) or not isinstance(step.get("inserted"), list):
        return False
    source, target, inserted = step.get("from"), step.get("to"), step["inserted"]
    if not (_is_int(source) and _is_int(target) and all(_is_int(i) for i in inserted)):
        return False
    return (0 < source < target and len(set(inserted)) == len(inserted)
            and all(0 <= i < target for i in inserted) and source + len(inserted) == target)


def _check_entry(entry):
    return (isinstance(entry, dict) and isinstance(entry.get("blocks"), str)
            and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", entry["blocks"]) is not None
            and isinstance(entry.get("skip", []), list) and all(isinstance(s, str) for s in entry.get("skip", []))
            and isinstance(entry.get("steps"), list) and all(isinstance(s, dict) and _check_step(s)
                                                              for s in entry["steps"]))


def load_tables(user_root):
    """Every table: the bundled ones, and the person's for structures that
    have none bundled. A file that cannot be read or used stops the run: a
    table the person wrote must not be dropped without a word."""
    tables = {name: entry for name, entry in BUNDLED_REMAPS.items()}
    if user_root is None:
        return tables
    from ..shared import safe_json
    try:
        found, document = safe_json.read_json_document(os.path.join(user_root, REMAPS_FILE),
                                                       validator=safe_json.accept_any)
    except safe_json.JsonStoreError:
        raise RemapError("lora_remap_table_unreadable", file=REMAPS_FILE)
    if not found:
        return tables
    if (not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION
            or not isinstance(document.get("remaps"), dict)):
        raise RemapError("lora_remap_table_invalid", file=REMAPS_FILE)
    for name, entry in document["remaps"].items():
        if not _check_entry(entry):
            raise RemapError("lora_remap_table_invalid", file=REMAPS_FILE)
        # A bundled table is not replaced: it is the measured record.
        if name not in tables:
            tables[name] = entry
    return tables


def table_file_state(user_root):
    """A value that changes when the person's table file changes: the hash of
    its bytes, "absent" without the file, "unreadable" when it cannot be read
    (the run then stops on reading it)."""
    import hashlib
    if user_root is None:
        return "absent"
    try:
        with open(os.path.join(user_root, REMAPS_FILE), "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except FileNotFoundError:
        return "absent"
    except OSError:
        return "unreadable"


def model_block_count(model, entry):
    """How many blocks the diffusion model has, read from its block list, or
    None when the list is not there."""
    diffusion = getattr(getattr(model, "model", None), "diffusion_model", None)
    blocks = getattr(diffusion, entry["blocks"], None)
    try:
        count = len(blocks) if blocks is not None else 0
    except TypeError:
        return None
    return count if count > 0 else None


def _patterns(entry):
    name = re.escape(entry["blocks"])
    # "diffusion_model.blocks.5.self_attn..." and the kohya form
    # "lora_unet_blocks_5_self_attn..." (also with "net_" before the name).
    dotted = re.compile(rf"(?P<prefix>(?:^|\.){name}\.)(?P<index>\d+)(?=\.)")
    kohya = re.compile(rf"(?P<prefix>^(?:lora_unet_(?:net_)?|lycoris_){name}_)(?P<index>\d+)(?=_)")
    return dotted, kohya


def _skipped(key, entry):
    lowered = key.lower()
    return lowered.startswith(_TEXT_ENCODER_PREFIXES) or any(marker in lowered for marker in entry.get("skip", []))


def lora_block_count(keys, entry):
    """The block count the LoRA was made for, or None when it names no block.

    A LoRA carries no record of its model, so the count comes from the highest
    block number it names: the smallest known layout (a count in the table)
    that holds that number. A LoRA trained on only the first blocks of a
    larger model is therefore taken for the smaller one; this is a known
    limit of reading the keys."""
    highest = None
    for pattern in _patterns(entry):
        for key in keys:
            if not isinstance(key, str) or _skipped(key, entry):
                continue
            for match in pattern.finditer(key):
                index = int(match.group("index"))
                highest = index if highest is None else max(highest, index)
    if highest is None:
        return None
    known = sorted({int(s["from"]) for s in entry["steps"]} | {int(s["to"]) for s in entry["steps"]})
    for count in known:
        if highest < count:
            return count
    return highest + 1


def _mapping(entry, source, target):
    """`{source block: target block}` for the original blocks, following the
    steps from `source` to `target` (28 -> 52 goes through 40). None when no
    chain of steps leads there."""
    steps = {int(step["from"]): step for step in entry["steps"]}
    mapping = {index: index for index in range(source)}
    current = source
    while current != target:
        step = steps.get(current)
        if step is None or int(step["to"]) > target:
            return None
        inserted = {int(i) for i in step["inserted"]}
        kept = [i for i in range(int(step["to"])) if i not in inserted]
        mapping = {old: kept[new] for old, new in mapping.items()}
        current = int(step["to"])
    return mapping


def remap(lora, entry, source, target):
    """The LoRA with its block numbers rewritten from the `source` layout to
    the `target` layout. Raises RemapError when there is no table for the
    pair."""
    mapping = _mapping(entry, source, target)
    if mapping is None:
        raise RemapError("lora_remap_no_table", source=source, target=target)
    dotted, kohya = _patterns(entry)
    out = {}
    for key, value in lora.items():
        if not isinstance(key, str) or _skipped(key, entry):
            out[key] = value
            continue
        match = dotted.search(key) or kohya.search(key)
        if match is None:
            out[key] = value
            continue
        new = mapping.get(int(match.group("index")))
        if new is None:
            # A block number past the source layout cannot come from a LoRA
            # whose count was read from its own highest number.
            raise RemapError("lora_remap_no_table", source=source, target=target)
        out[key[:match.start("index")] + str(new) + key[match.end("index"):]] = value
    return out


def model_variant(model, user_root):
    """`(structure, variant)` of the model actually connected, read from its
    config the same way the profile reads it from the file."""
    from ..core.model_variants import fingerprint, identify
    config = getattr(getattr(model, "model", None), "model_config", None)
    if config is None:
        return None, None
    structure = type(config).__name__
    return structure, identify(structure, fingerprint(dict(getattr(config, "unet_config", {}) or {})), user_root)

