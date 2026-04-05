import os
import logging
import uuid
from pathlib import Path
from typing import Optional

import cloudinary
import cloudinary.uploader
from fastapi import UploadFile, HTTPException, status

from app.config import settings

logger = logging.getLogger(__name__)

# Configure Cloudinary
if settings.cloudinary_configured:
    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME,
api_key=settings.CLOUDINARY_API_KEY,
api_secret=settings.CLOUDINARY_API_SECRET
    )
    logger.info("Cloudinary configured successfully")
else:
    logger.info("Cloudinary not configured – using local file storage")

# Local upload directory
UPLOAD_DIR = Path("uploads").resolve()
UPLOAD_DIR.mkdir(exist_ok=True)

# Allowed MIME types
_MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def _validate_image(file: UploadFile) -> str:
    content_type = (file.content_type or "").lower()

    if content_type not in settings.ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid image type '{content_type}'"
        )

    return _MIME_TO_EXT.get(content_type, "jpg")


async def upload_image(file: UploadFile, folder: str = "listings") -> Optional[str]:
    if not file:
        return None

    ext = _validate_image(file)

    content = await file.read()
    file.file.seek(0)  # IMPORTANT

    max_bytes = settings.MAX_IMAGE_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Image too large. Max size = {settings.MAX_IMAGE_SIZE_MB}MB"
        )

    filename = f"{uuid.uuid4().hex}.{ext}"

    # ✅ CLOUDINARY UPLOAD
    if settings.cloudinary_configured:
        try:
            result = cloudinary.uploader.upload(
                content,
                folder=f"apsit_tradehub/{folder}",
                public_id=filename.split('.')[0],
                resource_type="image"
            )
            return result.get("secure_url")
        except Exception as e:
            logger.error("Cloudinary upload failed: %s", e)
            return None

    # 🗂️ LOCAL FALLBACK
    try:
        safe_folder = Path(folder).name
        folder_path = (UPLOAD_DIR / safe_folder).resolve()

        if not str(folder_path).startswith(str(UPLOAD_DIR)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid upload folder"
            )

        folder_path.mkdir(exist_ok=True)

        file_path = folder_path / filename
        with open(file_path, "wb") as f:
            f.write(content)

        return f"/uploads/{safe_folder}/{filename}"

    except Exception as e:
        logger.error("Local upload failed: %s", e)
        return None


def delete_image(image_url: str) -> bool:
    if not image_url:
        return False

    # Cloudinary delete
    if settings.cloudinary_configured and "res.cloudinary.com" in image_url:
        try:
            parts = image_url.split("/")
            public_id = "/".join(parts[-2:]).split(".")[0]
            cloudinary.uploader.destroy(public_id)
            return True
        except Exception as e:
            logger.error("Cloudinary delete failed: %s", e)
            return False

    # Local delete
    try:
        if image_url.startswith("/uploads/"):
            file_path = (UPLOAD_DIR / image_url.split("/uploads/", 1)[1]).resolve()

            if not str(file_path).startswith(str(UPLOAD_DIR)):
                return False

            if file_path.exists():
                os.remove(file_path)
                return True

        return False

    except Exception as e:
        logger.error("Local delete failed: %s", e)
        return False