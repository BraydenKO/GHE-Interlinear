"""Project-wide policies for displaying imported English translations."""

from __future__ import annotations

import re


DIVINE_NAME_RE = re.compile(r"\bYahweh\b", re.IGNORECASE)


def apply_translation_policy(text: str) -> str:
    """Apply religious display conventions to imported English text."""
    return DIVINE_NAME_RE.sub("YKVK", text)
