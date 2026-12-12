"""Server-side Save/Load section handling that sits on top of the shared
parser.

Why this module exists
----------------------
`parser.parse_prompt` is the single authority for section syntax: it decides
whether a document has a recoverable structure at all and which structural
error a section carries. It deliberately returns as soon as it finds a
structural error, so it never yields section bodies for a document that has
one.

The Server needs both. A structural error whose section boundaries are still
unambiguous (multiple identifiers, empty atomic value, ...) must be saved with
a warning while the source text is preserved verbatim; only an unclosed or
nested section blocks the Save. So this module asks `parse_prompt` for the
verdict, and, when the verdict is recoverable, walks the same blocks a second
time to collect every section body.

That second walk reuses the parser's own helpers rather than restating their
rules: boundary detection is never re-decided here (a nested/unclosed document
is rejected on `parse_prompt`'s verdict alone before the walk runs), and body
normalization/joining calls straight into the parser. The private names are
imported on purpose -- duplicating the normalization rules would create the
second implementation the specification forbids.
"""

import re

from .json_schema import canonical_section_order
from ..shared.lora import strip_invalid_lora_blocks
from .model_family import DEFAULT_DELIMITER
from .parser import (
    NUMBERED_SECTION_RE,
    _ATOMIC_RE,
    _classify_name,
    _join_occurrences,
    _marker_matches,
    _mask_closed_lora_blocks,
    _normalize_body,
    _strip_code_fences,
    _validate_atomics,
    parse_prompt,
)
from .plain import PLAIN_BLOCKING_KINDS, PLAIN_SECTION, is_plain_source, parse_plain

# Structural errors that leave section boundaries ambiguous. These are the only
# ones that reject the Save outright; every other structural error keeps the
# source text and is reported as a warning.
SAVE_BLOCKING_ERROR_KINDS = frozenset({"unclosed_section", "nested_section"})

# `#character_N#` references that Runtime resolves against the character sections.
# Case does not matter, like section names. A `#` must close the reference: the
# older `CHARACTER_N` form and an unclosed `#character_N` are plain text, so a
# word that only looks like a reference is never replaced or warned about.
_CHARACTER_REF_RE = re.compile(r'#character_([1-9][0-9]*)#', re.IGNORECASE)

# Generic identifiers inserted when a structurally valid character section has
# no inline identifier of its own. Keyed by the section number N, never by the
# section's rank among the present characters.
_GENERIC_ORDINALS = {
    1: "the first character",
    2: "the second character",
    3: "the third character",
    4: "the fourth character",
    5: "the fifth character",
    6: "the sixth character",
    7: "the seventh character",
    8: "the eighth character",
    9: "the ninth character",
    10: "the tenth character",
}
_GENERIC_OVERFLOW = "multiple characters"
_GENERIC_SINGLE = "the character"


class ServerPromptAnalysis:
    """Outcome of analyzing the Server positive widget for a Save."""

    def __init__(self):
        self.save_blocked = False
        self.error_kind = None
        self.error_section = None
        self.sections = {}          # {canonical name: text}, canonical order
        self.warnings = []          # list of (kind, value_or_None)
        self.generic_identifiers_inserted = False

    @property
    def warning_kinds(self):
        return [k for k, _ in self.warnings]

    @property
    def structural_error(self):
        return self.error_kind is not None


def generic_identifier_value(number, character_count):
    """Return the generic identifier for `character_<number>`.

    A prompt holding exactly one character section always uses `the character`
    regardless of its number; otherwise the value comes from the number itself.
    """
    if character_count == 1:
        return _GENERIC_SINGLE
    return _GENERIC_ORDINALS.get(number, _GENERIC_OVERFLOW)


def _split_known_blocks(text):
    """Return [(canonical_name, raw_body), ...] plus the unknown section names,
    in source order. Only called once `parse_prompt` has confirmed the document
    has unambiguous boundaries, so the nested/unclosed cases cannot occur here.
    """
    text = _strip_code_fences(text or "")
    blocks = []
    unknown_names = []
    open_block = None
    prev_end = 0
    outside_has_text = False

    for m in _marker_matches(text):
        gap = text[prev_end:m.start()]
        if open_block is None and gap.strip():
            outside_has_text = True
        prev_end = m.end()

        if m.group(0) == "[/]":
            if open_block is None:
                continue
            body = text[open_block["start"]:m.start()]
            if open_block["is_known"]:
                blocks.append((open_block["canonical"], body))
            else:
                unknown_names.append(open_block["raw_name"])
            open_block = None
            continue

        raw_name = m.group(1)
        canonical, is_known = _classify_name(raw_name)
        open_block = {
            "raw_name": raw_name,
            "canonical": canonical,
            "is_known": is_known,
            "start": m.end(),
        }

    tail = text[prev_end:]
    if open_block is None and tail.strip():
        outside_has_text = True
    if open_block is not None:
        # Only an unknown section can still be open here; a known one would
        # have been rejected as `unclosed_section` by parse_prompt already.
        unknown_names.append(open_block["raw_name"])

    return blocks, unknown_names, outside_has_text


# `[…]:` that the formal marker scan cannot read as a section name (`[ジェスチャー]:`, `[gesture ]:`).
# Searched only in text outside every formal section.
_LOOSE_MARKER_RE = re.compile(r'\[([^\[\]\r\n]+?)\]:')
# What may stand outside a section without being reported: whitespace and commas.
_HARMLESS_OUTSIDE_RE = re.compile(r'[\s,]')


def find_human_section_errors(text):
    """Section-name mistakes in human-written Server `prompt_text`.

    Returns `(outside_text, wrong_names)`: the text standing outside every section
    (None when it is only whitespace and commas) and the wrong section names in
    source order, each once. A wrong name is an unknown formal marker
    (`[gesture]:`) or a `[…]:` the marker scan cannot read (`[ジェスチャー]:`); the
    text after such a marker, up to the next marker, is that wrong section's body
    and is not counted as outside text. A plain source keeps its own rules
    (`parse_plain`) and is not checked here. Boundary errors (unclosed, nested)
    stay with `parse_prompt`.
    """
    if not text or is_plain_source(text):
        return None, []
    parsed = parse_prompt(text)
    if parsed.structural_error and parsed.error_kind in SAVE_BLOCKING_ERROR_KINDS:
        return None, []   # an unclosed or nested section is reported by parse_prompt itself
    text = _strip_code_fences(text)
    masked = _mask_closed_lora_blocks(text)
    wrong = []
    outside = []

    def scan_gap(start, end):
        # Text between formal markers while no formal section is open
        looses = list(_LOOSE_MARKER_RE.finditer(masked, start, end))
        # Only the text before the first loose marker is outside; what follows is the
        # body of the wrong section(s)
        outside.append(text[start:looses[0].start()] if looses else text[start:end])
        wrong.extend(loose.group(1) for loose in looses)

    open_known = None
    prev_end = 0
    for m in _marker_matches(text):
        if open_known is None:
            scan_gap(prev_end, m.start())
        prev_end = m.end()
        if m.group(0) == "[/]":
            open_known = None
            continue
        raw_name = m.group(1)
        _canonical, is_known = _classify_name(raw_name)
        if not is_known and raw_name.lower() != PLAIN_SECTION:
            wrong.append(raw_name)
        open_known = raw_name
    if open_known is None:
        scan_gap(prev_end, len(text))

    joined = " ".join(part.strip() for part in outside if part.strip())
    outside_text = joined if _HARMLESS_OUTSIDE_RE.sub("", joined) else None
    return outside_text, list(dict.fromkeys(wrong))


def _collect_sections(blocks):
    ordered_names = []
    bodies_by_name = {}
    for name, body in blocks:
        bodies_by_name.setdefault(name, []).append(body)
        if name not in ordered_names:
            ordered_names.append(name)

    sections = {}
    for name in ordered_names:
        joined = _join_occurrences([_normalize_body(b) for b in bodies_by_name[name]])
        if joined:
            sections[name] = joined
    return sections


def _drop_invalid_lora_blocks(sections, model_family, delimiter=DEFAULT_DELIMITER):
    """Strip every invalid closed LoRA block from each section body before the
    Save. The specification requires this ahead of the
    Save as well as at Runtime, so the invalid block never reaches the stored
    JSON. Returns (new_sections, [section names that lost a block]).

    A section left empty by the removal is dropped: "空のセクションはJSONへ保存
    しない". This is not a structural error -- the Save carries on with a
    warning."""
    # The prompt delimiter is the caller's (the profile's), not the family's
    updated = {}
    touched = []
    for name, text in sections.items():
        stripped, removed = strip_invalid_lora_blocks(text, delimiter)
        if removed:
            touched.append(name)
            stripped = _normalize_body(stripped)
        if stripped:
            updated[name] = stripped
    return updated, touched


def _character_numbers(sections):
    numbers = []
    for name in sections:
        m = NUMBERED_SECTION_RE.match(name)
        if m and m.group(1) == "character":
            numbers.append(int(m.group(2)))
    return sorted(numbers)


def _costume_numbers(sections):
    numbers = []
    for name in sections:
        m = NUMBERED_SECTION_RE.match(name)
        if m and m.group(1) == "costume":
            numbers.append(int(m.group(2)))
    return sorted(numbers)


def _has_own_identifier(name, text):
    m = NUMBERED_SECTION_RE.match(name)
    if not m:
        return True
    kind, number = m.group(1), m.group(2)
    for token in _ATOMIC_RE.finditer(text):
        if token.group(1) == kind and token.group(2) == number:
            return True
    return False


def _insert_generic_identifiers(sections, model_family, delimiter=DEFAULT_DELIMITER):
    """Add a generic identifier to every character section that is missing its
    own. Only ever called for a document with no structural error at all.
    Returns (new_sections, inserted)."""
    numbers = _character_numbers(sections)
    if not numbers:
        return sections, False

    updated = dict(sections)
    inserted = False
    for number in numbers:
        name = f"character_{number}"
        text = updated[name]
        if _has_own_identifier(name, text):
            continue
        value = generic_identifier_value(number, len(numbers))
        wrapper = f"<{name}:{value}>"
        updated[name] = f"{wrapper}{delimiter}{text}" if text else wrapper
        inserted = True
    return updated, inserted


def _order_sections(sections):
    return {name: sections[name] for name in canonical_section_order(list(sections))}


def analyze_positive(text, model_family="illustrious", insert_generic_identifiers=True, delimiter=DEFAULT_DELIMITER):
    """Analyze the Server positive widget ahead of a Save.

    `parse_prompt` owns the structural verdict. An unclosed or nested section
    blocks the Save before any persistent mutation; every other structural
    error keeps the source text and becomes a warning.
    """
    if is_plain_source(text):
        return _analyze_plain(text, model_family, insert_generic_identifiers, delimiter)

    analysis = ServerPromptAnalysis()
    parsed = parse_prompt(text)

    if parsed.structural_error and parsed.error_kind in SAVE_BLOCKING_ERROR_KINDS:
        analysis.save_blocked = True
        analysis.error_kind = parsed.error_kind
        analysis.error_section = parsed.error_section
        return analysis

    blocks, unknown_names, outside_has_text = _split_known_blocks(text)
    sections = _collect_sections(blocks)
    sections, lora_stripped = _drop_invalid_lora_blocks(sections, model_family, delimiter)

    if parsed.structural_error:
        analysis.error_kind = parsed.error_kind
        analysis.error_section = parsed.error_section
        analysis.warnings.append((parsed.error_kind, parsed.error_section))
    elif insert_generic_identifiers:
        sections, inserted = _insert_generic_identifiers(sections, model_family, delimiter)
        analysis.generic_identifiers_inserted = inserted

    analysis.sections = _order_sections(sections)

    # Removing an invalid LoRA block is not a structural error: the Save goes
    # ahead, `error_kind` stays unset, and the human is told which section lost
    # a block.
    for name in lora_stripped:
        analysis.warnings.append(("invalid_lora_block", name))

    # Cross-section reference errors are only derived for an otherwise sound
    # document. A section that already carries a structural error is reported
    # by that error alone -- Runtime blocks on it either way, and piling a
    # second reason onto the same broken section tells the human nothing new.
    if not analysis.structural_error:
        character_numbers = set(_character_numbers(analysis.sections))
        referenced = set()
        for body in analysis.sections.values():
            for m in _CHARACTER_REF_RE.finditer(body):
                referenced.add(int(m.group(1)))
        for number in sorted(referenced - character_numbers):
            analysis.warnings.append(("unresolved_character_reference", number))

        for number in _costume_numbers(analysis.sections):
            if number not in character_numbers:
                analysis.warnings.append(("orphan_costume", number))

    for name in unknown_names:
        analysis.warnings.append(("unknown_section", name))
    if outside_has_text:
        analysis.warnings.append(("text_outside_section", None))
    if not analysis.sections:
        analysis.warnings.append(("empty_prompt", None))

    return analysis


def _analyze_plain(text, model_family, insert_generic_identifiers, delimiter=DEFAULT_DELIMITER):
    """Save-time analysis of a plain source.

    The stored form is one `plain` section whose text keeps the inner sections'
    markers in place. Plain body text is passed through untouched apart from
    invalid LoRA blocks, which leave as they do everywhere at Save. Inner
    sections follow the normal identifier checks (as warnings), but an inner
    character never gets a generic identifier: plain is kept as written
    (2026-10-18 exception).
    """
    analysis = ServerPromptAnalysis()
    plain = parse_plain(text)
    if plain.structural_error:
        if plain.error_kind in SAVE_BLOCKING_ERROR_KINDS or plain.error_kind in PLAIN_BLOCKING_KINDS:
            analysis.save_blocked = True
            analysis.error_kind = plain.error_kind
            analysis.error_section = plain.error_section
            return analysis

    segments = []
    inner = {}
    lora_stripped = False
    for seg in plain.segments:
        if seg[0] == "text":
            stripped, removed = strip_invalid_lora_blocks(seg[1], delimiter)
            lora_stripped = lora_stripped or bool(removed)
            segments.append(["text", stripped])
        else:
            stripped, removed = strip_invalid_lora_blocks(seg[2], delimiter)
            lora_stripped = lora_stripped or bool(removed)
            segments.append(["inner", seg[1], stripped])
            inner[seg[1]] = stripped

    error = None
    for name in canonical_section_order(list(inner)):
        error = _validate_atomics(name, inner[name]) if inner[name].strip() else None
        if error:
            break
    if error:
        analysis.error_kind, analysis.error_section = error
        analysis.warnings.append(error)
    # No generic identifier for an inner character (`insert_generic_identifiers`
    # applies to normal sections only): plain is saved as written.

    stored = "".join(seg[1] if seg[0] == "text" else f"[{seg[1]}]:{seg[2]}[/]" for seg in segments).strip()
    analysis.sections = {PLAIN_SECTION: stored} if stored else {}

    if lora_stripped:
        analysis.warnings.append(("invalid_lora_block", PLAIN_SECTION))
    if not analysis.structural_error:
        character_numbers = set(_character_numbers(inner))
        # No generic identifier is supplied inside plain, so a reference resolves
        # only to an inner character that carries its own identifier (an empty
        # body has none). Anything else is unresolved and warned here, as Runtime
        # will block on it.
        identified = {int(NUMBERED_SECTION_RE.match(name).group(2))
                      for name in inner
                      if name.startswith("character_") and inner[name].strip()
                      and _has_own_identifier(name, inner[name])}
        referenced = set()
        for body in inner.values():
            for m in _CHARACTER_REF_RE.finditer(body):
                referenced.add(int(m.group(1)))
        for number in sorted(referenced - identified):
            analysis.warnings.append(("unresolved_character_reference", number))
        for number in _costume_numbers(inner):
            if number not in character_numbers:
                analysis.warnings.append(("orphan_costume", number))
    if not analysis.sections:
        analysis.warnings.append(("empty_prompt", None))
    return analysis


def build_positive_text(sections):
    """Rebuild the internal section text from stored sections, in the canonical
    join order and independent of the JSON document's own property order.

    This is the product's internal form (sections unwrapped, plain as
    `[plain]:` + body + `[/]`), used by the Runtime and by Random. The text the
    Server's widget shows comes from `core.entry.to_widget_text`."""
    parts = []
    for name in canonical_section_order(list(sections)):
        value = sections[name]
        text = value["text"] if isinstance(value, dict) else value
        parts.append(f"[{name}]:\n{text}\n[/]")
    return "\n".join(parts)


def sections_to_json(sections):
    """Convert {name: text} into the JSON v2 `sections` mapping."""
    return {name: {"text": sections[name]} for name in canonical_section_order(list(sections))}
