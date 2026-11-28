"""`[plain]:` syntax shared by Save and Runtime.

A source that contains a formal `[plain]:` opening is in plain mode as a whole.
Inside it only `[character_N]:` and `[costume_N]:` are sections ("inner
sections", one level, closed by the first `[/]` after their opening). Every
other opening tag -- `[girl]:`, `[background]:` -- is plain body text and is
passed through untouched. A `[/]` may only close an inner section or the frame;
any other one stops as a writing mistake. The outer frame is the first
`[plain]:` and the last `[/]`; only whitespace may stand outside it.
"""

from .parser import NUMBERED_SECTION_RE, _classify_name, _marker_matches

PLAIN_SECTION = "plain"

# Structural errors that leave the boundaries ambiguous: the Save is refused and
# Runtime blocks.
ERROR_PLAIN_OUTSIDE_TEXT = "plain_outside_text"
ERROR_PLAIN_WITH_SECTIONS = "plain_with_sections"
ERROR_DUPLICATE_INNER = "duplicate_inner_section"
ERROR_STRAY_CLOSE = "stray_close_in_plain"
ERROR_UNCLOSED = "unclosed_section"
ERROR_NESTED = "nested_section"
PLAIN_BLOCKING_KINDS = frozenset({ERROR_PLAIN_OUTSIDE_TEXT, ERROR_PLAIN_WITH_SECTIONS, ERROR_DUPLICATE_INNER,
                                  ERROR_STRAY_CLOSE})


class PlainParse:
    """One plain source. `segments` is a list of `("text", str)` and
    `("inner", name, raw_body)` in source order; the body is already trimmed
    at both ends (only there)."""

    def __init__(self):
        self.error_kind = None
        self.error_section = None
        self.segments = []

    @property
    def structural_error(self):
        return self.error_kind is not None

    @property
    def inner_names(self):
        return [seg[1] for seg in self.segments if seg[0] == "inner"]

    def body_text(self):
        """The stored form: the body with the inner sections' markers kept."""
        parts = []
        for seg in self.segments:
            if seg[0] == "text":
                parts.append(seg[1])
            else:
                parts.append(f"[{seg[1]}]:{seg[2]}[/]")
        return "".join(parts)


def _is_plain_opening(match):
    return match.group(0) != "[/]" and match.group(1).lower() == PLAIN_SECTION


def _inner_name(match):
    """Canonical `character_N` / `costume_N` for an opening marker, else None."""
    if match.group(0) == "[/]":
        return None
    canonical, _known = _classify_name(match.group(1))
    return canonical if NUMBERED_SECTION_RE.match(canonical) else None


def is_plain_source(text):
    """True when `text` holds a formal `[plain]:` opening (outside LoRA blocks)."""
    return any(_is_plain_opening(m) for m in _marker_matches(text or ""))


def _error(result, kind, section=None):
    result.error_kind = kind
    result.error_section = section
    result.segments = []
    return result


def parse_plain(text):
    text = text or ""
    result = PlainParse()
    matches = _marker_matches(text)
    opening = next((m for m in matches if _is_plain_opening(m)), None)
    if opening is None:
        return _error(result, ERROR_UNCLOSED, PLAIN_SECTION)

    before = text[:opening.start()]
    if before.strip():
        has_section = any(m.start() < opening.start() and m.group(0) != "[/]" and _classify_name(m.group(1))[1]
                          for m in matches)
        return _error(result, ERROR_PLAIN_WITH_SECTIONS if has_section else ERROR_PLAIN_OUTSIDE_TEXT,
                      PLAIN_SECTION)

    closes = [m for m in matches if m.group(0) == "[/]" and m.start() >= opening.end()]
    if not closes:
        return _error(result, ERROR_UNCLOSED, PLAIN_SECTION)
    outer = closes[-1]
    if text[outer.end():].strip():
        return _error(result, ERROR_PLAIN_OUTSIDE_TEXT, PLAIN_SECTION)

    body = text[opening.end():outer.start()]
    # Leading/trailing whitespace of the whole body only.
    body = body.strip()

    segments = []
    seen = set()
    open_inner = None
    cursor = 0
    for m in _marker_matches(body):
        name = _inner_name(m)
        if m.group(0) == "[/]":
            if open_inner is None:
                # Inside plain, `[/]` only closes an inner section or the frame.
                # Any other one is a writing mistake (e.g. a normal section added
                # after the plain block): stop without reading further (2026-10-18).
                return _error(result, ERROR_STRAY_CLOSE, PLAIN_SECTION)
            segments.append(("text", body[cursor:open_inner[1]]))
            segments.append(("inner", open_inner[0], body[open_inner[2]:m.start()]))
            cursor = m.end()
            open_inner = None
            continue
        if name is None:
            continue  # `[girl]:`, `[background]:` ... are plain body text
        if open_inner is not None:
            return _error(result, ERROR_NESTED, open_inner[0])
        if name in seen:
            return _error(result, ERROR_DUPLICATE_INNER, name)
        seen.add(name)
        open_inner = (name, m.start(), m.end())

    if open_inner is not None:
        return _error(result, ERROR_UNCLOSED, open_inner[0])
    segments.append(("text", body[cursor:]))
    result.segments = [seg for seg in segments if not (seg[0] == "text" and seg[1] == "")]
    return result
