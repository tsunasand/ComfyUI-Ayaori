import os
import json
import struct
import folder_paths

from ..shared import safe_paths

# Setup user directory for presets strictly in user/default.
#
# These are plain constants. Importing this module must not
# create directories, move files or otherwise touch the filesystem - a node
# pack that mutates the disk at import time breaks read-only and relocated
# deployments, and it ran before anything could decide whether it should.
# The directory creation moved into `ensure_preset_store()`, which the size
# preset call site invokes on first use.
#
# The user root comes from `folder_paths.get_user_directory()` rather than
# being rebuilt from `base_path`, so that `--user-directory` is honoured.
USER_DIR = os.path.join(folder_paths.get_user_directory(), "default")
PRESETS_DIR = os.path.join(USER_DIR, "ComfyUI_Ayaori")
SIZE_PRESETS_FILE = os.path.join(PRESETS_DIR, "sizepresets.json")

# Profile presets live in named sets, `profile_presets/<set>.json`
# (`core/preset_sets.py`). Every caller reads this at call time. The legacy
# `presets.json` - here, in the custom_nodes folder or in the old router folder
# - is neither read nor moved any more.
PRESET_SETS_DIR = os.path.join(PRESETS_DIR, "profile_presets")

_preset_store_ready = False


def ensure_preset_store():
    """Create the preset directory (used by the size presets).

    Called on first access instead of at import. Runs its filesystem work at
    most once per process.
    """
    global _preset_store_ready
    if _preset_store_ready:
        return PRESETS_DIR

    try:
        os.makedirs(PRESETS_DIR, exist_ok=True)
    except OSError as e:
        # A read-only or unavailable user directory is reported, not fatal at
        # import time the way the old code made it.
        print(f"[Ayaori] Could not create {PRESETS_DIR}: {e}")
        return PRESETS_DIR

    _preset_store_ready = True
    return PRESETS_DIR

def get_full_ckpt_path(ckpt_name):
    """Resolve a workflow-supplied model name to a registered model file.

    This is the common root of several path checks, so the resolution lives in
    one place now. Three behaviours were removed
    because each of them returned a path no registered root covered:

    * an absolute `ckpt_name` was returned untouched, which is how
      `save_profile` came to write its sidecar anywhere on the filesystem
    * sibling directories were probed by hand for a StabilityMatrix layout;
      the measured roots already cover every installed model, so the guess only
      widened the surface
    * an unresolvable name fell back to "first checkpoints directory + name",
      handing callers a path to a file that does not exist

    Returns None when the name does not resolve. Callers must handle that
    rather than receiving a plausible-looking path.
    """
    return safe_paths.resolve_registered_model(ckpt_name)

def get_model_internal_name(full_path):
    """Extract internal model name from .safetensors metadata header"""
    if not full_path or not full_path.endswith(".safetensors") or not os.path.exists(full_path):
        return None
    try:
        with open(full_path, "rb") as f:
            header_size_bytes = f.read(8)
            if len(header_size_bytes) != 8:
                return None
            header_size = struct.unpack("<Q", header_size_bytes)[0]
            if header_size > 10 * 1024 * 1024: # Sanity check: header shouldn't be > 10MB
                return None
            header_json_bytes = f.read(header_size)
            header = json.loads(header_json_bytes)
            
            metadata = header.get("__metadata__", {})
            # Try various common fields in priority order
            name = (metadata.get("ss_model_name") or 
                    metadata.get("modelspec.title") or 
                    metadata.get("civitai_model_name") or 
                    metadata.get("ss_sd_model_name"))
            return name
    except Exception as e:
        print(f"Ayaori DEBUG: Failed to extract metadata: {e}")
        return None

def get_sidecar_json_path(ckpt_path):
    """The `*_ayaprofile.json` beside a resolved model, or "" when the model
    does not resolve. The name is derived from the resolved model path, never
    from the value the client sent."""
    full_ckpt_path = get_full_ckpt_path(ckpt_path)
    if not full_ckpt_path:
        return ""
    return safe_paths.sidecar_path_for_model(full_ckpt_path)


def selector_model_names():
    """The model names the Selector's `ckpt_name` offers, sorted.

    The profile copy list is built from the same names, so a model that can be
    chosen in the Selector is never missing from it.
    """
    names = []
    for cat in ["checkpoints", "diffusion_models", "unet"]:
        try:
            names.extend(folder_paths.get_filename_list(cat))
        except Exception:  # noqa: BLE001 - an unknown category lists nothing
            pass

    # get_filename_list does not know .gguf. Add the .gguf files under the same
    # registered roots instead of guessing sibling folders (DiffusionModels etc.) by name.
    for model_root in safe_paths.model_roots():
        if not os.path.isdir(model_root):
            continue
        for root, dirs, files in os.walk(model_root):
            for file in files:
                if file.lower().endswith(".gguf"):
                    names.append(os.path.relpath(os.path.join(root, file), model_root))

    return sorted(set(names))
