"""Ayaori LoRA Loader: applies LoRAs to a MODEL and CLIP.

It takes the LoRAs of the profile and the Server from `ayaori_pipe`, and every
LoRA from outside (an Ayaori List Extractor's lora_stack, an external LoRA
stacker, `<lora:...>` text). External LoRAs come here and not into the Server or
the Control Center: a general LoRA output of those nodes could be wired into an
external LoRA stacker, which then adds the trigger words of these LoRAs to its
own, and a trigger word toggle downstream passes all of them unfiltered.

A stack row is read by its first three values only (name, model strength, clip
strength). Anything after them is not looked at: extra values belong to the
node that made the stack, and following them would tie this node to it.

The LoRAs applied by each node are kept in memory for Ayaori Image Saver, which
writes them into `parameters` (see `applied_loras`).
"""

import collections
import hashlib
import json
import math
import os
import sys

from ..core import pipe as pipe_schema
from ..shared import messages
from ..shared.lora import LORA_MODE_RUNTIME, extract_loras

# node id -> {inputs signature: {"pipe_id": ..., "stack": [(name, model, clip), ...]}}
# ComfyUI's default cache keeps several results of one node, one for each set
# of inputs, and gives back an earlier result without running the node again
# when its inputs return to that set (a LoRA changed from A to B and back to
# A). One entry per node would then still hold B while the image was made
# with A, so the entries are kept per set of inputs, read from the graph the
# same way here and in the Saver (see `_signature`). Kept in memory only: a
# restart drops it together with ComfyUI's cache.
_APPLIED = {}

# Entries kept per node. Past this the oldest go; a result ComfyUI still holds
# for inputs whose entry is gone then gets no LoRAs written (left out rather
# than written wrong).
_KEPT_PER_NODE = 64

CLASS_TYPE = "AyaoriLoraLoader"


def _upstream(prompt, node_id):
    """The ids of the nodes whose outputs reach `node_id` through any input,
    following every link of the graph."""
    found = set()
    pending = [str(node_id)]
    while pending:
        node = prompt.get(pending.pop())
        if not isinstance(node, dict):
            continue
        for value in (node.get("inputs") or {}).values():
            if isinstance(value, list) and len(value) == 2 and str(value[0]) not in found:
                found.add(str(value[0]))
                pending.append(str(value[0]))
    return found


def _signature(prompt, node_id):
    """The inputs of one node as the graph `prompt` gives them: its class, its
    values, and for every link the same of the node it comes from (and the
    output used), all the way up. Two runs with equal signatures are runs
    ComfyUI may answer from one cached result. Values a node reads from
    outside the graph (a file changed on disk) are not in it.

    The node id is part of a node's entry where ComfyUI puts it in its own
    cache key: for a node that takes the hidden UNIQUE_ID or is marked
    NOT_IDEMPOTENT. Two such nodes with equal settings (two Control Centers)
    are different inputs to ComfyUI, and must be here too. A node whose class
    cannot be read gets its id as well: an id too many only leaves LoRAs out,
    never writes a wrong one."""
    mapping = getattr(sys.modules.get("nodes"), "NODE_CLASS_MAPPINGS", None) or {}
    memo = {}

    def keeps_id(class_type):
        class_def = mapping.get(class_type)
        if class_def is None:
            return True
        if getattr(class_def, "NOT_IDEMPOTENT", False):
            return True
        try:
            hidden = (class_def.INPUT_TYPES() or {}).get("hidden") or {}
        except Exception:
            return True
        return "UNIQUE_ID" in hidden.values()

    def walk(current, visiting):
        current = str(current)
        if current in memo:
            return memo[current]
        node = prompt.get(current)
        if not isinstance(node, dict) or current in visiting:
            return None
        inputs = {}
        for name, value in sorted((node.get("inputs") or {}).items()):
            if isinstance(value, list) and len(value) == 2 and isinstance(value[1], int):
                inputs[name] = ["link", walk(value[0], visiting | {current}), value[1]]
            else:
                inputs[name] = value
        own_id = current if keeps_id(node.get("class_type")) else None
        text = json.dumps([node.get("class_type"), own_id, inputs], sort_keys=True, default=repr, ensure_ascii=True)
        memo[current] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return memo[current]

    return walk(node_id, frozenset())


def _record(node_id, prompt, pipe_id, stack):
    """Keep what one run of the loader `node_id` applied, under its inputs."""
    signature = _signature(prompt, node_id) if isinstance(prompt, dict) else None
    entries = _APPLIED.setdefault(str(node_id), collections.OrderedDict())
    entries[signature] = {"pipe_id": pipe_id, "stack": list(stack)}
    entries.move_to_end(signature)
    while len(entries) > _KEPT_PER_NODE:
        entries.popitem(last=False)


def applied_loras(pipe_id, prompt, node_id):
    """The LoRAs applied in this run by the Ayaori LoRA Loaders upstream of the
    node `node_id` (the Saver) that take the pipe `pipe_id` or take no pipe, as
    one list of (name, model, clip). Rows equal in all three values appear
    once. An empty list when no such loader ran.

    The pipe's own `loras.stack` is not a fallback: only a loader applies those
    LoRAs, so without one they were not applied and must not be written.
    A loader without a pipe cannot be tied to a pipe, and its LoRAs did reach
    a model upstream of the Saver, so they are written.

    `prompt` is this run's graph. It holds every node on the canvas, also one
    whose outputs lead nowhere and so did not run this time; only a loader
    upstream of the Saver is used, so a loader left on the canvas with its
    wire taken off does not bring back the LoRAs of an earlier run.

    The entry used is the one kept for the loader's inputs in this graph, so a
    result ComfyUI gives back from its cache is matched with the LoRAs of the
    run that made it.
    """
    combined = []
    if not isinstance(prompt, dict) or node_id is None:
        return combined
    upstream = _upstream(prompt, node_id)
    seen = set()
    for node_id, node in prompt.items():
        if not isinstance(node, dict) or node.get("class_type") != CLASS_TYPE:
            continue
        if str(node_id) not in upstream:
            continue
        entry = (_APPLIED.get(str(node_id)) or {}).get(_signature(prompt, node_id))
        if not entry or entry.get("pipe_id") not in (pipe_id, None):
            continue
        for row in entry["stack"]:
            key = (row[0], row[1], row[2])
            if key in seen:
                continue
            seen.add(key)
            combined.append(key)
    return combined


def _stop(key, **values):
    raise RuntimeError(messages.text(key, messages.current_language(), **values))


def _is_strength(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _rows(stack, source):
    """The rows of one stack as (name, model, clip). A row whose first three
    values are not a name and two strengths stops the run."""
    rows = []
    # The message names the row by its number only: the row itself can hold a
    # path, and error messages do not show paths.
    for number, row in enumerate(stack or [], start=1):
        if (not isinstance(row, (list, tuple)) or len(row) < 3 or not isinstance(row[0], str)
                or not row[0].strip() or not _is_strength(row[1]) or not _is_strength(row[2])):
            _stop("lora_loader_bad_row", source=source, row=number)
        rows.append((row[0], float(row[1]), float(row[2])))
    return rows


def _shown_name(name):
    """The name put in a message: an absolute path is cut to its file name,
    because error messages do not show paths."""
    return os.path.basename(name.replace("\\", "/")) if os.path.isabs(name) else name


def _full_path(name):
    """The file of one row. A relative name is looked up in ComfyUI's LoRA
    folders. An absolute path is taken only inside one of those folders: the
    stack comes from the workflow, and a file anywhere else must not be read.

    The folder test is made on the path as written, with `..` folded, and does
    not resolve links. A link the user made inside a LoRA folder (often to a
    folder on another drive) is followed, as ComfyUI does for a relative name,
    so an absolute path and a relative name to the same file are treated the
    same."""
    import folder_paths

    if os.path.isabs(name):
        path = os.path.normpath(os.path.abspath(name))
        for root in folder_paths.get_folder_paths("loras"):
            root_path = os.path.normpath(os.path.abspath(root))
            try:
                inside = (os.path.normcase(os.path.commonpath([path, root_path]))
                          == os.path.normcase(root_path))
            except ValueError:
                # Different drives on Windows
                inside = False
            if inside:
                if os.path.isfile(path):
                    return path
                _stop("lora_loader_not_found", name=_shown_name(name))
        _stop("lora_loader_outside_folder", name=_shown_name(name))
    path = folder_paths.get_full_path("loras", name)
    if path is None:
        _stop("lora_loader_not_found", name=name)
    return path


class AyaoriLoraLoader:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "model": ("MODEL",),
            },
            "optional": {
                # Without CLIP the LoRAs are applied to the MODEL only (a
                # diffusion model loaded without a text encoder).
                "clip": ("CLIP",),
                # The profile's and the Server's LoRAs (`loras.stack`). The pipe
                # is only read: this node does not write to it.
                "ayaori_pipe": ("AYAORI_PIPE",),
                # Two stacks, so that an Ayaori List Extractor and an external
                # stacker can both be connected.
                "lora_stack_1": ("LORA_STACK",),
                "lora_stack_2": ("LORA_STACK",),
                # Text with <lora:...> blocks. Only the blocks are used.
                "lora_text": ("STRING", {"forceInput": True}),
            },
            "hidden": {
                "unique_id": "UNIQUE_ID",
                "prompt": "PROMPT",
            },
        }

    RETURN_TYPES = ("MODEL", "CLIP", "STRING")
    RETURN_NAMES = ("model", "clip", "info")
    FUNCTION = "apply"
    CATEGORY = "Ayaori/Loader"

    def __init__(self):
        # path -> (lora, metadata) of the last run. A LoRA used again is not
        # read from the disk again; one no longer used is dropped.
        self._loaded = {}

    @staticmethod
    def _read(path, name):
        """Read one LoRA file. A file that cannot be read (a broken or
        half-downloaded file) stops the run with the file name only: ComfyUI's
        own error carries the full path, and error messages do not show
        paths. The original error is not chained for the same reason."""
        import comfy.utils

        try:
            return comfy.utils.load_torch_file(path, safe_load=True, return_metadata=True)
        except Exception:
            error = RuntimeError(messages.text("lora_loader_unreadable", messages.current_language(),
                                               name=_shown_name(name)))
        raise error from None

    def apply(self, model, clip=None, ayaori_pipe=None, lora_stack_1=None, lora_stack_2=None, lora_text=None,
              unique_id=None, prompt=None):
        import comfy.sd
        import folder_paths

        pipe_id = None
        rows = []
        # A pipe wire that delivers None (an upstream node that sent no value)
        # stops here like at any other pipe consumer: going on would leave out
        # the profile's and the Server's LoRAs without a word. The graph tells
        # a connected input from an unconnected one; a call without it can
        # only go by the value.
        own = prompt.get(str(unique_id)) if isinstance(prompt, dict) and unique_id is not None else None
        pipe_connected = isinstance(own, dict) and "ayaori_pipe" in (own.get("inputs") or {})
        if ayaori_pipe is not None or pipe_connected:
            pipe_schema.validate(ayaori_pipe, "Ayaori LoRA Loader")
            pipe_id = pipe_schema.pipe_id(ayaori_pipe)
            rows.extend(_rows(ayaori_pipe["loras"].get("stack"), "ayaori_pipe"))
        rows.extend(_rows(lora_stack_1, "lora_stack_1"))
        rows.extend(_rows(lora_stack_2, "lora_stack_2"))
        if isinstance(lora_text, str) and lora_text.strip():
            try:
                available = folder_paths.get_filename_list("loras")
            except Exception:
                available = []
            extraction = extract_loras(lora_text, available_loras=available, mode=LORA_MODE_RUNTIME)
            rows.extend(_rows(extraction.stack, "lora_text"))

        loaded = {}
        applied = []
        for name, strength_model, strength_clip in rows:
            # Without a CLIP the clip strength takes no effect; the strength
            # actually used is what gets applied, shown and recorded.
            if clip is None:
                strength_clip = 0.0
            # Both strengths 0 changes nothing, as in ComfyUI's LoRA loader.
            if strength_model == 0 and strength_clip == 0:
                continue
            path = _full_path(name)
            if path in loaded:
                lora, metadata = loaded[path]
            elif path in self._loaded:
                lora, metadata = self._loaded[path]
            else:
                lora, metadata = self._read(path, name)
            loaded[path] = (lora, metadata)
            new_model, new_clip = comfy.sd.load_lora_for_models(
                model, clip, lora, strength_model, strength_clip, lora_metadata=metadata)
            model = new_model
            if clip is not None:
                clip = new_clip
            applied.append((name, strength_model, strength_clip))
        self._loaded = loaded

        if unique_id is not None:
            _record(unique_id, prompt, pipe_id, applied)

        lines = [f"LoRA: {len(applied)}"]
        for name, strength_model, strength_clip in applied:
            shown = os.path.splitext(os.path.basename(name.replace("\\", "/")))[0]
            lines.append(f"  {shown} ({strength_model:g}/{strength_clip:g})")
        info = "\n".join(lines)
        return {"ui": {"text": [info]}, "result": (model, clip, info)}
