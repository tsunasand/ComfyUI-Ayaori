import os
import json
import re
from aiohttp import web
from server import PromptServer
from . import paths as paths
from .paths import (
    get_full_ckpt_path,
    get_model_internal_name,
    get_sidecar_json_path,
)
from . import profile_config
from . import family_sources
from . import preset_matching
from . import preset_sets
from . import defaults
from .preset_sets import PresetSetError
from ..shared import safe_json
from ..shared import safe_paths
from . import thumbnail_guard
from . import server_paths as server_paths
from ..shared.safe_json import JsonStoreError
from .server_paths import PathValidationError
from .server_sections import analyze_positive, find_human_section_errors
from ..shared import messages as messages
from . import entry as prompt_entry
from . import model_family as family_registry
from . import model_structure
from . import model_variants
from .server_store import PromptStore, StoreError
from ..shared.user_scope import UserScopeError, get_user_root, resolve_http_user

def require_single_user_mode(multi_user=None):
    """Refuse every older user-data route (profile and preset) while `--multi-user` is set.

    The refusal existed in three places and agreed in none
    of them: the v2 routes resolved a validated user, node execution raised,
    and the older routes did neither and simply used `user/default`. In
    multi-user mode that means one user's request reading and writing another
    user's presets.

    This suite cannot implement a boundary between users - ComfyUI's user id is
    the `comfy-user` header and nothing authenticates it - so refusing is the
    honest behaviour, not serving the wrong scope. Single-user mode, which is
    what these routes were built for, is unaffected.

    `multi_user` is injectable so a test can exercise both sides without
    launching ComfyUI.
    """
    if multi_user is None:
        from comfy.cli_args import args  # local import: optional at test time
        multi_user = bool(getattr(args, "multi_user", False))
    if multi_user:
        raise UserScopeError("multi_user_pre_v2_scope_unavailable")
    return "default"


# Every older (profile and preset) route failure answers with a stable `error_kind`
# and a fixed human-readable `error`. The exception text and any absolute path
# stay server side: the frontend of those routes renders `error` directly, so whatever
# goes in that field is shown to whoever is looking at the screen.
API_ERROR_TEXT = {
    "no_ckpt_name": "No checkpoint was specified.",
    "model_not_registered": "That model is not in a registered model folder.",
    "no_pattern": "No preset pattern was specified.",
    "invalid_preset_pattern": "That preset pattern is not a valid expression.",
    "empty_preset_pattern": "The preset pattern cannot be empty.",
    "preset_not_found": "No preset with that name was found.",
    "preset_name_taken": "A preset with the new name already exists.",
    "presets_file_not_found": "No presets have been saved yet.",
    "missing_rename_arguments": "Both the old and the new preset name are required.",
    "profile_read_failed": "The stored profile could not be read.",
    "folder_open_failed": "The folder could not be opened.",
    "unknown_classification": "Set model_family before saving this profile.",
    # An empty prompt delimiter is refused; a missing one is not.
    "delimiter_empty": "Enter a prompt delimiter, for example \", \".",
    # Preset sets.
    "missing_preset_set": "No preset set was specified.",
    "invalid_preset_set_name": "That preset set name is not allowed.",
    "preset_set_not_found": "No preset set with that name was found.",
    "preset_set_name_taken": "A preset set with that name already exists.",
    "default_preset_set_protected": "The default preset set cannot be renamed or deleted.",
    "default_preset_set_missing": "The default preset set is missing from the preset folder.",
    "preset_set_outside_store": "That preset set points outside the preset folder.",
    "preset_store_unavailable": "The preset folder could not be prepared.",
    # A malformed request to delete orphan profiles. English only.
    "invalid_request": "The request must list at least one profile to delete.",
    # Copying another model's profile into the Selector.
    "unsupported_model_family": "Choose a registered model family first.",
    "profile_not_found": "That model has no saved profile.",
    "profile_unreadable": "That model's profile could not be read.",
    "model_family_mismatch": "That profile was saved for another model family.",
}
DEFAULT_API_ERROR_TEXT = "The request could not be completed."


def _api_error(error_kind, status=400):
    """An older (profile and preset) route failure. No detail field, no path, no exception text."""
    return web.json_response(
        {
            "status": "error",
            "error_kind": error_kind,
            "error": API_ERROR_TEXT.get(error_kind, DEFAULT_API_ERROR_TEXT),
        },
        status=status,
    )


def _preset_set_error(exc):
    return _api_error(exc.kind, status=exc.status)


def _sets_dir():
    """Read at call time, so a relocated or test store is always the one used."""
    return paths.PRESET_SETS_DIR


def _open_set(name):
    """Make the store usable and resolve one existing set. Raises
    `PresetSetError`."""
    directory = _sets_dir()
    preset_sets.ensure_store(directory)
    preset_sets.set_path(directory, name)
    return directory


def _containment_response(exc):
    """A path built from client input resolved outside its allowed root,
    or did not carry the reserved suffix."""
    return web.json_response(
        {
            "status": "error",
            "error_kind": exc.kind,
            "error": "The requested location is not allowed.",
        },
        status=400,
    )


def _store_error_response(exc):
    """A read or write that could not be completed safely. The stable
    `kind` identifies the failure; the underlying exception text is
    deliberately not handed to the client."""
    return web.json_response(
        {
            "status": "error",
            "error_kind": exc.kind,
            "error": "Could not read or write the stored data safely.",
        },
        status=500,
    )


@PromptServer.instance.routes.get("/ayaori/load")
async def load_profile(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    ckpt_name = request.rel_url.query.get("ckpt_name", "")
    if not ckpt_name:
        return _api_error("no_ckpt_name")
    # The set is named on every request and its name is checked first.
    # Whether the set exists matters only when the presets are consulted.
    try:
        preset_set = preset_sets.require_set_name(request.rel_url.query.get("preset_set"))
    except PresetSetError as exc:
        return _preset_set_error(exc)

    sidecar_json_path = get_sidecar_json_path(ckpt_name)
    # The path is derived from a resolved model, and the reserved
    # suffix plus the registered-root containment are asserted before the read.
    if sidecar_json_path:
        try:
            safe_paths.validate_sidecar_path(sidecar_json_path)
        except safe_paths.PathContainmentError as exc:
            return _containment_response(exc)
    full_ckpt_path = get_full_ckpt_path(ckpt_name)
    # The family registry and the variants are the requesting user's. A
    # load is a browser request, so it may create the registry, register a LoRA
    # Manager value and record the fingerprint as seen. The structure is
    # read in the load type of the profile, the preset or the file itself - not the
    # `load_type` the window sends, which is still the previous model's.
    model_file = full_ckpt_path or ckpt_name
    user_root = _load_user_root(request)
    try:
        entries = family_registry.load_families(user_root, create=True)
    except family_registry.FamilyRegistryError as exc:
        return _family_error(exc)
    language = _request_language(request)
    resolve_args = dict(entries=entries, register_root=user_root, language=language)
    if sidecar_json_path and os.path.isfile(sidecar_json_path):
        try:
            with open(sidecar_json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return _api_error("profile_read_failed", status=500)
        if not isinstance(data, dict):
            return _api_error("profile_read_failed", status=500)
        # The profile's family is checked against the header.
        # A mismatch applies nothing and does not fall through to LoRA Manager
        # or a preset. Every Selector field comes back; what
        # the document lacks is its default, so the previous model's values
        # never linger.
        try:
            resolution = family_sources.resolve(
                full_ckpt_path, profile=data,
                load_type=family_sources.detection_load_type(model_file, profile=data), **resolve_args)
        except (family_registry.FamilyRegistryError, model_variants.VariantError) as exc:
            return _family_error(exc)
        stored = resolution.document if resolution.status == "success" else None
        data, family_source = _with_sampling(resolution, full_ckpt_path, stored, language)
        return web.json_response({
            "status": resolution.status,
            "data": data,
            "filename": os.path.basename(sidecar_json_path),
            "family_source": family_source,
        })

    # One unreadable store is reported, and one broken pattern costs
    # only itself. The skipped count is the only thing the client is told.
    try:
        presets = preset_sets.read_set(_open_set(preset_set), preset_set)
    except PresetSetError as exc:
        return _preset_set_error(exc)
    except JsonStoreError as exc:
        return _store_error_response(exc)

    internal_name = get_model_internal_name(full_ckpt_path)
    result = preset_matching.match_presets(presets, [ckpt_name, internal_name])
    # LoRA Manager's base_model gives the family before the
    # preset does; a preset that disagrees with the model is not applied.
    try:
        preset = result.data if result.found else None
        resolution = family_sources.resolve(
            full_ckpt_path, preset=preset,
            load_type=family_sources.detection_load_type(model_file, preset=preset), **resolve_args)
    except (family_registry.FamilyRegistryError, model_variants.VariantError) as exc:
        return _family_error(exc)
    data, family_source = _with_sampling(resolution, full_ckpt_path, None, language)
    response = {
        "status": resolution.status,
        "data": data,
        "family_source": family_source,
    }
    if result.found:
        response["preset_set"] = preset_set
        response["pattern"] = result.pattern
    if result.skipped or result.found:
        response["skipped_patterns"] = result.skipped
    return web.json_response(response)

def _with_sampling(resolution, model_path, profile, language):
    """`(data, family_source)` with the model's kind of sampling.

    The kind is read in the load type the Selector will run with (`data`'s: the profile's, the preset's,
    or the one decided from the file's contents), so the load and the run agree. The "Model
    sampling" fields are the profile's when it has them, else the model's defaults, else
    `SELECTOR_DEFAULTS`; a preset's are never used. A field the profile lacks that could not be
    determined is marked (`undetermined_fields`) and told with the reason.
    """
    family_source = resolution.family_source()
    data = profile_config.complete_profile_data(resolution.document or {})
    sampling = model_structure.detect_sampling(model_path, data["load_type"])
    family_source["detected"]["sampling"] = sampling
    stored = profile if isinstance(profile, dict) else {}
    marks = []
    for field in profile_config.MODEL_SAMPLING_FIELDS:
        if field in stored:
            continue
        if field in sampling["defaults"]:
            data[field] = sampling["defaults"][field]
            continue
        data[field] = profile_config.SELECTOR_DEFAULTS[field]
        if field in sampling["undetermined"]:
            marks.append(field)
    family_source["undetermined_fields"] = marks
    if marks:
        family_source["notices"].append({
            "code": "sampling_undetermined",
            "message": messages.notice("sampling_undetermined", language, reason=sampling["reason"])})
    return data, family_source


# 本体の無いprofileの一覧と削除
@PromptServer.instance.routes.get("/ayaori/orphan_profiles")
async def list_orphan_profiles(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    from . import orphan_profiles
    items, skipped = orphan_profiles.find_orphans()
    return web.json_response({"status": "success", "items": items, "skipped": skipped})

def _orphan_item_shaped(item):
    # bool is an int subclass; a root number must be a real int
    return isinstance(item, dict) and type(item.get("root")) is int and isinstance(item.get("name"), str)

@PromptServer.instance.routes.post("/ayaori/delete_orphan_profiles")
async def delete_orphan_profiles(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = None
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items or not all(_orphan_item_shaped(i) for i in items):
        return _api_error("invalid_request")
    from . import orphan_profiles
    deleted, kept, failed = orphan_profiles.delete_orphans(items)
    return web.json_response({"status": "success", "deleted": deleted, "kept": kept, "failed": failed})

# Copying another model's profile: the list of models with a profile of one family, and the
# profile itself. Unlike /ayaori/load, neither falls back to a preset or the defaults, writes
# anything or creates the family registry: a copy only reads what another model has saved.
def _read_sidecar_document(sidecar):
    """The sidecar's JSON object, or None when it cannot be read as one."""
    try:
        with open(sidecar, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:  # noqa: BLE001 - any unreadable profile is reported the same way
        return None
    return data if isinstance(data, dict) else None


@PromptServer.instance.routes.get("/ayaori/list_profiles")
async def list_profiles(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    try:
        entries = family_registry.load_families(_load_user_root(request), create=False)
    except family_registry.FamilyRegistryError as exc:
        return _family_error(exc)
    wanted = family_registry.find_family(entries, request.rel_url.query.get("model_family", ""))
    if wanted is None:
        return _api_error("unsupported_model_family")
    items, skipped = [], 0
    for name in paths.selector_model_names():
        sidecar = get_sidecar_json_path(name)
        if not sidecar or not os.path.isfile(sidecar):
            continue
        try:
            safe_paths.validate_sidecar_path(sidecar)
        except safe_paths.PathContainmentError:
            skipped += 1
            continue
        data = _read_sidecar_document(sidecar)
        if data is None:
            skipped += 1
            continue
        # Aliases count as the family, the same way the registry matches names.
        if family_registry.find_family(entries, data.get("model_family")) is wanted:
            items.append(name)
    return web.json_response({"status": "success", "items": sorted(items, key=str.lower), "skipped": skipped})


@PromptServer.instance.routes.get("/ayaori/read_profile")
async def read_profile(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    ckpt_name = request.rel_url.query.get("ckpt_name", "")
    if not ckpt_name:
        return _api_error("no_ckpt_name")
    try:
        entries = family_registry.load_families(_load_user_root(request), create=False)
    except family_registry.FamilyRegistryError as exc:
        return _family_error(exc)
    # The window sends the family it listed for. A profile of another family is refused here
    # as well, so a family changed while the list was open never copies across families.
    wanted = family_registry.find_family(entries, request.rel_url.query.get("model_family", ""))
    if wanted is None:
        return _api_error("unsupported_model_family")
    sidecar = get_sidecar_json_path(ckpt_name)
    if not sidecar or not os.path.isfile(sidecar):
        return _api_error("profile_not_found", status=404)
    try:
        safe_paths.validate_sidecar_path(sidecar)
    except safe_paths.PathContainmentError as exc:
        return _containment_response(exc)
    data = _read_sidecar_document(sidecar)
    if data is None:
        return _api_error("profile_unreadable", status=500)
    if family_registry.find_family(entries, data.get("model_family")) is not wanted:
        return _api_error("model_family_mismatch")
    # Every Selector field, like a reload: what the profile lacks is its default, so the
    # previous model's value never lingers. Stored values, an empty one included, are kept.
    complete = profile_config.complete_profile_data(data)
    complete.update(data)
    return web.json_response({"status": "success", "data": complete})


@PromptServer.instance.routes.post("/ayaori/save")
async def save_profile(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    data = await request.json()
    ckpt_name = data.get("ckpt_name", "")
    if not ckpt_name:
        return _api_error("no_ckpt_name")
        
    sidecar_json_path = get_sidecar_json_path(ckpt_name)
    if not sidecar_json_path:
        return _api_error("model_not_registered", status=404)
    # The write target must carry the reserved suffix and sit inside a
    # registered model root. An absolute or traversing ckpt_name no longer
    # resolves at all, and this is the second gate behind that.
    try:
        safe_paths.validate_sidecar_path(sidecar_json_path)
    except safe_paths.PathContainmentError as exc:
        return _containment_response(exc)

    # A profile whose required classification is still
    # `unknown` must not be stored under the new schema. The frontend warns
    # before it sends, but this is the point that decides: the route is
    # reachable without it, and a rule enforced only in the browser is not
    # enforced. The check sits after containment and before the write, so a
    # rejected save leaves any existing sidecar exactly as it was.
    #
    # This applies to /ayaori/save only. The former Preset Editor node has no
    # classification widgets, so /ayaori/save_preset is
    # deliberately untouched.
    #
    # Only model_family is declared. The architecture follows
    # from the family, so it is neither required nor stored.
    if profile_config.normalize_classification(
            data.get("model_family")) == profile_config.UNKNOWN_CLASSIFICATION:
        return _api_error("unknown_classification")
    if _delimiter_refused(data):
        return _api_error("delimiter_empty")

    # Which preset set to search is the Selector's choice, not
    # part of a model's profile, so it is never stored in one.
    # The variant is detected, never stored.
    # The undetermined marks belong to the node, never to a profile.
    # The load's detection (`sampling_detected`) is never stored either.
    save_data = {k: v for k, v in data.items()
                 if k not in ("ckpt_name", "preset_set", "architecture", "variant", "sampling_undetermined",
                              "sampling_detected")}
    try:
        # Atomic: an interrupted save leaves the previous sidecar intact.
        safe_json.write_json_atomic(
            sidecar_json_path, save_data, validator=safe_json.accept_any)
    except JsonStoreError as exc:
        return _store_error_response(exc)
    except Exception:
        return _api_error("profile_read_failed", status=500)
    # `filename` lets the frontend build the status line in the display language;
    # `message` stays for callers that read the English sentence.
    saved_name = os.path.basename(sidecar_json_path)
    return web.json_response({"status": "success", "message": f"Saved to {saved_name}", "filename": saved_name})

@PromptServer.instance.routes.post("/ayaori/save_preset")
async def save_preset(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    data = await request.json()
    pattern = data.get("pattern", "")
    if not pattern:
        return _api_error("no_pattern")
    try:
        preset_set = preset_sets.require_set_name(data.get("preset_set"))
    except PresetSetError as exc:
        return _preset_set_error(exc)

    # A pattern that will not compile is refused before it is stored.
    # Model names contain "(" and "[", so this is reached by typing, not by
    # attack, and once stored it used to stop every later pattern.
    try:
        preset_matching.validate_pattern_for_save(pattern)
    except preset_matching.PresetPatternError as exc:
        return _api_error(exc.kind)

    if _delimiter_refused(data):
        return _api_error("delimiter_empty")

    # Remove pattern, ckpt_name and the set name from data to save
    # The variant is detected, never stored.
    # A preset never stores the "Model sampling" fields; they are the file's own.
    save_data = {k: v for k, v in data.items()
                 if k not in ("pattern", "ckpt_name", "preset_set", "variant", "sampling_undetermined",
                              "sampling_detected")
                 and k not in profile_config.MODEL_SAMPLING_FIELDS}

    def mutate(presets):
        presets[pattern] = save_data
        return presets

    try:
        # A set that exists but cannot be read aborts here. The old code fell
        # back to an empty dict and wrote it over every preset. A set that does
        # not exist is refused, not created: sets are made by create_preset_set.
        preset_sets.update_set(_open_set(preset_set), preset_set, mutate)
    except PresetSetError as exc:
        return _preset_set_error(exc)
    except JsonStoreError as exc:
        return _store_error_response(exc)
    except Exception:
        return _api_error("profile_read_failed", status=500)

    return web.json_response({"status": "success", "message": f"Preset '{pattern}' saved successfully."})

@PromptServer.instance.routes.get("/ayaori/load_preset_by_name")
async def load_preset_by_name(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    preset_name = request.rel_url.query.get("preset_name", "")
    if not preset_name:
        return _api_error("no_pattern")
    try:
        preset_set = preset_sets.require_set_name(request.rel_url.query.get("preset_set"))
        presets = preset_sets.read_set(_open_set(preset_set), preset_set)
    except PresetSetError as exc:
        return _preset_set_error(exc)
    except JsonStoreError as exc:
        return _store_error_response(exc)

    if preset_name in presets:
        # The Selector window loads a
        # preset into the profile fields, so - like /ayaori/load - every
        # field comes back and what the preset lacks is its default.
        # The "Model sampling" fields are not read from a preset; they come back as
        # the defaults and the window does not apply them.
        data = profile_config.complete_profile_data(presets[preset_name])
        for field in profile_config.MODEL_SAMPLING_FIELDS:
            data[field] = profile_config.SELECTOR_DEFAULTS[field]
        return web.json_response({
            "status": "success",
            "data": data,
        })
    return _api_error("preset_not_found", status=404)

@PromptServer.instance.routes.get("/ayaori/list_presets")
async def list_presets(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    try:
        preset_set = preset_sets.require_set_name(request.rel_url.query.get("preset_set"))
        presets = preset_sets.read_set(_open_set(preset_set), preset_set)
    except PresetSetError as exc:
        return _preset_set_error(exc)
    except JsonStoreError as exc:
        return _store_error_response(exc)
    return web.json_response({"status": "success", "presets": list(presets.keys())})

@PromptServer.instance.routes.post("/ayaori/rename_preset")
async def rename_preset(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    data = await request.json()
    old_name = data.get("old_name", "")
    new_name = data.get("new_name", "")
    if not old_name or not new_name:
        return _api_error("missing_rename_arguments")
    try:
        preset_set = preset_sets.require_set_name(data.get("preset_set"))
        directory = _open_set(preset_set)
        presets = preset_sets.read_set(directory, preset_set)
    except PresetSetError as exc:
        return _preset_set_error(exc)
    except JsonStoreError as exc:
        return _store_error_response(exc)
    if old_name not in presets:
        return _api_error("preset_not_found", status=404)
    # Without this check the rename collapsed two records into one and
    # answered success. Rebuilding the dict overwrote the colliding key, so
    # exactly one preset disappeared with no way to tell which.
    if new_name != old_name and new_name in presets:
        return _api_error("preset_name_taken", status=409)

    def mutate(current):
        # Keep order and replace the key name
        renamed = {}
        for k, v in current.items():
            if k == old_name:
                renamed[new_name] = v
            else:
                renamed[k] = v
        return renamed

    try:
        preset_sets.update_set(directory, preset_set, mutate)
    except PresetSetError as exc:
        return _preset_set_error(exc)
    except JsonStoreError as exc:
        return _store_error_response(exc)
    except Exception:
        return _api_error("profile_read_failed", status=500)
    return web.json_response({"status": "success", "message": f"Preset '{old_name}' renamed to '{new_name}'."})

@PromptServer.instance.routes.post("/ayaori/delete_preset")
async def delete_preset(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    data = await request.json()
    pattern = data.get("pattern", "")
    if not pattern:
        return _api_error("no_pattern")
    try:
        preset_set = preset_sets.require_set_name(data.get("preset_set"))
        directory = _open_set(preset_set)
        presets = preset_sets.read_set(directory, preset_set)
    except PresetSetError as exc:
        return _preset_set_error(exc)
    except JsonStoreError as exc:
        return _store_error_response(exc)
    if pattern not in presets:
        return _api_error("preset_not_found", status=404)

    def mutate(current):
        current.pop(pattern, None)
        return current

    try:
        preset_sets.update_set(directory, preset_set, mutate)
    except PresetSetError as exc:
        return _preset_set_error(exc)
    except JsonStoreError as exc:
        return _store_error_response(exc)
    except Exception:
        return _api_error("profile_read_failed", status=500)
    return web.json_response({"status": "success", "message": f"Preset '{pattern}' deleted successfully."})

# ── preset sets ──────────────────────────────────────────────────────────
# A set is one file, `profile_presets/<set>.json`. The Selector names the set
# it matches against, and its window edits the presets. `default` is created
# on first use and cannot be renamed or deleted.

@PromptServer.instance.routes.get("/ayaori/list_preset_sets")
async def list_preset_sets(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    directory = _sets_dir()
    try:
        preset_sets.ensure_store(directory)
        sets = preset_sets.list_sets(directory)
    except PresetSetError as exc:
        return _preset_set_error(exc)
    return web.json_response({"status": "success", "sets": sets})

@PromptServer.instance.routes.post("/ayaori/create_preset_set")
async def create_preset_set(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    data = await request.json()
    try:
        name = preset_sets.create_set(_sets_dir(), data.get("name"))
    except PresetSetError as exc:
        return _preset_set_error(exc)
    except JsonStoreError as exc:
        return _store_error_response(exc)
    return web.json_response({"status": "success", "message": f"Preset set '{name}' created."})

@PromptServer.instance.routes.post("/ayaori/rename_preset_set")
async def rename_preset_set(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    data = await request.json()
    try:
        name = preset_sets.rename_set(_sets_dir(), data.get("old_name"), data.get("new_name"))
    except PresetSetError as exc:
        return _preset_set_error(exc)
    return web.json_response({"status": "success", "message": f"Preset set renamed to '{name}'."})

@PromptServer.instance.routes.post("/ayaori/delete_preset_set")
async def delete_preset_set(request):
    try:
        require_single_user_mode()
    except UserScopeError as exc:
        return _scope_error_response(exc)
    data = await request.json()
    try:
        preset_sets.delete_set(_sets_dir(), data.get("name"))
    except PresetSetError as exc:
        return _preset_set_error(exc)
    return web.json_response({"status": "success", "message": "Preset set deleted."})

@PromptServer.instance.routes.get("/ayaori/thumbnail")
async def get_thumbnail(request):
    ckpt_name = request.rel_url.query.get("ckpt_name", "")
    if not ckpt_name:
        return _api_error("no_ckpt_name")
    
    full_ckpt_path = get_full_ckpt_path(ckpt_name)
    if not full_ckpt_path:
        return web.json_response({"status": "not_found"})

    # The extension order and the containment are the resolver's, shared with
    # view_thumbnail so the two routes cannot disagree about what is allowed.
    thumb_path, ext = safe_paths.find_model_thumbnail(full_ckpt_path)
    if not thumb_path:
        return web.json_response({"status": "not_found"})

    ckpt_base, _ = os.path.splitext(ckpt_name)
    thumb_name = f"{ckpt_base}{ext}"
    return web.json_response({
        "status": "success",
        "filename": os.path.basename(thumb_name),
        "subfolder": os.path.dirname(thumb_name),
        "type": "checkpoints",
        "format": "video" if ext == ".mp4" else "image"
    })

@PromptServer.instance.routes.get("/ayaori/view_thumbnail")
async def view_thumbnail(request):
    ckpt_name = request.rel_url.query.get("ckpt_name", "")
    filename = request.rel_url.query.get("filename", "")
    if not ckpt_name or not filename:
        return web.Response(status=400)

    # The client filename is not a path. `os.path.join` discards its
    # first argument when the second is absolute, so an absolute, a
    # drive-relative or a UNC filename used to defeat the directory entirely.
    # Only the extension is taken from it; the directory and the basename are
    # re-derived from the resolved model.
    full_ckpt_path = get_full_ckpt_path(ckpt_name)
    if not full_ckpt_path:
        return web.Response(status=404)

    try:
        ext = safe_paths.thumbnail_extension_of(filename)
        thumb_path = safe_paths.resolve_model_thumbnail(full_ckpt_path, ext)
    except safe_paths.PathContainmentError:
        return web.Response(status=400)

    if thumb_path:
        return web.FileResponse(thumb_path)
    return web.Response(status=404)

# ── Ayaori Prompt Server: JSON v2 prompt storage ──────────────────────────
# Every route below resolves the current user from the request context itself.
# A user id supplied by the client (query, body, widget or path) is never
# trusted, and a request whose user cannot be validated is refused rather than
# served from another user's data or from `default`.

def _store_for_request(request):
    return PromptStore(get_user_root(resolve_http_user(request)))


def _place_samples_before_reading(store):
    """Place the bundled sample prompts before a route reads the prompts folder.

    The sample workflow asks for its prompt's thumbnail, and may check whether
    its prompt is saved, before the user ever opens the prompt list. Placing
    the samples only on the listing left those first requests without the
    files: a broken thumbnail, and an "unsaved" question about a prompt nobody
    had edited. Nothing is placed when the prompts folder exists, even empty.

    A failure is printed and the route answers as if the samples were not
    there; the listing is the route that reports it to the user.
    """
    try:
        defaults.place_prompt_samples(store.prompts_root)
    except defaults.DefaultsError as exc:
        print(f"[Ayaori] Could not place the sample prompts: {exc}", flush=True)


def _request_language(request):
    """Language of the requesting user's error messages.
    Never raises: a user that cannot be resolved gets English."""
    try:
        return messages.current_language(resolve_http_user(request))
    except Exception:  # noqa: BLE001
        return "en"


def _scope_error_response(exc):
    return web.json_response(
        {"status": "error", "error_kind": exc.kind,
         "error": "Current user could not be validated for this request."},
        status=403)


def _rejection_response(error_kind, detail=None, status=400):
    payload = {"status": "error", "error_kind": error_kind}
    if detail is not None:
        payload["detail"] = str(detail)
    return web.json_response(payload, status=status)


def _family_error(exc):
    """A refused or failed family / variant operation. A similar name asks for a
    confirmation (`status: confirm`); the extra fields (similar names, prompt counts) go along."""
    info = dict(getattr(exc, "info", {}) or {})
    confirm = info.pop("confirm", False)
    payload = {"status": "confirm" if confirm else "error", "error_kind": exc.kind, "message": exc.message}
    payload.update(info)
    return web.json_response(payload, status=exc.status)


def _load_user_root(request):
    """The user area a Selector load reads the registry from. The older load route already
    refused multi-user mode, so a request whose user cannot be resolved is the single user's."""
    try:
        user = resolve_http_user(request)
    except Exception:  # noqa: BLE001 - single-user mode: ComfyUI's own `default`
        user = "default"
    return get_user_root(user)


def _delimiter_refused(data):
    """Profile and preset saves refuse an empty prompt delimiter; a missing one is not refused
    (an old caller), the load fills it in."""
    if "delimiter" not in data:
        return False
    value = data.get("delimiter")
    return not isinstance(value, str) or value == ""


def _unsupported_text(store, value, request):
    try:
        names = family_registry.family_names(store.families())
    except Exception:  # noqa: BLE001 - the sentence still names the value
        names = []
    return messages.unsupported_model_family("Ayaori Prompt Server", value, names, None,
                                                 _request_language(request))


def _families_payload(user_root, entries, extra=None, values=None):
    payload = {"status": "success",
               "families": family_registry.listing(entries, family_registry.prompt_usage(user_root)),
               "structures": family_registry.comfy_structures()}
    if values:
        payload["matches"] = family_registry.matches(entries, values)
    payload.update(extra or {})
    return web.json_response(payload)


def _family_request_root(request):
    return get_user_root(resolve_http_user(request))


@PromptServer.instance.routes.get("/ayaori/model_families")
async def model_families(request):
    """The family registry with the prompt counts. `value` (repeatable) asks which family each
    value names, so the window never compares names itself."""
    try:
        user_root = _family_request_root(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)
    try:
        entries = family_registry.load_families(user_root, create=True)
    except family_registry.FamilyRegistryError as exc:
        return _family_error(exc)
    query = request.rel_url.query
    values = query.getall("value", []) if hasattr(query, "getall") else []
    return _families_payload(user_root, entries, values=values)


async def _family_operation(request, operation):
    try:
        user_root = _family_request_root(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = None
    if not isinstance(data, dict):
        return _rejection_response("invalid_request")
    try:
        entries, extra = operation(user_root, data)
    except family_registry.FamilyRegistryError as exc:
        return _family_error(exc)
    return _families_payload(user_root, entries, extra)


@PromptServer.instance.routes.post("/ayaori/model_families/register")
async def model_families_register(request):
    return await _family_operation(request, lambda root, d: (family_registry.register_family(
        root, d.get("name"), d.get("structure"), bool(d.get("confirm_similar"))), None))


@PromptServer.instance.routes.post("/ayaori/model_families/update")
async def model_families_update(request):
    def operation(root, d):
        return family_registry.update_family(
            root, d.get("name"), new_name=d.get("new_name"), aliases=d.get("aliases"),
            structure=d["structure"] if "structure" in d else ...,
            confirm_similar=bool(d.get("confirm_similar"))), None
    return await _family_operation(request, operation)


@PromptServer.instance.routes.post("/ayaori/model_families/delete")
async def model_families_delete(request):
    return await _family_operation(request, lambda root, d: (family_registry.delete_family(root, d.get("name")),
                                                             None))


@PromptServer.instance.routes.post("/ayaori/model_families/restore_bundled")
async def model_families_restore_bundled(request):
    def operation(root, d):
        entries, differs = family_registry.restore_bundled(root, d.get("restore_structure") or [])
        return entries, {"structure_differs": differs}
    return await _family_operation(request, operation)


async def _variant_operation(request, operation):
    try:
        user_root = _family_request_root(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = None
    if not isinstance(data, dict):
        return _rejection_response("invalid_request")
    try:
        operation(user_root, data)
    except model_variants.VariantError as exc:
        return web.json_response({"status": "error", "error_kind": exc.kind, "message": exc.message},
                                 status=exc.status)
    return web.json_response({"status": "success"})


@PromptServer.instance.routes.post("/ayaori/model_variants/register")
async def model_variants_register(request):
    """Name the fingerprint of a model. The fingerprint is read here from the file, never taken
    from the browser."""
    def operation(root, d):
        ckpt_name = d.get("ckpt_name") or ""
        full_path = get_full_ckpt_path(ckpt_name) if ckpt_name else None
        found = model_structure.detect(full_path, d.get("load_type") or "checkpoint")
        model_variants.register(root, found.get("architecture"), found.get("fingerprint"), d.get("name"))
    return await _variant_operation(request, operation)


@PromptServer.instance.routes.post("/ayaori/model_variants/delete")
async def model_variants_delete(request):
    return await _variant_operation(request, lambda root, d: model_variants.delete(root, d.get("structure"),
                                                                                   d.get("name")))


def _warnings_payload(warnings):
    return [{"kind": kind, "value": value} for kind, value in warnings]


def _resolve_loaded_path(store, relative_path):
    """Resolve the Server's internal loaded-path back to an absolute path.

    The value is a prompt identity issued by this server,
    so the store re-resolves it against the formal prompt set instead of this
    route treating it as something to open. A value that is present but does
    not name a prompt is refused rather than silently ignored - the previous
    code returned None for anything that did not exist, which made a stale or
    hostile value look like a fresh Save.
    """
    return store.resolve_prompt_identity(relative_path)


@PromptServer.instance.routes.get("/ayaori/list_prompts")
async def list_prompts(request):
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)
    # The first listing from the browser places the bundled sample prompts
    # when the user has no prompts folder yet. A node run never places them.
    try:
        defaults.place_prompt_samples(store.prompts_root)
    except defaults.DefaultsError as exc:
        print(f"[Ayaori] Could not place the sample prompts: {exc}", flush=True)
        return _rejection_response("prompt_listing_failed", status=500)
    try:
        folders_list, prompts_map = store.list_folders_and_prompts()
        return web.json_response({
            "status": "success",
            "folders": folders_list,
            "prompts": prompts_map
        })
    except Exception as exc:
        # A v2 route, so the structured field is what the frontend
        # reads. The exception text stays server side.
        return _rejection_response("prompt_listing_failed", status=500)

@PromptServer.instance.routes.get("/ayaori/load_prompt")
async def load_prompt(request):
    """Load one stored prompt. The whole document is validated before anything
    is returned: a client that receives an error applies nothing, so a failed
    Load leaves every Server widget and the loaded-path state untouched."""
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)
    _place_samples_before_reading(store)

    query = request.rel_url.query
    try:
        layers = server_paths.validate_folder_layers(
            query.get("folder_layer_1", ""),
            query.get("folder_layer_2", ""),
            query.get("folder_layer_3", ""))
        name = server_paths.validate_prompt_name(query.get("prompt_name", ""))
    except PathValidationError as exc:
        return _rejection_response(exc.kind, exc.value)

    result = store.load(layers, name)
    if not result.accepted:
        status = 404 if result.error_kind == "prompt_not_found" else 400
        payload = {"status": "error", "error_kind": result.error_kind,
                   "error_field": result.error_field, "filename": f"{name}.json"}
        if result.error_kind == "unsupported_model_family":
            # The window offers to register the file's family
            payload["model_family"] = result.model_family
            payload["message"] = _unsupported_text(store, result.model_family, request)
        return web.json_response(payload, status=status)

    return web.json_response({
        "status": "success",
        "data": result.data,
        "warnings": _warnings_payload(result.warnings),
        "loaded_path": result.loaded_path,
        "thumbnail": result.thumbnail,
    })

@PromptServer.instance.routes.post("/ayaori/prompt_saved_state")
async def prompt_saved_state(request):
    """Whether the Server's current fields equal the loaded prompt on disk.

    Asked before an operation overwrites the Server's widgets (Random
    Prompt, Load). The answer is only `saved`; the path, the
    stored text and which field differs are never returned.
    """
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)
    _place_samples_before_reading(store)
    try:
        data = await request.json()
    except Exception:
        data = None
    fields = data.get("fields") if isinstance(data, dict) else None
    if (not isinstance(fields, dict) or not fields
            or any(name not in PromptStore.SAVED_STATE_FIELDS or not isinstance(value, str)
                   for name, value in fields.items())):
        return _rejection_response("invalid_field")
    loaded_path = data.get("loaded_path")
    if not isinstance(loaded_path, str):
        loaded_path = ""
    return web.json_response({"status": "success", "saved": store.is_saved(loaded_path, fields)})


@PromptServer.instance.routes.post("/ayaori/save_prompt")
async def save_prompt(request):
    """Save the Server's own widget state as JSON v2.

    Section syntax is validated before any persistent change. An unclosed or
    nested section rejects the Save outright; a structural error whose section
    boundaries are unambiguous is saved verbatim with a warning.
    """
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)

    data = await request.json()
    # The Save sends the prompt delimiter it used; it must be a non-empty string.
    delimiter = data.get("delimiter")
    if not isinstance(delimiter, str) or delimiter == "":
        return _rejection_response("delimiter_empty")
    # The family is looked up in the registry and saved under its current name.
    try:
        entry = family_registry.find_family(store.families(), data.get("model_family", "illustrious"))
    except family_registry.FamilyRegistryError as exc:
        return _family_error(exc)
    if entry is None:
        return web.json_response(
            {"status": "error", "error_kind": "unsupported_model_family",
             "model_family": data.get("model_family"),
             "message": _unsupported_text(store, data.get("model_family"), request)}, status=400)
    model_family = entry["name"]

    try:
        layers = server_paths.validate_folder_layers(
            data.get("folder_layer_1", ""),
            data.get("folder_layer_2", ""),
            data.get("folder_layer_3", ""))
        name = server_paths.validate_prompt_name(data.get("prompt_name", ""))
        loaded_path = _resolve_loaded_path(store, data.get("loaded_path"))
    except PathValidationError as exc:
        return _rejection_response(exc.kind, exc.value)

    # The widget is written in the new syntax; the analysis reads the internal form.
    # The wrapper error and a stray [/] carry the dictionary sentence; [plain]: does not.
    entered = prompt_entry.to_internal(data.get("prompt_text", ""))
    if entered.error_kind:
        payload = {"status": "error", "error_kind": entered.error_kind, "error_section": None}
        if entered.error_kind == prompt_entry.ERROR_FRAME:
            payload["message"] = messages.text("server_invalid_section_frame", _request_language(request))
        if entered.error_kind == prompt_entry.ERROR_WRONG_NAME:
            payload["message"], _code = messages.server_section_error("", ["section"], _request_language(request))
        return web.json_response(payload, status=400)
    analysis = analyze_positive(entered.text, model_family, delimiter=delimiter)
    if analysis.save_blocked:
        payload = {"status": "error", "error_kind": analysis.error_kind,
                   "error_section": analysis.error_section}
        if analysis.error_kind == "stray_close_in_plain":
            payload["message"] = messages.text("server_stray_close_in_plain", _request_language(request))
        return web.json_response(payload, status=400)

    # A wrong section name or text outside every section in the
    # human-written prompt_text is refused before anything is written, in the
    # requesting user's language.
    outside_text, wrong_names = find_human_section_errors(entered.text)
    message, code = messages.server_section_error(
        outside_text, wrong_names, _request_language(request))
    if message is not None:
        return web.json_response({"status": "error", "error_kind": code, "message": message}, status=400)

    try:
        result = store.save(
            model_family=model_family,
            content_rating=data.get("content_rating", "sfw"),
            sections=analysis.sections,
            negative_prompt=data.get("negative_prompt", ""),
            memo=data.get("memo", ""),
            layers=layers,
            name=name,
            loaded_path=loaded_path,
            warnings=analysis.warnings,
            delimiter=delimiter,
        )
    except PathValidationError as exc:
        return _rejection_response(exc.kind, exc.value)
    except StoreError as exc:
        return _rejection_response(exc.kind, exc.detail)
    except OSError as exc:
        return _rejection_response("save_failed", exc, status=500)

    return web.json_response({
        "status": "success",
        "operation": result.operation,
        "loaded_path": result.relative_path,
        "warnings": _warnings_payload(result.warnings),
        # Returned only after the atomic write and re-validation succeeded, so
        # the client can align the positive widget with what was actually
        # stored (including any inserted generic identifier).
        "prompt_text": prompt_entry.to_widget_text(result.sections),
        "message": f"Prompt '{name}' {result.operation} in '{server_paths.relative_folder_path(layers)}'.",
        # The thumbnail of the saved name, so a Save As or a new Save
        # does not keep showing the previous prompt's image. Nothing is copied.
        "thumbnail": store.find_thumbnail(name) or "",
    })

@PromptServer.instance.routes.post("/ayaori/delete_prompt")
async def delete_prompt(request):
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)

    data = await request.json()
    try:
        layers = server_paths.validate_folder_layers(
            data.get("folder_layer_1", ""),
            data.get("folder_layer_2", ""),
            data.get("folder_layer_3", ""))
        name = server_paths.validate_prompt_name(data.get("prompt_name", ""))
        prompt_path = server_paths.resolve_prompt_path(store.user_root, layers, name)
    except PathValidationError as exc:
        return _rejection_response(exc.kind, exc.value)

    try:
        removed = store.delete_prompt(prompt_path)
    except StoreError as exc:
        return _rejection_response(exc.kind, exc.detail, status=404)
    except OSError as exc:
        return _rejection_response("delete_failed", exc, status=500)

    return web.json_response({
        "status": "success",
        "removed_thumbnails": removed,
        "message": f"Prompt '{name}' deleted successfully.",
    })


@PromptServer.instance.routes.post("/ayaori/create_prompt_folder")
async def create_prompt_folder(request):
    """Create an empty prompt folder from the window's New folder button, so it
    is still there after a reload even before anything is saved into it.

    The layers pass the same validation as a Save, except that an empty first
    layer is refused instead of meaning `default`: creating a folder with no
    name is a mistake, not a request for the default folder. Sample prompts
    are not placed here; like every other writing route, this one only writes
    what was asked for.
    """
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)

    try:
        data = await request.json()
    except Exception:
        data = None
    if not isinstance(data, dict):
        data = {}
    layer_1 = data.get("folder_layer_1", "")
    if not layer_1:
        return _rejection_response("invalid_folder_layer", layer_1)
    try:
        layers = server_paths.validate_folder_layers(
            layer_1, data.get("folder_layer_2", ""), data.get("folder_layer_3", ""))
        store.create_folder(layers)
    except PathValidationError as exc:
        return _rejection_response(exc.kind, exc.value)
    except StoreError as exc:
        # Only the existing folder's name is returned, never a path
        return web.json_response({"status": "error", "error_kind": exc.kind, "existing": exc.detail}, status=400)
    except OSError:
        # The OS message carries the absolute path, so it stays out of the response
        return _rejection_response("folder_create_failed", status=500)
    return web.json_response({"status": "success"})


@PromptServer.instance.routes.post("/ayaori/delete_prompt_thumbnail")
async def delete_prompt_thumbnail(request):
    """promptを残したまま、同じbasenameのthumbnailだけを削除する。

    userはUserManagerが解決した値だけを使い、bodyのuserやpathは見ない。
    一部を削除できなかった場合は、削除できたものを戻さず失敗として返す。
    返すのはfile名だけで、pathは返さない。"""
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)

    data = await request.json()
    try:
        name = server_paths.validate_prompt_name((data or {}).get("prompt_name", ""))
    except PathValidationError as exc:
        return _rejection_response(exc.kind, exc.value)

    report = store.delete_thumbnails_reporting(name)
    if report["failed"]:
        return web.json_response({
            "status": "error",
            "error_kind": "thumbnail_delete_incomplete",
            "removed": report["removed"],
            "failed": report["failed"],
        }, status=500)
    return web.json_response({"status": "success", "removed": report["removed"]})

# `/ayaori/model_family_delimiter` was removed. The prompt delimiter is the
# profile's (AYAORI_PROFILE_CONFIG `prompt.delimiter`), not a family's.

@PromptServer.instance.routes.get("/ayaori/prompt_thumbnail")
async def prompt_thumbnail(request):
    """Resolve the thumbnail for a prompt basename. A missing thumbnail is a
    normal state, not a warning."""
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)
    _place_samples_before_reading(store)
    try:
        name = server_paths.validate_prompt_name(request.rel_url.query.get("prompt_name", ""))
    except PathValidationError as exc:
        return _rejection_response(exc.kind, exc.value)
    filename = store.find_thumbnail(name)
    # The version is the file's modification time. The prompt list puts it in
    # the thumbnail URL: a thumbnail replaced under the same file name would
    # otherwise keep the same URL, and the browser reuses an image it already
    # loaded on the page without asking the server, whatever the cache header.
    version = None
    if filename:
        # Same boundary as view_prompt_thumbnail: a link leading out of the
        # thumbnail folder gets no version, so the modification time of a file
        # outside it is never returned.
        try:
            thumb_path = server_paths.resolve_within_root(store.thumbnails_root, filename)
        except PathValidationError:
            thumb_path = None
        if thumb_path:
            version = str(os.stat(thumb_path).st_mtime_ns)
    return web.json_response({"status": "success", "filename": filename, "version": version})

@PromptServer.instance.routes.post("/ayaori/save_prompt_image")
async def save_prompt_image(request):
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)

    # The body is consumed as a stream. `request.post()`
    # would read all of it into memory first, which makes a size limit applied
    # afterwards meaningless.
    try:
        reader = await request.multipart()
    except Exception:
        return _rejection_response("malformed_upload")

    fields = {}
    temp_path = None
    ext = None
    name = None
    try:
        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name == "image":
                source_filename = part.filename or ""
                # The temporary file does not carry the prompt name, so the
                # image may arrive before the name; the target is resolved
                # after the fields are known.
                # Every image part reserves its own temporary
                # file, so an earlier one in the same request is dropped here
                # rather than left behind (the last image part is the upload).
                if temp_path is not None:
                    thumbnail_guard.discard(temp_path)
                    temp_path = None
                try:
                    ext, temp_path = store.thumbnail_upload_temp_path(source_filename)
                except PathValidationError as exc:
                    return _rejection_response(exc.kind, exc.value)
                await thumbnail_guard.stream_to_temp(part, temp_path)
            else:
                fields[part.name] = (await part.text()).strip()
                if part.name == "prompt_name":
                    try:
                        name = server_paths.validate_prompt_name(fields[part.name])
                    except PathValidationError as exc:
                        return _rejection_response(exc.kind, exc.value)

        if name is None:
            try:
                name = server_paths.validate_prompt_name(fields.get("prompt_name", ""))
            except PathValidationError as exc:
                return _rejection_response(exc.kind, exc.value)
        if temp_path is None:
            return _rejection_response("missing_thumbnail_image")

        filename = store.commit_thumbnail(name, ext, temp_path)
        temp_path = None
    except thumbnail_guard.ThumbnailRejected as exc:
        return _rejection_response(exc.kind, exc.detail)
    except PathValidationError as exc:
        # Rejected before the replace: no conversion, no extension rewrite, and
        # every existing thumbnail is left alone.
        return _rejection_response(exc.kind, exc.value)
    except OSError as exc:
        return _rejection_response("thumbnail_write_failed", exc, status=500)
    finally:
        if temp_path is not None:
            thumbnail_guard.discard(temp_path)

    return web.json_response({"status": "success", "filename": filename})

@PromptServer.instance.routes.get("/ayaori/view_prompt_thumbnail")
async def view_prompt_thumbnail(request):
    try:
        store = _store_for_request(request)
    except UserScopeError:
        return web.Response(status=403)
    _place_samples_before_reading(store)

    filename = request.rel_url.query.get("filename", "")
    if not filename:
        return web.Response(status=400)
    try:
        thumb_path = server_paths.resolve_within_root(store.thumbnails_root, filename)
    except PathValidationError:
        return web.Response(status=400)
    if os.path.exists(thumb_path):
        # A thumbnail replaced under the same file name keeps the same URL, so
        # the browser must check before reusing its copy; an unchanged file
        # still answers 304 from the Last-Modified/ETag the response carries.
        return web.FileResponse(thumb_path, headers={"Cache-Control": "no-cache"})
    return web.Response(status=404)


@PromptServer.instance.routes.post("/ayaori/open_prompt_image_folder")
async def open_prompt_image_folder(request):
    """サンプル画像の保存フォルダを OS 標準のファイルマネージャーで開く。
    ComfyUI がローカル実行される前提のローカル操作。

    開く対象は、request contextから確定した検証済みcurrent user自身の
    thumbnail directoryだけとする。user解決に失敗した場合は、directory作成と
    GUI起動のどちらよりも前に停止し、`default`へfallbackしない。"""
    try:
        store = _store_for_request(request)
    except UserScopeError as exc:
        return _scope_error_response(exc)

    target_dir = store.thumbnails_root
    try:
        os.makedirs(target_dir, exist_ok=True)
        _open_in_file_manager(target_dir)
        # The absolute path is not returned. The frontend never read
        # it, and it named a directory outside anything the client should know.
        return web.json_response({"status": "success"})
    except Exception:
        return _api_error("folder_open_failed", status=500)


def _open_in_file_manager(target_dir):
    """folderを OS 標準のファイルマネージャーで開く（Windowsはエクスプローラー、macOSはFinder、他は xdg-open）。"""
    import sys
    import subprocess

    if sys.platform.startswith("win"):
        os.startfile(target_dir)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target_dir])
    else:
        subprocess.Popen(["xdg-open", target_dir])


@PromptServer.instance.routes.post("/ayaori/open_saver_folder")
async def open_saver_folder(request):
    """Ayaori Image Saverが最後に保存したfolderを OS 標準のファイルマネージャーで開く。
    ComfyUI がローカル実行される前提のローカル操作。

    `subfolder` は Saver が保存の結果として画面へ返した値（outputからの相対、`/` 区切り、空なら output 自体）。
    画面から来る値なので、output の内側だけを開き、外を指す値は止める（保存時と同じ検査）。
    folderは作らない（保存の後に消されていたら、それを伝える）。応答に絶対pathは入れない。"""
    import folder_paths

    try:
        data = await request.json()
    except Exception:
        data = None
    subfolder = data.get("subfolder") if isinstance(data, dict) else None
    if not isinstance(subfolder, str):
        return _rejection_response("invalid_subfolder")

    output_dir = folder_paths.get_output_directory()
    target_dir = os.path.join(output_dir, subfolder)
    if not safe_paths.is_within(output_dir, target_dir):
        return _rejection_response("folder_outside_output")
    if not os.path.isdir(target_dir):
        return _rejection_response("folder_not_found", status=404)
    try:
        _open_in_file_manager(target_dir)
    except Exception:
        return _rejection_response("folder_open_failed", status=500)
    return web.json_response({"status": "success"})


# ── 同梱のHelp ─────────────────────────────────────────────
# このfileは core/ の下にあるので、同梱の guides/ は1つ上（製品root）にある
GUIDES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "guides")


@PromptServer.instance.routes.get("/ayaori/selector_help")
async def selector_help(request):
    """Ayaori Profile SelectorのHelp。同梱の`guides/selector_help.md`
    （4言語の節）をそのまま返す。user領域は使わない。pathや例外本文はclientへ返さない。"""
    try:
        with open(os.path.join(GUIDES_DIR, "selector_help.md"), "r", encoding="utf-8") as f:
            markdown = f.read()
    except (OSError, UnicodeDecodeError):
        return web.json_response({"status": "error", "error_kind": "selector_help_unreadable"}, status=500)
    return web.json_response({"status": "ok", "markdown": markdown})


@PromptServer.instance.routes.get("/ayaori/saver_help")
async def saver_help(request):
    """Ayaori Image SaverのHelp。同梱の`guides/saver_help.md`（4言語の節）を
    そのまま返す。user領域は使わない。pathや例外本文はclientへ返さない。"""
    try:
        with open(os.path.join(GUIDES_DIR, "saver_help.md"), "r", encoding="utf-8") as f:
            markdown = f.read()
    except (OSError, UnicodeDecodeError):
        return web.json_response({"status": "error", "error_kind": "saver_help_unreadable"}, status=500)
    return web.json_response({"status": "ok", "markdown": markdown})


@PromptServer.instance.routes.get("/ayaori/server_help")
async def server_help(request):
    """Ayaori Prompt ServerのHelp。同梱の`guides/server_help.md`（4言語の節）を
    そのまま返す。user領域は使わない。pathや例外本文はclientへ返さない。"""
    try:
        with open(os.path.join(GUIDES_DIR, "server_help.md"), "r", encoding="utf-8") as f:
            markdown = f.read()
    except (OSError, UnicodeDecodeError):
        return web.json_response({"status": "error", "error_kind": "server_help_unreadable"}, status=500)
    return web.json_response({"status": "ok", "markdown": markdown})
