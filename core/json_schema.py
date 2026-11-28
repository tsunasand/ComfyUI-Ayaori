"""JSON v2 validator, reader and writer shared by Server, Runtime, and the
future Random Prompt / Legacy migration paths."""

import re
from collections import OrderedDict

from .model_family import BUNDLED_FAMILIES, find_family
from .parser import _marker_matches
from .plain import is_plain_source

TOP_LEVEL_ORDER = [
    "schema_version", "model_family", "content_rating",
    "delimiter", "sections", "negative_prompt", "memo",
]
ALLOWED_TOP_LEVEL = set(TOP_LEVEL_ORDER)

NUMBERED_SECTION_RE = re.compile(r'^(character|costume)_([1-9][0-9]*)$')
# `plain` sits after the costumes in the canonical join order. It never shares
# a document with another section (see validate_v2).
FIXED_SECTION_ORDER = ["costume", "plain", "gestures", "background", "environment", "composition", "lighting",
                       "other", "lora"]
ALLOWED_SECTION_NAMES = set(FIXED_SECTION_ORDER)  # numbered ones matched separately
ALLOWED_CONTENT_RATINGS = {"sfw", "nsfw"}


class ValidationResult:
    def __init__(self):
        self.accepted = False
        self.error_kind = None
        self.error_field = None
        self.sections = None  # normalized {name: {"text": str}} with empties removed
        self.warnings = []

    @property
    def warning_kinds(self):
        return [k for k, _ in self.warnings]


def _reject(result, kind, field=None):
    result.accepted = False
    result.error_kind = kind
    result.error_field = field
    return result


def section_sort_key(name):
    m = NUMBERED_SECTION_RE.match(name)
    if m:
        base = 0 if m.group(1) == "character" else 1
        return (base, int(m.group(2)))
    return (2, FIXED_SECTION_ORDER.index(name))


def canonical_section_order(names):
    return sorted(names, key=section_sort_key)


def _is_known_section_name(name):
    return bool(NUMBERED_SECTION_RE.match(name)) or name in ALLOWED_SECTION_NAMES


def validate_v2(data, families=None):
    """Validate a decoded JSON v2 document. Never mutates `data`. Returns a
    ValidationResult; on failure the caller must leave existing state
    unchanged (this function only inspects, it does not apply anything).

    `families` is the family registry (the bundled two when None); the
    `model_family` must be a name or an alias in it. The delimiter is the one
    the Save used and only has to be a non-empty string."""
    result = ValidationResult()

    if not isinstance(data, dict):
        return _reject(result, "invalid_document")

    if "schema_version" not in data:
        return _reject(result, "missing_schema_version")

    schema_version = data["schema_version"]
    if schema_version != 2:
        return _reject(result, "unsupported_schema_version")

    for field in TOP_LEVEL_ORDER:
        if field == "schema_version":
            continue
        if field not in data:
            return _reject(result, "missing_required_field", field)

    for key in data.keys():
        if key not in ALLOWED_TOP_LEVEL:
            return _reject(result, "unknown_field", key)

    model_family = data["model_family"]
    if find_family(BUNDLED_FAMILIES if families is None else families, model_family) is None:
        return _reject(result, "unsupported_model_family", "model_family")

    delimiter = data["delimiter"]
    if not isinstance(delimiter, str) or delimiter == "":
        return _reject(result, "unsupported_delimiter", "delimiter")

    content_rating = data["content_rating"]
    if not isinstance(content_rating, str) or content_rating not in ALLOWED_CONTENT_RATINGS:
        return _reject(result, "invalid_content_rating", "content_rating")

    sections = data["sections"]
    if not isinstance(sections, dict):
        return _reject(result, "invalid_section_value", "sections")

    normalized_sections = {}
    for name, value in sections.items():
        if not _is_known_section_name(name):
            return _reject(result, "unknown_section", name)
        if not isinstance(value, dict):
            return _reject(result, "invalid_section_value", name)
        extra_keys = [k for k in value.keys() if k != "text"]
        if extra_keys:
            return _reject(result, "unknown_section_property", extra_keys[0])
        if "text" not in value or not isinstance(value["text"], str):
            return _reject(result, "invalid_section_value", name)
        if value["text"].strip():
            normalized_sections[name] = {"text": value["text"]}

    # `plain` holds the whole prompt; its inner sections live inside its text.
    # Any other key beside it is refused.
    if "plain" in sections and len(sections) > 1:
        return _reject(result, "plain_with_sections", "sections")
    # A plain body must read back as the same plain at the Server's entrance. One holding [plain]:
    # or [section]: would stop there or be read as section syntax; neither the Save nor the migration
    # script writes one, so only a hand-edited file can, and it is treated like any broken file.
    if "plain" in sections:
        body = sections["plain"]["text"]
        if is_plain_source(body):
            return _reject(result, "plain_marker_not_allowed", "plain")
        if any(m.group(0) != "[/]" and m.group(1).lower() == "section" for m in _marker_matches(body)):
            return _reject(result, "invalid_section_frame", "plain")

    if not isinstance(data["negative_prompt"], str):
        return _reject(result, "invalid_field_type", "negative_prompt")
    if not isinstance(data["memo"], str):
        return _reject(result, "invalid_field_type", "memo")

    result.accepted = True
    result.sections = normalized_sections
    if not normalized_sections:
        result.warnings.append(("empty_prompt", None))
    return result


def write_v2(data):
    """Return an OrderedDict with every top-level key in the exact canonical
    serialization order, regardless of the input mapping's own order."""
    return OrderedDict((field, data[field]) for field in TOP_LEVEL_ORDER)
