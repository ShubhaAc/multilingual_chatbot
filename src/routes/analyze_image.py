from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from config import OPENAI_API_KEY, OPENAI_MODEL
from src.models.schema import ImageAnalysisResponse
from src.observability import opik_tracer
from src.services.vision_utils import parse_json_response, to_data_url

router = APIRouter(prefix="/analyze-image", tags=["multimodal"])

UPLOAD_DIR = Path("uploads").resolve()

SYSTEM_PROMPT = """You are a banking support OCR assistant.

Your job is to read visible text from an uploaded banking app image or screenshot.

Return only valid JSON with exactly this key:
- extracted_text

Rules:
1. Read only text that is actually visible in the image.
2. Do not guess hidden details or invent missing words.
3. If some text is unclear, extract only the part you can read confidently.
4. Preserve line breaks where helpful.
5. Output JSON only. Do not add explanations, markdown, or code fences.
"""

USER_PROMPT = """Extract the visible text from this image.
Return valid JSON only.
"""


@lru_cache(maxsize=1)
def get_vision_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=OPENAI_MODEL,
        api_key=OPENAI_API_KEY,
        temperature=0.0,
        max_tokens=80,
    )


def validate_upload_path(saved_path: str) -> Path:
    path = Path(saved_path).resolve()

    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Uploaded file not found.")

    try:
        path.relative_to(UPLOAD_DIR)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid file path.")

    return path


@router.post("", response_model=ImageAnalysisResponse)
async def analyze_image(saved_path: str = Body(..., embed=True)) -> ImageAnalysisResponse:
    image_path = validate_upload_path(saved_path)
    image_data_url = to_data_url(image_path)

    llm = get_vision_llm()

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content=[
                {"type": "text", "text": USER_PROMPT},
                {"type": "image_url", "image_url": {"url": image_data_url, "detail": "low"}},
            ]
        ),
    ]

    response = await llm.ainvoke(
        messages,
        config={
            "callbacks": [opik_tracer],
            "run_name": "analyze_image",
            "metadata": {
                "feature": "multimodal_image_text_extraction",
                "file_path": str(image_path),
            },
            "tags": ["multimodal", "vision", "ocr"],
        },
    )

    raw_content = response.content if isinstance(response.content, str) else str(response.content)
    parsed = parse_json_response(raw_content)
    if not parsed:
        raise HTTPException(status_code=500, detail="Model did not return valid JSON.")

    usage = getattr(response, "usage_metadata", None) or response.response_metadata.get("token_usage", {})
    print("IMAGE ANALYSIS USAGE:", usage)

    return ImageAnalysisResponse(
        extracted_text=parsed.get("extracted_text", "").strip(),
    )