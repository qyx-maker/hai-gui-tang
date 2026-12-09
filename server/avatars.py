"""Decode uploaded photos and publish only a small, metadata-free avatar."""
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD = 1024 * 1024
FORMATS = ("JPEG", "PNG", "WEBP")
MAX_PIXELS = 16_000_000
SIZE = (128, 128)


def normalize(raw: bytes, *, size: tuple[int, int] = SIZE) -> bytes:
    try:
        with Image.open(BytesIO(raw), formats=FORMATS) as source:
            if source.width * source.height > MAX_PIXELS or getattr(source, "is_animated", False):
                raise ValueError("请选择不超过 1600 万像素的静态图片")
            oriented = ImageOps.exif_transpose(source)
            framed = ImageOps.fit(oriented.convert("RGBA"), size, Image.Resampling.LANCZOS)
            clean = Image.new("RGBA", size)
            clean.paste(framed)
            output = BytesIO()
            clean.save(output, format="WEBP", quality=85)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("请选择可读取的 JPG、PNG 或 WebP 图片") from exc
