from uuid import uuid4

import pytest

from api import campaign_service
from api.errors import ServiceError
from api.identity import Actor
from scripts.demo_progress import ProgressRequest, advance
from scripts.local_demo import RESIDENTS, WORKSPACE_ID


class Result:
    def __init__(self, row=None):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


class Connection:
    def __init__(self, *, roles=(), members=(), repair_actor=None, photo=None):
        self.roles, self.members = set(roles), set(members)
        self.repair_actor, self.photo = repair_actor, photo
        self.statements = []
        self.updated_status = None

    def scalar(self, query, params):
        sql = str(query)
        if 'workspace_roles' in sql:
            return True if (params['w'], params['u']) in self.roles else None
        if 'campaign_members' in sql:
            return True if (params['c'], params['u']) in self.members else None
        if 'SELECT actor_id' in sql:
            return self.repair_actor
        raise AssertionError(sql)

    def execute(self, query, params):
        sql = str(query)
        self.statements.append((sql, params))
        if 'UPDATE wardwatch.campaigns' in sql:
            self.updated_status = params['status']
        if 'FROM wardwatch.photos' in sql:
            return Result(self.photo)
        return Result()


@pytest.fixture
def setup(monkeypatch):
    first, second = (user for _, user in RESIDENTS)
    campaign = uuid4()
    state = {'status': 'open', 'version': 1}

    def case_row(connection, campaign_id, lock=False):
        assert campaign_id == campaign and lock
        return {'id': campaign, 'workspace_id': WORKSPACE_ID,
                'status': state['status'], 'version': state['version']}

    def detail(connection, actor, campaign_id):
        return {'status': connection.updated_status or state['status'], 'campaign_id': campaign_id}

    monkeypatch.setattr(campaign_service, 'case_row', case_row)
    monkeypatch.setattr(campaign_service, 'detail', detail)
    return first, second, campaign, state


def connection_for(campaign, user, **kwargs):
    return Connection(roles={(WORKSPACE_ID, user)}, members={(campaign, user)}, **kwargs)


def test_supported_member_advances_one_step_and_writes_event(setup):
    user, _, campaign, state = setup
    connection = connection_for(campaign, user)
    result = advance(connection, Actor(user), campaign, ProgressRequest(status='acknowledged'))
    assert result['status'] == 'acknowledged'
    assert any('UPDATE wardwatch.campaigns' in sql for sql, _ in connection.statements)
    assert any('INSERT INTO wardwatch.campaign_events' in sql for sql, _ in connection.statements)


def test_nonmember_and_skipped_step_are_rejected(setup):
    user, _, campaign, _ = setup
    with pytest.raises(ServiceError) as denied:
        advance(Connection(), Actor(user), campaign, ProgressRequest(status='acknowledged'))
    assert denied.value.status == 403
    connection = connection_for(campaign, user)
    with pytest.raises(ServiceError) as skipped:
        advance(connection, Actor(user), campaign, ProgressRequest(status='in_progress'))
    assert skipped.value.status == 409


def test_repair_requires_owned_ready_unattached_photo_and_is_marked_repair(setup, monkeypatch):
    user, _, campaign, _ = setup
    photo_id = uuid4()
    photo = {'owner_id': user, 'workspace_id': WORKSPACE_ID, 'campaign_id': None, 'state': 'ready'}
    connection = connection_for(campaign, user, photo=photo)
    # Move the mocked campaign to the repair submission step.
    monkeypatch.setattr(campaign_service, 'case_row', lambda *_args, **_kwargs: {
        'id': campaign, 'workspace_id': WORKSPACE_ID, 'status': 'in_progress', 'version': 3}
    )
    result = advance(connection, Actor(user), campaign,
                     ProgressRequest(status='repair_submitted', photo_id=photo_id))
    assert result['status'] == 'repair_submitted'
    assert any("kind='repair'" in sql for sql, _ in connection.statements)


def test_resolution_requires_a_different_supporting_resident(setup, monkeypatch):
    user, other, campaign, _ = setup
    monkeypatch.setattr(campaign_service, 'case_row', lambda *_args, **_kwargs: {
        'id': campaign, 'workspace_id': WORKSPACE_ID, 'status': 'repair_submitted', 'version': 4}
    )
    same = connection_for(campaign, user, repair_actor=user)
    with pytest.raises(ServiceError) as denied:
        advance(same, Actor(user), campaign, ProgressRequest(status='resolved'))
    assert denied.value.status == 403
    different = connection_for(campaign, other, repair_actor=user)
    assert advance(different, Actor(other), campaign, ProgressRequest(status='resolved'))['status'] == 'resolved'
