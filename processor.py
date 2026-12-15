from __future__ import annotations

from pathlib import Path
import re

_METADATA_GROUP = re.compile(r"\s*(?:\([^()]*\)|\[[^\[\]]*\])")
_TRAILING_SEPARATOR = re.compile(r"[\s~\-–—]+$")


def generate_title(filename: str | Path) -> str:
    """Return a clean display title without changing the source filename."""
    name = Path(filename).name
    title = Path(name).stem
    previous = None
    while title != previous:
        previous = title
        title = _METADATA_GROUP.sub(" ", title)
    title = _TRAILING_SEPARATOR.sub("", title)
    return " ".join(title.split())