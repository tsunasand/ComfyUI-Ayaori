"""Fail-closed JSON reads and atomic JSON writes shared by the older (profile and preset) and the newer
stores.

Two defects are closed here and they are one chain:

    non-atomic write ──▶ an interrupted write leaves a truncated file
                             │
                             ▼
    read-modify-write treats the unreadable file as empty
                             │
                             ▼
    the next save writes that empty document over every record

The read side is the important half. `read_json_document()` separates "the file
is not there" from "the file is there and could not be read", and the caller is
expected to abort on the second. Returning an empty document for a corrupt file
is what turned a single interrupted write into total data loss.

The write side deliberately does NOT reuse `PromptStore._write_json_atomic`.
Every document here has a different shape - a preset map, a size-preset map,
a model sidecar - so the atomic mechanism and the document
validation are separated and the caller passes the validator it needs.
"""

import json
import os

TEMP_SUFFIX = ".sp4s-tmp"


class JsonStoreError(Exception):
    """Raised for a read that failed and for a write that could not be
    completed safely. `kind` is a stable code; `detail` is for logs and tests
    and must not be handed to an HTTP client verbatim."""

    def __init__(self, kind, detail=None):
        super().__init__(kind if detail is None else f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail


def accept_any(document):
    """Validator for documents with no structural contract beyond being JSON."""
    return None


def require_mapping(document):
    """Validator for the flat `{key: value}` stores (presets, size presets). A list or a scalar at the top level is a different document and
    must not be written back as if it were a record map."""
    if not isinstance(document, dict):
        raise JsonStoreError("document_not_a_mapping", type(document).__name__)
    return None


def read_json_document(path, validator=require_mapping):
    """Return `(found, document)`.

    `found` is False only when the file genuinely does not exist; the document
    is then None and the caller may start from an empty record set. Any other
    failure - unreadable, truncated, not JSON, wrong shape - raises
    `JsonStoreError` so that the caller stops instead of overwriting the file
    with a fresh document.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except FileNotFoundError:
        return False, None
    except OSError as exc:
        raise JsonStoreError("document_read_failed", str(exc))
    except UnicodeDecodeError as exc:
        # A file that is not UTF-8 is unreadable like any other, so
        # every store gets its own error instead of an unexpected exception.
        raise JsonStoreError("document_decode_failed", str(exc))

    try:
        document = json.loads(raw)
    except ValueError as exc:
        raise JsonStoreError("document_parse_failed", str(exc))

    validator(document)
    return True, document


def write_json_atomic(path, document, validator=require_mapping, indent=4):
    """Write `document` to `path` through a temporary file in the same
    directory, re-reading and re-validating it before the replace.

    The temp file shares the target's directory so that `os.replace()` is a
    rename within one filesystem. A failure at any point removes the temp file
    and leaves the existing target byte-for-byte untouched.
    """
    validator(document)

    directory = os.path.dirname(path) or "."
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError as exc:
        raise JsonStoreError("document_directory_unavailable", str(exc))

    temp_path = os.path.join(directory, f".{os.path.basename(path)}{TEMP_SUFFIX}")
    try:
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(document, f, indent=indent, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())

        # Re-read what actually landed on disk. A truncated or unparsable temp
        # file must never reach the target through the replace below.
        with open(temp_path, "r", encoding="utf-8") as f:
            reloaded = json.load(f)
        validator(reloaded)

        os.replace(temp_path, path)
    except JsonStoreError:
        _discard(temp_path)
        raise
    except (OSError, ValueError) as exc:
        _discard(temp_path)
        raise JsonStoreError("document_write_failed", str(exc))
    except Exception:
        _discard(temp_path)
        raise


def update_json_document(path, mutate, validator=require_mapping, indent=4):
    """Read-modify-write with the read side closed.

    `mutate` receives the current document (an empty dict when the file does
    not exist yet) and returns the document to write. A read failure propagates
    and no write is attempted, which is the whole point of this helper.
    """
    found, document = read_json_document(path, validator=validator)
    if not found:
        document = {}
    updated = mutate(document)
    write_json_atomic(path, updated, validator=validator, indent=indent)
    return updated


def cleanup_stale_temp_files(directory):
    """Remove temp files left behind by an interrupted write. Safe to call at
    any time: a live write holds its temp file only between the open and the
    replace, and a leftover is by definition not referenced by anything."""
    removed = []
    try:
        names = os.listdir(directory)
    except OSError:
        return removed
    for name in names:
        if not name.endswith(TEMP_SUFFIX):
            continue
        path = os.path.join(directory, name)
        try:
            os.remove(path)
            removed.append(path)
        except OSError:
            pass
    return removed


def _discard(temp_path):
    if os.path.exists(temp_path):
        try:
            os.remove(temp_path)
        except OSError:
            pass
