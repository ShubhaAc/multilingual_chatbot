from pathlib import Path

from src.services.image_preprocessing import preprocess_for_ocr
from src.services.ocr_extraction import extract_and_normalize


def run_ocr_pipeline(image_path: str | Path) -> dict:
    preprocessed_image = preprocess_for_ocr(image_path)
    result = extract_and_normalize(preprocessed_image)

    return {
        "image_path": str(image_path),
        "raw_text": result["raw_text"],
        "normalized_text": result["normalized_text"],
        "ocr_engine": result["ocr_engine"],
    }