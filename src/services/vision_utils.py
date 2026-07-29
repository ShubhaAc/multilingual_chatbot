
import base64
import io
import json
from pathlib import Path
from PIL import Image, ImageOps
from config import LLM_IMAGE_MAX_DIMENSION


def strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return text


def parse_json_response(raw_content: str) -> dict:

    cleaned = strip_code_fences(raw_content)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {}


def get_mime_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".png":
        return "image/png"
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if suffix == ".webp":
        return "image/webp"
    return "application/octet-stream"


def to_data_url(path: Path) -> str:
    mime_type = get_mime_type(path)
    encoded = base64.b64encode(path.read_bytes()).decode("utf-8")
    return f"data:{mime_type};base64,{encoded}"


def downscale_for_llm(path: Path, max_dimension: int = LLM_IMAGE_MAX_DIMENSION) -> bytes:

    with Image.open(path) as image:
        image = image.convert("RGB")
        image = ImageOps.autocontrast(image, cutoff=1)

        if max(image.width, image.height) > max_dimension:
            scale = max_dimension / max(image.width, image.height)
            new_size = (int(image.width * scale), int(image.height * scale))
            image = image.resize(new_size, Image.LANCZOS)

        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=90)
        return buffer.getvalue()


def to_downscaled_data_url(path: Path, max_dimension: int = LLM_IMAGE_MAX_DIMENSION) -> str:
    image_bytes = downscale_for_llm(path, max_dimension)
    encoded = base64.b64encode(image_bytes).decode("utf-8")
    return f"data:image/jpeg;base64,{encoded}"