"""promptのテキストの共通処理（3グループが使う）。"""
import re

# promptの区切りの既定値。checkpointごとのprofileが`delimiter`を持たない時と、Configを受け取らない
# ノード（Ayaori List Extractor）が使う。区切りはfamilyに持たない（`core/model_family.py`）。
# 出所はここ1か所（`core.model_family`・`core.profile_config`・`shared.lora`はここから読む）
DEFAULT_DELIMITER = ", "


def strip_comments(text):
    if not text: return ""
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.DOTALL)
    lines = text.split('\n')
    clean_lines = []
    for line in lines:
        line = line.split('//')[0]
        if line.strip():
            clean_lines.append(line.rstrip())
    return '\n'.join(clean_lines).strip()


def clean_text_delimiters(text):
    if not text:
        return ""
    
    # 1. Strip comments (comments like //, /* */)
    # `#`はコメントではない（`#ff0000`や`#tag`をそのまま残す）
    text = strip_comments(text)

    # 2. Trim whitespace
    text = text.strip()

    # 3. Clean up multiple newlines
    text = re.sub(r'(?:\s*\n\s*)+', '\n', text)

    # 4. Clean up multiple commas
    # 行の中だけでまとめる（空白とtabだけを飲み、改行は飲まない）。
    # 行末の`,`と行頭の`,`は残す
    text = re.sub(r'(?:[ \t]*,[ \t]*)+', ', ', text)

    # 5. Clean up multiple vertical bars
    # 4と同じく行の中だけ
    text = re.sub(r'(?:[ \t]*\|[ \t]*)+', ' | ', text)

    # 6.（やめた）改行の隣の`,`・`|`は消さない。4を行の中だけにしたので、
    # 残すと行末の`,`を消してしまう

    # 7. Clean up multiple spaces
    text = re.sub(r'[ \t]+', ' ', text)

    # 行ごとの末尾の空白を消す（4・5で行末の`,`の後ろに足した空白など）
    text = re.sub(r'[ \t]+\n', '\n', text)

    # 8. Trim leading/trailing delimiter characters
    text = text.strip(" \t\n\r,|")

    return text
