"""Canonical section-syntax parser and normalizer shared by the Server,
Runtime and Receiver.
"""

import re

NUMBERED_SECTION_RE = re.compile(r'^(character|costume)_([1-9][0-9]*)$')
KNOWN_SIMPLE_SECTIONS = {
    "costume", "gestures", "background", "environment",
    "composition", "lighting", "other", "lora",
}

# A marker is either a known/unknown opening tag `[name]:` (no space before
# the colon) or the closing tag `[/]`. Anything that doesn't match this exact
# shape (e.g. `[character_1] :`) is left as ordinary text.
_MARKER_RE = re.compile(r'\[([A-Za-z0-9_-]+)\]:|\[/\]')

# Fence delimiter lines only; an optional language label is allowed, inline
# single backticks are untouched because they never match a whole line.
_FENCE_LINE_RE = re.compile(r'^```[ \t]*[A-Za-z0-9_+-]*[ \t]*$', re.MULTILINE)

# Atomic character/costume identifiers, e.g. <character_1:name> or <costume:name>.
_ATOMIC_RE = re.compile(r'<(character|costume)(?:_([0-9]+))?:([^<>]*)>')

# Opening half of an atomic wrapper, used to find candidates whose value
# contains a forbidden `<`/`>` and therefore does not match `_ATOMIC_RE`
# at all (or matches it only up to a spurious early `>`).
_ATOMIC_CANDIDATE_RE = re.compile(r'<(character|costume)(?:_([0-9]+))?:')

# Opening of a LoRA block. Used to bound where an atomic candidate's
# forbidden-character scope ends, so a following `<lora:...>` block is
# never mistaken for part of the atomic value, and to find the blocks whose
# interior `_marker_matches` must hide from the section marker scan.
_LORA_OPEN_RE = re.compile(r'<lora:', re.IGNORECASE)

# Filler used to blank out a closed LoRA block's interior for the marker scan.
# It never appears in `_MARKER_RE`, so no `[TAG]:` or `[/]` can survive inside a
# masked span, and it is exactly one character wide so every offset in the
# masked copy still points at the same character of the original text.
_LORA_MASK_CHAR = "\x00"

# Token delimiters that terminate a wrapper attempt's glued tail once its
# canonical closing `>` has been found. A cleanly delimited wrapper is
# followed by one of these (or by another protected opening / end of body);
# anything glued directly onto the closing `>` still belongs to the same
# wrapper attempt for forbidden-character purposes.
_TOKEN_BOUNDARY_RE = re.compile(r'[ \t,\r\n]')

# Any protectable inline token: atomic identifiers and LoRA blocks. Their
# interior must survive ordinary whitespace/delimiter normalization untouched.
_PROTECTED_RE = re.compile(
    r'<(?P<kind>character|costume)(?:_(?P<num>[0-9]+))?:(?P<value>[^<>]*)>'
    r'|<(?P<lora>lora:[^<>]*)>',
    re.IGNORECASE,
)

_PLACEHOLDER_OPEN = ""
_PLACEHOLDER_CLOSE = ""


class ParseResult:
    def __init__(self):
        self.structural_error = False
        self.error_kind = None
        self.error_section = None
        self.sections = {}
        self.warnings = []  # list of (kind, value_or_None)
        self.character_identifiers = {}
        self.code_fence_delimiters_removed = True

    @property
    def warning_kinds(self):
        return [k for k, _ in self.warnings]

    @property
    def warning_values(self):
        return [v for _, v in self.warnings if v is not None]

    def as_dict(self):
        return {
            "structural_error": self.structural_error,
            "error_kind": self.error_kind,
            "error_section": self.error_section,
            "sections": dict(self.sections),
            "warning_kinds": self.warning_kinds,
            "warning_values": self.warning_values,
            "character_identifiers": dict(self.character_identifiers),
        }


def _strip_code_fences(text):
    return _FENCE_LINE_RE.sub("", text)


def _classify_name(raw_name):
    """Return (canonical_name, is_known) for a raw marker name. Case is
    normalized to lowercase only for recognized canonical names."""
    lower = raw_name.lower()
    if NUMBERED_SECTION_RE.match(lower):
        return lower, True
    if lower in KNOWN_SIMPLE_SECTIONS:
        return lower, True
    return raw_name, False


def _mask_closed_lora_blocks(text):
    """Return a copy of `text` with the interior of every closed `<lora:...>`
    block replaced by `_LORA_MASK_CHAR`, one filler per original character.

    A LoRA name may legitimately contain square-bracket tags, and nothing in
    the specification forbids one that ends in `[TAG]` immediately before the
    strength colon (`<lora:realistic filter [IL]:1.00>`). Scanning the raw text
    for section markers would read that `[IL]:` as a section opening and report
    the document as `nested_section`. Masking the interior first keeps a LoRA
    block opaque to the marker scan without touching the text the sections are
    actually cut from -- the mask is only ever used to locate markers.

    "Closed" follows the block-level rule the specification already uses:
    from the opening `<lora:`, the
    matching `>` is the first one reached before any `<`. An opening with no
    such `>` is not a block at all: it is left unmasked and never repaired,
    normalized, or removed here. Whether a masked block's interior is a *valid*
    LoRA is not decided here either -- that stays with the LoRA rules.
    """
    if not text:
        return text

    chars = None
    pos = 0
    length = len(text)
    while True:
        opening = _LORA_OPEN_RE.search(text, pos)
        if opening is None:
            break
        start = opening.end()
        close = -1
        i = start
        while i < length:
            char = text[i]
            if char == "<":
                break
            if char == ">":
                close = i
                break
            i += 1
        if close == -1:
            # Unterminated (or cut off by a nested `<`): not a block. Resume
            # after this opening so any later block is still found.
            pos = opening.end()
            continue
        if chars is None:
            chars = list(text)
        for j in range(start, close):
            chars[j] = _LORA_MASK_CHAR
        pos = close + 1

    if chars is None:
        return text
    return "".join(chars)


def _marker_matches(text):
    """Return the section marker matches for `text`, ignoring markers that sit
    inside a closed `<lora:...>` block.

    Match offsets index into `text` itself, so callers slice section bodies out
    of the original text and never see the mask. This is the single place the
    LoRA exclusion is decided; every marker scan goes through it.
    """
    return list(_MARKER_RE.finditer(_mask_closed_lora_blocks(text)))


def _atomic_forbidden_char_error(body):
    """Return True if any character/costume atomic wrapper candidate in `body`
    contains a forbidden `<` or `>` inside its value. Every candidate is
    checked regardless of whether its kind matches its owning section: a
    broken candidate is an `invalid_atomic_value` structural error wherever it
    appears.

    `_ATOMIC_RE` alone cannot see this: a `<` inside the value stops it from
    matching at all, and a stray `>` after the value's own closing `>` is
    simply left as unmatched trailing text.

    Per-candidate scan rule (the wrapper's own structure decides where its
    value scope ends — not the presence of a comma/newline somewhere later):

    1. From the candidate's opening `<kind[_num]:`, look for the canonical
       closing `>`, bounded by the next protected opening (another atomic
       candidate or `<lora:`). No `>` there means an unterminated attempt
       (or one cut off by a forbidden `<`): reject.
    2. The scope then extends past that `>` only through text glued directly
       onto it, ending at the first token boundary (comma, space, tab,
       newline), the next protected opening, or the end of the body. A
       cleanly delimited wrapper therefore contributes exactly `value>` and
       nothing after it — trailing ordinary body text is never swept in.
    3. The scope must contain exactly one `>` and no `<`; otherwise the
       glued run carries a forbidden character (e.g. `<character_1:a>b>`).

    `<lora:` openings act only as protected boundaries here; their interior is
    never validated by this check. Cleanly matched tokens still go through the
    token-level checks in `_validate_atomics` (empty value, comma/newline in
    value, counts, numbering, placement) — this pre-check never replaces those.
    """
    candidates = list(_ATOMIC_CANDIDATE_RE.finditer(body))
    if not candidates:
        return False

    protected_starts = sorted(
        [c.start() for c in candidates]
        + [m.start() for m in _LORA_OPEN_RE.finditer(body)]
    )

    for cand in candidates:
        start = cand.end()
        limit = next((p for p in protected_starts if p >= start), len(body))
        close = body.find(">", start, limit)
        if close == -1:
            return True
        boundary = _TOKEN_BOUNDARY_RE.search(body, close + 1, limit)
        span_end = boundary.start() if boundary else limit
        span = body[start:span_end]
        if "<" in span or span.count(">") != 1:
            return True
    return False


def _validate_atomics(section_name, body):
    """Return (error_kind, section) or None. Checked in this priority order:
    forbidden character in any atomic candidate's value (regardless of the
    candidate's kind vs. this section), wrong-kind placement, multiple
    identifiers, number/subtype mismatch, empty or forbidden-character value
    on a cleanly matched token.

    The forbidden-character pre-check runs for every known section — including
    the simple sections that never own an atomic identifier — so a broken
    candidate is caught as `invalid_atomic_value` before the token-level
    placement/count checks, per the error priority."""
    if _atomic_forbidden_char_error(body):
        return ("invalid_atomic_value", section_name)

    m = NUMBERED_SECTION_RE.match(section_name)

    tokens = list(_ATOMIC_RE.finditer(body))
    if not tokens:
        return None

    if m and m.group(1) == "character":
        my_number = m.group(2)
        char_tokens = [t for t in tokens if t.group(1) == "character"]
        costume_tokens = [t for t in tokens if t.group(1) == "costume"]
        if costume_tokens:
            return ("misplaced_identifier", section_name)
        if len(char_tokens) > 1:
            return ("multiple_identifiers", section_name)
        token = char_tokens[0]
        if token.group(2) != my_number:
            return ("identifier_number_mismatch", section_name)
        value = token.group(3)
        if not value.strip() or "," in value or "\n" in value:
            return ("invalid_atomic_value", section_name)
        return None

    if m and m.group(1) == "costume":
        my_number = m.group(2)
        costume_tokens = [t for t in tokens if t.group(1) == "costume"]
        char_tokens = [t for t in tokens if t.group(1) == "character"]
        if char_tokens:
            return ("misplaced_identifier", section_name)
        if len(costume_tokens) > 1:
            return ("multiple_costume_identifiers", section_name)
        token = costume_tokens[0]
        if token.group(2) != my_number:
            return ("identifier_number_mismatch", section_name)
        value = token.group(3)
        if not value.strip() or "," in value or "\n" in value:
            return ("invalid_atomic_value", section_name)
        return None

    if section_name == "costume":
        costume_tokens = [t for t in tokens if t.group(1) == "costume"]
        char_tokens = [t for t in tokens if t.group(1) == "character"]
        if char_tokens:
            return ("misplaced_identifier", section_name)
        if len(costume_tokens) > 1:
            return ("multiple_costume_identifiers", section_name)
        token = costume_tokens[0]
        if token.group(2) is not None:
            return ("identifier_number_mismatch", section_name)
        value = token.group(3)
        if not value.strip() or "," in value or "\n" in value:
            return ("invalid_atomic_value", section_name)
        return None

    # Any other known section (gestures/background/environment/composition/
    # lighting/other/lora) never owns an atomic identifier.
    return ("misplaced_identifier", section_name)


def _protect_tokens(body):
    protected = {}

    def repl(m):
        if m.group("kind"):
            num = m.group("num")
            value = m.group("value").strip()
            suffix = f"_{num}" if num else ""
            canonical = f"<{m.group('kind')}{suffix}:{value}>"
        else:
            canonical = f"<{m.group('lora')}>"
        key = f"{_PLACEHOLDER_OPEN}{len(protected)}{_PLACEHOLDER_CLOSE}"
        protected[key] = canonical
        return key

    return _PROTECTED_RE.sub(repl, body), protected


def _restore_tokens(text, protected):
    for key, value in protected.items():
        text = text.replace(key, value)
    return text


def _normalize_body(raw_body):
    protected_text, protected = _protect_tokens(raw_body)
    out_lines = []
    for line in protected_text.split("\n"):
        line = re.sub(r"[ \t]+", " ", line)
        line = re.sub(r",{2,}", ",", line)
        line = re.sub(r"\s+,", ",", line)
        line = re.sub(r",(?=\S)", ", ", line)
        line = line.strip()
        if line:
            out_lines.append(line)
    body = "\n".join(out_lines)
    return _restore_tokens(body, protected)


def _join_occurrences(bodies):
    parts = [b for b in bodies if b.strip()]
    if not parts:
        return ""
    result = parts[0]
    for nxt in parts[1:]:
        left = re.sub(r"[ \t]*,[ \t]*$", "", result)
        right = re.sub(r"^[ \t]*,[ \t]*", "", nxt)
        if left and right:
            result = f"{left}, {right}"
        else:
            result = left or right
    return result


def parse_prompt(text):
    """Parse canonical section syntax shared by the Server positive widget
    and prompt_input. Returns a ParseResult."""
    result = ParseResult()
    text = _strip_code_fences(text or "")

    matches = _marker_matches(text)
    if not matches:
        result.warnings = [("empty_prompt", None)]
        return result

    blocks = []
    open_block = None
    outside_has_text = False
    prev_end = 0

    for m in matches:
        gap = text[prev_end:m.start()]
        if open_block is None and gap.strip():
            outside_has_text = True
        prev_end = m.end()

        if m.group(0) == "[/]":
            if open_block is None:
                continue  # stray closing tag; not a recognized error case
            open_block["end"] = m.start()
            blocks.append(open_block)
            open_block = None
            continue

        raw_name = m.group(1)
        canonical, is_known = _classify_name(raw_name)
        if open_block is not None:
            error_section = open_block["canonical"] if open_block["is_known"] else None
            result.structural_error = True
            result.error_kind = "nested_section"
            result.error_section = error_section
            return result
        open_block = {"raw_name": raw_name, "canonical": canonical, "is_known": is_known, "start": m.end(), "end": None}

    tail = text[prev_end:]
    if open_block is None and tail.strip():
        outside_has_text = True

    unknown_warnings = []
    if open_block is not None:
        if open_block["is_known"]:
            result.structural_error = True
            result.error_kind = "unclosed_section"
            result.error_section = open_block["canonical"]
            return result
        unknown_warnings.append(("unknown_section", open_block["raw_name"]))

    ordered_names = []
    bodies_by_name = {}
    for b in blocks:
        if not b["is_known"]:
            unknown_warnings.append(("unknown_section", b["raw_name"]))
            continue
        body = text[b["start"]:b["end"]]
        bodies_by_name.setdefault(b["canonical"], []).append(body)
        if b["canonical"] not in ordered_names:
            ordered_names.append(b["canonical"])

    for name in ordered_names:
        for body in bodies_by_name[name]:
            error = _validate_atomics(name, body)
            if error:
                result.structural_error = True
                result.error_kind, result.error_section = error
                return result

    for name in ordered_names:
        joined = _join_occurrences([_normalize_body(b) for b in bodies_by_name[name]])
        if joined:
            result.sections[name] = joined

    for name in ordered_names:
        m = NUMBERED_SECTION_RE.match(name)
        if not m or m.group(1) != "character":
            continue
        number = m.group(2)
        combined = "\n".join(bodies_by_name[name])
        found = [t for t in _ATOMIC_RE.finditer(combined) if t.group(1) == "character"]
        if len(found) == 1:
            result.character_identifiers[number] = found[0].group(3).strip()

    result.warnings = list(unknown_warnings)
    if outside_has_text:
        result.warnings.append(("text_outside_section", None))
    if not result.sections:
        # A document whose only sections were unknown still has to name them:
        # The specification keeps the unknown content out of the official output
        # but requires the recognized unknown section names to reach the status
        # display, and it does not make that conditional on a formal section
        # surviving. `empty_prompt` is appended to those warnings rather than
        # replacing them.
        result.warnings.append(("empty_prompt", None))

    return result
