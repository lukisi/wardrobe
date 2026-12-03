"""Normalize costume images before storing (resize + EXIF orientation + JPEG)."""

from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from .models import Inventario

# Match frontend prepareCostumeImage limits.
IMMAGINE_MAX_EDGE = 1600
IMMAGINE_JPEG_QUALITY = 82
IMMAGINE_UPLOAD_MAX_BYTES = 20 * 1024 * 1024


class ImagePrepareError(Exception):
    """Raised when an uploaded image cannot be prepared for storage."""


def prepare_costume_image(data: bytes, content_type: str) -> tuple[bytes, str]:
    """
    Orient, downscale (max long edge), and re-encode as JPEG.

    Does not upscale. Returns (jpeg_bytes, 'image/jpeg').
    """
    content_type = (content_type or '').lower()
    if content_type not in Inventario.IMMAGINE_CONTENT_TYPES:
        raise ImagePrepareError(
            'Tipo file non ammesso. Usa: ' + ', '.join(Inventario.IMMAGINE_CONTENT_TYPES),
        )
    if not data:
        raise ImagePrepareError('Il file è vuoto')
    if len(data) > IMMAGINE_UPLOAD_MAX_BYTES:
        raise ImagePrepareError(
            f'Dimensione massima in upload {IMMAGINE_UPLOAD_MAX_BYTES} byte',
        )

    try:
        img = Image.open(BytesIO(data))
        img.load()
        img = ImageOps.exif_transpose(img)
        img = _to_rgb(img)

        width, height = img.size
        long_edge = max(width, height)
        if long_edge > IMMAGINE_MAX_EDGE:
            scale = IMMAGINE_MAX_EDGE / long_edge
            img = img.resize(
                (max(1, round(width * scale)), max(1, round(height * scale))),
                Image.Resampling.LANCZOS,
            )

        out = BytesIO()
        img.save(
            out,
            format='JPEG',
            quality=IMMAGINE_JPEG_QUALITY,
            optimize=True,
        )
        result = out.getvalue()
    except UnidentifiedImageError as exc:
        raise ImagePrepareError('Immagine non valida o corrotta') from exc
    except OSError as exc:
        raise ImagePrepareError('Impossibile elaborare l’immagine') from exc

    if len(result) > Inventario.IMMAGINE_MAX_BYTES:
        raise ImagePrepareError(
            f'Dimensione massima {Inventario.IMMAGINE_MAX_BYTES} byte dopo compressione',
        )

    return result, 'image/jpeg'


def _to_rgb(img: Image.Image) -> Image.Image:
    if img.mode == 'RGB':
        return img
    if img.mode in ('RGBA', 'LA', 'P'):
        rgba = img.convert('RGBA')
        background = Image.new('RGB', rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[3])
        return background
    return img.convert('RGB')
