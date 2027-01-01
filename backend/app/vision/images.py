"""Turn an untrusted upload into a clean JPEG, and read where the photo was taken."""

import io

from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

from app.core.errors import Unprocessable

MAX_SIDE = 1600
MAX_PIXELS = 50_000_000


def clean_photo(data: bytes) -> tuple[bytes, tuple[float, float] | None]:
    """Return (jpeg, gps). Re-encoding drops all metadata, so photos shown to the public do not
    reveal the phone, the owner, or a home address."""
    try:
        image = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if image.width * image.height > MAX_PIXELS:
            raise Unprocessable("The photo has too many pixels.")
        gps = _gps(image)
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise Unprocessable("The file is not a readable JPEG, PNG or WebP photo.") from exc
    if min(image.size) < 64:
        raise Unprocessable("The photo is too small to judge.")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue(), gps


def _gps(image: Image.Image) -> tuple[float, float] | None:
    try:
        tags = image.getexif().get_ifd(ExifTags.IFD.GPSInfo)

        def degrees(values, ref, negative):
            d, m, s = (float(v) for v in values)
            return round((d + m / 60 + s / 3600) * (-1 if ref == negative else 1), 6)

        lat, lon = degrees(tags[2], tags[1], "S"), degrees(tags[4], tags[3], "W")
    except (KeyError, TypeError, ValueError, ZeroDivisionError, OSError, SyntaxError):
        return None
    return (lat, lon) if abs(lat) <= 90 and abs(lon) <= 180 and (lat, lon) != (0, 0) else None
