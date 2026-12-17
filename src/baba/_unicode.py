"""Invisible and look-alike-space characters, defined once for detection and cleaning.

The quality check that reports them and the cleaning operation that removes them
must agree, so both read the patterns from here.
"""

from __future__ import annotations

import re

#: Characters with no visible form that are removed outright: soft hyphen, Arabic
#: letter mark, Mongolian vowel separator, zero-width space (U+200B) and the
#: left-to-right/right-to-left marks (U+200E, U+200F), bidirectional embedding,
#: override and isolate controls (U+202A-U+202E, U+2066-U+2069, the source of
#: "Trojan Source" tricks), word joiner and invisible operators (U+2060-U+2064),
#: deprecated format controls (U+206A-U+206F), the byte-order mark, interlinear
#: annotation marks, Unicode "tag" characters (U+E0000-U+E007F), and ASCII/C1 control
#: characters other than tab, line feed and carriage return.
#:
#: Kept on purpose: the zero-width non-joiner and joiner (U+200C, U+200D), which are
#: part of the spelling of Persian, Arabic and Indic words and join emoji sequences
#: (for example the family emoji), and tag characters that complete a subdivision
#: flag emoji (black flag U+1F3F4, tags, cancel tag U+E007F).
INVISIBLE_REMOVED = (
    "\u00ad\u061c\u180e\u200b\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff"
    "\ufff9-\ufffb\U000e0000-\U000e007f"
    "\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f"
)
#: Space-like characters replaced by an ordinary space: no-break space, Ogham space,
#: the en/em/thin/hair... spaces (U+2000-U+200A), line and paragraph separators,
#: narrow no-break space, medium mathematical space and ideographic space.
SPACE_LIKE = "\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000"

#: A complete subdivision flag emoji such as England's; its tag characters are kept.
_TAG_FLAG = "\U0001f3f4[\U000e0020-\U000e007e]+\U000e007f"
#: Group 1 matches a flag emoji to keep; otherwise a single character to remove.
REMOVED_RE = re.compile(f"({_TAG_FLAG})|[{INVISIBLE_REMOVED}]")
SPACE_LIKE_RE = re.compile(f"[{SPACE_LIKE}]")
#: Anything either of the two patterns above matches.
ANY_INVISIBLE_RE = re.compile(f"[{INVISIBLE_REMOVED}{SPACE_LIKE}]")


def normalize_invisible(text: str) -> str:
    """Remove invisible characters and turn space-like characters into plain spaces."""
    return SPACE_LIKE_RE.sub(" ", REMOVED_RE.sub(_keep_flag, text))


def _keep_flag(match: re.Match[str]) -> str:
    return match.group(1) or ""


def has_invisible(text: str) -> bool:
    """True when :func:`normalize_invisible` would change ``text``."""
    return bool(ANY_INVISIBLE_RE.search(text)) and normalize_invisible(text) != text
