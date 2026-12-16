from uuid import uuid4

import pytest
from sqlalchemy import text
from scripts.create_demo_workspace import DEMO_ID, provision

pytestmark = pytest.mark.integration


def test_profile_is_persisted_once_and_no_role_is_granted_automatically(connection, signed_client):
    client, headers = signed_client
    user_id = uuid4()
    auth = headers(user_id, user_metadata={'role': 'admin', 'display_name': '<script>unsafe</script>'})
    for _ in range(2):
        response = client.get('/api/v1/me', headers=auth)
        assert response.status_code == 200
        assert response.json() == {'user_id': str(user_id), 'display_name': 'Member', 'workspaces': []}
    assert connection.scalar(text('SELECT count(*) FROM wardwatch.profiles WHERE user_id=:u'), {'u': user_id}) == 1


def test_membership_is_loaded_from_database_and_other_users_cannot_inherit_it(connection, signed_client):
    client, headers = signed_client
    user_id, other_user, workspace = uuid4(), uuid4(), uuid4()
    client.get('/api/v1/me', headers=headers(user_id))
    connection.execute(text("INSERT INTO wardwatch.workspaces(id,name) VALUES (:w,'Synthetic workspace')"), {'w': workspace})
    connection.execute(text("INSERT INTO wardwatch.workspace_roles VALUES (:w,:u,'citizen')"),
                       {'w': workspace, 'u': user_id})
    own = client.get('/api/v1/me', headers=headers(user_id, user_metadata={'role': 'admin'}))
    assert own.json()['workspaces'] == [{'id': str(workspace), 'name': 'Synthetic workspace', 'is_demo': True, 'role': 'citizen'}]
    assert client.get('/api/v1/me', headers=headers(other_user)).json()['workspaces'] == []


def test_requested_account_deletion_blocks_new_authenticated_requests(connection, signed_client):
    client, headers = signed_client
    user_id = uuid4()
    auth = headers(user_id)
    assert client.get('/api/v1/me', headers=auth).status_code == 200
    connection.execute(text("UPDATE wardwatch.profiles SET deletion_state='requested' WHERE user_id=:u"), {'u': user_id})
    response = client.get('/api/v1/me', headers=auth)
    assert response.status_code == 403
    assert response.json()['code'] == 'account_inactive'


def test_explicit_local_demo_provisioning_is_repeatable(connection, signed_client):
    client, headers = signed_client
    user_id = uuid4()
    provision(connection, user_id, 'citizen')
    provision(connection, user_id, 'citizen')
    response = client.get('/api/v1/me', headers=headers(user_id))
    assert response.status_code == 200
    assert response.json()['workspaces'] == [{'id': str(DEMO_ID), 'name': 'Personal synthetic demo', 'is_demo': True, 'role': 'citizen'}]
