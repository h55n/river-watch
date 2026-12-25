"""
safe_paths.py — one guard for every identifier that becomes a file name.

Segment ids and card ids end up inside data/ (`baseline_<segment>.json`,
`case_files/<card_id>/evidence_card.json`). A value carrying a path separator,
or "." / "..", would place the write outside that directory, so every on-disk
name is checked here first.
"""

from __future__ import annotations


def safe_component(value: str, kind: str = "identifier") -> str:
    """Return value if it is usable as a single path component, else raise."""
    text = str(value if value is not None else "").strip()
    if (
        not text
        or text in (".", "..")
        or "/" in text
        or "\\" in text
        or "\x00" in text
    ):
        raise ValueError(f"unsafe {kind} for a file name: {value!r}")
    return text
