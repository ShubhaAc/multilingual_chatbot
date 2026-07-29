import asyncio

from fastapi import APIRouter, Body

from src.models.schema import MultimodalSupportResponse
from src.routes.analyze_image import validate_upload_path
from src.services.classification import classify_and_resolve
from src.services.hybrid_search import get_candidates
from src.services.ocr_pipeline import run_ocr_pipeline
from src.services.reranker import score_candidates
from src.nodes.language_node import detect_language_and_translate

router = APIRouter(prefix="/multimodal-support", tags=["multimodal"])


@router.post("", response_model=MultimodalSupportResponse)
async def multimodal_support(saved_path: str = Body(..., embed=True)) -> MultimodalSupportResponse:
    image_path = validate_upload_path(saved_path)

    ocr_result = await asyncio.to_thread(run_ocr_pipeline, image_path)
    normalized_text = ocr_result["normalized_text"]

    translation_state = await detect_language_and_translate({"user_query": normalized_text})
    search_query = translation_state["english_search_query"] or normalized_text

    search_result = await asyncio.to_thread(get_candidates, search_query)
    ranked_candidates = score_candidates(search_query, search_result)

    resolution = await classify_and_resolve(ranked_candidates, image_path=image_path, ocr_text=ocr_result["raw_text"])

    return MultimodalSupportResponse(
        saved_path=saved_path,
        extracted_text=resolution["llm_extracted_text"] or ocr_result["raw_text"],
        normalized_text=normalized_text,
        ocr_engine=ocr_result["ocr_engine"],
        issue_class=resolution["issue_class"],
        response=resolution["response"],
        next_step=resolution["next_step"],
        escalation_required=resolution["escalation_required"],
        confidence_score=resolution["confidence_score"],
        top_candidate=ranked_candidates[0] if ranked_candidates else None,
        source=resolution["source"],
    )