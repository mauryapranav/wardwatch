from io import BytesIO

import pytest
from PIL import Image

from api.errors import ServiceError
from api.images import LocalPhotoStore, sanitize_image
from api.settings import Settings
from pydantic import ValidationError


def test_image_is_reencoded_and_metadata_is_removed():
    raw = BytesIO()
    exif = Image.Exif()
    exif[270] = 'PRIVATE_EXIF_CANARY'
    Image.new('RGB', (100, 80), 'red').save(raw, format='JPEG', exif=exif)
    clean = sanitize_image(raw.getvalue())
    with Image.open(BytesIO(clean.data)) as image:
        assert image.format == 'JPEG'
        assert image.size == (100, 80)
        assert not image.getexif()
    assert b'PRIVATE_EXIF_CANARY' not in clean.data
    assert len(clean.sha256) == 64


@pytest.mark.parametrize('data', [b'<svg><script>bad()</script></svg>', b'not an image', b'x' * (6*1024*1024+1)],
                         ids=['svg', 'invalid-bytes', 'oversized'])
def test_non_images_and_oversized_uploads_are_rejected(data):
    with pytest.raises(ServiceError):
        sanitize_image(data)


def test_large_dimensions_and_animated_images_are_rejected():
    large = BytesIO()
    Image.new('RGB', (4000, 3100)).save(large, format='PNG')
    with pytest.raises(ServiceError):
        sanitize_image(large.getvalue())
    animated = BytesIO()
    Image.new('RGB', (20, 20), 'red').save(animated, format='WEBP', save_all=True,
        append_images=[Image.new('RGB', (20, 20), 'blue')], duration=50)
    with pytest.raises(ServiceError):
        sanitize_image(animated.getvalue())


def test_private_store_rejects_paths_and_never_overwrites(tmp_path):
    store = LocalPhotoStore(tmp_path)
    with pytest.raises(ValueError):
        store.write('../outside.jpg', b'data')
    key = '00000000-0000-0000-0000-000000000001/00000000-0000-0000-0000-000000000002.jpg'
    store.write(key, b'first')
    with pytest.raises(FileExistsError):
        store.write(key, b'replacement')
    assert store.read(key) == b'first'


def test_local_images_are_forbidden_in_production_or_public_directories(tmp_path):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment='production', local_photo_dir=tmp_path)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, local_photo_dir=tmp_path / 'assets', web_dist=tmp_path)
