"""What ends up inside a saved image.

The output matrix, as executable rules:

    mode      core prompt   core workflow   own positive/negative   path mask
    raw       unmodified    unmodified      removed                 not applied
    sharing   not carried   not carried     removed                 n/a for now
    stripped  not written   not written     removed                 n/a

改めた点: `metadata_mode`は`raw`／`stripped`の2つ、既定`raw`。`sharing`は外した
（`stripped`と同じ結果で何もしていなかった。許可一覧を作る時に中身と一緒に戻す）。
`raw`はComfyUIの`prompt`・`extra_pnginfo`に加え、ayaori_pipeがあればA1111形式の
`parameters`も書く。`stripped`は何も書かない。上の表は`sharing`を外す前の記録。

Forced outcomes, which override the selected mode:

* `--disable-metadata` forces `stripped`, whatever the workflow asked for
* anything that is not a PNG is `stripped`; there is no fallback to `raw`
* a failure while building the metadata falls back to `stripped`
* 選択肢に無い`metadata_mode`の値も`stripped`（既定の`raw`へ戻すと、書かないつもりの値で
  全部書くことになるため）

The last-but-one rule is the fail-closed direction:
the previous sanitizer returned the ORIGINAL metadata when it raised, so a failure
in the privacy step turned into publishing everything.
"""

import json
import os
import re

from ..shared import messages
from .saver_filename import base_preset, model_name, size_values

RAW = "raw"
STRIPPED = "stripped"

MODES = (RAW, STRIPPED)
DEFAULT_MODE = RAW

# resolve_mode の reason
REASON_SELECTED = "selected"
REASON_UNKNOWN = "unknown"
REASON_DISABLED = "--disable-metadata"
REASON_FORMAT = "format"

# Chunks this node used to add on its own. They are removed in every mode:
# the same text is already inside the core prompt chunk when the mode carries
# it, and a mode that omits the workflow must not leak it back through a
# convenience field.
OWN_CHUNKS = ("positive", "negative")

# Local path masking. Each pattern repeats a PATH ELEMENT: `(?:[^"/]+/)+`, not
# `(?:[^"]/)+`, which repeats "any single character then a separator" and so
# never matched a directory name longer than one character. The
# replacement keeps the basename, which is the documented contract.
_WIN_ESCAPED = re.compile(r'[a-zA-Z]:\\\\(?:[^"\\]+\\\\)+([^"\\]+\.[a-zA-Z0-9]+)')
_WIN_RAW = re.compile(r'[a-zA-Z]:/(?:[^"/]+/)+([^"/]+\.[a-zA-Z0-9]+)')
_NIX = re.compile(
    r'/(?:home|Users|usr|var|tmp|opt|etc)/(?:[^"/]+/)+([^"/]+\.[a-zA-Z0-9]+)')


class MetadataPolicyError(Exception):
    def __init__(self, kind, detail=None):
        super().__init__(kind if detail is None else f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail


def mask_local_paths(document):
    """Replace absolute local paths inside a JSON-serialisable document with
    `[MASKED_PATH]` plus the basename.

    Raises instead of returning the input on failure. The caller decides what a
    failure means, and for image metadata it means `stripped`.

    今は呼ぶ所は無い（`sharing`の許可一覧を作る時に使う予定）。
    """
    if not document:
        return document
    try:
        text = json.dumps(document)
    except (TypeError, ValueError) as exc:
        raise MetadataPolicyError("metadata_not_serialisable", str(exc))

    text = _WIN_ESCAPED.sub(r"[MASKED_PATH]\\\\\1", text)
    text = _WIN_RAW.sub(r"[MASKED_PATH]/\1", text)
    text = _NIX.sub(r"[MASKED_PATH]/\1", text)

    try:
        return json.loads(text)
    except ValueError as exc:
        raise MetadataPolicyError("metadata_mask_broke_document", str(exc))


def resolve_mode(requested, save_format, disable_metadata=False):
    """Return `(effective_mode, reason)`.

    reasonは`None`（`raw`）、`"selected"`（`stripped`を選んだ）、`"unknown"`（選択肢に無い値）、
    `"--disable-metadata"`、`"format"`（PNGでない）。強制の順は `--disable-metadata` → PNGでない →
    選んだ値。
    """
    if disable_metadata:
        return STRIPPED, REASON_DISABLED
    if save_format != "png":
        return STRIPPED, REASON_FORMAT
    if requested == RAW:
        return RAW, None
    if requested == STRIPPED:
        return STRIPPED, REASON_SELECTED
    return STRIPPED, REASON_UNKNOWN


def status_line(effective_mode, reason, *, parameters_written, save_format, failure=None, language=None):
    """statusのmetadataの行（4言語の辞書、`messages.NOTICES`の`saver_metadata_*`）。

    `failure`（組み立てに失敗した時のcode）があればそれを優先する。選択肢に無いmode（`unknown`）は
    `stripped`の文。
    """
    if failure:
        return messages.notice("saver_metadata_failed", language, reason=failure)
    if effective_mode == RAW:
        key = "saver_metadata_raw" if parameters_written else "saver_metadata_raw_no_pipe"
        return messages.notice(key, language)
    if reason == REASON_DISABLED:
        return messages.notice("saver_metadata_disabled", language)
    if reason == REASON_FORMAT:
        return messages.notice("saver_metadata_format", language, format=save_format)
    return messages.notice("saver_metadata_stripped", language)


def _number(value):
    """LoRAの強さ。余計な0を付けない（`1.0`→`1`、`0.0`→`0`、`0.8`→`0.8`）。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number.is_integer():
        return str(int(number))
    return repr(number)


def _lora_name(path):
    """pathからfolderと最後の拡張子を除いた名前（`third.v2.safetensors`→`third.v2`）。"""
    return os.path.splitext(os.path.basename(str(path).replace("\\", "/")))[0]


def _present(value):
    return value is not None and str(value) != ""


def build_parameters(pipe_data, seed_value, image_size=None, lora_stack=None):
    """A1111形式の`parameters`の文。ayaori_pipeが無い（`pipe_data`が空）なら`None`。

    1行目はpositiveの後ろにLoRA（`lora_stack`の並びのまま）を`, `でつなぐ。両方空なら空行。
    2行目は`Negative prompt:`（negativeが空なら書かない）。3行目は値がある項目だけを
    Steps、Sampler、Schedule type、CFG scale、Seed、Size、Modelの順に書く。
    LoRAとmodelはfolderを除いた名前だけを書く（pathを画像に残さない）。
    `Size`は実際の画像の大きさ（`image_size` = `(width, height)`）。無ければ書かない。
    `lora_stack`はAyaori LoRA Loaderが実際に当てたLoRA。pipeの`loras.stack`は書かない
    （Loaderへ渡す前の一覧で、Loaderが受けなければ当たっていない）。Ayaori LoRA Loaderの後ろに
    重ねた外のLoaderが当てたLoRAは、どちらにも入らない。
    """
    if not pipe_data:
        return None
    prompt = pipe_data.get("manager_prompt")
    prompt = prompt if isinstance(prompt, dict) else {}
    positive = prompt.get("positive") or ""
    negative = prompt.get("negative") or ""

    lora_tags = []
    for entry in lora_stack or []:
        if not isinstance(entry, (list, tuple)) or len(entry) < 2:
            continue
        clip = entry[2] if len(entry) > 2 else entry[1]
        lora_tags.append(f"<lora:{_lora_name(entry[0])}:{_number(entry[1])}:{_number(clip)}>")
    first = ", ".join(([positive] if positive else []) + lora_tags)

    base = base_preset(pipe_data)
    width, height, _ratio = size_values(pipe_data, image_size)
    fields = []
    for label, value in (("Steps", base.get("steps")),
                         ("Sampler", base.get("sampler_name")),
                         ("Schedule type", base.get("scheduler")),
                         ("CFG scale", base.get("cfg")),
                         ("Seed", seed_value)):
        if _present(value):
            fields.append(f"{label}: {value}")
    if _present(width) and _present(height):
        fields.append(f"Size: {width}x{height}")
    fields.append(f"Model: {model_name(pipe_data)}")

    lines = [first]
    if negative:
        lines.append(f"Negative prompt: {negative}")
    lines.append(", ".join(fields))
    return "\n".join(lines)


def build_png_text_chunks(effective_mode, prompt=None, extra_pnginfo=None, parameters=None):
    """The text chunks to write for this mode, as an ordered list of pairs.

    An empty list means "write no metadata at all". A failure anywhere here is
    reported by raising, and the caller must fall back to `stripped` rather
    than to the unfiltered document.

    `raw`の時は`prompt`、`extra_pnginfo`の各key、最後に`parameters`（`None`なら書かない）。
    """
    if effective_mode != RAW:
        return []

    def dump(value, what):
        try:
            return json.dumps(value)
        except (TypeError, ValueError) as exc:
            # Raised, not swallowed: the caller falls back to `stripped`. A
            # partial set of chunks would be worse than none, because the
            # reader cannot tell which half is missing.
            raise MetadataPolicyError("metadata_not_serialisable",
                                      f"{what}: {exc}")

    chunks = []
    if prompt is not None:
        chunks.append(("prompt", dump(prompt, "prompt")))
    if extra_pnginfo is not None:
        for key in extra_pnginfo:
            chunks.append((key, dump(extra_pnginfo[key], key)))
    if parameters is not None:
        if not isinstance(parameters, str):
            raise MetadataPolicyError("parameters_not_text")
        chunks.append(("parameters", parameters))
    return chunks
