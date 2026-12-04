"""Prompt name, folder layer and path validation for the Server's storage
tree.

Nothing here sanitizes: an invalid name or folder layer is rejected outright so
that no directory, temporary file, move or thumbnail mutation is ever started
for it. Silently rewriting a rejected value into a "safe looking" one would
write the prompt to a path the human never asked for.
"""

import os

from ..shared import safe_paths

# Reserved on Windows regardless of extension.
_WINDOWS_DEVICE_NAMES = frozenset(
    ["CON", "PRN", "AUX", "NUL"]
    + [f"COM{i}" for i in range(1, 10)]
    + [f"LPT{i}" for i in range(1, 10)]
)

_WINDOWS_FORBIDDEN_CHARS = set('<>:"|?*')
_PATH_SEPARATORS = ("/", "\\")

PROMPTS_DIR_NAME = "prompts"
THUMBNAIL_DIR_NAME = "image"
SUPPORTED_THUMBNAIL_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")

DEFAULT_FOLDER_LAYER_1 = "default"


class PathValidationError(Exception):
    """A prompt name, folder layer or resolved path was rejected before any
    filesystem mutation. `kind` is the stable reason code the Server reports."""

    def __init__(self, kind, value=None, detail=None):
        self.kind = kind
        self.value = value
        self.detail = detail
        super().__init__(f"{kind}: {value!r}" if value is not None else kind)


def _has_common_name_defect(value):
    """Defects shared by prompt names and folder layers."""
    if value in (".", ".."):
        return True
    if any(sep in value for sep in _PATH_SEPARATORS):
        return True
    if any(ch in _WINDOWS_FORBIDDEN_CHARS for ch in value):
        return True
    if any(ord(ch) < 32 for ch in value):
        return True
    if value != value.rstrip(" ."):
        return True
    stem = value.split(".", 1)[0]
    if stem.upper() in _WINDOWS_DEVICE_NAMES:
        return True
    return False


def validate_prompt_name(name):
    """Return the accepted prompt name (no extension) or raise
    PathValidationError('invalid_prompt_name'). The Server appends `.json`
    itself, so an extension in the human's input is rejected rather than
    stripped."""
    if not isinstance(name, str) or not name:
        raise PathValidationError("invalid_prompt_name", name)
    if _has_common_name_defect(name):
        raise PathValidationError("invalid_prompt_name", name)
    if os.path.splitext(name)[1]:
        raise PathValidationError("invalid_prompt_name", name)
    return name


def validate_folder_layer(value, layer_index):
    """Return the accepted single directory name for one folder layer.

    `folder_layer_1` falls back to `default` only when it is empty; layers 2
    and 3 may legitimately be empty. Any non-empty value must be one plain
    directory name.
    """
    value = value or ""
    if not value:
        if layer_index == 1:
            return DEFAULT_FOLDER_LAYER_1
        return ""
    if not isinstance(value, str):
        raise PathValidationError("invalid_folder_layer", value)
    if os.path.isabs(value) or value.startswith("~"):
        raise PathValidationError("invalid_folder_layer", value)
    if _has_common_name_defect(value):
        raise PathValidationError("invalid_folder_layer", value)
    # The top-level `image` is the shared thumbnail folder. Listings and the
    # prompt scan skip it, so a prompt saved there would be stored but never
    # listed nor caught by the duplicate-name check. Windows and macOS match
    # it regardless of case, so every spelling is refused.
    if layer_index == 1 and value.lower() == THUMBNAIL_DIR_NAME:
        raise PathValidationError("invalid_folder_layer", value)
    return value


def validate_folder_layers(layer_1, layer_2, layer_3):
    """Return the accepted layers as a tuple with empty trailing layers dropped.

    A populated layer under an empty parent would silently change the folder
    depth, so it is rejected instead of being collapsed.
    """
    l1 = validate_folder_layer(layer_1, 1)
    l2 = validate_folder_layer(layer_2, 2)
    l3 = validate_folder_layer(layer_3, 3)
    if l3 and not l2:
        raise PathValidationError("invalid_folder_layer", layer_3)
    layers = [l1]
    if l2:
        layers.append(l2)
    if l3:
        layers.append(l3)
    return tuple(layers)


def prompts_root(user_root):
    return os.path.join(user_root, PROMPTS_DIR_NAME)


def thumbnails_root(user_root):
    return os.path.join(prompts_root(user_root), THUMBNAIL_DIR_NAME)


def resolve_within_root(root, *parts):
    """Join `parts` under `root` and confirm the result stays inside it.

    Guards against a canonicalized combination escaping the prompts tree even
    when each individual layer passed name validation.

    The containment decision is ComfyUI's
    `folder_paths.is_within_directory()`, which compares realpaths. The
    previous `abspath` plus string-prefix test could not see through a symlink
    or a junction that already existed at check time, and it also mis-rejected
    the legitimate case where an allowed root is itself a symlink.
    """
    candidate = os.path.abspath(os.path.join(root, *parts))
    if not safe_paths.is_within(root, candidate):
        raise PathValidationError("path_outside_prompts_root", os.path.join(*parts) if parts else "")
    return candidate


def resolve_prompt_dir(user_root, layers):
    return resolve_within_root(prompts_root(user_root), *layers)


def resolve_prompt_path(user_root, layers, name):
    return os.path.join(resolve_prompt_dir(user_root, layers), f"{name}.json")


def relative_folder_path(layers):
    return "/".join(layers)


def validate_thumbnail_extension(filename):
    """Return the accepted lowercase extension for an uploaded thumbnail.

    Only the final extension decides, case-insensitively. Anything else is
    rejected before any write; no format conversion and no extension rewrite
    is ever performed on the human's behalf.
    """
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in SUPPORTED_THUMBNAIL_EXTENSIONS:
        raise PathValidationError("unsupported_thumbnail_extension", filename)
    return ext
