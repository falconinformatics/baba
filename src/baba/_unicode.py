"""Invisible and look-alike-space characters, defined once for detection and cleaning.

The quality check that reports them and the cleaning operation that removes them
must agree, so both read the patterns from here.
"""

from __future__ import annotations

import re

#: Characters with no visible form that are removed outright: soft hyphen, Arabic
#: letter mark, Mongolian vowel separator, zero-width space/joiners and the
#: left-to-right/right-to-left marks (U+200B-U+200F), bidirectional embedding,
#: override and isolate controls (U+202A-U+202E, U+2066-U+2069, the source of
#: "Trojan Source" tricks), word joiner and invisible operators (U+2060-U+2064),
#: deprecated format controls (U+206A-U+206F), the byte-order mark, interlinear
#: annotation marks, Unicode "tag" characters (U+E0000-U+E007F), and ASCII/C1 control
#: characters other than tab, line feed and carriage return.
INVISIBLE_REMOVED = (
    "\u00ad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff"
    "\ufff9-\ufffb\U000e0000-\U000e007f"
    "\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f"
)
#: Space-like characters replaced by an ordinary space: no-break space, Ogham space,
#: the en/em/thin/hair... spaces (U+2000-U+200A), line and paragraph separators,
#: narrow no-break space, medium mathematical space and ideographic space.
SPACE_LIKE = "\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000"

REMOVED_RE = re.compile(f"[{INVISIBLE_REMOVED}]")
SPACE_LIKE_RE = re.compile(f"[{SPACE_LIKE}]")
#: Anything either of the two patterns above matches.
ANY_INVISIBLE_RE = re.compile(f"[{INVISIBLE_REMOVED}{SPACE_LIKE}]")


def normalize_invisible(text: str) -> str:
    """Remove invisible characters and turn space-like characters into plain spaces."""
    return SPACE_LIKE_RE.sub(" ", REMOVED_RE.sub("", text))
