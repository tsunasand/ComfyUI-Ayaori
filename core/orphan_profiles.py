"""Profiles whose model file is gone.

A model is deleted through LoRA Manager, which removes the model and its own
sidecar but leaves `*_ayaprofile.json` behind. This finds those leftovers and
deletes the ones the user picks.

A profile has a model when a file with the same stem and one of the model
extensions sits beside it. Other files with that stem (images, `.txt`, LoRA
Manager's `.metadata.json`) are not a model and are never touched. When the
folder cannot be listed, the profile is "unknown", never "no model": it is not
listed and not deleted.
"""

import os

import folder_paths

from ..shared import safe_paths


def model_extensions():
    """ComfyUI's model extensions at call time, plus `.gguf`."""
    return {ext.lower() for ext in folder_paths.supported_pt_extensions} | {".gguf"}


def has_model(sidecar_path, extensions=None):
    """True when a model file with the sidecar's stem sits beside it.

    The folder listing's `OSError` goes to the caller: a folder that cannot be
    listed cannot tell whether the model is there.
    """
    extensions = model_extensions() if extensions is None else extensions
    directory = os.path.dirname(sidecar_path)
    # The name is compared without case: on Windows `casename.safetensors` is the model
    # of `CaseName_ayaprofile.json`, and on a case-sensitive filesystem a near match keeps the profile
    # rather than risking a profile whose model is there.
    stem = os.path.basename(sidecar_path)[:-len(safe_paths.SIDECAR_SUFFIX)].casefold()
    for name in os.listdir(directory):
        base, ext = os.path.splitext(name)
        if base.casefold() == stem and ext.lower() in extensions and os.path.isfile(os.path.join(directory, name)):
            return True
    return False


def _label(root, relative):
    """`<root folder name>/<relative path without the suffix>`, "/" separated."""
    relative = relative.replace("\\", "/")
    return os.path.basename(os.path.normpath(root)) + "/" + relative[:-len(safe_paths.SIDECAR_SUFFIX)]


def find_orphans():
    """`(items, skipped)`. Each item is `{"root", "name", "label"}`; no absolute path."""
    extensions = model_extensions()
    roots = safe_paths.model_roots()
    seen = set()
    items = []
    skipped = 0

    def count_error(_error):
        nonlocal skipped
        skipped += 1

    for index, root in enumerate(roots):
        # A registered root that does not exist (ComfyUI's default folders under another
        # base directory) holds nothing; it is not an unreadable folder.
        if not os.path.isdir(root):
            continue
        for directory, _dirs, files in os.walk(root, onerror=count_error):
            unreadable = False
            for name in files:
                if not name.endswith(safe_paths.SIDECAR_SUFFIX):
                    continue
                path = os.path.join(directory, name)
                key = os.path.normcase(os.path.realpath(path))
                if key in seen:
                    continue
                seen.add(key)
                try:
                    if has_model(path, extensions):
                        continue
                except OSError:
                    # The folder became unreadable for the check: count it once, list nothing from it.
                    if not unreadable:
                        skipped += 1
                        unreadable = True
                    continue
                relative = os.path.relpath(path, root).replace(os.sep, "/")
                items.append({"root": index, "name": relative, "label": _label(root, relative)})
    items.sort(key=lambda item: item["label"].lower())
    return items, skipped


def delete_orphans(items):
    """Delete the picked profiles. `items` are `{"root": int, "name": str}` already shape-checked.

    Returns `(deleted, kept, failed)` in the order sent. The path is rebuilt from the root number and
    the relative name; the browser never sends a
    path. The model is checked again right before removing, never taken from the earlier list.
    """
    roots = safe_paths.model_roots()
    extensions = model_extensions()
    suffix = safe_paths.SIDECAR_SUFFIX
    deleted, kept, failed = [], [], []
    for item in items:
        index, name = item["root"], item["name"]
        if not 0 <= index < len(roots) or os.path.isabs(name) or not name.endswith(suffix):
            failed.append({"label": name, "reason": "invalid"})
            continue
        root = roots[index]
        path = os.path.normpath(os.path.join(root, name))
        try:
            # Inside the numbered root itself, not merely inside some registered root.
            safe_paths.resolve_within(root, path, kind="sidecar_outside_registered_root")
            safe_paths.validate_sidecar_path(path)
        except safe_paths.PathContainmentError:
            failed.append({"label": name, "reason": "invalid"})
            continue
        label = _label(root, name)
        if not os.path.isfile(path):
            kept.append({"label": label, "reason": "missing"})
            continue
        try:
            found = has_model(path, extensions)
        except OSError:
            failed.append({"label": label, "reason": "check_failed"})
            continue
        if found:
            kept.append({"label": label, "reason": "model_exists"})
            continue
        try:
            os.remove(path)
        except OSError:
            failed.append({"label": label, "reason": "remove_failed"})
            continue
        deleted.append(label)
    return deleted, kept, failed
