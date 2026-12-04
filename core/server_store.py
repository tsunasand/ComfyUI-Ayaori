"""Filesystem layer for the Server's prompt and thumbnail storage.

Every persistent change goes through here so the ordering guarantees hold in
one place: validate first, write a temporary file beside the target, re-read
and re-validate it, and only then replace the formal path. A failure at any
step must leave the previous document intact and must not start the later
steps (move, thumbnail work) at all.

`Hooks` is the seam tests use to inject the faults the
specification describes (write failure, re-validation failure, move failure, a
target appearing between the duplicate check and the move). Production callers
leave it unset.
"""

import json
import os

from . import server_paths
from . import thumbnail_guard
from .json_schema import validate_v2, write_v2
from .server_sections import sections_to_json
from . import entry as _entry

TEMP_SUFFIX = ".tmp"


class StoreError(Exception):
    """A persistent operation was refused or failed. `kind` is the stable
    reason code reported to the human; nothing was left half-applied."""

    def __init__(self, kind, detail=None):
        self.kind = kind
        self.detail = detail
        super().__init__(f"{kind}: {detail}" if detail else kind)


class Hooks:
    """Test seam. Each attribute, when set, is called at the named point and
    may raise to simulate the corresponding failure."""

    def __init__(self, after_temp_write=None, before_revalidate=None,
                 before_replace=None, before_move=None, on_move=None,
                 after_thumbnail_write=None):
        self.after_temp_write = after_temp_write
        self.before_revalidate = before_revalidate
        self.before_replace = before_replace
        self.before_move = before_move
        self.on_move = on_move
        self.after_thumbnail_write = after_thumbnail_write

    def call(self, name, *args):
        hook = getattr(self, name, None)
        if hook is not None:
            hook(*args)


class SaveResult:
    def __init__(self, operation, path, relative_path, warnings=None,
                 positive_text=None, sections=None):
        self.operation = operation
        self.path = path
        self.relative_path = relative_path
        self.warnings = warnings or []
        self.positive_text = positive_text
        self.sections = sections or {}

    @property
    def warning_kinds(self):
        return [k for k, _ in self.warnings]


def build_document(model_family, content_rating, sections, negative_prompt, memo, delimiter=", "):
    """Assemble a JSON v2 document from the Server's own widget state.

    `delimiter` is the prompt delimiter the Save used (the profile's, sent by
    the window; no longer the family's); folder, prompt name and thumbnail are
    storage facts and are deliberately absent from the document.
    """
    return {
        "schema_version": 2,
        "model_family": model_family,
        "content_rating": content_rating,
        "delimiter": delimiter,
        "sections": sections_to_json(sections),
        "negative_prompt": negative_prompt or "",
        "memo": memo or "",
    }


class LoadResult:
    """Outcome of a Load. `data` is populated only when the whole document
    validated, so a caller that checks `accepted` has nothing partial to
    apply and leaves every widget and the loaded-path state untouched."""

    def __init__(self):
        self.accepted = False
        self.error_kind = None
        self.error_field = None
        self.data = None
        self.warnings = []
        self.loaded_path = None
        self.thumbnail = None
        self.model_family = None

    @property
    def warning_kinds(self):
        return [k for k, _ in self.warnings]


class PromptStore:
    def __init__(self, user_root, hooks=None):
        self.user_root = user_root
        self.prompts_root = server_paths.prompts_root(user_root)
        self.thumbnails_root = server_paths.thumbnails_root(user_root)
        self.hooks = hooks or Hooks()

    # ── listing ──────────────────────────────────────────────────────────

    def iter_prompt_paths(self):
        """Yield every stored prompt path, ordered by canonical relative path.

        The shared thumbnail directory is skipped, and temporary files are not
        prompts: a `.tmp` left behind by a failed write must never appear in a
        listing, a Load, a duplicate-name check or a Random candidate set.
        """
        found = []
        if os.path.isdir(self.prompts_root):
            for root, dirs, files in os.walk(self.prompts_root):
                if root == self.prompts_root and server_paths.THUMBNAIL_DIR_NAME in dirs:
                    dirs.remove(server_paths.THUMBNAIL_DIR_NAME)
                for name in files:
                    if name.endswith(".json"):
                        found.append(os.path.join(root, name))
        return sorted(found, key=self.relative_path)

    def relative_path(self, path):
        return os.path.relpath(path, self.prompts_root).replace("\\", "/")

    def families(self):
        """The user's family registry, read only. Raises `FamilyRegistryError` when unusable."""
        from .model_family import load_families
        return load_families(self.user_root, create=False)

    def resolve_prompt_identity(self, relative_path):
        """Resolve a client-supplied loaded-path back to an absolute prompt.

        The client value is a *prompt identity* issued by
        this server, not a path to open. Treating it as a path is what allowed
        `image/foo.png` to pass containment, be classified as a move, and have
        a thumbnail overwritten with JSON and then relocated.

        The decisive check is membership of the formal prompt set: whatever the
        value looks like, it has to name a prompt this store would list. That
        subsumes the individual exclusions - the thumbnail directory, leftover
        temporary files, backups and migration work - because none of them are
        prompts. The cheaper structural checks run first so a malformed value
        is refused without a directory walk.

        Returns None for an empty value (a Save that is not an update). Any
        value that is present but does not name a prompt is refused.
        """
        if relative_path in (None, ""):
            return None

        value = str(relative_path).replace("\\", "/").strip()
        if not value:
            return None
        if not value.lower().endswith(".json"):
            raise server_paths.PathValidationError(
                "loaded_path_not_a_prompt", relative_path)

        # Containment first: this raises for a traversal and for an absolute
        # value outside the prompts root. An absolute value inside the root
        # names the same prompt as its relative form and is accepted, like a
        # LoRA stack consumer (LoraManager) accepting an absolute path within
        # its known roots. The value is never carried forward:
        # the prompt is re-resolved server side below.
        candidate = server_paths.resolve_within_root(self.prompts_root, value)
        if not os.path.isfile(candidate):
            raise server_paths.PathValidationError(
                "loaded_path_not_a_prompt", relative_path)

        target = os.path.normcase(os.path.abspath(candidate))
        for path in self.iter_prompt_paths():
            if os.path.normcase(os.path.abspath(path)) == target:
                # Re-resolved server side. The client value is never carried
                # forward as an absolute path.
                return candidate

        raise server_paths.PathValidationError(
            "loaded_path_not_a_prompt", relative_path)

    def find_basename_conflict(self, basename, exclude_path=None):
        """Return the relative path of an existing prompt with the same
        basename, or None. Comparison ignores case so a name that collides only
        on Windows is refused everywhere."""
        target = basename.lower()
        exclude = os.path.abspath(exclude_path) if exclude_path else None
        for path in self.iter_prompt_paths():
            if exclude and os.path.abspath(path) == exclude:
                continue
            if os.path.splitext(os.path.basename(path))[0].lower() == target:
                return self.relative_path(path)
        return None

    def read_document(self, path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    # ── load ─────────────────────────────────────────────────────────────

    def load(self, layers, name):
        """Validate and read one stored prompt.

        Nothing is returned for the caller to apply unless the complete
        document passed validation: there is no partial application and no
        re-read as an older schema version.
        """
        result = LoadResult()
        path = server_paths.resolve_prompt_path(self.user_root, tuple(layers), name)

        if not os.path.exists(path):
            result.error_kind = "prompt_not_found"
            return result

        try:
            document = self.read_document(path)
        except (OSError, ValueError) as exc:
            result.error_kind = "unreadable_document"
            result.error_field = type(exc).__name__
            return result

        from .model_family import FamilyRegistryError
        try:
            families = self.families()
        except FamilyRegistryError as exc:
            result.error_kind = exc.kind
            return result
        validation = validate_v2(document, families)
        if not validation.accepted:
            result.error_kind = validation.error_kind
            result.error_field = validation.error_field
            result.model_family = document.get("model_family") if isinstance(document, dict) else None
            return result

        result.accepted = True
        result.warnings = list(validation.warnings)
        result.loaded_path = self.relative_path(path)
        # The thumbnail comes from the shared image folder by basename, never
        # from the document. A missing one is a normal state.
        result.thumbnail = self.find_thumbnail(name)
        # A prompt saved under a former name (an alias) loads as the family's current name
        from .model_family import find_family
        entry = find_family(families, document["model_family"])
        result.data = {
            "model_family": entry["name"] if entry else document["model_family"],
            "content_rating": document["content_rating"],
            "delimiter": document["delimiter"],
            "prompt_text": _entry.to_widget_text(validation.sections),
            "negative_prompt": document["negative_prompt"],
            "memo": document["memo"],
        }
        return result

    # ── saved state ──────────────────────────────────────────────────────

    SAVED_STATE_FIELDS = ("prompt_text", "negative_prompt", "memo", "model_family", "content_rating")

    def is_saved(self, loaded_path, fields):
        """Whether `fields` equal what the loaded prompt holds on disk.

        Used before an operation would overwrite the Server's widgets. Anything
        that prevents a confident "yes" - no loaded path, a value that does not
        name a stored prompt, an unreadable or non-v2 document - answers False,
        so the frontend asks rather than silently discards. The positive is
        compared with the text a Load would put into the widget.

        The loaded path the frontend holds is always the relative identity a
        Load or Save issued, so an absolute value is not treated as naming a
        prompt here, even one that happens to point inside the prompts tree.
        """
        value = str(loaded_path or "").replace("\\", "/").strip()
        if os.path.isabs(value) or os.path.splitdrive(value)[0] or value.startswith("/"):
            return False
        try:
            path = self.resolve_prompt_identity(loaded_path)
        except server_paths.PathValidationError:
            return False
        if path is None:
            return False
        try:
            document = self.read_document(path)
        except (OSError, ValueError):
            return False
        try:
            families = self.families()
            validation = validate_v2(document, families)
        except Exception:  # noqa: BLE001 - an unusable registry is not a confident yes
            return False
        if not validation.accepted:
            return False
        stored = {
            "prompt_text": _entry.to_widget_text(validation.sections),
            "negative_prompt": document["negative_prompt"],
            "memo": document["memo"],
            "model_family": document["model_family"],
            "content_rating": document["content_rating"],
        }

        # A Load gives the family's current name and a Config may give an
        # alias, so the family is the same when both name the same registered
        # family, not only when the text matches.
        def same(name, value):
            if name != "model_family" or stored[name] == value:
                return stored[name] == value
            from .model_family import find_family
            entry = find_family(families, stored[name])
            return entry is not None and find_family(families, value) is entry

        return all(same(name, value) for name, value in fields.items())

    # ── atomic JSON write ────────────────────────────────────────────────

    def write_json_atomic(self, target_path, document, expect_existing=None):
        """Write `document` to `target_path` through a temporary file in the
        same directory, re-reading and re-validating it before the replace.

        `expect_existing` re-checks the target immediately before the replace:
        True for an update, False for a new file. This is the last-moment guard
        against a concurrent Save of the same basename being overwritten
        silently.
        """
        directory = os.path.dirname(target_path)
        os.makedirs(directory, exist_ok=True)
        temp_path = os.path.join(
            directory, f".{os.path.basename(target_path)}{TEMP_SUFFIX}")

        try:
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(write_v2(document), f, indent=4, ensure_ascii=False)
            self.hooks.call("after_temp_write", temp_path)

            self.hooks.call("before_revalidate", temp_path)
            with open(temp_path, "r", encoding="utf-8") as f:
                reloaded = json.load(f)
            result = validate_v2(reloaded, self.families())
            if not result.accepted:
                raise StoreError("temporary_document_revalidation_failed", result.error_kind)

            if expect_existing is not None:
                exists = os.path.exists(target_path)
                if expect_existing and not exists:
                    raise StoreError("save_target_missing", target_path)
                if not expect_existing and exists:
                    raise StoreError("save_target_exists", target_path)

            self.hooks.call("before_replace", temp_path, target_path)
            os.replace(temp_path, target_path)
        except Exception:
            # A failed attempt must not leave the temporary file behind as a
            # half-written document; the formal target is untouched either way.
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
            raise

    def cleanup_stale_temp_files(self):
        """Remove temporary files left by an interrupted write. Safe to call at
        startup; formal prompts are never matched."""
        removed = []
        if not os.path.isdir(self.prompts_root):
            return removed
        for root, dirs, files in os.walk(self.prompts_root):
            for name in files:
                if name.endswith(TEMP_SUFFIX):
                    path = os.path.join(root, name)
                    try:
                        os.remove(path)
                        removed.append(path)
                    except OSError:
                        pass
        return removed

    # ── save ─────────────────────────────────────────────────────────────

    def plan_operation(self, loaded_path, layers, name):
        """Decide what an explicit Save means for the currently loaded prompt.

        A changed name is always a Save As -- a rename is never inferred -- and
        only a changed folder with an unchanged name is a move.
        """
        if not loaded_path or not os.path.exists(loaded_path):
            return "new_save"
        loaded_name = os.path.splitext(os.path.basename(loaded_path))[0]
        if loaded_name != name:
            return "save_as"
        loaded_dir = os.path.abspath(os.path.dirname(loaded_path))
        target_dir = server_paths.resolve_prompt_dir(self.user_root, layers)
        if loaded_dir != os.path.abspath(target_dir):
            return "move"
        return "update"

    def save(self, model_family, content_rating, sections, negative_prompt, memo,
             layers, name, loaded_path=None, warnings=None, delimiter=", "):
        """Perform an explicit Save. Order is fixed: validate names and the
        document, refuse a duplicate basename, write the JSON atomically, and
        only then move when the folder changed."""
        name = server_paths.validate_prompt_name(name)
        layers = tuple(layers)
        target_dir = server_paths.resolve_prompt_dir(self.user_root, layers)
        target_path = os.path.join(target_dir, f"{name}.json")

        document = build_document(model_family, content_rating, sections,
                                  negative_prompt, memo, delimiter)
        validation = validate_v2(document, self.families())
        if not validation.accepted:
            raise StoreError(validation.error_kind, validation.error_field)

        operation = self.plan_operation(loaded_path, layers, name)
        exclude = loaded_path if operation in ("update", "move") else None
        conflict = self.find_basename_conflict(name, exclude_path=exclude)
        if conflict:
            raise StoreError("duplicate_basename", conflict)

        if operation == "move":
            # The document is updated in place first; only a successful update
            # is allowed to move. A failed move then leaves the updated file in
            # its original folder rather than losing it.
            self.write_json_atomic(loaded_path, document, expect_existing=True)
            self._move(loaded_path, target_path)
            final_path = target_path
        elif operation == "update":
            self.write_json_atomic(loaded_path, document, expect_existing=True)
            final_path = loaded_path
        else:
            self.write_json_atomic(target_path, document, expect_existing=False)
            final_path = target_path

        return SaveResult(
            operation=operation,
            path=final_path,
            relative_path=self.relative_path(final_path),
            warnings=warnings or [],
            sections=sections,
        )

    def _move(self, source_path, target_path):
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        self.hooks.call("before_move", source_path, target_path)
        # Checked once, immediately before the move. Global basename uniqueness
        # normally rules this out, so an existing target means something
        # appeared concurrently: stop instead of overwriting it, and never fall
        # back to another name.
        if os.path.exists(target_path):
            raise StoreError("move_target_exists", self.relative_path(target_path))
        self.hooks.call("on_move", source_path, target_path)
        os.rename(source_path, target_path)

    # ── delete ───────────────────────────────────────────────────────────

    def delete_prompt(self, path):
        """Delete a prompt and every same-basename thumbnail."""
        if not os.path.exists(path):
            raise StoreError("prompt_not_found", path)
        basename = os.path.splitext(os.path.basename(path))[0]
        os.remove(path)
        return self.delete_thumbnails(basename)

    # ── thumbnails ───────────────────────────────────────────────────────

    def thumbnail_paths(self, basename):
        """Every supported thumbnail sharing this basename, in extension order.
        Both the basename and the extension compare case-insensitively."""
        if not os.path.isdir(self.thumbnails_root):
            return []
        target = basename.lower()
        found = []
        for name in sorted(os.listdir(self.thumbnails_root)):
            stem, ext = os.path.splitext(name)
            if stem.lower() != target:
                continue
            if ext.lower() not in server_paths.SUPPORTED_THUMBNAIL_EXTENSIONS:
                continue
            found.append(os.path.join(self.thumbnails_root, name))
        return found

    def find_thumbnail(self, basename):
        paths = self.thumbnail_paths(basename)
        return os.path.basename(paths[0]) if paths else None

    def thumbnail_upload_temp_path(self, source_filename):
        """Validate the extension and return where the upload should be
        streamed. Called before any byte is read so that an unsupported
        extension costs nothing.

        Each call reserves a new temporary file: the caller
        owns it and must commit or discard it, and no other upload uses it.
        The prompt name is not part of it, so the upload can be streamed
        before the name has arrived."""
        ext = server_paths.validate_thumbnail_extension(source_filename)
        os.makedirs(self.thumbnails_root, exist_ok=True)
        return ext, thumbnail_guard.reserve_temp_path(self.thumbnails_root)

    def commit_thumbnail(self, basename, ext, temp_path, open_image=None):
        """Verify a streamed upload and put it in place atomically.

        The file is already on disk under a temporary name
        and bounded in size by the streaming step. Here it is parsed, checked
        against the extension and the pixel cap, decoded to catch truncation,
        and only then replaced into the formal path. Any rejection removes the
        temporary file and leaves every previous thumbnail untouched.
        """
        try:
            thumbnail_guard.verify_image(temp_path, ext, open_image=open_image)
            # 縮小、sRGB変換、metadataの除去。失敗しても既存の
            # thumbnailには触れない（置き換えはこの後でだけ起こる）
            thumbnail_guard.normalize_image(temp_path, ext)
        except Exception:
            thumbnail_guard.discard(temp_path)
            raise
        return self._replace_thumbnail(basename, ext, temp_path)

    def save_thumbnail(self, basename, source_filename, read_bytes):
        """Byte-level store operation for callers that already hold the image
        in memory.

        The extension is validated before anything is read, the size cap still
        applies, and the file lands through the same atomic replace, so a
        failure keeps every previous thumbnail. Format verification belongs to
        the streamed upload path (`commit_thumbnail`); no HTTP route reaches
        this method.
        """
        ext, temp_path = self.thumbnail_upload_temp_path(source_filename)
        try:
            data = read_bytes()
            if len(data) > thumbnail_guard.MAX_FILE_BYTES:
                raise thumbnail_guard.ThumbnailRejected(
                    "thumbnail_too_large", thumbnail_guard.MAX_FILE_BYTES)
            with open(temp_path, "wb") as f:
                f.write(data)
        except Exception:
            thumbnail_guard.discard(temp_path)
            raise
        return self._replace_thumbnail(basename, ext, temp_path)

    def _replace_thumbnail(self, basename, ext, temp_path):
        """Put a verified temporary file in place and drop the older images
        sharing the basename. The replace is the only moment the formal path
        changes; every failure before it leaves the directory as it was."""
        target_path = os.path.join(self.thumbnails_root, f"{basename}{ext}")
        previous = self.thumbnail_paths(basename)

        try:
            os.replace(temp_path, target_path)
            self.hooks.call("after_thumbnail_write", target_path)
        except Exception:
            # The formal target still holds whatever it held before: a failed
            # replace is not a partial write.
            thumbnail_guard.discard(temp_path)
            raise

        for path in previous:
            if os.path.abspath(path) == os.path.abspath(target_path):
                continue
            try:
                os.remove(path)
            except OSError:
                pass
        return os.path.basename(target_path)

    def delete_thumbnails(self, basename):
        return self.delete_thumbnails_reporting(basename)["removed"]

    def delete_thumbnails_reporting(self, basename):
        """Delete every same-basename thumbnail and say what could not go.

        Files that were removed stay removed (no restore fallback). The names
        are file names only, never paths, so they are safe to hand to the UI.
        """
        removed, failed = [], []
        for path in self.thumbnail_paths(basename):
            try:
                os.remove(path)
                removed.append(os.path.basename(path))
            except OSError:
                failed.append(os.path.basename(path))
        return {"removed": removed, "failed": failed}

    # ── folder creation from the window ──────────────────────────────────

    def create_folder(self, layers):
        """Create the (possibly empty) folder for `layers` so it survives a
        reload. An existing folder with the exact same spelling is accepted as
        is.

        A sibling whose name differs only in letter case is refused with its
        name as the detail. Windows and macOS would treat it as the same
        folder while the window keeps the typed spelling, and on a
        case-sensitive system it would become a second folder that collides
        when the prompts folder is synced to Windows or macOS. The comparison
        is done here instead of by the filesystem so the result is the same on
        every system. Only siblings are compared: the same name under another
        parent is a different place everywhere.
        """
        target = server_paths.resolve_prompt_dir(self.user_root, layers)
        parent = self.prompts_root
        for layer in layers:
            if os.path.isdir(parent):
                siblings = [n for n in os.listdir(parent) if os.path.isdir(os.path.join(parent, n))]
                if layer not in siblings:
                    for name in sorted(siblings):
                        if name.lower() == layer.lower():
                            raise StoreError("folder_name_case_conflict", name)
            parent = os.path.join(parent, layer)
        os.makedirs(target, exist_ok=True)

    # ── folder listing for the UI ────────────────────────────────────────

    def list_folders_and_prompts(self):
        folders = []
        prompts = {}
        for path in self.iter_prompt_paths():
            rel_dir = os.path.dirname(self.relative_path(path))
            prompts.setdefault(rel_dir, []).append(
                os.path.splitext(os.path.basename(path))[0])
        if os.path.isdir(self.prompts_root):
            for root, dirs, _ in os.walk(self.prompts_root):
                if root == self.prompts_root and server_paths.THUMBNAIL_DIR_NAME in dirs:
                    dirs.remove(server_paths.THUMBNAIL_DIR_NAME)
                rel = self.relative_path(root)
                if rel != ".":
                    folders.append(rel)
        if server_paths.DEFAULT_FOLDER_LAYER_1 not in folders:
            folders.append(server_paths.DEFAULT_FOLDER_LAYER_1)
            prompts.setdefault(server_paths.DEFAULT_FOLDER_LAYER_1, [])
        for names in prompts.values():
            names.sort()
        folders.sort()
        return folders, prompts
