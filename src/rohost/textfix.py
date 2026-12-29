"""Repair mojibake: UTF-8 text that was decoded as cp1252/latin-1.

On Windows, subprocess text mode defaults to the locale encoding
(cp1252), so Copilot's UTF-8 output used to arrive as e.g.
"I couldnâ€™t" instead of "I couldn't". The decode paths now force
UTF-8; this repair is a safety net for text that is already garbled
(from an older build, a tool, or a file). It only touches known
mojibake sequences, so clean text passes through unchanged.
"""
from __future__ import annotations

# Known UTF-8-as-cp1252 sequences -> the intended character.
_KNOWN = {
    "â€™": "’",   # right single quote
    "â€˜": "‘",   # left single quote
    "â€œ": "“",   # left double quote
    "â€\u009d": "”",  # right double quote (cp1252 has no char for 0x9D)
    "â€": "”",
    "â€�": "”",
    "â€“": "–",   # en dash
    "â€”": "—",   # em dash
    "â€¦": "…",   # ellipsis
    "â€¢": "•",   # bullet
    "Â ": " ",    # non-breaking space
    "Â·": "·",
    "Ã©": "é", "Ã¨": "è", "Ã¡": "á", "Ã³": "ó", "Ã­": "í",
    "Ã±": "ñ", "Ã¼": "ü", "Ã¶": "ö", "Ã¤": "ä", "Ã§": "ç",
}

# Characters that almost only appear when UTF-8 was mis-decoded.
_MARKERS = ("â€", "Ã", "Â")


def _marker_count(text: str) -> int:
    return sum(text.count(m) for m in _MARKERS)


def repair_mojibake(text: str) -> str:
    """Return text with known mojibake sequences repaired.

    Clean text (including Hindi/emoji/smart quotes) is unchanged:
    repair only runs when mojibake markers are present, and the
    generic round-trip is accepted only if it strictly reduces them.
    """
    if not text or _marker_count(text) == 0:
        return text
    # Generic path first: re-encode as the mis-decoding, decode UTF-8.
    # This restores everything (Hindi, emoji) in one go when it works.
    def roundtrip(segment: str) -> str:
        for enc in ("cp1252", "latin-1"):
            try:
                candidate = segment.encode(enc).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
            return (candidate if _marker_count(candidate)
                    < _marker_count(segment) else segment)
        return segment

    # Per segment, so one lossy replacement char cannot block the rest.
    text = "�".join(roundtrip(seg) for seg in text.split("�"))
    fixed = text
    for bad, good in _KNOWN.items():
        fixed = fixed.replace(bad, good)
    return fixed
