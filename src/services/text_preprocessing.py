import re
import unicodedata

TIMESTAMP_PATTERN = re.compile(r"\b\d{1,2}[:.]\d{2}(?:[:.]\d{2})?\s?(?:am|pm)?\b")
BATTERY_PATTERN = re.compile(r"\b\d{1,3}\s?%")
NETWORK_NOISE_PATTERN = re.compile(r"\b(4g|5g|lte|e|wifi|wi-fi|volte|vpn)\b")
DATA_SPEED_PATTERN = re.compile(r"\b\w{1,6}/s\b")
NAV_CHROME_PATTERN = re.compile(r"\b(cancel|back)\b")
EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"  
    "\U00002600-\U000027BF"  
    "\U0001F1E6-\U0001F1FF"  
    "\U0000FE0F"             
    "\U0000200D"             
    "]+"
)
PUNCTUATION_PATTERN = re.compile(r"[^\w\s\u0900-\u097F]")
MULTI_SPACE_PATTERN = re.compile(r"\s+")
LETTER_DIGIT_BOUNDARY_PATTERN = re.compile(r"(?<=[a-zA-Z])(?=\d)|(?<=\d)(?=[a-zA-Z])")


def strip_status_bar_noise(text: str) -> str:
    for pattern in (TIMESTAMP_PATTERN, BATTERY_PATTERN, NETWORK_NOISE_PATTERN,DATA_SPEED_PATTERN, NAV_CHROME_PATTERN):
        text = pattern.sub(" ", text)
    return text


def strip_emoji(text: str) -> str:
    return EMOJI_PATTERN.sub(" ", text)


def insert_letter_digit_boundaries(text: str) -> str:
    return LETTER_DIGIT_BOUNDARY_PATTERN.sub(" ", text)


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.lower()
    text = strip_emoji(text)
    text = strip_status_bar_noise(text)
    text = insert_letter_digit_boundaries(text)
    text = PUNCTUATION_PATTERN.sub(" ", text)
    return MULTI_SPACE_PATTERN.sub(" ", text).strip()


def merge_normalized_sources(*sources: str) -> str:
    parts = [s.strip() for s in sources if s and s.strip()]
    return " ".join(parts)


def merge_ocr_texts(*texts: str) -> str:
    
    seen: set[str] = set()
    merged_lines: list[str] = []

    for text in texts:
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped in seen:
                continue
            seen.add(stripped)
            merged_lines.append(stripped)

    return "\n".join(merged_lines)