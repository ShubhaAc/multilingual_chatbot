import os
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL")

OPIK_API_KEY = os.getenv("OPIK_API_KEY")
OPIK_PROJECT_NAME = os.getenv("OPIK_PROJECT_NAME")
OPIK_WORKSPACE = os.getenv("OPIK_WORKSPACE")


OCR_LANGS = tuple(
    lang.strip() for lang in os.getenv("OCR_LANGS", "en").split(",") if lang.strip()
)
OCR_TARGET_WIDTH = int(os.getenv("OCR_TARGET_WIDTH", "900"))
OCR_MAX_UPSCALE = float(os.getenv("OCR_MAX_UPSCALE", "2.0"))
OCR_CONTRAST_CUTOFF = int(os.getenv("OCR_CONTRAST_CUTOFF", "1"))
OCR_WHITESPACE_THRESHOLD = int(os.getenv("OCR_WHITESPACE_THRESHOLD", "245"))
OCR_CROP_PADDING = int(os.getenv("OCR_CROP_PADDING", "10"))



STATUS_BAR_CROP_PERCENT = float(os.getenv("STATUS_BAR_CROP_PERCENT", "0.05"))

RERANK_WEIGHT_EMBEDDING = float(os.getenv("RERANK_WEIGHT_EMBEDDING", "0.5"))
RERANK_WEIGHT_FUZZY = float(os.getenv("RERANK_WEIGHT_FUZZY", "0.3"))
RERANK_WEIGHT_KEYWORD = float(os.getenv("RERANK_WEIGHT_KEYWORD", "0.2"))

CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.75"))

TIE_BREAK_MARGIN = float(os.getenv("TIE_BREAK_MARGIN", "0.05"))

LLM_IMAGE_MAX_DIMENSION = int(os.getenv("LLM_IMAGE_MAX_DIMENSION", "1280"))

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "1800"))