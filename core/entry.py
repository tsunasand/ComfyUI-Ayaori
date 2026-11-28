"""The entrance and exit of Ayaori Prompt Server's positive prompt.

The Server's `prompt_text` is written in the new syntax: text without a `[section]:` wrapper is
plain; section syntax is wrapped as a whole
in `[section]:` ... `[/]`; a `[plain]:` marker stops. Inside the product the Parser, the Runtime and
the Save analysis keep their own form (plain as `[plain]:` + body + `[/]`, sections unwrapped).
This module translates between the two at the Server's entrances (Save, run) and exits (Save
response, Load, saved-state check), so nothing else has to know the new syntax.

Why `[plain]:` stops: inside the product a plain prompt is held as `[plain]:` + body + `[/]`, so a
`[plain]:` written in the body could not be told apart from that internal delimiter. It is a
reserved word of the internal form, not part of the public syntax. The internal form is a known
debt; once the Parser stops using
it, `[plain]:` can be read as ordinary text like any other `[name]:` in a plain prompt, and these
checks can go.
"""

from .parser import _marker_matches
from .plain import PLAIN_SECTION, is_plain_source
from .server_sections import build_positive_text

FRAME = "section"
MODE_PLAIN = "plain"
MODE_SECTION = "section"
ERROR_PLAIN_MARKER = "plain_marker_not_allowed"
ERROR_FRAME = "invalid_section_frame"
ERROR_WRONG_NAME = "invalid_section_name"


class Entry(object):
    """`text` is the internal form; `error_kind` is set when the input must stop."""

    def __init__(self, text="", mode=MODE_PLAIN, error_kind=None):
        self.text = text
        self.mode = mode
        self.error_kind = error_kind


def has_plain_marker(text):
    """A formal `[plain]:` opening anywhere (case-insensitive, LoRA blocks are not looked into)."""
    return is_plain_source(text or "")


def _unwrap(text):
    """(inner text, error_kind) for a text that contains a `[section]:` wrapper, else (None, None)."""
    matches = _marker_matches(text)
    frames = [m for m in matches if m.group(0) != "[/]" and m.group(1).lower() == FRAME]
    if not frames:
        return None, None
    first = frames[0]
    if text[:first.start()].strip():
        return None, ERROR_FRAME
    closes = [m for m in matches if m.group(0) == "[/]" and m.start() >= first.end()]
    if not closes or text[closes[-1].end():].strip():
        return None, ERROR_FRAME
    inner = text[first.end():closes[-1].start()]
    if len(frames) > 1:
        # a second [section]: inside the wrapper (the spec: a wrong section name)
        return inner, ERROR_WRONG_NAME
    return inner, None


def to_internal(text):
    """The Server's `prompt_text` in the internal form."""
    text = text or ""
    # [plain]: is reserved by the internal form (see the module docstring); it stops instead of passing as text.
    if has_plain_marker(text):
        return Entry(error_kind=ERROR_PLAIN_MARKER)
    inner, error = _unwrap(text)
    if error:
        return Entry(inner or "", MODE_SECTION, error)
    if inner is not None:
        return Entry(inner, MODE_SECTION)
    if not text.strip():
        return Entry("", MODE_PLAIN)
    return Entry("[plain]:" + text + "[/]", MODE_PLAIN)


def prompt_input_internal(text):
    """`prompt_input` is written without the wrapper; a correct wrapper is taken off."""
    text = text or ""
    # in section syntax the Parser would read [plain]: as the internal plain opening (see the module docstring).
    if has_plain_marker(text):
        return Entry(error_kind=ERROR_PLAIN_MARKER)
    inner, error = _unwrap(text)
    if error:
        # in prompt_input a second [section]: is a wrapper error too
        return Entry(mode=MODE_SECTION, error_kind=ERROR_FRAME)
    return Entry(text if inner is None else inner, MODE_SECTION)


def to_widget_text(sections):
    """Stored sections as the text a Load, a Save response and the saved-state check use."""
    if not sections:
        return ""
    if PLAIN_SECTION in sections:
        value = sections[PLAIN_SECTION]
        return value["text"] if isinstance(value, dict) else value
    return "[section]:\n" + build_positive_text(sections) + "\n[/]"
