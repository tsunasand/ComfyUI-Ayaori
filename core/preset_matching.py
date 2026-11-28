"""Preset pattern compilation and matching, shared by both call sites.

`presets.json` maps a regular expression to a stored profile.
Two places walked that map inside a single `try`, so one `re.error` abandoned
the whole loop and every pattern after the broken one stopped being evaluated.
The only signal was a DEBUG print, which is not where anyone looks when a
profile silently stops loading.

This is an accident, not an attack: model names contain `(` and `[`, and typing
one into the pattern field produces an invalid expression. `save_preset` never
compiled what it stored, so the UI led straight to it.

Three rules follow:

* a pattern that will not compile is refused at Save, before it can be stored
* at Load each pattern is isolated, so a broken one costs only itself
* the client is told HOW MANY patterns were skipped and nothing else. The
  pattern text and any internal path stay out of the response and the log,
  because both are attacker- or accident-supplied content that a UI would
  render.

Compiling is not a ReDoS defence and is not meant to be: a pattern can compile
and still backtrack catastrophically. That is an accepted risk and a separate
problem.
"""

import re


class PresetPatternError(Exception):
    def __init__(self, kind, detail=None):
        super().__init__(kind if detail is None else f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail


def compile_pattern(pattern):
    """Compile one stored pattern, or raise `PresetPatternError`."""
    try:
        return re.compile(pattern, re.IGNORECASE)
    except (re.error, TypeError, ValueError, RecursionError) as exc:
        raise PresetPatternError("invalid_preset_pattern", str(exc))


def validate_pattern_for_save(pattern):
    """Refuse a pattern that cannot be compiled, before it reaches the store."""
    if not pattern:
        raise PresetPatternError("empty_preset_pattern")
    compile_pattern(pattern)
    return pattern


class MatchResult(object):
    """`pattern` and `data` are None when nothing matched. `skipped` counts the
    patterns that could not be compiled; it is a number, deliberately without
    the offending text."""

    def __init__(self, pattern=None, data=None, skipped=0, matched_against=None):
        self.pattern = pattern
        self.data = data
        self.skipped = skipped
        self.matched_against = matched_against

    @property
    def found(self):
        return self.pattern is not None


def match_presets(presets, candidates):
    """Return the first preset whose pattern matches any of `candidates`.

    Iteration order is the stored order, and each pattern is isolated: a
    pattern that will not compile is counted and skipped, and the ones after it
    are still evaluated.
    """
    skipped = 0
    values = [c for c in (candidates or []) if c]

    for pattern, data in (presets or {}).items():
        try:
            compiled = compile_pattern(pattern)
        except PresetPatternError:
            skipped += 1
            continue
        for value in values:
            if compiled.search(value):
                return MatchResult(pattern=pattern, data=data, skipped=skipped,
                                   matched_against=value)
    return MatchResult(skipped=skipped)
