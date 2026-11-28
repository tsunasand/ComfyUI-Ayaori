"""Resource and format boundaries for uploaded prompt thumbnails.

The previous upload path had no size limit, no format check
and no atomicity: the whole request body was read into memory, any bytes were
accepted as long as the filename ended in a supported extension, and the target
file was opened for writing directly, so a failure part way through left the
previous thumbnail truncated.

The order of the checks is the boundary, not the limits themselves:

    1. stop while reading    - a body over the cap is abandoned mid-stream, so
                               the bytes never all exist at once
    2. parse, do not sniff   - the image parser decides the format, not the
                               magic bytes and not the filename
    3. dimensions before decode - a decompression bomb is rejected from the
                               header, before anything is expanded
    4. decode to catch truncation - only once the dimensions are known to be
                               within the cap
    5. replace atomically    - the previous thumbnail survives every failure

Reading first and measuring afterwards would leave the memory boundary already
broken by the time the limit is applied.
"""

import os
import tempfile

MAX_FILE_BYTES = 16 * 1024 * 1024      # 16 MB
MAX_PIXELS = 16 * 1024 * 1024          # 16 MP

# Which parser formats an extension may legitimately carry. The uploaded
# extension is never rewritten to match the content: a mismatch is a rejection.
EXTENSION_FORMATS = {
    ".png": {"PNG"},
    ".jpg": {"JPEG"},
    ".jpeg": {"JPEG"},
    ".webp": {"WEBP"},
}

TEMP_SUFFIX = ".sp4s-upload"

# 登録時に縮小する長辺。thumbnailはpromptを見分けるための画像で、
# ノード上の表示（300〜400px程度）に足りる大きさに抑える。
MAX_THUMBNAIL_EDGE = 384
NORMALIZE_SUFFIX = ".normalize"
SAVE_OPTIONS = {
    "PNG": {"optimize": True},
    "JPEG": {"quality": 90},
    "WEBP": {"quality": 90},
}


class ThumbnailRejected(Exception):
    """An upload that must not reach the thumbnail directory. `kind` is a
    stable code; `detail` is for logs and tests only."""

    def __init__(self, kind, detail=None):
        super().__init__(kind if detail is None else f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail


TEMP_PREFIX = ".ayaori-thumb-"


def reserve_temp_path(directory):
    """Create an empty temporary file of our own in `directory` and return its
    path.

    Every upload gets its own file (created exclusively, with a random part in
    the name). A fixed name per prompt was shared by two uploads in flight at
    once - and by every upload whose image arrived before its prompt name - so
    one request's write or clean-up could spoil the other's file. The caller
    owns the file: it streams into it, commits it, or discards it.

    The name holds a short fixed prefix and the random part only, never the
    prompt name: one file name may have at most 255 characters, and the resize
    step adds NORMALIZE_SUFFIX to it, so a name built from a long prompt name
    would fail where the final `<prompt name>.<ext>` still fits.
    """
    fd, path = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=TEMP_SUFFIX, dir=directory)
    os.close(fd)
    return path


async def stream_to_temp(part, temp_path, max_bytes=MAX_FILE_BYTES, chunk_size=65536):
    """Copy an aiohttp multipart part to `temp_path`, stopping as soon as the
    running total exceeds `max_bytes`.

    Content-Length is not consulted: it is client supplied and absent for a
    chunked body. The measured total is the only thing that decides.
    """
    total = 0
    try:
        with open(temp_path, "wb") as f:
            while True:
                chunk = await part.read_chunk(chunk_size)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ThumbnailRejected("thumbnail_too_large", max_bytes)
                f.write(chunk)
    except ThumbnailRejected:
        discard(temp_path)
        raise
    except OSError as exc:
        discard(temp_path)
        raise ThumbnailRejected("thumbnail_write_failed", str(exc))
    return total


def verify_image(path, ext, open_image=None):
    """Verify a downloaded temp file against `ext` and the pixel cap.

    Returns `(format, width, height)`. Raises `ThumbnailRejected` for a file
    the parser cannot read, for a format that does not match the extension,
    for an image over the pixel cap, and for a truncated image.
    """
    if open_image is None:
        from PIL import Image
        open_image = Image.open

    allowed = EXTENSION_FORMATS.get(ext)
    if allowed is None:
        raise ThumbnailRejected("unsupported_thumbnail_extension", ext)

    try:
        image = open_image(path)
    except Exception as exc:  # noqa: BLE001 - any parser failure is a rejection
        raise ThumbnailRejected("thumbnail_parse_failed", type(exc).__name__)

    try:
        # `Image.open` is lazy: the header is read but the pixels are not.
        image_format = getattr(image, "format", None)
        if image_format not in allowed:
            raise ThumbnailRejected("thumbnail_format_mismatch",
                                    f"{ext} carries {image_format}")

        width, height = image.size
        if width <= 0 or height <= 0:
            raise ThumbnailRejected("thumbnail_parse_failed", "empty dimensions")
        if width * height > MAX_PIXELS:
            # Rejected from the header. Nothing has been expanded yet.
            raise ThumbnailRejected("thumbnail_too_many_pixels", width * height)

        # Only now is a decode bounded enough to be safe, and only a decode
        # reveals a file that is truncated after a valid header.
        try:
            image.load()
        except ThumbnailRejected:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ThumbnailRejected("thumbnail_truncated", type(exc).__name__)
    finally:
        close = getattr(image, "close", None)
        if callable(close):
            try:
                close()
            except Exception:  # noqa: BLE001
                pass

    return image_format, width, height


def _to_srgb(image, icc_bytes):
    """ICC profileが示す色を、表示上の色を保ったままsRGBの画素へ変換する。
    透過は保つ。"""
    import io
    from PIL import ImageCms
    source = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
    target = ImageCms.createProfile("sRGB")
    has_alpha = "A" in image.getbands()
    if has_alpha and image.mode != "RGBA":
        image = image.convert("RGBA")
    elif not has_alpha and image.mode not in ("RGB", "CMYK", "L"):
        image = image.convert("RGB")
    return ImageCms.profileToProfile(image, source, target,
                                     outputMode="RGBA" if has_alpha else "RGB")


def normalize_image(path, ext):
    """検証済みの画像fileを、thumbnailとして保存する形へ書き直す。

    - EXIFの向き（Orientation）を画素へ反映する
    - 透過（パレット形式の透過色を含む）はalphaとして保つ
    - 長辺が`MAX_THUMBNAIL_EDGE`を超えるなら縦横比を保って縮小する。小さい画像は拡大しない
    - ICC profileを持つ画像は画素をsRGBへ変換する
    - 形式は保ち、埋込みmetadata（text chunk、EXIF、XMP、ICC profile）は書き出さない
      （Pillowは`info`の値を保存時に引き継ぐことがあるため、`info`を空にしてから保存する）

    書直しは別の一時fileへ行い、成功した時だけ`path`を置き換える。失敗したら
    `ThumbnailRejected("thumbnail_normalize_failed")`を投げ、`path`も一時fileも残さない
    （呼び出し側が`path`を破棄する）。
    """
    from PIL import Image, ImageOps

    image_format = next(iter(EXTENSION_FORMATS[ext]))
    work_path = path + NORMALIZE_SUFFIX
    try:
        with Image.open(path) as source:
            source.load()
            icc = source.info.get("icc_profile")
            # EXIFの向き（Orientation）は、EXIFを書き出さない前に画素へ反映する。
            # 反映しないと、向き情報で回して表示していた画像が横倒しになる
            image = ImageOps.exif_transpose(source)
            # パレット形式等の透過は info["transparency"] にあり、info を空にすると消える。
            # 透過を画素（alpha）へ移してから処理する
            if "transparency" in source.info or image.mode in ("P", "PA", "LA", "La"):
                image = image.convert("RGBA")
            image = _to_srgb(image, icc) if icc else image.copy()
        if max(image.size) > MAX_THUMBNAIL_EDGE:
            image.thumbnail((MAX_THUMBNAIL_EDGE, MAX_THUMBNAIL_EDGE), Image.LANCZOS)
        if image_format == "JPEG" and image.mode not in ("RGB", "L", "CMYK"):
            image = image.convert("RGB")
        image.info = {}
        image.save(work_path, format=image_format, **SAVE_OPTIONS[image_format])
        os.replace(work_path, path)
    except ThumbnailRejected:
        discard(work_path)
        raise
    except Exception as exc:  # noqa: BLE001 - any failure keeps the previous thumbnail
        discard(work_path)
        raise ThumbnailRejected("thumbnail_normalize_failed", type(exc).__name__)


def discard(path):
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass
