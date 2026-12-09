"""Upload validation shared by every view that accepts a file.

Keeps the rules in one place: max size from ``MAX_UPLOAD_SIZE_MB`` and an
extension allow-list from settings, plus a basic content sniff so a renamed
.exe is not stored as a product photo.
"""
from __future__ import annotations

import os

from django.conf import settings

MAX_BYTES = int(getattr(settings, "MAX_UPLOAD_SIZE_MB", 5)) * 1024 * 1024

_IMAGE_MAGIC = (
    b"\xff\xd8\xff",      # JPEG
    b"\x89PNG\r\n",       # PNG
    b"RIFF",              # WEBP (RIFF....WEBP)
    b"GIF87a",
    b"GIF89a",
)


def extension_of(upload) -> str:
    name = getattr(upload, "name", "") or ""
    return os.path.splitext(name)[1].lower().lstrip(".")


def validate_upload(upload, *, kind: str = "image") -> str | None:
    """Return an error message, or None when the upload is acceptable."""
    if upload is None:
        return None
    if getattr(upload, "size", 0) > MAX_BYTES:
        return f"File is too large (max {MAX_BYTES // (1024 * 1024)} MB)."

    ext = extension_of(upload)
    allowed = (
        getattr(settings, "ALLOWED_IMAGE_EXTENSIONS", [])
        if kind == "image"
        else getattr(settings, "ALLOWED_DOCUMENT_EXTENSIONS", [])
    )
    if ext not in [a.lower() for a in allowed]:
        return f"Only {', '.join(allowed)} files are accepted."

    if kind == "image" and ext in {"jpg", "jpeg", "png", "webp", "gif"}:
        head = upload.read(16)
        upload.seek(0)
        if not any(head.startswith(magic) for magic in _IMAGE_MAGIC):
            return "That file does not look like an image."
        if ext == "webp" and head[8:12] != b"WEBP":
            return "That file does not look like a WEBP image."
    return None
