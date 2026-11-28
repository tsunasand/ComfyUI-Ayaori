"""Containment checks for paths built from workflow-supplied values.

The rule is deliberately thin: containment is decided by ComfyUI's
own `folder_paths.is_within_directory()`, which resolves both operands with
`realpath` and is fail-closed on the error cases. Writing a private resolver
here would mean maintaining a second, subtly different answer to a question the
host application already answers - and the `abspath` plus string-prefix
comparison this replaces could not see through a symlink or a junction.

Two rules follow the host's behaviour rather than inventing our own:

* a candidate outside the root is REJECTED, never clamped back inside. Core
  `SaveImage` rejects, and a node pack that silently relocated the same value
  somewhere else would make identical inputs produce different results
  depending on which node saved them.
* the check runs before the directory is created and again on the final file
  path. The first stops a traversal from materialising directories outside the
  root; the second covers everything the filename template contributes after
  the directory is known.
"""

import os

import folder_paths


class PathContainmentError(Exception):
    """A path built from workflow input resolved outside its allowed root.

    `kind` is a stable code. `detail` names the offending value for the node's
    error message; it is a value the user typed into the workflow, not an
    internal path.
    """

    def __init__(self, kind, detail=None):
        message = kind if detail is None else f"{kind}: {detail}"
        super().__init__(message)
        self.kind = kind
        self.detail = detail


def is_within(root, candidate):
    """True when `candidate` resolves inside `root`. Never raises."""
    try:
        return folder_paths.is_within_directory(root, candidate)
    except Exception:  # noqa: BLE001 - an undecidable answer is a negative one
        return False


def resolve_within(root, candidate, kind="path_escapes_root", detail=None):
    """Return `candidate` when it resolves inside `root`, else raise.

    The returned value is the candidate itself, not a normalised form: callers
    keep using the path they built, and nothing is silently rewritten.
    """
    if not is_within(root, candidate):
        raise PathContainmentError(kind, candidate if detail is None else detail)
    return candidate


def resolve_within_any(roots, candidate, kind="path_escapes_root", detail=None):
    """Same as `resolve_within` against a set of roots. Used where a value may
    legitimately live under any registered model directory."""
    for root in roots:
        if is_within(root, candidate):
            return candidate
    raise PathContainmentError(kind, candidate if detail is None else detail)


# ── model roots and checkpoint resolution ────────────────────────────────

# `unet` is not a separate category: folder_paths.map_legacy() folds it into
# `diffusion_models`, whose default list already contains the models/unet
# directory. All three are asked for anyway, so that a host which changes the
# alias table keeps working, and the result is de-duplicated.
MODEL_CATEGORIES = ("checkpoints", "diffusion_models", "unet")

# The schema change moved profiles to a new suffix. The
# old `_SPsettings.json` is not read.
SIDECAR_SUFFIX = "_ayaprofile.json"

# Checkpoint-adjacent preview files. `.preview.png` is a compound suffix and
# must be tried before `.png`, or the plain extension would match first and the
# preview would never be found.
THUMBNAIL_EXTENSIONS = (".preview.png", ".png", ".jpg", ".jpeg", ".webp",
                        ".mp4", ".gif")


def model_roots():
    """Every registered directory a model may legitimately live in."""
    roots = []
    seen = set()
    for category in MODEL_CATEGORIES:
        try:
            paths = folder_paths.get_folder_paths(category)
        except Exception:  # noqa: BLE001 - an unknown category is simply absent
            continue
        for path in paths:
            key = os.path.normcase(os.path.abspath(path))
            if key not in seen:
                seen.add(key)
                roots.append(path)
    return roots


def resolve_registered_model(ckpt_name):
    """Return the absolute path of a registered model file, or None.

    Only names the host itself resolves are accepted, and only when they land
    on a regular file inside a registered root. An absolute path from the
    workflow is not honoured: it once was returned untouched, which
    is what let `save_profile` write its sidecar anywhere on the filesystem.
    There is also no manual probing of sibling directories any more - a
    deployment-specific guess produced paths no registered root covered.
    """
    if not ckpt_name:
        return None

    roots = model_roots()
    for category in MODEL_CATEGORIES:
        try:
            candidate = folder_paths.get_full_path(category, ckpt_name)
        except Exception:  # noqa: BLE001
            continue
        if not candidate:
            continue
        if not os.path.isfile(candidate):
            continue
        try:
            return resolve_within_any(roots, candidate,
                                      kind="model_outside_registered_root")
        except PathContainmentError:
            continue
    return None


def sidecar_path_for_model(model_path):
    """The `*_ayaprofile.json` that belongs beside a resolved model file."""
    if not model_path:
        return None
    base, _ = os.path.splitext(model_path)
    return base + SIDECAR_SUFFIX


def validate_sidecar_path(path):
    """A sidecar must carry the reserved suffix and stay inside a registered
    model root. The suffix constraint is what keeps this from being a general
    read or write primitive for arbitrary JSON."""
    if not path:
        raise PathContainmentError("sidecar_path_missing")
    if not os.path.basename(path).endswith(SIDECAR_SUFFIX):
        raise PathContainmentError("sidecar_suffix_required",
                                   os.path.basename(path))
    return resolve_within_any(model_roots(), path,
                              kind="sidecar_outside_registered_root")


def resolve_model_thumbnail(model_path, extension):
    """Re-derive a checkpoint's preview file from the model path itself.

    The client never contributes a path here: only the extension it asks for,
    which must be one of the fixed set. Everything else - the directory and the
    basename - comes from the already-resolved model file.
    """
    if not model_path:
        return None
    ext = (extension or "").lower()
    if ext not in THUMBNAIL_EXTENSIONS:
        raise PathContainmentError("unsupported_thumbnail_extension", extension)

    base, _ = os.path.splitext(model_path)
    candidate = base + ext
    if not os.path.isfile(candidate):
        return None
    return resolve_within_any(model_roots(), candidate,
                              kind="thumbnail_outside_registered_root")


def find_model_thumbnail(model_path):
    """The first existing preview for a model, in extension order."""
    for ext in THUMBNAIL_EXTENSIONS:
        try:
            found = resolve_model_thumbnail(model_path, ext)
        except PathContainmentError:
            continue
        if found:
            return found, ext
    return None, None


def thumbnail_extension_of(filename):
    """The extension a client asked for, matched against the fixed set.

    The value must be a bare filename. Re-deriving the path from the model
    would already make a directory component harmless, but a request that
    carries one is asking for something this route does not do, and answering
    it with a different file would be the confusing kind of safe. Separators, a
    drive prefix and a UNC prefix are therefore refused outright.

    `.preview.png` is a compound suffix, so it is tested before the plain
    extensions. The value picks an extension and is never used as a path.
    """
    name = filename or ""
    if "/" in name or "\\" in name or ":" in name:
        raise PathContainmentError("thumbnail_filename_not_bare", filename)

    lowered = name.lower()
    for ext in THUMBNAIL_EXTENSIONS:
        if lowered.endswith(ext):
            return ext
    raise PathContainmentError("unsupported_thumbnail_extension", filename)
