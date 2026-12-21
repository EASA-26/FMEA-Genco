"""Upload checks shared by the server and the browser edition, moved unchanged from upload.py (browser-edition design spec 4.1)."""
from __future__ import annotations

from collections.abc import Iterable

def wrong_type_message(extensions: Iterable[str]) -> str:
    listed = " or ".join(extensions)
    return f"Please upload an Excel workbook ({listed})."


def too_large_message(max_bytes: int) -> str:
    megabytes = max_bytes / (1024 * 1024)
    size = f"{megabytes:g} MB" if megabytes >= 1 else f"{max_bytes // 1024} KB"
    return f"The file is larger than {size}. Please upload a smaller workbook."


MSG_NO_FILE = "No file was received. Please choose an Excel workbook and try again."
MSG_INCOMPLETE = "The upload did not finish. Please try again."


def clean_filename(raw: str) -> str:
    """Just the file name: no folders, control characters or surrounding spaces."""
    name = raw.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if ord(ch) >= 32 and ord(ch) != 127)
    return name.strip()[:255]


def has_accepted_extension(filename: str, extensions: Iterable[str]) -> bool:
    lowered = filename.lower()
    return any(lowered.endswith(ext.lower()) and len(lowered) > len(ext) for ext in extensions)
