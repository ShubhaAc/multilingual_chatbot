from pathlib import Path

from PIL import Image, ImageChops, ImageOps

from config import (
    OCR_CONTRAST_CUTOFF,
    OCR_CROP_PADDING,
    OCR_MAX_UPSCALE,
    OCR_TARGET_WIDTH,
    OCR_WHITESPACE_THRESHOLD,
    STATUS_BAR_CROP_PERCENT,
)


def load_image(path: str | Path) -> Image.Image:
    return Image.open(path).convert("RGB")


def crop_status_bar(image: Image.Image, percent: float = STATUS_BAR_CROP_PERCENT) -> Image.Image:
    if percent <= 0:
        return image

    crop_height = int(image.height * percent)
    if crop_height <= 0:
        return image

    return image.crop((0, crop_height, image.width, image.height))


def autocrop_whitespace(
    image: Image.Image,
    threshold: int = OCR_WHITESPACE_THRESHOLD,
    padding: int = OCR_CROP_PADDING,
) -> Image.Image:
    grayscale = image.convert("L")
    background = Image.new("L", grayscale.size, 255)
    diff = ImageChops.difference(grayscale, background)
    diff = diff.point(lambda pixel: 255 if pixel > (255 - threshold) else 0)

    bbox = diff.getbbox()
    if not bbox:
        return image

    left, top, right, bottom = bbox
    left = max(left - padding, 0)
    top = max(top - padding, 0)
    right = min(right + padding, image.width)
    bottom = min(bottom + padding, image.height)
    return image.crop((left, top, right, bottom))


def enhance_contrast(image: Image.Image, cutoff: int = OCR_CONTRAST_CUTOFF) -> Image.Image:
    return ImageOps.autocontrast(image, cutoff=cutoff)


def resize_for_ocr(
    image: Image.Image,
    target_width: int = OCR_TARGET_WIDTH,
    max_upscale: float = OCR_MAX_UPSCALE,
) -> Image.Image:

    if image.width >= target_width:
        return image

    scale = min(target_width / image.width, max_upscale)
    if scale <= 1.0:
        return image

    new_size = (int(image.width * scale), int(image.height * scale))
    return image.resize(new_size, Image.LANCZOS)


def preprocess_for_ocr(path: str | Path) -> Image.Image:
  
    image = load_image(path)
    image = crop_status_bar(image)
    image = autocrop_whitespace(image)
    image = enhance_contrast(image)
    image = resize_for_ocr(image)
    return image