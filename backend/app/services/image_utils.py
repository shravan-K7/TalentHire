import io
import os
from django.core.files.base import ContentFile
from PIL import Image, ImageOps


def convert_to_webp_content_file(
    file_obj_or_bytes,
    filename_stem: str = "image",
    max_size: tuple[int, int] = (1400, 1400),
    quality: int = 82,
) -> tuple[ContentFile, int, int]:
    """
    Convert an uploaded image file or raw bytes into an optimized WebP ContentFile.
    Preserves orientation via EXIF transpose and resizes proportionally within max_size.
    Returns (ContentFile, width, height).
    """
    if isinstance(file_obj_or_bytes, (bytes, bytearray)):
        stream = io.BytesIO(file_obj_or_bytes)
    else:
        if hasattr(file_obj_or_bytes, "seek"):
            file_obj_or_bytes.seek(0)
        stream = file_obj_or_bytes

    im = Image.open(stream)
    im = ImageOps.exif_transpose(im)

    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
    else:
        im = im.convert("RGB")

    im.thumbnail(max_size, Image.Resampling.LANCZOS)
    width, height = im.size

    out = io.BytesIO()
    im.save(out, format="WEBP", quality=quality, method=6)
    out.seek(0)

    stem = os.path.splitext(os.path.basename(filename_stem))[0] or "image"
    return ContentFile(out.read(), name=f"{stem}.webp"), width, height
