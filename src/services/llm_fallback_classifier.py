from functools import lru_cache
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from config import OPENAI_API_KEY, OPENAI_MODEL
from src.observability import opik_tracer
from src.services.issue_resolution import ISSUE_CLASSES
from src.services.vision_utils import parse_json_response, to_downscaled_data_url

SYSTEM_PROMPT = f"""You are a banking error classification assistant.

You may receive a screenshot of a mobile banking app error, a user's written
description of the issue, OCR-extracted text, and a shortlist of candidate
issue classes suggested by a retrieval system, in any combination. Do exactly
two things:
1. Extract/summarize the visible or described error text.
2. Classify the issue into exactly one of these classes: {sorted(ISSUE_CLASSES)}

Rules:
- Use the full screen context (title, surrounding fields, UI elements) visible
  in the image, not just the error dialog text alone, to judge what business
  action the error relates to (e.g. login, transfer, verification).
- The candidate list is a hint from a separate retrieval system, not ground
  truth. Prefer it when it fits, but override it if the image or text clearly
  point to a different, more specific class.
- Do NOT write a resolution, advice, or next steps. That is handled elsewhere.
- Do NOT invent details not visible in the image or stated by the user.
- If no class fits confidently, use "unknown_error".
- Output valid JSON only, with exactly these keys: extracted_text, issue_class.
"""


@lru_cache(maxsize=1)
def get_fallback_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=OPENAI_MODEL,
        api_key=OPENAI_API_KEY,
        temperature=0.0,
        max_tokens=150,
    )


def _parse_response(raw_content: str) -> dict:
    parsed = parse_json_response(raw_content)

    extracted_text = (parsed.get("extracted_text") or "").strip()
    issue_class = (parsed.get("issue_class") or "unknown_error").strip()

    if issue_class not in ISSUE_CLASSES:
        issue_class = "unknown_error"

    return {
        "extracted_text": extracted_text,
        "issue_class": issue_class,
        "source": "llm_fallback",
    }


def _format_candidates(candidates: list[dict] | None) -> str | None:
    if not candidates:
        return None

    lines = [
        f"- {c['issue_class']} (score={c['combined_score']:.2f}, matched=\"{c['matched_pattern']}\")"
        for c in candidates[:5]
    ]
    return "Candidate issue classes from retrieval (ranked, highest first):\n" + "\n".join(lines)


async def classify_via_llm_fallback(
    image_path: str | Path | None = None,
    user_text: str | None = None,
    ocr_text: str | None = None,
    candidates: list[dict] | None = None,
) -> dict:
    if not image_path and not user_text and not ocr_text:
        raise ValueError("classify_via_llm_fallback requires an image_path, user_text, ocr_text, or a combination.")

    llm = get_fallback_llm()

    content: list[dict] = [
        {"type": "text", "text": "Extract the text and classify the issue. Return valid JSON only."}
    ]

    if user_text:
        content.append({"type": "text", "text": f"User's description of the issue: {user_text}"})

    if ocr_text:
        content.append({"type": "text", "text": f"OCR-extracted text from the screenshot: {ocr_text}"})

    candidate_summary = _format_candidates(candidates)
    if candidate_summary:
        content.append({"type": "text", "text": candidate_summary})

    file_path = Path(image_path) if image_path else None
    if file_path:
        content.append(
            {"type": "image_url", "image_url": {"url": to_downscaled_data_url(file_path), "detail": "low"}}
        )

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=content),
    ]

    response = await llm.ainvoke(
        messages,
        config={
            "callbacks": [opik_tracer],
            "run_name": "llm_fallback_classify",
            "metadata": {
                "feature": "low_confidence_llm_fallback",
                "file_path": str(file_path) if file_path else None,
                "has_user_text": bool(user_text),
                "has_candidates": bool(candidates),
            },
            "tags": ["multimodal", "vision", "fallback-classification"],
        },
    )

    raw_content = response.content if isinstance(response.content, str) else str(response.content)
    return _parse_response(raw_content)