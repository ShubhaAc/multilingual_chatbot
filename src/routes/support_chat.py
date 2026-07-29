import asyncio
import time
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from src.models.schema import ConversationSupportResponse
from src.routes.upload import ALLOWED_IMAGE_EXTENSIONS, ALLOWED_IMAGE_TYPES, UPLOAD_DIR
from src.services.ocr_pipeline import run_ocr_pipeline
from src.services.support_chat_orchestrator import handle_support_chat_turn


router = APIRouter(prefix="/support/chat", tags=["support"])


def _is_supported_image(file: UploadFile) -> bool:
    content_type = (file.content_type or "").lower()
    if content_type in ALLOWED_IMAGE_TYPES:
        return True
    suffix = Path(file.filename or "").suffix.lower()
    return suffix in ALLOWED_IMAGE_EXTENSIONS


async def _save_upload(file: UploadFile) -> Path:
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided.")
    if not _is_supported_image(file):
        raise HTTPException(status_code=400, detail=f"Unsupported image type: {file.content_type}")

    safe_name = file.filename.replace(" ", "_")
    saved_path = UPLOAD_DIR / f"{uuid4()}_{safe_name}"
    saved_path.write_bytes(await file.read())
    return saved_path


@router.post("", response_model=ConversationSupportResponse)
async def support_chat(
    message: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    conversation_id: str | None = Form(default=None),
) -> ConversationSupportResponse:
    if not message and not file:
        raise HTTPException(status_code=400, detail="Provide a message, an image, or both.")

    image_path: Path | None = None
    ocr_raw = ""
    ocr_normalized = ""
    ocr_engine: str | None = None

    if file is not None:
        image_path = await _save_upload(file)
        t0 = time.perf_counter()
        ocr_result = await asyncio.to_thread(run_ocr_pipeline, image_path)
        print(f"OCR took {time.perf_counter() - t0:.2f}s")
        ocr_raw = ocr_result["raw_text"]
        ocr_normalized = ocr_result["normalized_text"]
        ocr_engine = ocr_result["ocr_engine"]

    t1 = time.perf_counter()
    result = await handle_support_chat_turn(
        conversation_id=conversation_id,
        message=message,
        image_path=image_path,
        ocr_raw=ocr_raw,
        ocr_normalized=ocr_normalized,
        ocr_engine=ocr_engine,
    )
    print(f"handle_support_chat_turn took {time.perf_counter() - t1:.2f}s")

    return ConversationSupportResponse(**result)