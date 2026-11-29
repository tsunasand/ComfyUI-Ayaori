"""Profile preset sets: `profile_presets/<set>.json`.

Presets used to live in one `presets.json`. They are now kept in named sets, one
file per set, each `{"schema_version": 1, "presets": {pattern: profile}}`. The
Selector names the set it matches against; a model with its own sidecar never
looks at a set at all.

Rules that shape this module:

* A set name is checked with the same rules as a prompt name (no separators,
  no Windows-reserved names or characters, no extension) before any file is
  touched, so a refused name never creates a folder or a file.
* Names compare without regard to case, as the filesystem underneath does on
  Windows: `Default` is the set `default`.
* `default` always exists. It is created empty on the very first use (the
  folder does not exist yet); if the folder exists and `default.json` does
  not, something removed it by hand, and that is reported rather than quietly
  rebuilt. It cannot be renamed or deleted.
* The legacy `presets.json` is neither read nor moved here.
* Nothing is decided once per process: the store is checked on every use, so a
  folder changed underneath a running server is seen on the next request.
"""

import os

from ..shared import safe_json
from ..shared.safe_json import JsonStoreError
from .server_paths import PathValidationError, validate_prompt_name

DEFAULT_SET = "default"
SET_SCHEMA_VERSION = 1
SET_EXTENSION = ".json"


class PresetSetError(Exception):
    """A request about a set that cannot be served. `kind` is the stable code
    the route reports; `status` is its HTTP status."""

    def __init__(self, kind, status):
        super().__init__(kind)
        self.kind = kind
        self.status = status


def empty_set():
    return {"schema_version": SET_SCHEMA_VERSION, "presets": {}}


def validate_set_document(document):
    """`safe_json` validator for one set file."""
    if not isinstance(document, dict):
        raise JsonStoreError("preset_set_invalid", "not an object")
    if document.get("schema_version") != SET_SCHEMA_VERSION:
        raise JsonStoreError("preset_set_invalid", "schema_version")
    presets = document.get("presets")
    if not isinstance(presets, dict):
        raise JsonStoreError("preset_set_invalid", "presets")
    for pattern, profile in presets.items():
        if not isinstance(profile, dict):
            raise JsonStoreError("preset_set_invalid", f"presets.{pattern}")


def validate_set_name(name):
    """The accepted name, or `PresetSetError("invalid_preset_set_name")`."""
    try:
        return validate_prompt_name(name)
    except PathValidationError:
        raise PresetSetError("invalid_preset_set_name", 400)


def require_set_name(value):
    """A route's `preset_set`: absent is its own error, then the name rules
    (an empty string was sent, so it is a name, and an invalid one)."""
    if value is None:
        raise PresetSetError("missing_preset_set", 400)
    return validate_set_name(value)


def _is_default(name):
    return name.casefold() == DEFAULT_SET


def _within(directory, path):
    try:
        directory = os.path.realpath(directory)
        path = os.path.realpath(path)
        return os.path.commonpath((directory, path)) == directory
    except ValueError:
        return False


def _entries(directory):
    """`{casefolded name: (name, path)}` for every set file in the folder.
    Files that are not sets (other extensions, rule-breaking names, folders,
    anything resolving outside the folder) are not part of the store."""
    found = {}
    try:
        names = os.listdir(directory)
    except OSError:
        # Not "no sets": a listing that failed must not let a create or a
        # rename believe the name is free and write over an existing set.
        raise PresetSetError("preset_store_unavailable", 500)
    for entry in names:
        stem, ext = os.path.splitext(entry)
        if ext != SET_EXTENSION:
            continue
        path = os.path.join(directory, entry)
        if not os.path.isfile(path) or not _within(directory, path):
            continue
        try:
            validate_prompt_name(stem)
        except PathValidationError:
            continue
        found[stem.casefold()] = (stem, path)
    return found


def ensure_store(directory):
    """Make the store usable or say why it is not.

    A missing store is created from the bundled preset folder, which holds the
    default set with the bundled presets. It is published whole, so a failed
    attempt leaves no folder and the next request tries again. A folder that
    appears meanwhile is kept and checked like any existing one.
    """
    if not os.path.isdir(directory):
        # Imported here: `defaults` reads this module's validator.
        from . import defaults
        try:
            defaults.place_preset_store(directory)
        except defaults.DefaultsError as exc:
            print(f"[Ayaori] Could not create the preset store: {exc}", flush=True)
            raise PresetSetError("preset_store_unavailable", 500)
    if not os.path.isfile(os.path.join(directory, DEFAULT_SET + SET_EXTENSION)):
        raise PresetSetError("default_preset_set_missing", 409)


def set_path(directory, name):
    """The file of an existing set. Raises `preset_set_outside_store` when the
    file resolves outside the folder (a link) and `preset_set_not_found` when
    there is no such set."""
    name = validate_set_name(name)
    path = os.path.join(directory, name + SET_EXTENSION)
    if os.path.lexists(path) and not _within(directory, path):
        raise PresetSetError("preset_set_outside_store", 400)
    if not os.path.isfile(path):
        raise PresetSetError("preset_set_not_found", 404)
    return path


def read_set(directory, name):
    """The presets of a set. Store errors propagate as `JsonStoreError`."""
    path = set_path(directory, name)
    found, document = safe_json.read_json_document(path, validator=validate_set_document)
    if not found:
        raise PresetSetError("preset_set_not_found", 404)
    return document["presets"]


def update_set(directory, name, mutate):
    """Read-modify-write one set. `mutate` receives the presets mapping and
    returns the new one. A read failure stops before any write."""
    path = set_path(directory, name)

    def apply(document):
        if not document:
            raise PresetSetError("preset_set_not_found", 404)
        return {"schema_version": SET_SCHEMA_VERSION, "presets": mutate(document["presets"])}

    safe_json.update_json_document(path, apply, validator=validate_set_document)


def _require_free_target(directory, name):
    """The file a create or a rename would write must not exist in any form.
    The listing leaves out links and other non-sets, so it alone cannot say a
    name is free: a link that leads outside the folder is refused as such, and
    anything else already there is a taken name."""
    path = os.path.join(directory, name + SET_EXTENSION)
    if os.path.lexists(path):
        if not _within(directory, path):
            raise PresetSetError("preset_set_outside_store", 400)
        raise PresetSetError("preset_set_name_taken", 409)
    return path


def list_sets(directory):
    return sorted((name for name, _path in _entries(directory).values()), key=str.casefold)


def create_set(directory, name):
    name = validate_set_name(name)
    ensure_store(directory)
    if name.casefold() in _entries(directory):
        raise PresetSetError("preset_set_name_taken", 409)
    path = _require_free_target(directory, name)
    safe_json.write_json_atomic(path, empty_set(), validator=validate_set_document)
    return name


def rename_set(directory, old_name, new_name):
    old_name = validate_set_name(old_name)
    new_name = validate_set_name(new_name)
    if _is_default(old_name):
        raise PresetSetError("default_preset_set_protected", 400)
    ensure_store(directory)
    entries = _entries(directory)
    current = entries.get(old_name.casefold())
    if current is None:
        raise PresetSetError("preset_set_not_found", 404)
    target = os.path.join(directory, new_name + SET_EXTENSION)
    if new_name.casefold() != old_name.casefold():
        if new_name.casefold() in entries:
            raise PresetSetError("preset_set_name_taken", 409)
        # `os.replace` would overwrite whatever is there, a link included.
        target = _require_free_target(directory, new_name)
    try:
        os.replace(current[1], target)
    except OSError:
        raise PresetSetError("preset_store_unavailable", 500)
    return new_name


def delete_set(directory, name):
    name = validate_set_name(name)
    if _is_default(name):
        raise PresetSetError("default_preset_set_protected", 400)
    ensure_store(directory)
    current = _entries(directory).get(name.casefold())
    if current is None:
        raise PresetSetError("preset_set_not_found", 404)
    try:
        os.remove(current[1])
    except OSError:
        raise PresetSetError("preset_store_unavailable", 500)
