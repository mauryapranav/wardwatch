"""Transactional reporting; actor/roles never come from model or client fields."""

import hashlib
import json
from uuid import uuid4

from sqlalchemy import text

from api.access import workspace_role
from api.errors import ServiceError


def case_row(connection, campaign_id, *, lock=False):
    row = connection.execute(text('''SELECT id,workspace_id,title,description,issue_type,status,version,created_at,
        ST_Y(location::geometry) AS latitude, ST_X(location::geometry) AS longitude
        FROM wardwatch.campaigns WHERE id=:c''' + (' FOR UPDATE' if lock else '')),
        {'c': campaign_id}).mappings().first()
    if row is None:
        raise ServiceError(404, 'not_found', 'The requested report was not found.')
    return row


def detail(connection, actor, campaign_id):
    row = dict(case_row(connection, campaign_id))
    role = workspace_role(connection, actor, row['workspace_id'])
    membership = connection.scalar(text('''SELECT true FROM wardwatch.campaign_members
        WHERE campaign_id=:c AND user_id=:u'''), {'c': campaign_id, 'u': actor.user_id}) is True
    row['is_member'] = membership
    row['supporter_count'] = connection.scalar(text('SELECT count(*) FROM wardwatch.campaign_members WHERE campaign_id=:c'),
                                              {'c': campaign_id})
    private = membership or role in {'reviewer', 'admin'}
    row['photo_ids'] = connection.execute(text("""SELECT id FROM wardwatch.photos
        WHERE campaign_id=:c AND state='ready' ORDER BY created_at,id"""), {'c': campaign_id}).scalars().all() if private else []
    if not private:
        row['latitude'] = row['longitude'] = None
    row['permitted_actions'] = ['join'] if not membership and row['status'] != 'resolved' else []
    return row


def create(connection, actor, report, idempotency_key):
    workspace_role(connection, actor, report.workspace_id)
    normalized = json.dumps(report.model_dump(mode='json'), sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    request_hash = hashlib.sha256(normalized.encode()).hexdigest()
    existing = connection.execute(text('''SELECT id,request_hash FROM wardwatch.campaigns
        WHERE workspace_id=:w AND creator_id=:u AND create_key=:k'''),
        {'w': report.workspace_id, 'u': actor.user_id, 'k': idempotency_key}).mappings().first()
    if existing:
        if existing['request_hash'] != request_hash:
            raise ServiceError(409, 'idempotency_conflict', 'This request key was already used for different report fields.')
        return detail(connection, actor, existing['id'])
    photo = connection.execute(text('''SELECT owner_id,workspace_id,state,campaign_id,kind
        FROM wardwatch.photos WHERE id=:p FOR UPDATE'''), {'p': report.photo_id}).mappings().first()
    if not photo or photo['owner_id'] != actor.user_id or photo['workspace_id'] != report.workspace_id:
        raise ServiceError(404, 'not_found', 'The requested photo was not found.')
    if photo['state'] != 'ready' or photo['kind'] != 'initial':
        raise ServiceError(422, 'photo_not_ready', 'Choose a ready initial evidence photo.')
    if photo['campaign_id'] is not None:
        raise ServiceError(409, 'photo_already_used', 'This photo is already attached to a report.')
    campaign_id = uuid4()
    connection.execute(text('''INSERT INTO wardwatch.campaigns
        (id,workspace_id,creator_id,title,description,issue_type,location,create_key,request_hash)
        VALUES (:id,:w,:u,:title,:description,:issue_type,
        ST_SetSRID(ST_MakePoint(:longitude,:latitude),4326)::geography,:key,:hash)'''),
        {'id': campaign_id, 'w': report.workspace_id, 'u': actor.user_id, 'title': report.title,
         'description': report.description, 'issue_type': report.issue_type, 'longitude': report.longitude,
         'latitude': report.latitude, 'key': idempotency_key, 'hash': request_hash})
    connection.execute(text('UPDATE wardwatch.photos SET campaign_id=:c WHERE id=:p'),
                       {'c': campaign_id, 'p': report.photo_id})
    connection.execute(text('INSERT INTO wardwatch.campaign_members(campaign_id,user_id) VALUES (:c,:u)'),
                       {'c': campaign_id, 'u': actor.user_id})
    connection.execute(text("""INSERT INTO wardwatch.campaign_events
        (campaign_id,actor_id,action,to_status,campaign_version) VALUES (:c,:u,'created','open',1)"""),
        {'c': campaign_id, 'u': actor.user_id})
    return detail(connection, actor, campaign_id)


def join(connection, actor, campaign_id):
    initial = case_row(connection, campaign_id)
    workspace_role(connection, actor, initial['workspace_id'])
    row = case_row(connection, campaign_id, lock=True)
    if row['status'] == 'resolved':
        raise ServiceError(409, 'report_closed', 'This report is closed to new supporters.')
    added = connection.scalar(text('''INSERT INTO wardwatch.campaign_members(campaign_id,user_id)
        VALUES (:c,:u) ON CONFLICT DO NOTHING RETURNING user_id'''), {'c': campaign_id, 'u': actor.user_id})
    if added:
        connection.execute(text('''INSERT INTO wardwatch.campaign_events(campaign_id,actor_id,action,campaign_version)
            VALUES (:c,:u,'joined',:version)'''), {'c': campaign_id, 'u': actor.user_id, 'version': row['version']})
    return detail(connection, actor, campaign_id)


def nearby(connection, actor, workspace_id, latitude, longitude, radius, cursor, limit):
    workspace_role(connection, actor, workspace_id)
    rows = connection.execute(text('''SELECT c.id,c.title,c.issue_type,c.status,
        (SELECT count(*) FROM wardwatch.campaign_members m WHERE m.campaign_id=c.id) AS supporter_count
        FROM wardwatch.campaigns c WHERE c.workspace_id=:w
        AND (CAST(:cursor AS uuid) IS NULL OR c.id>CAST(:cursor AS uuid))
        AND ST_DWithin(c.location,ST_SetSRID(ST_MakePoint(:lng,:lat),4326)::geography,:radius)
        ORDER BY c.id LIMIT :limit'''), {'w': workspace_id, 'lat': latitude, 'lng': longitude,
        'radius': radius, 'cursor': cursor, 'limit': limit + 1}).mappings().all()
    return {'items': [dict(row) for row in rows[:limit]],
            'next_cursor': str(rows[limit - 1]['id']) if len(rows) > limit else None}
