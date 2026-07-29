import logging
import string
import re
from functools import lru_cache

import numpy as np
from PIL import Image

from config import OCR_LANGS
from src.services.text_preprocessing import (
    normalize_text,
    strip_status_bar_noise,
)

logger = logging.getLogger(__name__)


STATUS_BAR_ANCHOR_ZONE_PERCENT = 0.15
STATUS_BAR_MAX_LINE_LENGTH = 20


_ASCII_ALNUM = set(string.ascii_letters + string.digits)

_ANCHOR_TIME_PATTERN = re.compile(r"\d{1,2}[:.]\d{1,2}")
_ANCHOR_BATTERY_PATTERN = re.compile(r"\d{1,3}\s?%")
_ANCHOR_NETWORK_PATTERN = re.compile(r"4g|5g|lte|wifi|wi-fi|volte|vpn", re.IGNORECASE)
_ANCHOR_SPEED_PATTERN = re.compile(r"\d+(?:\.\d+)?\s?[kmg]?/?s", re.IGNORECASE)


@lru_cache
def get_paddle_ocr(lang: str):
    from paddleocr import PaddleOCR

    return PaddleOCR(
        lang=lang,
        enable_mkldnn=False,  
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        text_rec_score_thresh=0.5,
        text_detection_model_name="PP-OCRv6_small_det",
        text_recognition_model_name="PP-OCRv6_small_rec",
    )


def _looks_like_status_bar_text(text: str) -> bool:

    candidate = text.strip().lower()
    if not candidate or len(candidate) > STATUS_BAR_MAX_LINE_LENGTH:
        return False

    return bool(
        _ANCHOR_TIME_PATTERN.search(candidate)
        or _ANCHOR_BATTERY_PATTERN.search(candidate)
        or _ANCHOR_NETWORK_PATTERN.search(candidate)
        or _ANCHOR_SPEED_PATTERN.search(candidate)
    )


def _is_stray_artifact_line(text: str) -> bool:

    candidate = text.strip()
    return len(candidate) == 1 and candidate not in _ASCII_ALNUM


def _run_paddle_ocr(engine, image_array: np.ndarray) -> list[dict]:
    image_height = image_array.shape[0]
    anchor_zone_cutoff = image_height * STATUS_BAR_ANCHOR_ZONE_PERCENT

    lines = []
    for result in engine.predict(image_array) or []:
        rec_texts = result.get("rec_texts", [])
        rec_polys = result.get("rec_polys") or result.get("dt_polys") or []

        for index, text in enumerate(rec_texts):
            if index < len(rec_polys):
                xs = [point[0] for point in rec_polys[index]]
                ys = [point[1] for point in rec_polys[index]]
                top, bottom = min(ys), max(ys)
                left, right = min(xs), max(xs)
            else:
                top = bottom = left = right = None
            lines.append(
                {"text": text, "top": top, "bottom": bottom, "left": left, "right": right}
            )

    anchors = [
        line
        for line in lines
        if line["top"] is not None
        and line["top"] <= anchor_zone_cutoff
        and _looks_like_status_bar_text(line["text"])
    ]

    if not anchors:

        return [line for line in lines if not _is_stray_artifact_line(line["text"])]

    anchor_centers = [(a["top"] + a["bottom"]) / 2 for a in anchors]
    anchor_heights = [a["bottom"] - a["top"] for a in anchors]
    row_center = sum(anchor_centers) / len(anchor_centers)

    tolerance = max(max(anchor_heights) * 1.25, image_height * 0.02, 6)

    def _in_status_bar_row(line: dict) -> bool:
        if line["top"] is None or line["bottom"] is None:
            return False
        center = (line["top"] + line["bottom"]) / 2
        return abs(center - row_center) <= tolerance

    return [
        line
        for line in lines
        if not _in_status_bar_row(line) and not _is_stray_artifact_line(line["text"])
    ]


def _run_ocr_for_lang(lang: str, image_array: np.ndarray) -> list[dict] | None:
    try:
        return _run_paddle_ocr(get_paddle_ocr(lang), image_array)
    except Exception:
        logger.warning("PaddleOCR (%s) failed.", lang, exc_info=True)
        return None


def _merge_lines_across_langs(lines_by_lang: dict[str, list[dict]]) -> str:
    items: list[tuple[float, str]] = []
    seen: set[str] = set()

    for lines in lines_by_lang.values():
        for line in lines:
            text = line["text"].strip()
            if not text or text in seen:
                continue
            seen.add(text)
            items.append((line["top"] or 0, text))

    items.sort(key=lambda item: item[0])
    return "\n".join(text for _, text in items)


def extract_raw_text(image: Image.Image, langs: tuple[str, ...] = OCR_LANGS) -> tuple[str, str]:

    image_array = np.array(image.convert("RGB"))

    results: dict[str, list[dict]] = {}
    for lang in langs:
        lines = _run_ocr_for_lang(lang, image_array)
        if lines:
            results[lang] = lines

    if not results:
        return "", "paddleocr_failed"

    merged_text = _merge_lines_across_langs(results)
    engine_name = "paddleocr:" + "+".join(results.keys())
    return merged_text, engine_name


#  Main 


def extract_and_normalize(image: Image.Image) -> dict:
    raw_text, engine = extract_raw_text(image)

    return {
        "raw_text": raw_text.strip(),
        "normalized_text": normalize_text(raw_text),
        "ocr_engine": engine,
    }


# Re-exported so existing imports (e.g. tests/test_ocr_extraction.py) keep working.
__all__ = [
    "get_paddle_ocr",
    "extract_raw_text",
    "extract_and_normalize",
    "normalize_text",
    "strip_status_bar_noise",
]