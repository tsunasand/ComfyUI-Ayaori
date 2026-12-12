"""Random Prompt candidate selection for the Server node.

Random Prompt is a Runtime-only read: it picks one fully validated JSON v2
document from the current user's own prompts tree and uses it as that run's
base positive. It never writes anything, never touches widget or loaded-path
state, and never falls back to anything else -- not even when
there is no valid candidate at all.
"""

import os
import random

from . import server_paths
from .json_schema import validate_v2
from .runtime import build_runtime
from .server_sections import build_positive_text

# Keeps the Random draw from correlating with other nodes seeded from the same
# workflow seed value.
SEED_DECORRELATION_XOR = 0x3C6EF372

OFF = "Off"
ALL_FOLDERS = "All Folders"
LAYER_1 = "Folder layer 1"
LAYER_2 = "Folder layer 2"
LAYER_3 = "Folder layer 3"

# Random_Prompt_rating: `All` takes every rating, the others only prompts saved with that rating.
RATING_ALL = "All"
RATING_CHOICES = [RATING_ALL, "sfw", "nsfw"]


class RandomSelection:
    def __init__(self):
        self.selected_path = None
        self.relative_path = None
        self.document = None
        self.sections = None
        self.negative_prompt = ""
        self.invalid_candidates = []   # [(relative_path, reason)]
        # Valid but saved for another model family. Counted apart from the
        # broken ones - nothing is wrong with these files, they are just not for this run.
        self.family_mismatch_candidates = []   # [relative_path]
        # Valid and for this family, but saved with another rating than the one asked for.
        self.rating_mismatch_candidates = []   # [relative_path]
        self.valid_candidate_count = 0
        self.warning_kind = None

    @property
    def invalid_candidate_count(self):
        return len(self.invalid_candidates)


def _scope_directories(store, mode, layers):
    """Return the candidate directories to try, in fallback order.

    Only `Folder layer 3` falls back, and only to its own parent layers; every
    other mode stays inside the scope the human selected.
    """
    root = store.prompts_root
    l1 = layers[0] if len(layers) > 0 else server_paths.DEFAULT_FOLDER_LAYER_1
    l2 = layers[1] if len(layers) > 1 else ""
    l3 = layers[2] if len(layers) > 2 else ""

    if mode == ALL_FOLDERS:
        return [root]
    if mode == LAYER_1:
        return [os.path.join(root, l1)]
    if mode == LAYER_2:
        parts = [root, l1] + ([l2] if l2 else [])
        return [os.path.join(*parts)]
    if mode == LAYER_3:
        chain = []
        parts = [root, l1] + ([l2] if l2 else []) + ([l3] if l3 else [])
        chain.append(os.path.join(*parts))
        if l3:
            parent = [root, l1] + ([l2] if l2 else [])
            chain.append(os.path.join(*parent))
        if l2:
            chain.append(os.path.join(root, l1))
        # Preserve order while dropping the duplicates an empty layer creates.
        seen = set()
        ordered = []
        for path in chain:
            key = os.path.abspath(path)
            if key not in seen:
                seen.add(key)
                ordered.append(path)
        return ordered
    return []


def _candidates_in(store, directory):
    directory = os.path.abspath(directory)
    return [p for p in store.iter_prompt_paths()
            if os.path.abspath(p) == directory
            or os.path.abspath(p).startswith(directory + os.sep)]


def _unusable_reason(document, sections):
    """Why a schema-valid candidate still cannot drive a run, or None.

    A prompt may be saved with a warning while it is still being written (no
    formal sections, or a structural error such as an orphan costume). Picking
    one at random would only stop the Server, so it is excluded here the same
    way a broken file is, with the reason reported alongside it.
    """
    if not sections:
        return "empty_sections"
    check = build_runtime(build_positive_text(sections),
                          model_family=document.get("model_family"))
    if check.blocked:
        return check.error_kind
    if not check.sections:
        return "empty_sections"
    return None


def select(store, mode, layers, seed, model_family=None, content_rating=RATING_ALL):
    """Choose one validated candidate deterministically.

    Candidates are ordered by canonical relative path and validated with the
    complete v2 validator before selection, so a malformed, unreadable or
    non-v2 file can never become the run's prompt. A valid file with no formal
    sections or with a Runtime structural error is excluded too. The same
    candidate set and seed always select the same relative path.

    With `model_family`, a valid candidate saved for a different family is
    excluded as well and reported in `family_mismatch_candidates`. With a
    `content_rating` other than `All`, a candidate saved with another rating is
    excluded and reported in `rating_mismatch_candidates`; one already excluded
    for its family is counted there only.
    """
    selection = RandomSelection()
    if mode == OFF:
        return selection

    # Families are compared through the registry, so a prompt saved under a
    # former name (an alias) is a candidate for the renamed family.
    from .model_family import find_family
    families = store.families()
    wanted = find_family(families, model_family) if model_family is not None else None

    for directory in _scope_directories(store, mode, layers):
        valid = []
        invalid = []
        mismatched = []
        rating_mismatched = []
        for path in _candidates_in(store, directory):
            rel = store.relative_path(path)
            try:
                document = store.read_document(path)
            except (OSError, ValueError) as exc:
                invalid.append((rel, type(exc).__name__))
                continue
            result = validate_v2(document, families)
            if not result.accepted:
                invalid.append((rel, result.error_kind))
                continue
            if model_family is not None and find_family(families, document.get("model_family")) is not wanted:
                mismatched.append(rel)
                continue
            if content_rating != RATING_ALL and document.get("content_rating") != content_rating:
                rating_mismatched.append(rel)
                continue
            reason = _unusable_reason(
                document, {name: value["text"] for name, value in result.sections.items()})
            if reason:
                invalid.append((rel, reason))
                continue
            valid.append((rel, path, document, result))

        if not valid:
            # A scope with only broken candidates still reports them, then the
            # fallback chain continues.
            selection.invalid_candidates = invalid
            selection.family_mismatch_candidates = mismatched
            selection.rating_mismatch_candidates = rating_mismatched
            continue

        selection.invalid_candidates = invalid
        selection.family_mismatch_candidates = mismatched
        selection.rating_mismatch_candidates = rating_mismatched
        selection.valid_candidate_count = len(valid)
        rng = random.Random(seed ^ SEED_DECORRELATION_XOR)
        rel, path, document, result = rng.choice(valid)
        selection.selected_path = path
        selection.relative_path = rel
        selection.document = document
        selection.sections = {name: value["text"] for name, value in result.sections.items()}
        selection.negative_prompt = document.get("negative_prompt", "")
        return selection

    selection.warning_kind = "no_valid_random_prompt"
    return selection
