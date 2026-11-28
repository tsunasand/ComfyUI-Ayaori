"""Runtime formatting for the prompt the Server owns: section override, the
structural verdict, costume fallback, `CHARACTER_N` resolution, atomic
expansion, LoRA extraction and the canonical join.

Order matters and is fixed by the specification:

    override -> per-section syntax check -> generic identifier insertion
    -> cross-section check -> costume fallback -> CHARACTER_N resolution
    -> atomic expansion -> LoRA extraction -> normalization -> canonical join

The generic identifier goes onto the merged composition, so the character
count and numbers are those after the override; a section with a syntax error
never receives one.

Resolving `CHARACTER_N` before expanding the wrappers is what lets a reference
pick up the atomic value; expanding first would leave nothing to resolve
against. Extracting LoRA before normalization keeps the shared normalizer from
reaching inside a block it must not touch.

Nothing here writes back to a Server widget. Save owns the widget text; this
module only reads it.
"""

from .json_schema import canonical_section_order
from ..shared.lora import (
    LORA_MODE_RUNTIME,
    extract_loras,
    strip_invalid_lora_blocks,
)
from .model_family import DEFAULT_DELIMITER
from .parser import (
    NUMBERED_SECTION_RE,
    _ATOMIC_RE,
    _normalize_body,
    _validate_atomics,
    parse_prompt,
)
from .plain import PLAIN_SECTION, is_plain_source, parse_plain
from .server_sections import (
    SAVE_BLOCKING_ERROR_KINDS,
    _CHARACTER_REF_RE,
    _character_numbers,
    _collect_sections,
    _costume_numbers,
    _insert_generic_identifiers,
    _split_known_blocks,
)


class RuntimeResult:
    """What the Server hands downstream for one execution."""

    def __init__(self):
        self.blocked = False
        self.error_kind = None
        self.error_detail = None      # section name, or the offending number
        self.positive = ""
        self.negative = ""
        self.sections = {}            # canonical sections after override
        # The same sections after the positive's processing (CHARACTER_N,
        # atomic wrappers, LoRA syntax, normalisation), one line each. This is
        # what a detailer reads through PROMPT_PIPE `server_sections`.
        # `sections` stays raw: ordering and structure checks use it.
        self.rendered_sections = {}
        self.lora_stack = []
        self.warnings = []            # list of (kind, value_or_None)

    @property
    def warning_kinds(self):
        return [k for k, _ in self.warnings]

    def as_dict(self):
        return {
            "blocked": self.blocked,
            "error_kind": self.error_kind,
            "error_detail": self.error_detail,
            "positive": self.positive,
            "negative": self.negative,
            "sections": dict(self.sections),
            "lora_stack": list(self.lora_stack),
            "warning_kinds": self.warning_kinds,
        }


def _is_character(name):
    m = NUMBERED_SECTION_RE.match(name)
    return bool(m) and m.group(1) == "character"


def _is_costume_section(name):
    if name == "costume":
        return True
    m = NUMBERED_SECTION_RE.match(name)
    return bool(m) and m.group(1) == "costume"


def _source_sections(text):
    """Collect canonical sections from one prompt source.

    Returns (sections, warnings, blocking_error). A source whose section
    boundaries are ambiguous (unclosed/nested) yields the blocking error and no
    sections -- there is nothing to override with or against. Every other
    structural error still yields section bodies, because the override may
    replace the offending section outright; the merged composition is what gets
    validated later.
    """
    warnings = []
    parsed = parse_prompt(text or "")

    if parsed.structural_error and parsed.error_kind in SAVE_BLOCKING_ERROR_KINDS:
        return {}, warnings, (parsed.error_kind, parsed.error_section)

    blocks, unknown_names, outside_has_text = _split_known_blocks(text or "")
    sections = _collect_sections(blocks)

    for name in unknown_names:
        warnings.append(("unknown_section", name))
    if outside_has_text:
        warnings.append(("text_outside_section", None))

    return sections, warnings, None


def _identifier_values(sections):
    """`{number: atomic value}` for every character section that carries
    exactly one matching identifier. A section missing one is simply absent.
    In a normal section prompt the generic identifier has already been inserted
    by then (`build_runtime`); inside `plain` it never is."""
    values = {}
    for name, body in sections.items():
        m = NUMBERED_SECTION_RE.match(name)
        if not m or m.group(1) != "character":
            continue
        number = m.group(2)
        found = [t for t in _ATOMIC_RE.finditer(body)
                 if t.group(1) == "character" and t.group(2) == number]
        if len(found) == 1:
            value = found[0].group(3).strip()
            if value:
                values[int(number)] = value
    return values


def _syntax_error(sections):
    """First per-section syntax error (`_validate_atomics`) in canonical order,
    or None. Checked before the generic identifier goes in, so a broken
    character section is reported as it was written."""
    for name in canonical_section_order(list(sections)):
        error = _validate_atomics(name, sections[name])
        if error:
            return error
    return None


def _structural_error(sections, identifiers):
    """First structural error in canonical order, or None.

    Per-section syntax comes from the shared `_validate_atomics`; the
    cross-section checks (unresolved reference, orphan costume) are applied
    afterwards against the merged composition.
    """
    for name in canonical_section_order(list(sections)):
        error = _validate_atomics(name, sections[name])
        if error:
            return error

    character_numbers = set(_character_numbers(sections))
    referenced = set()
    for body in sections.values():
        for m in _CHARACTER_REF_RE.finditer(body):
            referenced.add(int(m.group(1)))

    # A reference is unresolved when no character section carries the number,
    # and equally when the section exists but has no usable atomic identifier:
    # there is no value to substitute and guessing one from the leading tag is
    # forbidden. A character section without an identifier is fine on its own
    # as long as nothing refers to it.
    for number in sorted(referenced):
        if number not in character_numbers or number not in identifiers:
            return ("unresolved_character_reference", number)

    for number in _costume_numbers(sections):
        if number not in character_numbers:
            return ("orphan_costume", number)

    return None


def _costume_outputs(sections, delimiter):
    """One `(CHARACTER_N, <costume body>, from_common)` entry per character
    that has a costume.

    A specific `costume_N` wins; otherwise the common `costume` applies. The
    common costume is repeated per character rather than appended once, and it
    is dropped entirely when every character has their own or when there is no
    character at all -- it stays in the saved JSON either way. `from_common`
    lets the caller put the common costume's LoRAs on the stack once, however
    many characters it is repeated for.
    """
    outputs = []
    common = sections.get("costume", "").strip()
    for number in _character_numbers(sections):
        specific = sections.get(f"costume_{number}", "").strip()
        body = specific or common
        if body:
            outputs.append((f"CHARACTER_{number}{delimiter}{body}", not specific))
    return outputs


def _resolve_references(text, identifiers):
    def repl(m):
        return identifiers.get(int(m.group(1)), m.group(0))
    return _CHARACTER_REF_RE.sub(repl, text)


def _expand_atomics(text):
    """Replace the three atomic wrappers with their trimmed value. Only ever
    called at Runtime -- Save and widget sync keep the wrapper intact."""
    return _ATOMIC_RE.sub(lambda m: m.group(3).strip(), text)


def build_runtime(server_text, prompt_input="", negative_prompt="",
                  model_family="illustrious", available_loras=(),
                  external_stack=None, delimiter=DEFAULT_DELIMITER):
    """Build the Server-owned Runtime outputs for one execution.

    `delimiter` is the prompt delimiter (the profile's, AYAORI_PROFILE_CONFIG
    `prompt.delimiter`); it is no longer derived from the family.
    """
    # `plain`: a
    # plain prompt_input replaces the base whole; a plain base takes only the
    # same-named inner sections from a normal prompt_input.
    if is_plain_source(prompt_input):
        return _build_plain_runtime(prompt_input, "", negative_prompt, model_family,
                                    available_loras, external_stack, delimiter)
    if is_plain_source(server_text):
        return _build_plain_runtime(server_text, prompt_input, negative_prompt, model_family,
                                    available_loras, external_stack, delimiter)

    result = RuntimeResult()

    sections, warnings, blocking = _source_sections(server_text)
    result.warnings.extend(warnings)
    if blocking:
        return _block(result, blocking[0], blocking[1])

    # `prompt_input` is parsed on its own: concatenating the sources first
    # would let one source's trailing section swallow the next source's head.
    override, override_warnings, override_blocking = _source_sections(prompt_input)
    # Unknown section names in prompt_input are reported too.
    # Text outside sections is not: a prompt_input without formal sections is
    # an ordinary source that is simply ignored as an override.
    result.warnings.extend(w for w in override_warnings if w[0] == "unknown_section")
    if not override_blocking and override:
        # Whole-section replacement. Bodies are never merged, and replacing a
        # character never touches its costume (or the other way round).
        sections.update(override)

    # Invalid LoRA blocks are removed here as well as at Save, so a prompt that
    # was never saved still keeps them out of the Runtime text and the stack.
    cleaned = {}
    for name, body in sections.items():
        stripped, removed = strip_invalid_lora_blocks(body, delimiter)
        if removed:
            result.warnings.append(("invalid_lora_block", name))
            stripped = _normalize_body(stripped)
        if stripped:
            cleaned[name] = stripped
    sections = cleaned
    result.sections = {name: sections[name]
                       for name in canonical_section_order(list(sections))}

    error = _syntax_error(sections)
    if error:
        return _block(result, error[0], error[1])

    # An unsaved run uses the same generic identifier Save would write, decided
    # on the composition after the override. Nothing is written back to the
    # widget, and nothing is reported.
    sections, _inserted = _insert_generic_identifiers(sections, model_family, delimiter)
    result.sections = {name: sections[name]
                       for name in canonical_section_order(list(sections))}

    identifiers = _identifier_values(sections)
    error = _structural_error(sections, identifiers)
    if error:
        return _block(result, error[0], error[1])

    if not sections:
        result.warnings.append(("empty_prompt", None))
        result.negative = _normalize_body(negative_prompt or "").strip()
        result.negative = _strip_trailing_delimiter(result.negative, delimiter)
        result.lora_stack = list(external_stack or [])
        return result

    costume_outputs = _costume_outputs(sections, delimiter)

    # (text, from_common_costume)
    parts = []
    costumes_placed = False
    for name in canonical_section_order(list(sections)):
        if _is_costume_section(name):
            if not costumes_placed:
                parts.extend(costume_outputs)
                costumes_placed = True
            continue
        if not costumes_placed and not _is_character(name):
            parts.extend(costume_outputs)
            costumes_placed = True
        parts.append((sections[name], False))
    if not costumes_placed:
        parts.extend(costume_outputs)

    stack = []
    rendered = []
    common_loras_taken = False
    for part, from_common in parts:
        text, entries = _render_part(part, identifiers, delimiter, available_loras)
        # Runtime mode: every closed block leaves the text, the valid ones
        # become stack entries in source order. Save-time invalid removal above
        # and this share the one implementation in `shared/lora.py`. The common
        # costume is repeated per character, but what the human wrote once is
        # applied once: its LoRAs join the stack at the first application only.
        if from_common:
            if not common_loras_taken:
                stack.extend(entries)
            common_loras_taken = True
        else:
            stack.extend(entries)
        if text:
            rendered.append(text)

    # Detailer view: each section through the same processing, without the
    # positive's `CHARACTER_N, costume` pairing and without touching the stack.
    result.rendered_sections = {
        name: _render_part(sections[name], identifiers, delimiter, available_loras)[0]
        for name in canonical_section_order(list(sections))}

    positive = _join_parts(rendered, delimiter)
    result.positive = _strip_trailing_delimiter(positive, delimiter)

    negative = _normalize_body(negative_prompt or "").strip()
    result.negative = _strip_trailing_delimiter(negative, delimiter)

    # External stack goes after whatever the Server extracted, in input order.
    result.lora_stack = stack + list(external_stack or [])
    return result


_SLOT = "\x02"  # stands in for an inner section while the plain body's LoRAs are removed


def _build_plain_runtime(text, prompt_input, negative_prompt, model_family, available_loras, external_stack,
                         delimiter=DEFAULT_DELIMITER):
    """Runtime for a plain source.

    The plain body is sent as it is: only LoRA blocks leave it, with the
    separator around each one tidied by the shared rule and the family's
    delimiter. Inner `character_N` / `costume_N` sections go through the normal
    section processing (structure checks, `CHARACTER_N`, atomic expansion, LoRA,
    normalisation) and are put back where they stand; an inner costume gives its
    body alone, without the positive's `CHARACTER_N, costume` pairing. An inner
    character never gets a generic identifier, at Save or here: plain is kept as
    written (2026-10-18). An empty inner section stays empty.
    """
    result = RuntimeResult()

    plain = parse_plain(text)
    if plain.structural_error:
        return _block(result, plain.error_kind, plain.error_section)

    inner = {}
    for seg in plain.segments:
        if seg[0] == "inner":
            inner[seg[1]] = _normalize_body(seg[2])

    override, override_warnings, override_blocking = _source_sections(prompt_input)
    result.warnings.extend(w for w in override_warnings if w[0] == "unknown_section")
    if not override_blocking:
        for name, body in override.items():
            if name in inner:  # anything the plain base does not hold is ignored
                inner[name] = body

    for name in list(inner):
        stripped, removed = strip_invalid_lora_blocks(inner[name], delimiter)
        if removed:
            result.warnings.append(("invalid_lora_block", name))
            stripped = _normalize_body(stripped)
        inner[name] = stripped

    identifiers = _identifier_values(inner)
    error = _structural_error(inner, identifiers)
    if error:
        return _block(result, error[0], error[1])

    rendered = {}
    inner_stack = []
    for seg in plain.segments:
        if seg[0] != "inner":
            continue
        body = inner[seg[1]]
        text_out, entries = _render_part(body, identifiers, delimiter, available_loras) if body else ("", [])
        rendered[seg[1]] = text_out
        inner_stack.extend(entries)

    slots = []
    pieces = []
    for seg in plain.segments:
        if seg[0] == "text":
            pieces.append(seg[1])
        else:
            pieces.append(f"{_SLOT}{len(slots)}{_SLOT}")
            slots.append(seg[1])
    extraction = extract_loras("".join(pieces), delimiter, available_loras, mode=LORA_MODE_RUNTIME)
    if extraction.invalid_count:
        result.warnings.append(("invalid_lora_block", PLAIN_SECTION))
    positive = extraction.text
    for index, name in enumerate(slots):
        positive = positive.replace(f"{_SLOT}{index}{_SLOT}", rendered[name])
    positive = positive.strip()

    if positive:
        result.sections = {PLAIN_SECTION: positive}
    result.rendered_sections = {PLAIN_SECTION: positive, **rendered} if positive else {}
    result.positive = positive

    negative = _normalize_body(negative_prompt or "").strip()
    result.negative = _strip_trailing_delimiter(negative, delimiter)
    result.lora_stack = list(extraction.stack) + inner_stack + list(external_stack or [])
    if not positive:
        result.warnings.append(("empty_prompt", None))
    return result


def _render_part(text, identifiers, delimiter, available_loras):
    """One body through the Runtime processing: CHARACTER_N, atomic wrappers,
    LoRA extraction, normalisation onto one line. Returns (text, stack entries)."""
    text = _resolve_references(text, identifiers)
    text = _expand_atomics(text)
    extraction = extract_loras(text, delimiter, available_loras, mode=LORA_MODE_RUNTIME)
    return _flatten_lines(_normalize_body(extraction.text), delimiter), list(extraction.stack)


def _flatten_lines(text, delimiter):
    """Collapse a section body onto one line for the final prompt.

    The stored/display form keeps its line breaks; Runtime joins them into a
    single line instead.
    Each line boundary becomes exactly one delimiter -- which also supplies the
    delimiter the specification guarantees at a non-empty line boundary. For a
    family whose delimiter is the newline itself, this puts the line breaks
    straight back.
    """
    lines = [line.strip() for line in text.split("\n")]
    return _join_parts([line for line in lines if line], delimiter)


def _join_parts(parts, delimiter):
    """Join section bodies, keeping exactly one delimiter at each boundary even
    when one side already ends (or begins) with one."""
    token = delimiter.strip()
    out = ""
    for part in parts:
        if not out:
            out = part
            continue
        left = out.rstrip()
        if token and left.endswith(token):
            left = left[:-len(token)].rstrip()
        right = part.lstrip()
        if token and right.startswith(token):
            right = right[len(token):].lstrip()
        out = f"{left}{delimiter}{right}"
    return out


def _strip_trailing_delimiter(text, delimiter):
    """The only place a delimiter may be dropped outright: the very end of the
    finished prompt."""
    token = delimiter.strip()
    text = text.rstrip()
    if token:
        while text.endswith(token):
            text = text[:-len(token)].rstrip()
    return text


def _block(result, error_kind, error_detail):
    """Fail closed: every Server-owned output goes empty, including a
    pass-through stack that arrived on the Server's own input."""
    result.blocked = True
    result.error_kind = error_kind
    result.error_detail = error_detail
    result.positive = ""
    result.negative = ""
    result.lora_stack = []
    return result


def block_report(result):
    """The console/status lines for a blocked run."""
    lines = ["ERROR: Server prompt output was blocked due to structural errors."]
    if result.error_kind == "unresolved_character_reference":
        lines.append(f"Unresolved character reference: CHARACTER_{result.error_detail}")
    elif result.error_kind == "orphan_costume":
        lines.append(f"Costume without character: costume_{result.error_detail}")
    else:
        lines.append(f"{result.error_kind}: {result.error_detail}")
    lines.append("Server positive: empty")
    lines.append("Server negative: empty")
    lines.append("Server LoRA stack: empty")
    return "\n".join(lines)
