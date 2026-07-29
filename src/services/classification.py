from pathlib import Path

from src.services.business_rules import apply_priority_reranking
from src.services.confidence import evaluate_confidence
from src.services.llm_fallback_classifier import classify_via_llm_fallback
from src.services.response_lookup import lookup_response_by_issue_class

LLM_FALLBACK_ENABLED = True


async def resolve_issue_class(
    ranked_candidates: list[dict],
    image_path: str | Path | None = None,
    user_text: str | None = None,
    ocr_text: str | None = None,
) -> dict:
    ranked_candidates = apply_priority_reranking(ranked_candidates)
    confidence = evaluate_confidence(ranked_candidates)
    top = confidence["top_candidate"]

    if confidence["decision"] == "high_confidence":
        return {
            "issue_class": top["issue_class"],
            "confidence_score": top["combined_score"],
            "source": "hybrid_search",
            "llm_extracted_text": None,
        }

    if not LLM_FALLBACK_ENABLED:
        return {
            "issue_class": None,
            "confidence_score": top["combined_score"] if top else 0.0,
            "source": "llm_fallback_disabled_for_testing",
            "llm_extracted_text": None,
        }

    # --- LLM fallback (disabled for testing via LLM_FALLBACK_ENABLED above) 
    fallback = await classify_via_llm_fallback(
        image_path=image_path,
        user_text=user_text,
        ocr_text=ocr_text,
        candidates=ranked_candidates,
    )

    return {
        "issue_class": fallback["issue_class"],
        "confidence_score": top["combined_score"] if top else 0.0,
        "source": "llm_fallback",
        "llm_extracted_text": fallback["extracted_text"],
    }


async def classify_and_resolve(
    ranked_candidates: list[dict],
    image_path: str | Path | None = None,
    user_text: str | None = None,
    ocr_text: str | None = None,
) -> dict:
    classification = await resolve_issue_class(
        ranked_candidates,
        image_path=image_path,
        user_text=user_text,
        ocr_text=ocr_text,
    )

    if classification["source"] == "llm_fallback_disabled_for_testing":
        return {
            "issue_class": "llm_fallback_disabled_for_testing",
            "response": (
                "Hybrid search confidence was too low to resolve this automatically, "
                "and LLM fallback is currently disabled for PaddleOCR testing."
            ),
            "next_step": (
                "Set LLM_FALLBACK_ENABLED = True in src/services/classification.py "
                "to re-enable LLM fallback once OCR quality is confirmed."
            ),
            "escalation_required": False,
            "priority": 999,
            "confidence_score": classification["confidence_score"],
            "source": classification["source"],
            "llm_extracted_text": None,
        }

    grounded = lookup_response_by_issue_class(classification["issue_class"])

    return {
        **grounded,
        "confidence_score": classification["confidence_score"],
        "source": classification["source"],
        "llm_extracted_text": classification["llm_extracted_text"],
    }