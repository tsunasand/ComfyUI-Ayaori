"""The bundled first-run contents: sample prompts and the default preset set.

A fresh install has no prompts and an empty preset set, so a new user sees
nothing to start from. The package ships `defaults/` with the same layout as
the user's Ayaori folder, and a store that does not exist yet is created from
it the first time the browser asks for it.

Rules, each for a reason:

* A store is placed only when its folder does not exist. Existing files are
  never changed, and a sample the user deleted is not placed again while the
  folder is there.
* Everything is copied into a temporary folder next to the store and renamed
  into place at the end, so a failure part way leaves no half-filled store
  behind - a half-filled folder would count as existing and block every later
  attempt.
* A store that appears while copying (another request, a Save) is kept as it
  is, even when empty, and the copy is discarded.
* The bundled files are checked before anything is copied, and exactly the
  files that were checked are copied. The folder is not walked a second
  time, so a file that cannot be read during the copy stops it instead of
  being skipped. Broken bundled files stop with `DefaultsError` instead of
  placing part of them.
* Only browser requests place stores. A node run reads and never writes.

A temporary folder left by a killed process is not removed automatically: its
name is unique per attempt, so it does not block the next one.
"""

import json
import os
import shutil
import struct
import uuid
import zlib

from .json_schema import validate_v2
from .model_family import BUNDLED_FAMILIES

# Read at call time so a relocated package (or a test) is always the one used.
DEFAULTS_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "defaults")

TEMP_PREFIX = ".ayaori-defaults-"
PROMPTS_DIR = "prompts"
IMAGE_DIR = "image"
PRESETS_DIR = "profile_presets"
DEFAULT_PRESET_SET_FILE = "default.json"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class DefaultsError(Exception):
    """The bundled files cannot be used, or placing them failed. The message is
    for the console; routes answer with their existing error kind."""


def place_prompt_samples(prompts_root):
    """Place the bundled sample prompts when `prompts_root` does not exist.
    True when placed, False when the folder already existed or appeared
    meanwhile. Raises `DefaultsError`."""
    source = os.path.join(DEFAULTS_ROOT, PROMPTS_DIR)
    if os.path.exists(prompts_root):
        return False
    files = _check_prompts(source)
    return _publish(source, prompts_root, files)


def place_preset_store(directory):
    """Place the bundled preset folder (the default set) when `directory` does
    not exist. True when placed, False when it already existed or appeared
    meanwhile. Raises `DefaultsError`."""
    source = os.path.join(DEFAULTS_ROOT, PRESETS_DIR)
    if os.path.exists(directory):
        return False
    files = _check_presets(source)
    return _publish(source, directory, files)


def _publish(source, target, files):
    """Copy `files` (paths relative to `source`, all checked) into a temporary
    folder and rename it to `target`."""
    parent = os.path.dirname(target)
    temp = os.path.join(parent, TEMP_PREFIX + uuid.uuid4().hex)
    try:
        os.makedirs(parent, exist_ok=True)
        os.mkdir(temp)
        for relative in files:
            destination = os.path.join(temp, relative)
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            shutil.copyfile(os.path.join(source, relative), destination)
        # On POSIX a rename onto an empty folder replaces it, so look once more
        # right before renaming. Only the moment between this check and the
        # rename stays open there; on Windows the rename itself refuses.
        if os.path.exists(target):
            _discard(temp)
            return False
        os.rename(temp, target)
        return True
    except OSError as exc:
        _discard(temp)
        if os.path.isdir(target):
            # Another request created the store first: theirs is kept.
            return False
        raise DefaultsError(f"could not place {os.path.basename(target)}: {exc}")


def _discard(temp):
    shutil.rmtree(temp, ignore_errors=True)


def _raise_walk_error(exc):
    raise exc


def _check_prompts(source):
    """Every bundled prompt passes the load validation, every image is a whole
    PNG, and prompts and images pair up one to one by name. Returns the files
    to copy, relative to `source`."""
    if not os.path.isdir(source):
        raise DefaultsError(f"the bundled prompts are missing ({source})")
    try:
        return _checked_prompt_files(source)
    except OSError as exc:
        # A folder that cannot be listed is not an empty one.
        raise DefaultsError(f"the bundled prompts cannot be read: {exc}")


def _checked_prompt_files(source):
    image_root = os.path.join(source, IMAGE_DIR)
    prompts = {}
    files = []
    for root, dirs, names in os.walk(source, onerror=_raise_walk_error):
        if root == source and IMAGE_DIR in dirs:
            dirs.remove(IMAGE_DIR)
        for name in names:
            path = os.path.join(root, name)
            stem, ext = os.path.splitext(name)
            if ext.lower() != ".json":
                raise DefaultsError(f"unexpected bundled file {name}")
            try:
                with open(path, encoding="utf-8") as fh:
                    document = json.load(fh)
            except (OSError, ValueError) as exc:
                raise DefaultsError(f"the bundled prompt {name} cannot be read: {exc}")
            validation = validate_v2(document, BUNDLED_FAMILIES)
            if not validation.accepted:
                raise DefaultsError(f"the bundled prompt {name} is invalid: {validation.error_kind}")
            # Prompt names are unique across folders (the Server refuses a
            # duplicate), and a thumbnail is found by the name alone.
            key = stem.casefold()
            if key in prompts:
                raise DefaultsError(f"two bundled prompts are named {stem}")
            prompts[key] = stem
            files.append(os.path.relpath(path, source))
    if not prompts:
        raise DefaultsError("no bundled prompt")
    images = {}
    names = os.listdir(image_root) if os.path.isdir(image_root) else []
    for name in names:
        stem, ext = os.path.splitext(name)
        path = os.path.join(image_root, name)
        if ext.lower() != ".png" or not os.path.isfile(path) or not _is_png(path):
            raise DefaultsError(f"the bundled image {name} is not a whole PNG")
        key = stem.casefold()
        if key in images:
            raise DefaultsError(f"two bundled images are named {stem}")
        images[key] = stem
        files.append(os.path.relpath(path, source))
    if set(prompts) != set(images):
        raise DefaultsError("the bundled prompts and images do not pair up: "
                            + ", ".join(sorted(set(prompts) ^ set(images))))
    return files


def _is_png(path):
    """A whole PNG: the signature, IHDR first with a size, every chunk inside
    the file with a matching CRC, and IEND at the very end. Read here rather
    than with Pillow, which other nodes may set to accept truncated images."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return False
    if data[:8] != _PNG_SIGNATURE:
        return False
    pos, first = 8, True
    while pos + 12 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        end = pos + 12 + length
        if end > len(data):
            return False
        body = data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length:end])
        if zlib.crc32(kind + body) & 0xFFFFFFFF != crc:
            return False
        if first:
            if kind != b"IHDR" or length < 8 or 0 in struct.unpack(">II", body[:8]):
                return False
            first = False
        if kind == b"IEND":
            return end == len(data)
        pos = end
    return False


def _check_presets(source):
    # Imported here: `preset_sets` calls this module from `ensure_store`.
    from .preset_sets import validate_set_document
    from ..shared.safe_json import JsonStoreError
    path = os.path.join(source, DEFAULT_PRESET_SET_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            document = json.load(fh)
    except (OSError, ValueError) as exc:
        raise DefaultsError(f"the bundled preset set cannot be read: {exc}")
    try:
        validate_set_document(document)
    except JsonStoreError as exc:
        raise DefaultsError(f"the bundled preset set is invalid: {exc}")
    return [DEFAULT_PRESET_SET_FILE]
