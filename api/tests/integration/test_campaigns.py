from io import BytesIO
from uuid import UUID, uuid4

import pytest
from PIL import Image
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from api.images import LocalPhotoStore

pytestmark = pytest.mark.integration


@pytest.fixture
def report(signed_client, workspace, tmp_path):
    client, headers = signed_client
    client.app.state.photo_store = LocalPhotoStore(tmp_path)
    data = BytesIO()
    Image.new('RGB', (80, 60), 'grey').save(data, format='PNG')
    uploaded = client.post('/api/v1/photos', params={'workspace_id': str(workspace['id'])},
        headers=headers(workspace['owner']), files={'file': ('evidence.png', data.getvalue(), 'image/png')})
    assert uploaded.status_code == 201
    return dict(workspace_id=str(workspace['id']), title='Broken road surface', description='Synthetic test pothole',
                issue_type='pothole', latitude=19.10, longitude=72.85, photo_id=uploaded.json()['photo_id'])


def submit(client, headers, workspace, report, key=None, user='owner'):
    return client.post('/api/v1/campaigns', json=report,
        headers={**headers(workspace[user]), 'Idempotency-Key': str(key or uuid4())})


def test_create_is_saved_atomically_and_retry_does_not_duplicate_any_effect(connection, signed_client, workspace, report):
    client, headers = signed_client
    key = uuid4()
    first = submit(client, headers, workspace, report, key)
    assert first.status_code == 201
    campaign_id = first.json()['id']
    repeated = submit(client, headers, workspace, report, key)
    assert repeated.status_code == 201
    assert repeated.json()['id'] == campaign_id
    assert first.json()['supporter_count'] == 1 and first.json()['is_member'] is True
    assert connection.scalar(text('SELECT campaign_id FROM wardwatch.photos WHERE id=:p'), {'p': report['photo_id']}) == UUID(campaign_id)
    for table in ('campaigns', 'campaign_members', 'campaign_events'):
        field = 'id' if table == 'campaigns' else 'campaign_id'
        assert connection.scalar(text(f'SELECT count(*) FROM wardwatch.{table} WHERE {field}=:c'), {'c': campaign_id}) == 1
    changed = submit(client, headers, workspace, {**report, 'title': 'A different title'}, key)
    assert changed.status_code == 409


def test_foreign_photo_or_workspace_cannot_create_campaign(connection, signed_client, workspace, report):
    client, headers = signed_client
    assert submit(client, headers, workspace, report, user='member').status_code == 404
    assert submit(client, headers, workspace, report, user='outsider').status_code == 403
    assert connection.scalar(text('SELECT count(*) FROM wardwatch.campaigns WHERE workspace_id=:w'), {'w': workspace['id']}) == 0


def test_join_is_repeatable_and_private_evidence_requires_membership(connection, signed_client, workspace, report):
    client, headers = signed_client
    created = submit(client, headers, workspace, report)
    assert created.status_code == 201
    campaign_id = created.json()['id']
    auth = headers(workspace['member'])
    before = client.get('/api/v1/campaigns/' + campaign_id, headers=auth).json()
    assert before['latitude'] is None and before['photo_ids'] == []
    for _ in range(2):
        joined = client.post('/api/v1/campaigns/' + campaign_id + '/join', headers=auth)
        assert joined.status_code == 200
        assert joined.json()['supporter_count'] == 2
    after = client.get('/api/v1/campaigns/' + campaign_id, headers=auth).json()
    assert after['latitude'] == pytest.approx(19.10)
    assert after['photo_ids'] == [report['photo_id']]
    assert client.get('/api/v1/photos/' + report['photo_id'], headers=auth).status_code == 200
    assert connection.scalar(text("SELECT count(*) FROM wardwatch.campaign_events WHERE campaign_id=:c AND action='joined'"),
                             {'c': campaign_id}) == 1
    assert client.get('/api/v1/campaigns/' + campaign_id, headers=headers(workspace['outsider'])).status_code == 403


def test_nearby_filters_real_distance_and_never_exposes_private_fields(signed_client, workspace, report):
    client, headers = signed_client
    campaign_id = submit(client, headers, workspace, report).json()['id']
    query = dict(workspace_id=str(workspace['id']), latitude=19.10, longitude=72.85, radius=500)
    found = client.get('/api/v1/campaigns/nearby', params=query, headers=headers(workspace['member']))
    assert found.status_code == 200
    assert found.json()['items'] == [{'id': campaign_id, 'title': report['title'], 'issue_type': 'pothole',
                                     'status': 'open', 'supporter_count': 1}]
    far = client.get('/api/v1/campaigns/nearby', params={**query, 'longitude': 73.85}, headers=headers(workspace['member']))
    assert far.json()['items'] == []
    invalid = client.get('/api/v1/campaigns/nearby', params={**query, 'radius': 5000}, headers=headers(workspace['member']))
    assert invalid.status_code == 422


def test_server_fields_invalid_coordinates_and_reused_photos_are_rejected(signed_client, workspace, report):
    client, headers = signed_client
    for changed in ({'status': 'resolved'}, {'creator_id': str(workspace['reviewer'])},
                    {'latitude': 100}, {'title': '  '}, {'longitude': True}):
        assert submit(client, headers, workspace, {**report, **changed}).status_code == 422
    assert submit(client, headers, workspace, report).status_code == 201
    assert submit(client, headers, workspace, report).status_code == 409


def test_audit_events_are_append_only_even_for_the_database_owner(connection, signed_client, workspace, report):
    client, headers = signed_client
    campaign_id = submit(client, headers, workspace, report).json()['id']
    for statement in ("UPDATE wardwatch.campaign_events SET action='forged' WHERE campaign_id=:c",
                      'DELETE FROM wardwatch.campaign_events WHERE campaign_id=:c'):
        with pytest.raises(DBAPIError) as denied, connection.begin_nested():
            connection.execute(text(statement), {'c': campaign_id})
        assert denied.value.orig.sqlstate == '55000'


def test_incomplete_idempotency_identity_is_rejected_by_the_database(connection, workspace):
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(text('''INSERT INTO wardwatch.campaigns
            (workspace_id,creator_id,title,description,issue_type,location,create_key,request_hash)
            VALUES (:w,:u,'Fixture','Synthetic issue','pothole',
            ST_SetSRID(ST_MakePoint(72.85,19.1),4326)::geography,:key,NULL)'''),
            {'w': workspace['id'], 'u': workspace['owner'], 'key': uuid4()})


def test_late_event_failure_rolls_back_campaign_membership_and_photo_attachment(connection, signed_client, workspace, report):
    client, headers = signed_client
    connection.execute(text('''CREATE FUNCTION pg_temp.reject_created_event() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'TEST_EVENT_FAILURE'; END; $$;
        CREATE TRIGGER test_reject_created_event BEFORE INSERT ON wardwatch.campaign_events
        FOR EACH ROW EXECUTE FUNCTION pg_temp.reject_created_event();'''))
    failed = submit(client, headers, workspace, report)
    assert failed.status_code == 500
    assert failed.json()['code'] == 'internal_error'
    assert 'TEST_EVENT_FAILURE' not in failed.text
    assert connection.scalar(text('SELECT count(*) FROM wardwatch.campaigns WHERE workspace_id=:w'), {'w': workspace['id']}) == 0
    assert connection.scalar(text('SELECT campaign_id FROM wardwatch.photos WHERE id=:p'), {'p': report['photo_id']}) is None


def test_nearby_endpoint_filters_all_candidates_and_pages_without_duplicates(connection, signed_client, workspace, report):
    client, headers = signed_client
    expected = submit(client, headers, workspace, report).json()['id']
    connection.execute(text('''INSERT INTO wardwatch.campaigns
        (workspace_id,creator_id,title,description,issue_type,location)
        SELECT :w,:u,'Far fixture','Synthetic issue','pothole',
            ST_SetSRID(ST_MakePoint(73.85,19.1),4326)::geography FROM generate_series(1,250)'''),
        {'w': workspace['id'], 'u': workspace['owner']})
    params = dict(workspace_id=str(workspace['id']), latitude=19.1, longitude=72.85, radius=1000, limit=1)
    auth = headers(workspace['member'])
    assert client.get('/api/v1/campaigns/nearby', params=params, headers=auth).json()['items'][0]['id'] == expected
    connection.execute(text('''INSERT INTO wardwatch.campaigns
        (workspace_id,creator_id,title,description,issue_type,location)
        SELECT :w,:u,'Near fixture','Synthetic issue','pothole',
            ST_SetSRID(ST_MakePoint(72.85,19.1),4326)::geography FROM generate_series(1,3)'''),
        {'w': workspace['id'], 'u': workspace['owner']})
    seen = []
    for _ in range(4):
        page = client.get('/api/v1/campaigns/nearby', params=params, headers=auth).json()
        seen.extend(row['id'] for row in page['items'])
        if page['next_cursor'] is None:
            break
        params['cursor'] = page['next_cursor']
    assert len(seen) == len(set(seen)) == 4
