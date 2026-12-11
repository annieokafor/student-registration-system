import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from config import settings

AVATARS = "avatars"
ASSIGNMENTS = "assignments"

_CHUNK = 64 * 1024
_IMAGE_SIGNATURES = {
    b"\xff\xd8\xff": ".jpg",
    b"\x89PNG\r\n\x1a\n": ".png",
}


def read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read the upload in chunks and stop with 413 as soon as it passes max_bytes.
    Synchronous on purpose: upload routes are plain `def`, so FastAPI runs them in its threadpool."""
    data = bytearray()
    while chunk := upload.file.read(_CHUNK):
        data.extend(chunk)
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File is larger than the {max_bytes // 1024} KB limit",
            )
    if not data:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="File is empty")
    return bytes(data)


def image_extension(data: bytes) -> str:
    """Decide the type from the file's own bytes, not the client's file name or content type."""
    for signature, extension in _IMAGE_SIGNATURES.items():
        if data.startswith(signature):
            return extension
    raise HTTPException(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail="Profile pictures must be JPEG or PNG images",
    )


def ensure_pdf(data: bytes) -> None:
    if not data.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Assignments must be PDF files",
        )


def upload_path(folder: str, filename: str) -> Path:
    return settings.upload_dir / folder / filename


def save_upload(folder: str, data: bytes, extension: str) -> str:
    """Save under a random name, so one user can never overwrite another's file. Returns the stored name."""
    directory = settings.upload_dir / folder
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{extension}"
    with open(directory / filename, "xb") as file:  # "x": fail rather than overwrite
        file.write(data)
    return filename


def delete_upload(folder: str, filename: str | None) -> None:
    if filename:
        upload_path(folder, filename).unlink(missing_ok=True)
