"""The model family registry: the bundled families and the ones a person adds.

A family is a group of models whose
prompts are written the same way. It is identified by its name; a renamed
family keeps its former names as aliases, so prompts, profiles and presets
saved under them still resolve. Names are compared after NFKC, casefold and
stripping, never as raw strings.

The registry lives in the current user's area (`model_families.json`). A
request from the browser creates it from the bundled two when it is missing; a
node run only reads, and without the file it uses the bundled two as they are.
A file that cannot be read or has the wrong shape stops whoever reads it: it is
never silently replaced by the bundled two.

Validator, Server and Runtime all look families up here instead of
hard-coding a list of their own. The prompt delimiter is not a family's
property any more: it comes from the profile (AYAORI_PROFILE_CONFIG
`prompt.delimiter`).
"""

import copy
import os
import unicodedata

FAMILIES_FILE = "model_families.json"
SCHEMA_VERSION = 1
UNKNOWN = "unknown"
NAME_LIMIT = 40
# promptの区切りの既定値は shared/text.py の1か所で持つ（既存の参照のため名前は残す）
from ..shared.text import DEFAULT_DELIMITER  # noqa: E402

# 区切りはfamilyに持たない（profileの`delimiter`）。構造はComfyUIのクラス名、nullは照合しない
BUNDLED_FAMILIES = [
    {"name": "illustrious", "aliases": [], "structure": "SDXL"},
    {"name": "anima", "aliases": [], "structure": "Anima"},
]

# Characters dropped when looking for a similar (not identical) name.
_SIMILAR_DROP = set("_-.")


class FamilyRegistryError(Exception):
    """The registry file cannot be used, or an operation on it is refused.

    `kind` is the stable code; `message` is the sentence shown to the person
    (it names the file for an unreadable registry); `info` carries the fields a
    route adds to its answer (similar names, prompt counts).
    """

    def __init__(self, kind, message=None, status=400, **info):
        super().__init__(message or kind)
        self.kind = kind
        self.message = message or kind
        self.status = status
        self.info = info


class UnsupportedModelFamily(Exception):
    """The family to use is not registered. `model` is the Config's model, or
    None when the value came from the node's own widget. `families` is the
    registry's current names, for the message."""

    def __init__(self, family, model=None, families=()):
        super().__init__(family)
        self.family = family
        self.model = model
        self.families = list(families)


# ── comparison ──────────────────────────────────────────────────────────

def compare_key(value):
    """The form two names are compared in: NFKC, casefold, outer spaces removed."""
    if not isinstance(value, str):
        return None
    return unicodedata.normalize("NFKC", value).casefold().strip()


def similar_key(value):
    """The compared form without `_`, `-`, `.` and spaces: equal keys are similar names."""
    key = compare_key(value)
    if key is None:
        return None
    return "".join(ch for ch in key if ch not in _SIMILAR_DROP and not ch.isspace())


def _names_of(entry):
    return [entry["name"]] + list(entry.get("aliases") or [])


def find_family(entries, value):
    """The entry whose name or alias compares equal to `value`, or None."""
    key = compare_key(value)
    if not key:
        return None
    for entry in entries:
        if any(compare_key(name) == key for name in _names_of(entry)):
            return entry
    return None


def family_names(entries):
    return [entry["name"] for entry in entries]


# ── the file ────────────────────────────────────────────────────────────

def registry_path(user_root):
    return os.path.join(user_root, FAMILIES_FILE)


def _broken(kind, detail):
    return FamilyRegistryError(
        kind,
        f"The model family registry {FAMILIES_FILE} cannot be used ({detail}). "
        f"Fix the file, or move it away to start again from the bundled families.",
        status=500)


def _check_document(document):
    """Raise `family_registry_invalid` unless `document` is a well-formed registry."""
    if not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION:
        raise _broken("family_registry_invalid", "not a version 1 registry")
    families = document.get("families")
    if not isinstance(families, list):
        raise _broken("family_registry_invalid", "families is not a list")
    seen = {}
    for index, entry in enumerate(families):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise _broken("family_registry_invalid", f"entry {index} has no name")
        aliases = entry.get("aliases", [])
        if not isinstance(aliases, list) or not all(isinstance(a, str) for a in aliases):
            raise _broken("family_registry_invalid", f"the aliases of {entry['name']} are not a list of names")
        structure = entry.get("structure")
        if structure is not None and not isinstance(structure, str):
            raise _broken("family_registry_invalid", f"the structure of {entry['name']} is not a class name")
        for name in [entry["name"]] + aliases:
            key = compare_key(name)
            if not key or key == UNKNOWN:
                raise _broken("family_registry_invalid", f"{name!r} cannot be a family name")
            if key in seen:
                raise _broken("family_registry_invalid", f"{name!r} and {seen[key]!r} name the same family")
            seen[key] = name


def _normalized(document):
    return [{"name": e["name"], "aliases": list(e.get("aliases") or []), "structure": e.get("structure")}
            for e in document["families"]]


def load_families(user_root=None, create=False):
    """The registry's entries.

    Without a file: `create` (a browser request) writes the bundled two and
    returns them; otherwise (a node run) the bundled two are returned and
    nothing is written. Raises `FamilyRegistryError` for an unusable file.
    """
    if user_root is None:
        return copy.deepcopy(BUNDLED_FAMILIES)
    from ..shared import safe_json
    path = registry_path(user_root)
    try:
        found, document = safe_json.read_json_document(path, validator=safe_json.accept_any)
    except safe_json.JsonStoreError as exc:
        raise _broken("family_registry_unreadable", exc.kind)
    if not found:
        entries = copy.deepcopy(BUNDLED_FAMILIES)
        if create:
            save_families(user_root, entries)
        return entries
    _check_document(document)
    return _normalized(document)


def save_families(user_root, entries):
    from ..shared import safe_json
    document = {"schema_version": SCHEMA_VERSION, "families": entries}
    _check_document(document)
    try:
        safe_json.write_json_atomic(registry_path(user_root), document, validator=safe_json.accept_any)
    except safe_json.JsonStoreError as exc:
        raise FamilyRegistryError("family_registry_write_failed",
                                  f"The model family registry {FAMILIES_FILE} could not be written ({exc.kind}).",
                                  status=500)


def node_user_root():
    """The user area a node run reads the registry from (single-user `default`)."""
    from ..shared.user_scope import get_user_root, resolve_node_execution_user
    return get_user_root(resolve_node_execution_user())


def node_families():
    """The registry as a node run sees it (read only)."""
    return load_families(node_user_root(), create=False)


# ── saved prompts per family ────────────────────────────────────────────

def prompt_usage(user_root):
    """{compare key of a model_family value: [prompt names relative to the prompt root, in order]}.

    Every stored prompt counts, whatever else is wrong with it: a prompt that
    names a family keeps that family from being deleted.
    """
    import json
    from .server_store import PromptStore
    store = PromptStore(user_root)
    usage = {}
    for path in store.iter_prompt_paths():
        try:
            with open(path, "r", encoding="utf-8") as handle:
                document = json.load(handle)
        except (OSError, ValueError):
            continue
        value = document.get("model_family") if isinstance(document, dict) else None
        key = compare_key(value)
        if not key:
            continue
        relative = store.relative_path(path)
        if relative.lower().endswith(".json"):
            relative = relative[:-len(".json")]
        usage.setdefault(key, []).append(relative)
    for names in usage.values():
        names.sort()
    return usage


def _usage_of(usage, names):
    found = []
    for name in names:
        found.extend(usage.get(compare_key(name), []))
    return sorted(set(found))


def listing(entries, usage):
    """The route's view of the registry: each entry with its prompt counts and first prompt."""
    items = []
    for entry in entries:
        names = _names_of(entry)
        counts = {name: len(usage.get(compare_key(name), [])) for name in names}
        prompts = _usage_of(usage, names)
        items.append({"name": entry["name"], "aliases": list(entry["aliases"]), "structure": entry["structure"],
                      "prompt_counts": counts, "first_prompt": prompts[0] if prompts else None})
    return items


def matches(entries, values):
    """{value: the current name of the family it names, or None}."""
    out = {}
    for value in values:
        entry = find_family(entries, value)
        out[value] = entry["name"] if entry else None
    return out


# ── operations ──────────────────────────────────────────────────────────

def comfy_structures():
    """The class names ComfyUI supports, in name order (empty when ComfyUI cannot be read)."""
    try:
        import comfy.supported_models as supported
        return sorted({cls.__name__ for cls in supported.models})
    except Exception:  # noqa: BLE001 - outside ComfyUI nothing is offered
        return []


def _check_name(name):
    if not isinstance(name, str):
        raise FamilyRegistryError("family_name_invalid", "A family name must be text.")
    text = name.strip()
    if not text or len(text) > NAME_LIMIT:
        raise FamilyRegistryError("family_name_invalid", f"A family name must be 1 to {NAME_LIMIT} characters.")
    if any(unicodedata.category(ch) == "Cc" for ch in text):
        raise FamilyRegistryError("family_name_invalid", "A family name cannot hold line breaks or control characters.")
    if compare_key(text) == UNKNOWN:
        raise FamilyRegistryError("family_name_invalid", f"{UNKNOWN!r} cannot be a family name.")
    return text


def _check_free(entries, name, exclude=None):
    """Refuse a name that another family already uses as its name or alias."""
    key = compare_key(name)
    for entry in entries:
        if entry is exclude:
            continue
        if any(compare_key(other) == key for other in _names_of(entry)):
            raise FamilyRegistryError("family_name_taken", f"{name!r} is already used by the family {entry['name']!r}.")


def _similar_to(entries, name, exclude=None):
    key = similar_key(name)
    return [entry["name"] for entry in entries
            if entry is not exclude and any(similar_key(other) == key for other in _names_of(entry))]


def _check_structure(structure):
    if structure is None:
        return None
    if not isinstance(structure, str) or structure not in comfy_structures():
        raise FamilyRegistryError("family_structure_invalid", f"{structure!r} is not a ComfyUI model class.")
    return structure


def _confirm(similar):
    return FamilyRegistryError("family_name_similar", "A similar family name exists.", status=409,
                               similar_to=similar, confirm=True)


def register_family(user_root, name, structure=None, confirm_similar=False):
    entries = load_families(user_root, create=True)
    name = _check_name(name)
    _check_free(entries, name)
    structure = _check_structure(structure)
    similar = _similar_to(entries, name)
    if similar and not confirm_similar:
        raise _confirm(similar)
    entries.append({"name": name, "aliases": [], "structure": structure})
    save_families(user_root, entries)
    return entries


def _find_exact(entries, name):
    entry = find_family(entries, name)
    if entry is None:
        raise FamilyRegistryError("family_not_found", f"No family {name!r} is registered.")
    return entry


def update_family(user_root, name, new_name=None, aliases=None, structure=..., confirm_similar=False):
    """Change a family's name, aliases and structure. A rename keeps the former name as an alias;
    an alias that saved prompts use cannot be removed."""
    entries = load_families(user_root, create=True)
    entry = _find_exact(entries, name)
    old_name = entry["name"]
    final_name = old_name
    if new_name is not None:
        final_name = _check_name(new_name)
        if compare_key(final_name) != compare_key(old_name):
            _check_free(entries, final_name, exclude=entry)
            similar = _similar_to(entries, final_name, exclude=entry)
            if similar and not confirm_similar:
                raise _confirm(similar)
    final_aliases = list(entry["aliases"]) if aliases is None else []
    if aliases is not None:
        if not isinstance(aliases, list):
            raise FamilyRegistryError("family_name_invalid", "The aliases must be a list of names.")
        for alias in aliases:
            alias = _check_name(alias)
            if compare_key(alias) in {compare_key(a) for a in final_aliases}:
                continue
            _check_free(entries, alias, exclude=entry)
            final_aliases.append(alias)
    if compare_key(final_name) != compare_key(old_name) \
            and compare_key(old_name) not in {compare_key(a) for a in final_aliases}:
        final_aliases.append(old_name)
    final_aliases = [a for a in final_aliases if compare_key(a) != compare_key(final_name)]
    kept = {compare_key(a) for a in final_aliases} | {compare_key(final_name)}
    removed = [a for a in entry["aliases"] if compare_key(a) not in kept]
    if removed:
        usage = prompt_usage(user_root)
        for alias in removed:
            prompts = usage.get(compare_key(alias), [])
            if prompts:
                raise FamilyRegistryError("family_alias_in_use", f"Saved prompts use the alias {alias!r}.",
                                          status=409, value=alias, count=len(prompts), first=prompts[0])
    entry["name"] = final_name
    entry["aliases"] = final_aliases
    if structure is not ...:
        entry["structure"] = _check_structure(structure)
    save_families(user_root, entries)
    return entries


def delete_family(user_root, name):
    entries = load_families(user_root, create=True)
    entry = _find_exact(entries, name)
    prompts = _usage_of(prompt_usage(user_root), _names_of(entry))
    if prompts:
        raise FamilyRegistryError("family_in_use", f"Saved prompts use the family {entry['name']!r}.", status=409,
                                  value=entry["name"], count=len(prompts), first=prompts[0])
    entries = [e for e in entries if e is not entry]
    save_families(user_root, entries)
    return entries


def restore_bundled(user_root, restore_structure=()):
    """Copy back the bundled families that no name or alias finds. For a bundled family that exists
    with another structure, restore the structure only when its current name is in `restore_structure`.
    Returns `(entries, structure_differs)`."""
    entries = load_families(user_root, create=True)
    wanted = {compare_key(n) for n in (restore_structure or []) if isinstance(n, str)}
    differs = []
    for bundled in BUNDLED_FAMILIES:
        entry = find_family(entries, bundled["name"])
        if entry is None:
            entries.append(copy.deepcopy(bundled))
            continue
        if entry["structure"] != bundled["structure"]:
            if compare_key(entry["name"]) in wanted:
                entry["structure"] = bundled["structure"]
            else:
                differs.append({"name": entry["name"], "structure": entry["structure"],
                                "bundled_structure": bundled["structure"]})
    save_families(user_root, entries)
    return entries, differs


def auto_register(user_root, value):
    """Register a LoRA Manager value as a family with no structure check. Returns the entry."""
    entries = load_families(user_root, create=True)
    entry = find_family(entries, value)
    if entry is not None:
        return entry, False
    name = _check_name(value)
    entry = {"name": name, "aliases": [], "structure": None}
    entries.append(entry)
    save_families(user_root, entries)
    return entry, True


# ── use ─────────────────────────────────────────────────────────────────

def structure_of(entries, family):
    """The structure (ComfyUI class name) a family is checked against, or None (not checked)."""
    entry = find_family(entries, family)
    return entry["structure"] if entry else None


def is_supported_model_family(model_family, entries=None):
    if entries is None:
        entries = copy.deepcopy(BUNDLED_FAMILIES)
    return find_family(entries, model_family) is not None


def effective_model_family(widget_value, ayaori_profile_config=None, entries=None):
    """The family a Server run uses (its current name), and the model it came from.

    A connected AYAORI_PROFILE_CONFIG wins over the node's widget; the widget is
    the fallback for a node used without a Selector. The value is never guessed
    from the checkpoint. Raises `ProfileConfigError` for a malformed Config,
    `FamilyRegistryError` for an unusable registry and `UnsupportedModelFamily`
    for a value no family's name or alias names.
    """
    model = None
    family = widget_value
    if ayaori_profile_config is not None:
        from .profile_config import validate_config
        config = validate_config(ayaori_profile_config)
        family = config["model"]["model_family"]
        model = config["model"]["selected_path"] or "(unknown model)"
    if entries is None:
        entries = node_families()
    entry = find_family(entries, family)
    if entry is None or compare_key(family) == UNKNOWN:
        raise UnsupportedModelFamily(family, model, family_names(entries))
    return entry["name"], model


def unsupported_message(exc, node, language=None):
    """The `unsupported_model_family` sentence for a node."""
    from ..shared import messages
    return messages.unsupported_model_family(node, exc.family, exc.families, exc.model, language)
