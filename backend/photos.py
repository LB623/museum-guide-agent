"""Normalize one picture and discard GPS, EXIF and other metadata."""
from io import BytesIO
from PIL import Image, ImageOps

MAX_FILE = 10 * 1024 * 1024


def normalize(content: bytes, *, reference=False) -> bytes:
    try:
        with Image.open(BytesIO(content), formats=("JPEG", "PNG", "WEBP")) as im:
            if im.width * im.height > 32_000_000 or min(im.size) < 64 or getattr(im, "is_animated", False):
                raise ValueError
            im.thumbnail((1280, 1280))
            frame = ImageOps.exif_transpose(im).convert("RGBA")
            if reference:
                box = frame.getchannel("A").getbbox()
                if box:
                    frame = frame.crop(box)
            flat = Image.new("RGB", frame.size, (245, 243, 238))
            flat.paste(frame, mask=frame.getchannel("A"))
            out = BytesIO()
            flat.save(out, "JPEG", quality=91)
            return out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("请使用清晰的单张 JPG、PNG 或 WebP 静态照片，短边至少 64 像素，总像素不超过 3200 万。") from exc
