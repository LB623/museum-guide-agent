"""Normalize and crop pictures in memory, after applying EXIF orientation."""
from io import BytesIO

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_FILE = 10 * 1024 * 1024


class Region(BaseModel):
    """Relative to the visible, oriented picture, excluding UI padding."""
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, allow_inf_nan=False)
    image_id: str = Field(min_length=1, max_length=96)
    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def inside_photo(self):
        if self.x + self.w > 1 + 1e-9 or self.y + self.h > 1 + 1e-9:
            raise ValueError("选区超出图片边界。")
        return self


def _jpeg(frame: Image.Image) -> bytes:
    out = BytesIO()
    frame.save(out, "JPEG", quality=91)
    return out.getvalue()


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
            return _jpeg(flat)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("请使用清晰的单张 JPG、PNG 或 WebP 静态照片，短边至少 64 像素，总像素不超过 3200 万。") from exc


def crop_region(photo: bytes, region: Region) -> bytes:
    """Input is a normalized JPEG. Keep coordinates aligned with the full frame."""
    with Image.open(BytesIO(photo)) as frame:
        left, top = round(region.x * frame.width), round(region.y * frame.height)
        right = round((region.x + region.w) * frame.width)
        bottom = round((region.y + region.h) * frame.height)
        if right <= left or bottom <= top:
            raise ValueError("选区过小，请放大范围。")
        return _jpeg(frame.crop((left, top, right, bottom)))


def side_by_side(photo: bytes, crop: bytes) -> bytes:
    """Preserve both views if the provider accepts a single image only."""
    panel = Image.new("RGB", (1608, 800), (245, 243, 238))
    for offset, content in ((0, photo), (808, crop)):
        with Image.open(BytesIO(content)) as frame:
            fitted = ImageOps.contain(frame, (800, 800))
            panel.paste(fitted, (offset + (800 - fitted.width) // 2, (800 - fitted.height) // 2))
    panel.paste((70, 70, 70), (800, 0, 808, 800))
    return _jpeg(panel)
