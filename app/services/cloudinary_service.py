import os
import uuid
from typing import Union
from fastapi import UploadFile
import cloudinary
import cloudinary.uploader


def _credentials() -> dict:
    """The documented names win; the older short names still work.

    .env.example has always listed CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY and
    CLOUDINARY_API_SECRET while this module read CLOUD_NAME, API_KEY and
    API_SECRET, so an upload would fail in production with no clue why. One set
    is read here, with the legacy names as a fallback for older deployments.
    """
    return {
        "cloud_name": os.getenv("CLOUDINARY_CLOUD_NAME") or os.getenv("CLOUD_NAME"),
        "api_key": os.getenv("CLOUDINARY_API_KEY") or os.getenv("API_KEY"),
        "api_secret": os.getenv("CLOUDINARY_API_SECRET") or os.getenv("API_SECRET"),
    }

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/jpg"}


def looks_like_image(data: bytes) -> bool:
    """Check the bytes, not the name the client gave the file."""
    if len(data) < 12:
        return False
    if data.startswith(b"\xff\xd8\xff"):
        return True
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False
ADMIN_MAX_SIZE = 5 * 1024 * 1024  # 5MB
USER_MAX_SIZE = 2 * 1024 * 1024   # 2MB

def new_public_id() -> str:
    """A name nothing else will take.

    This used to be the second the upload happened in, which two uploads in the
    same second share: Cloudinary overwrites on a repeated public id, so a
    customer's photo could land on top of a product photo. The id is random now,
    so no two uploads can name the same file.
    """
    return f"greenify-{uuid.uuid4().hex}"


def upload_image(file: Union[bytes, UploadFile], is_admin: bool = False) -> dict:
    cloudinary.config(**_credentials())

    max_size = ADMIN_MAX_SIZE if is_admin else USER_MAX_SIZE

    # More robust check for UploadFile
    if hasattr(file, "file") and hasattr(file, "content_type"):
        if file.content_type not in ALLOWED_IMAGE_TYPES:
            raise ValueError(f"Invalid file type. Allowed types: image/jpeg, image/png, image/jpg")
        
        file_bytes = file.file.read()
        file.file.seek(0)
    else:
        file_bytes = file

    # Ensure file_bytes is a bytes-like object that has len()
    if not isinstance(file_bytes, (bytes, bytearray)):
        raise ValueError(f"Invalid file data. Expected bytes, got {type(file_bytes).__name__}")

    if not looks_like_image(file_bytes):
        raise ValueError("That file is not an image.")

    if len(file_bytes) > max_size:
        allowed_mb = max_size // (1024 * 1024)
        raise ValueError(f"File size exceeds limit of {allowed_mb}MB")

    public_id = new_public_id()

    try:
        result = cloudinary.uploader.upload(
            file_bytes,
            folder="greenify/products",
            public_id=public_id,
            format="webp",
            transformation=[
                {"width": 800, "crop": "limit"},
                {"quality": 70}
            ]
        )
        return {
            "url": result.get("secure_url"),
            "public_id": result.get("public_id")
        }
    except Exception as e:
        raise RuntimeError(f"Cloudinary upload failed: {str(e)}")

def delete_image(public_id: str) -> None:
    cloudinary.config(**_credentials())
    try:
        cloudinary.uploader.destroy(public_id)
    except Exception:
        pass
