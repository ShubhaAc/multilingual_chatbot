from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, File, HTTPException, UploadFile
from src.models.schema import UploadResponse
from PIL import Image

router =APIRouter(prefix="/upload", tags = ["upload"])

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok = True)

ALLOWED_IMAGE_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
}

ALLOWED_IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
}

def is_supported_image(file: UploadFile) -> bool:
    content_type = (file.content_type or "").lower()
    if content_type in ALLOWED_IMAGE_TYPES:
        return True

    suffix = Path(file.filename or "").suffix.lower()
    return suffix in ALLOWED_IMAGE_EXTENSIONS


def detect_image_type(image_path: Path) -> str:
    try:
        with Image.open(image_path) as img:
            width, height = img.size

        if width <= 0 or height <= 0:
            return "unknown"

        aspect_ratio = height / width

        # Very rough heuristic for phone screenshots
        if 1.6 <= aspect_ratio <= 2.4:
            return "screenshot"

        return "photo"
    except Exception:
        return "unknown"

@router.post("", response_model=UploadResponse)
async def upload_file(file: UploadFile = File(...)) -> UploadResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided.")

    if not is_supported_image(file):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image type: {file.content_type}",
        )

    file_id = str(uuid4())
    safe_name = file.filename.replace(" ", "_")
    saved_name = f"{file_id}_{safe_name}"
    saved_path = UPLOAD_DIR / saved_name

    file_bytes = await file.read()
    saved_path.write_bytes(file_bytes)

    image_type = detect_image_type(saved_path)

    return UploadResponse(
        file_id=file_id,
        file_name=file.filename,
        content_type=file.content_type or "",
        saved_path=str(saved_path),
        size_bytes=len(file_bytes),
        image_type=image_type,
    )