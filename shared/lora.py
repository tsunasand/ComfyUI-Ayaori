"""Shared LoRA candidate syntax processing used by the Parser, Ayaori Prompt
Server, Ayaori List Extractor, and Ayaori Control Center.
"""

import os
import re
from decimal import Decimal

from .text import DEFAULT_DELIMITER

_LORA_BLOCK_RE = re.compile(r'<lora:([^<>]*)>', re.IGNORECASE)
_FLOAT_RE = re.compile(r'^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$')


class LoraEntry:
    def __init__(self, raw_name, model_strength, clip_strength):
        self.raw_name = raw_name
        self.model_strength = model_strength
        self.clip_strength = clip_strength


def _parse_float_strict(value):
    value = value.strip()
    if not value or not _FLOAT_RE.match(value):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse_lora_block(inner):
    """Parse the content between `<lora:` and `>` (exclusive). Returns a
    LoraEntry on success, or None for any invalid closed block (missing or
    excess fields, empty name, non-finite/legacy comma strengths). Invalid
    blocks are never repaired or reinterpreted."""
    parts = inner.split(":")
    if len(parts) not in (2, 3):
        return None
    name = parts[0].strip()
    if not name or "\r" in name or "\n" in name:
        return None
    model_strength = _parse_float_strict(parts[1])
    if model_strength is None:
        return None
    if len(parts) == 3:
        clip_strength = _parse_float_strict(parts[2])
        if clip_strength is None:
            return None
    else:
        clip_strength = model_strength
    return LoraEntry(name, model_strength, clip_strength)


KNOWN_LORA_EXTENSIONS = (".safetensors", ".pt", ".ckpt", ".bin")


def _split_known_extension(name):
    """`(stem, ext)` where ext is one of the known LoRA extensions or "".

    Any other `.` is part of the name (`2.5D_Art_Style`, `my.char.v2`):
    `os.path.splitext` would cut those names at the dot.
    """
    lower = name.lower()
    for ext in KNOWN_LORA_EXTENSIONS:
        if lower.endswith(ext):
            return name[: -len(ext)], name[-len(ext):]
    return name, ""


def resolve_lora_path(name, available_loras):
    """Resolve a bare or partially-qualified LoRA name to its path relative
    to the LoRA root. Never returns an absolute path.

    Matching treats `/` and `\\` alike and ignores case. A resolved name is
    returned exactly as `folder_paths.get_filename_list("loras")` lists it,
    OS separators included: Easy Apply LoraStack finds a LoRA by `endswith`
    against that list, and LoraManager normalises the separators itself.
    An unresolvable name is not guessed at: it gets the OS
    separator and, when it carries no known extension, `.safetensors` -- the
    existing resolver's rule."""
    normalized = name.replace("\\", "/").strip()
    target = normalized.lower()
    candidates = [(p, p.replace("\\", "/")) for p in available_loras]

    for original, slashed in candidates:
        if slashed.lower() == target:
            return original

    stem, ext = _split_known_extension(normalized)
    if not ext:
        for original, slashed in candidates:
            if _split_known_extension(slashed)[0].lower() == target:
                return original

    # Basename fallback. A name written with a known extension only matches a
    # file with that same extension: `model.pt` must not quietly load
    # `model.safetensors`. Without an extension the stem
    # matches any known extension, as before.
    base_target = normalized.rsplit("/", 1)[-1].lower()
    if not ext:
        base_target = _split_known_extension(base_target)[0]
    for original, slashed in candidates:
        cand_base = slashed.rsplit("/", 1)[-1].lower()
        if not ext:
            cand_base = _split_known_extension(cand_base)[0]
        if cand_base == base_target:
            return original

    unresolved = normalized.replace("/", os.sep)
    return unresolved if ext else unresolved + ".safetensors"


def _separator_pattern(delimiter):
    """Matches a run made only of whitespace and the family's delimiter -- the
    material that sits between a LoRA block and the visible text around it."""
    token = delimiter.strip()
    alternatives = r'[ \t\r\n]'
    if token:
        alternatives = r'(?:[ \t\r\n]|%s)' % re.escape(token)
    return r'%s*' % alternatives


def _reflow_separator(removed, delimiter):
    """Rebuild the single separator that stands in for a removed block, from
    whatever the removed run contained. Only called when visible text survives on both sides."""
    token = delimiter.strip()
    has_newline = "\n" in removed or "\r" in removed
    if not token:
        # The family's own delimiter is a newline: the delimiter and the
        # physical line break are the same character, so emit one, not two.
        return "\n" if delimiter else " "
    joined = delimiter if token in removed else ""
    if has_newline:
        return (joined.rstrip() + "\n") if joined else "\n"
    return joined or " "


def _remove_blocks_with_reflow(text, spans, delimiter):
    """Cut `spans` out of `text` and rebuild the separator each cut leaves
    behind. Spans
    separated only by delimiters and whitespace collapse into one removal so a
    single separator stands in for the whole run.

    The rule lives here alone: Save-time invalid-block removal and Runtime LoRA
    extraction both call in rather than restating it."""
    if not spans:
        return text, 0

    sep = _separator_pattern(delimiter)

    regions = []
    current = list(spans[0])
    for start, end in spans[1:]:
        if re.fullmatch(sep, text[current[1]:start]):
            current[1] = end
        else:
            regions.append(tuple(current))
            current = [start, end]
    regions.append(tuple(current))

    out = []
    pos = 0
    for start, end in regions:
        left = text[pos:start]
        left_sep = re.search(sep + r'$', left)
        removed = left_sep.group(0)
        left = left[:left_sep.start()]

        right_sep = re.match(sep, text[end:])
        removed += right_sep.group(0)
        end += right_sep.end()

        out.append(left)
        if left.strip() and text[end:].strip():
            out.append(_reflow_separator(removed, delimiter))
        pos = end
    out.append(text[pos:])

    return "".join(out), len(regions)


LORA_MODE_SAVE = "save"
LORA_MODE_RUNTIME = "runtime"
LORA_MODE_STACK_ONLY = "stack_only"

_LORA_MODES = (LORA_MODE_SAVE, LORA_MODE_RUNTIME, LORA_MODE_STACK_ONLY)


class LoraExtraction:
    """What one pass over a body yields: the text after removal, the stack the
    valid blocks became, the valid entries in source order, and how many invalid
    blocks the pass saw. `removed_regions` counts the reflow regions, not the
    blocks -- blocks separated only by delimiters and whitespace collapse into
    one region."""

    def __init__(self, text, stack, entries, invalid_count, removed_regions):
        self.text = text
        self.stack = stack
        self.entries = entries
        self.invalid_count = invalid_count
        self.removed_regions = removed_regions


def extract_loras(text, delimiter=DEFAULT_DELIMITER, available_loras=(), mode=LORA_MODE_RUNTIME):
    """The single implementation of LoRA block handling: one scan, one validity
    judgement, one path resolution, one stack construction, one removal and one
    separator reflow. Every consumer -- Save, Runtime, Ayaori List and the
    Profile `lora_text` path -- calls in here rather than restating any part of
    it, so validity, stack order and separator treatment cannot diverge between
    them.

    The mode picks which blocks leave the text; it never changes what counts as
    valid, how a name resolves, or the order entries reach the stack:

    - `LORA_MODE_SAVE`: drop invalid blocks only. Valid blocks stay in the body
      so the saved JSON keeps them. No stack is built.
    - `LORA_MODE_RUNTIME`: drop every closed block. Valid ones become the stack,
      in source order, duplicates preserved.
    - `LORA_MODE_STACK_ONLY`: leave the text alone and only build the stack, for
      a `lora_text` field that has no prompt body to reflow.

    Unclosed `<lora:`, ordinary triggers, visible descriptions and atomic
    wrappers are never touched in any mode."""
    if mode not in _LORA_MODES:
        raise ValueError("unknown LoRA mode: %r" % (mode,))

    entries = []
    stack = []
    invalid_count = 0
    spans = []

    for match in _LORA_BLOCK_RE.finditer(text):
        entry = parse_lora_block(match.group(1))
        if entry is None:
            invalid_count += 1
            if mode in (LORA_MODE_SAVE, LORA_MODE_RUNTIME):
                spans.append((match.start(), match.end()))
            continue
        entries.append(entry)
        if mode in (LORA_MODE_RUNTIME, LORA_MODE_STACK_ONLY):
            stack.append((resolve_lora_path(entry.raw_name, available_loras),
                          entry.model_strength, entry.clip_strength))
        if mode == LORA_MODE_RUNTIME:
            spans.append((match.start(), match.end()))

    stripped, removed_regions = _remove_blocks_with_reflow(text, spans, delimiter)
    return LoraExtraction(stripped, stack, entries, invalid_count, removed_regions)


def strip_invalid_lora_blocks(text, delimiter):
    """Remove every invalid closed `<lora:...>` block, tidying the separator it
    leaves behind so the surrounding visible text keeps its relationship.
    Valid blocks, unclosed `<lora:`, ordinary triggers, visible descriptions
    and atomic wrappers are left untouched. Returns (text, removed_count).

    Save-mode view of `extract_loras`; the removal rule itself lives there."""
    result = extract_loras(text, delimiter, mode=LORA_MODE_SAVE)
    return result.text, result.removed_regions


def extract_and_strip_loras(text, available_loras):
    """Scan `text` for every closed `<lora:...>` block. Valid blocks are
    resolved into stack tuples (in source order, duplicates preserved,
    never deduplicated) and removed from the returned text; invalid blocks
    are removed without being added to the stack. Ordinary text and other
    protected atomic wrappers outside these blocks are left untouched.

    Predates `extract_loras` and cuts blocks out without reflowing the
    separator they leave behind, so product paths use `extract_loras` instead.
    Kept unchanged because its returned text is an external contract."""
    stack = []

    def repl(match):
        entry = parse_lora_block(match.group(1))
        if entry is None:
            return ""
        resolved = resolve_lora_path(entry.raw_name, available_loras)
        stack.append((resolved, entry.model_strength, entry.clip_strength))
        return ""

    stripped = _LORA_BLOCK_RE.sub(repl, text)
    return stripped, stack


def parse_lora_text(lora_text):
    """Parse LoRA text into a list of (name, model_str, clip_str) tuples.

    Syntax comes from the shared processing in this module, which is the one
    implementation for the Parser, Server, Ayaori List Extractor and this
    Manager path. Only `<lora:name:model>` and `<lora:name:model:clip>` are
    valid; the comma-separated ClipStrength this function used to accept
    (`<lora:Name:1.0,0.8>`) and any surplus field are invalid blocks now and
    contribute nothing to the stack -- no colon repair, no first-field
    fallback, no guessing at what a surplus value meant.

    Returns (lora_stack, lora_names)."""
    if not lora_text or not lora_text.strip():
        return [], []
    # folder_pathsはComfyUIのmoduleなので、このmoduleの読込時ではなく
    # 呼ばれた時に読む（LoRAの構文処理だけを使う側に、ComfyUIへの依存を持ち込まないため）
    import folder_paths
    try:
        available = folder_paths.get_filename_list("loras")
    except Exception:
        available = []
    # A profile's `lora_text` has no prompt body to reflow, so only the stack is
    # taken; validity, path resolution and ordering come from the same shared
    # implementation every other consumer uses.
    extraction = extract_loras(lora_text, available_loras=available,
                               mode=LORA_MODE_STACK_ONLY)
    return extraction.stack, [entry.raw_name for entry in extraction.entries]


# Characters that cannot appear in a name inside `<lora:name:strength>`: the
# block ends at ">", strengths are split off at ":", and "<" or a line break
# would make another tool read a different block.
_UNWRITABLE_NAME_CHARS = (":", "<", ">", "\r", "\n")


def _format_strength(value):
    """A plain decimal that reads back as the same float: no exponent, no "+",
    no trailing zeros, no decimal point on whole numbers (`1`, `-2`, `0.35`,
    `0.00001`). Loaders such as Anima LoRA Tag Loader accept only digits and
    dots here, so `repr` (which switches to exponent notation for small
    values) is not used directly."""
    text = format(Decimal(repr(float(value))), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _relative_to_roots(name, roots):
    """An absolute path inside one of `roots` becomes the path relative to
    that root; anything else is returned unchanged. LoraManager can hand over
    an absolute path when it finds a file by its own search."""
    if not os.path.isabs(name):
        return name
    target = os.path.normcase(os.path.abspath(name))
    for root in roots:
        try:
            base = os.path.normcase(os.path.abspath(root))
            if os.path.commonpath([target, base]) == base and target != base:
                return os.path.relpath(os.path.abspath(name), os.path.abspath(root))
        except (TypeError, ValueError):
            # ValueError: a different drive on Windows. The path is then not
            # inside this root.
            continue
    return name


def lora_stack_to_text(stack, roots):
    """Build `<lora:name:strength>` text from a LoRA stack, one block per
    entry in the same order, joined by single spaces.

    Names use "/" whatever the OS, so the text is the same everywhere; the
    extension is kept as the stack has it. The clip strength is written only
    when it differs from the model strength by more than 0.001, the threshold
    LoraManager's Lora Stacker uses for the same choice.

    Returns `(text, None)`, or `(None, name)` with the first name that cannot
    be written: still absolute after `roots` are tried, or containing a
    character the block syntax reserves. Such a name is reported rather than
    dropped, because a silently missing LoRA is hard to notice in an image."""
    blocks = []
    for entry in stack or ():
        raw_name, model_strength, clip_strength = entry[0], entry[1], entry[2]
        name = _relative_to_roots(str(raw_name), roots)
        if os.path.isabs(name) or any(ch in name for ch in _UNWRITABLE_NAME_CHARS):
            return None, str(raw_name)
        name = name.replace("\\", "/")
        if name.startswith("/"):
            return None, str(raw_name)
        model_text = _format_strength(model_strength)
        if abs(float(model_strength) - float(clip_strength)) > 0.001:
            blocks.append(f"<lora:{name}:{model_text}:{_format_strength(clip_strength)}>")
        else:
            blocks.append(f"<lora:{name}:{model_text}>")
    return " ".join(blocks), None



# A trigger word may carry a weight, as in "(word:0.80)". TriggerWord Toggle
# (LoraManager) writes words that way when a strength is set, and writes a
# group as "(a, b:0.80)", while its on-screen list holds the plain word. Words
# are therefore told apart by the word without the weight, and the weight is
# kept in the form that goes into the prompt.
_TRIGGER_SEPARATORS = (",", "\uff0c", "\n", "\r")
_WEIGHTED_TRIGGER_RE = re.compile(r"^\((.+):(-?(?:\d+\.?\d*|\.\d+))\)$", re.DOTALL)


def split_trigger_text(text):
    """Split trigger word text on commas (half or full width) and line breaks
    that are not inside parentheses, so "(a, b:0.80)" stays one part."""
    parts = []
    current = []
    depth = 0
    for char in str(text or ""):
        if char == "(":
            depth += 1
        elif char == ")" and depth > 0:
            depth -= 1
        if depth == 0 and char in _TRIGGER_SEPARATORS:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return [part.strip() for part in parts if part.strip()]


def trigger_word_units(part):
    """`(word, form)` pairs for one part from split_trigger_text. A weighted
    part gives one pair per word inside it, each with the same weight:
    "(a, b:0.80)" gives ("a", "(a:0.80)") and ("b", "(b:0.80)"), which mean
    the same in a prompt. Any other part is its own word and form."""
    match = _WEIGHTED_TRIGGER_RE.match(part)
    if match is None:
        return [(part, part)]
    weight = match.group(2)
    return [(word, f"({word}:{weight})") for word in split_trigger_text(match.group(1))]
