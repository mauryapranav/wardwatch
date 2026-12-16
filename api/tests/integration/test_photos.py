from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import text

from api.images import LocalPhotoStore

pytestmark = pytest.mark.integration


def photo_bytes():
    data = BytesIO()
    exif = Image.Exif()
    exif[270] = 'PRIVATE_LOCATION_CANARY'
    Image.new('RGB', (100, 80), 'green').save(data, format='JPEG', exif=exif)
    return data.getvalue()


def upload(client, headers, workspace_id, user_id):
    return client.post('/api/v1/photos', params={'workspace_id': str(workspace_id)}, headers=headers(user_id),
                       files={'file': ('../../untrusted.jpg', photo_bytes(), 'image/jpeg')})


def test_uploaded_photo_is_sanitized_and_only_authorized_people_can_read_it(connection, signed_client, workspace, tmp_path):
    client, headers = signed_client
    client.app.state.photo_store = LocalPhotoStore(tmp_path)
    response = upload(client, headers, workspace['id'], workspace['owner'])
    assert response.status_code == 201
    photo_id = response.json()['photo_id']
    own = client.get('/api/v1/photos/' + photo_id, headers=headers(workspace['owner']))
    assert own.status_code == 200
    assert own.headers['content-type'] == 'image/jpeg'
    assert b'PRIVATE_LOCATION_CANARY' not in own.content
    assert client.get('/api/v1/photos/' + photo_id, headers=headers(workspace['reviewer'])).status_code == 200
    assert client.get('/api/v1/photos/' + photo_id, headers=headers(workspace['member'])).status_code == 404
    assert client.get('/api/v1/photos/' + photo_id, headers=headers(workspace['outsider'])).status_code == 403
    row = connection.execute(text('SELECT object_key,sha256,state FROM wardwatch.photos WHERE id=:p'),
                             {'p': photo_id}).mappings().one()
    assert '..' not in row['object_key'] and row['state'] == 'ready'
    assert row['object_key'] not in str(response.json())
    assert len(list(tmp_path.rglob('*.jpg'))) == 1


def test_unauthorized_or_invalid_upload_creates_no_photo(connection, signed_client, workspace, tmp_path):
    client, headers = signed_client
    client.app.state.photo_store = LocalPhotoStore(tmp_path)
    assert upload(client, headers, workspace['id'], workspace['outsider']).status_code == 403
    response = client.post('/api/v1/photos', params={'workspace_id': str(workspace['id'])},
        headers=headers(workspace['owner']), files={'file': ('fake.jpg', b'<svg>unsafe</svg>', 'image/jpeg')})
    assert response.status_code == 422
    assert connection.scalar(text('SELECT count(*) FROM wardwatch.photos WHERE workspace_id=:w'),
                             {'w': workspace['id']}) == 0
    assert not list(tmp_path.rglob('*.jpg'))


def test_upload_limit_is_enforced_before_multipart_parsing(signed_client):
    client, _ = signed_client
    response = client.post('/api/v1/photos', content=b'x' * (7*1024*1024),
                           headers={'content-type': 'multipart/form-data; boundary=test'})
    assert response.status_code == 413
    assert response.json()['request_id'] == response.headers['x-request-id']
    assert response.headers['x-content-type-options'] == 'nosniff'


def test_unconfigured_private_storage_does_not_accept_uploads(signed_client, workspace):
    client, headers = signed_client
    assert upload(client, headers, workspace['id'], workspace['owner']).status_code == 503
