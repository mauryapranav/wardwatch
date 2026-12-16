"""Bounded image processing and private local development storage."""

import hashlib
import re
import warnings
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from api.errors import ServiceError

MAX_UPLOAD = 6 * 1024 * 1024


@dataclass(frozen=True)
class CleanImage:
    data: bytes
    sha256: str
    width: int
    height: int


def sanitize_image(data: bytes) -> CleanImage:
    if not data or len(data) > MAX_UPLOAD:
        raise ServiceError(413, 'image_too_large', 'Choose an image smaller than 6 MiB.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as source:
                width, height = source.size
                if width * height > 12000000 or max(width, height) > 8000 or getattr(source, 'n_frames', 1) != 1:
                    raise ValueError('Unsupported dimensions or animation')
                source.load()
                oriented = ImageOps.exif_transpose(source)
                rgba = oriented.convert('RGBA')
                rgb = Image.new('RGB', rgba.size, 'white')
                rgb.paste(rgba, mask=rgba.getchannel('A'))
                rgb.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                # New pixels only: do not copy EXIF, comments or embedded profiles.
                output = BytesIO()
                rgb.save(output, format='JPEG', quality=85)
                encoded = output.getvalue()
                return CleanImage(encoded, hashlib.sha256(encoded).hexdigest(), *rgb.size)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError):
        raise ServiceError(422, 'invalid_image', 'Choose a still JPEG, PNG or WebP image under 12 megapixels.') from None


class LocalPhotoStore:
    """Development only. Never mount this directory as public static files."""
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key):
        if not re.fullmatch(r'[a-f0-9-]{36}/[a-f0-9-]{36}\.jpg', key):
            raise ValueError('Invalid immutable object key')
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError('Object key escapes storage')
        return path

    def write(self, key: str, data: bytes):
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as handle:
            handle.write(data)

    def read(self, key: str):
        return self._path(key).read_bytes()

    def remove(self, key: str):
        self._path(key).unlink(missing_ok=True)
