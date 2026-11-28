"""解像度の行の読み方。Ayaori Profile Selector（Core）とAyaori Size Selector（Extensions）が使う。"""
import re


def parse_resolution_line(line):
    """Parse a resolution line like '1024x1024' or '1024 x 1024 (1:1)' into (width, height)"""
    if not line or not line.strip():
        return None
    m = re.match(r'(\d+)\s*[xX×]\s*(\d+)', line.strip())
    return (int(m.group(1)), int(m.group(2))) if m else None

# profileの解像度の行だけの読み方。
# 行の先頭が半角の数字、半角の x か X、半角の数字（間に空白なし）で、幅・高さとも16〜16384の時だけ大きさを返す。
# 後ろの書き添え（"(3:2)" 等）は読み飛ばす。8の倍数は問わない。\d は全角の数字にも一致するので [0-9] で書く。
# 上の parse_resolution_line は Local の preset が使うので変えない。
# 同じ規則を web/js/shared/size_candidates.js の resolutionOptions も持つ（候補に比を付ける行）。
PROFILE_RESOLUTION_MIN = 16
PROFILE_RESOLUTION_MAX = 16384
_PROFILE_RESOLUTION_RE = re.compile(r'([0-9]+)[xX]([0-9]+)')
# 上限（16384）の桁数。先頭の0を除いてこれより長い数字列は、整数にせず範囲外とする（Pythonの整数への
# 変換は4300桁を超えると ValueError を出し、決まった文に届かないため。frontend の parseInt は Infinity になり範囲外）
_PROFILE_RESOLUTION_DIGITS = len(str(PROFILE_RESOLUTION_MAX))


def _bounded_int(digits, max_digits):
    """半角の数字列を整数にする。先頭の0を除いた桁数が max_digits を超える時は None（整数にしない）。"""
    significant = digits.lstrip("0") or "0"
    if len(significant) > max_digits:
        return None
    return int(significant)


def parse_profile_resolution_line(line):
    """profileの解像度の行を (width, height) にする。使える大きさでなければ None。"""
    m = _PROFILE_RESOLUTION_RE.match(str(line or "").strip())
    if not m:
        return None
    w = _bounded_int(m.group(1), _PROFILE_RESOLUTION_DIGITS)
    h = _bounded_int(m.group(2), _PROFILE_RESOLUTION_DIGITS)
    if w is None or h is None:
        return None
    if not (PROFILE_RESOLUTION_MIN <= w <= PROFILE_RESOLUTION_MAX
            and PROFILE_RESOLUTION_MIN <= h <= PROFILE_RESOLUTION_MAX):
        return None
    return (w, h)
