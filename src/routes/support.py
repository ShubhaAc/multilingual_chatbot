from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from src.models.schema import SupportResponse
from src.nodes.language_node import detect_language_and_translate
from src.routes.upload import ALLOWED_IMAGE_EXTENSIONS, ALLOWED_IMAGE_TYPES, UPLOAD_DIR
from src.services.classification import classify_and_resolve
from src.services.hybrid_search import get_candidates
from src.services.ocr_pipeline import run_ocr_pipeline
from src.services.reranker import score_candidates
from src.services.text_preprocessing import merge_normalized_sources, normalize_text as normalize_user_text

router = APIRouter(prefix="/support", tags=["support"])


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


@router.post("", response_model=SupportResponse)
async def support(
    message: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
) -> SupportResponse:
    if not message and not file:
        raise HTTPException(status_code=400, detail="Provide a message, an image, or both.")

    saved_path: Path | None = None
    ocr_normalized = ""
    ocr_raw = ""
    ocr_engine: str | None = None

    if file is not None:
        saved_path = await _save_upload(file)
        ocr_result = run_ocr_pipeline(saved_path)
        ocr_raw = ocr_result["raw_text"]
        ocr_normalized = ocr_result["normalized_text"]
        ocr_engine = ocr_result["ocr_engine"]

    user_normalized = normalize_user_text(message) if message else ""
    combined_normalized = merge_normalized_sources(user_normalized, ocr_normalized)

    #  translate to English before searching (text-only LLM)
    translation_state = await detect_language_and_translate({"user_query": combined_normalized})
    search_query = translation_state["english_search_query"] or combined_normalized

    search_result = get_candidates(search_query)
    ranked_candidates = score_candidates(search_query, search_result)

    resolution = await classify_and_resolve(
        ranked_candidates,
        image_path=saved_path,
        user_text=message,
        ocr_text=ocr_raw or None,
    )

    extracted_text = resolution["llm_extracted_text"] or ocr_raw or message or ""

    return SupportResponse(
        saved_path=str(saved_path) if saved_path else None,
        user_message=message,
        extracted_text=extracted_text,
        normalized_text=combined_normalized,
        ocr_engine=ocr_engine,
        issue_class=resolution["issue_class"],
        response=resolution["response"],
        next_step=resolution["next_step"],
        escalation_required=resolution["escalation_required"],
        confidence_score=resolution["confidence_score"],
        source=resolution["source"],
    )