"""Ayaori Image Saverの保存名。

`filename_format`を`/`（`\\`も`/`とみなす）で区画に分け、最後を名前、前をoutputの下のfolderにする。
語の置き換え、空の値の除去、`counter`の除去、末尾の番号の決まりをここに集める。
outputの外を指すかどうかはここでは見ない（Saverが`safe_paths.resolve_within`で2回確かめる）。
"""

import datetime
import os
import re

# 保存名で置き換わる語。`modelname`は`model`の別名なのでここに入れない
WORDS = ("date", "time", "model", "seed", "steps", "cfg", "sampler", "scheduler", "width", "height",
         "upscale_ratio")
ALIASES = {"modelname": "model"}
# 語ではないが、書かれていれば黙って取り除く（番号は末尾に必ず付く）
COUNTER = "counter"

# 番号として数える拡張子（`save_format`によらない。`.jpeg`は数えない）
COUNTED_EXTENSIONS = (".png", ".jpg", ".webp")
COUNTER_DIGITS = 5
SEPARATORS = ("_", "-")

_ALL_NAMES = sorted(set(WORDS) | set(ALIASES) | {COUNTER}, key=len, reverse=True)
# 素の語。前後が英字でも数字でもない時だけ語とみなす
_BARE_WORD = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(n) for n in _ALL_NAMES) + r")(?![A-Za-z0-9])")
_ALNUM = re.compile(r"[A-Za-z0-9]")
_NUMBERED = re.compile(r"(?:^|_)(\d{%d,})$" % COUNTER_DIGITS)

# 区画の中の部品の種類
_LIT = "lit"      # そのまま残す文字
_VALUE = "value"  # 置き換えた値（空でない）
_EMPTY = "empty"  # 置き換えた結果が空の語、または取り除くcounter


def current_time():
    """保存名の日時。testが差し替えて固定する。"""
    return datetime.datetime.now()


def _text(value):
    return "" if value is None else str(value)


def _dict(value):
    return value if isinstance(value, dict) else {}


def model_name(pipe_data):
    """`models.primary.display_name`のbasenameから拡張子を除いた名前。無い・空なら`unknown`。"""
    display = _dict(_dict(_dict(pipe_data).get("models")).get("primary")).get("display_name")
    if not isinstance(display, str) or not display.strip():
        return "unknown"
    stem = os.path.splitext(os.path.basename(display.replace("\\", "/")))[0]
    return stem if stem else "unknown"


def _positive_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def size_values(pipe_data, image_size=None):
    """`(width, height, upscale_ratio)`。無い値は`None`。

    `width`・`height`はSaverが受け取った画像の実際の大きさ（`image_size` = `(width, height)`）。
    pipeの`size`の幅・高さは使わない（拡大する予定の大きさと、保存した大きさが食い違うため）。
    `upscale_ratio`は画像の幅 ÷ pipeの`size.width`を小数2桁にし、余計な0と小数点を付けない文字
    （`1.5`、`1`、`1.42`）。画像の大きさか使える`size.width`が無ければ`None`。
    """
    if image_size is None:
        return None, None, None
    width, height = image_size
    size_width = _dict(_dict(pipe_data).get("size")).get("width")
    ratio = None
    if _positive_number(size_width) and _positive_number(width):
        ratio = format(width / size_width, ".2f").rstrip("0").rstrip(".")
    return width, height, ratio


def base_preset(pipe_data):
    """`sampling.presets.base`（profileの値。下流で実際に使った設定とは限らない）。"""
    return _dict(_dict(_dict(_dict(pipe_data).get("sampling")).get("presets")).get("base"))


def values_from_pipe(pipe_data, seed_value, now, image_size=None):
    """保存名の語ごとの値（文字）。値が無い語は`""`。`image_size`は実際の画像の`(width, height)`。"""
    base = base_preset(pipe_data)
    width, height, ratio = size_values(pipe_data, image_size)
    return {
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H%M%S"),
        "model": model_name(pipe_data),
        "seed": _text(seed_value),
        "steps": _text(base.get("steps")),
        "cfg": _text(base.get("cfg")),
        "sampler": _text(base.get("sampler_name")),
        "scheduler": _text(base.get("scheduler")),
        "width": _text(width),
        "height": _text(height),
        "upscale_ratio": _text(ratio),
    }


def _word_token(name, values):
    if name == COUNTER:
        return (_EMPTY, "")
    value = _text(values.get(ALIASES.get(name, name)))
    return (_VALUE, value) if value else (_EMPTY, "")


def _tokenize(section, values):
    """区画を部品の列にする。`%`で区切り、中身が語と完全に一致すればその値、
    一致しなければ中の素の語（前後が英数字でないもの）だけを置き換える。`%`は残さない。"""
    tokens = []
    for piece in section.split("%"):
        if piece in _ALL_NAMES:
            tokens.append(_word_token(piece, values))
            continue
        position = 0
        for match in _BARE_WORD.finditer(piece):
            if match.start() > position:
                tokens.append((_LIT, piece[position:match.start()]))
            tokens.append(_word_token(match.group(1), values))
            position = match.end()
        if position < len(piece):
            tokens.append((_LIT, piece[position:]))
    return tokens


def _merge_literals(tokens):
    merged = []
    for kind, text in tokens:
        if kind == _LIT:
            if not text:
                continue
            if merged and merged[-1][0] == _LIT:
                merged[-1] = (_LIT, merged[-1][1] + text)
                continue
        merged.append((kind, text))
    return merged


def _remove_empty(tokens):
    """空の語を、その前の区切り（`_`か`-`の1文字）と一緒に消す。区画の先頭で前に区切りが無ければ
    後ろの区切りを消す。"""
    tokens = _merge_literals(tokens)
    while True:
        index = next((i for i, (kind, _t) in enumerate(tokens) if kind == _EMPTY), None)
        if index is None:
            return tokens
        before = tokens[index - 1] if index > 0 else None
        after = tokens[index + 1] if index + 1 < len(tokens) else None
        if before is not None and before[0] == _LIT and before[1][-1] in SEPARATORS:
            tokens[index - 1] = (_LIT, before[1][:-1])
        elif before is None and after is not None and after[0] == _LIT and after[1][0] in SEPARATORS:
            tokens[index + 1] = (_LIT, after[1][1:])
        del tokens[index]
        tokens = _merge_literals(tokens)


def _join(tokens):
    """置き換えた値の前後が英数字か別の値に接する時、その間に`_`を入れてつなぐ。"""
    out = []
    previous = None
    for kind, text in tokens:
        if previous is not None and (kind == _VALUE or previous[0] == _VALUE):
            if kind == _VALUE and previous[0] == _VALUE:
                out.append("_")
            elif kind == _VALUE and _ALNUM.match(previous[1][-1]):
                out.append("_")
            elif previous[0] == _VALUE and _ALNUM.match(text[0]):
                out.append("_")
        out.append(text)
        previous = (kind, text)
    return "".join(out)


def _render(section, values):
    return _join(_remove_empty(_tokenize(section, values)))


def build_name(filename_format, values):
    """`(subfolder, base)`。`subfolder`は`/`でつないだ文字（無ければ`""`）、`base`は空でもよい。

    空の値やcounterで空になったfolderの区画は消す。書いた時から空の区画（`a//b`）は消すが、
    先頭が`/`の書式は`/`から始まるsubfolderのまま返す（outputの外としてSaverが止める）。"""
    text = str(filename_format if filename_format is not None else "").strip().replace("\\", "/")
    sections = text.split("/")
    absolute = len(sections) > 1 and sections[0] == ""
    folders = []
    for section in sections[:-1]:
        rendered = _render(section, values)
        if rendered:
            folders.append(rendered)
    base = _render(sections[-1], values)
    subfolder = "/".join(folders)
    if absolute:
        subfolder = "/" + subfolder
    return subfolder, base


def next_counter(folder):
    """保存先folderの直下の番号の最大値＋1。folderが無ければ1。"""
    try:
        names = os.listdir(folder)
    except OSError:
        return 1
    highest = 0
    for name in names:
        stem, ext = os.path.splitext(name)
        if ext.lower() not in COUNTED_EXTENSIONS:
            continue
        match = _NUMBERED.search(stem)
        if not match or not os.path.isfile(os.path.join(folder, name)):
            continue
        highest = max(highest, int(match.group(1)))
    return highest + 1


def file_stem(base, counter):
    """拡張子を除いたfile名。名前が空なら番号だけ。"""
    if base:
        return f"{base}_{counter:0{COUNTER_DIGITS}d}"
    return f"{counter:0{COUNTER_DIGITS}d}"
