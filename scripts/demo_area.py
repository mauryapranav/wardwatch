"""Small demo workspace only. Normal workspaces never share precise locations."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from api.access import database, workspace_role
from api.identity import Actor, current_actor

router = APIRouter()


@router.get('/api/v1/demo/area')
def area(latitude: float = Query(ge=-90, le=90), longitude: float = Query(ge=-180, le=180),
         issue_type: str = Query(max_length=32), actor: Actor = Depends(current_actor),
         connection=Depends(database, scope='function')):
    from scripts.local_demo import WORKSPACE_ID
    workspace_role(connection, actor, WORKSPACE_ID)
    rows = connection.execute(text("""
        WITH centre AS (SELECT ST_SetSRID(ST_MakePoint(:lng,:lat),4326)::geography AS pt)
        SELECT c.id,c.title,c.issue_type,c.status,c.created_at,
          ST_Y(c.location::geometry) latitude, ST_X(c.location::geometry) longitude,
          round(ST_Distance(c.location,centre.pt))::integer distance_m,
          (c.status <> 'resolved' AND c.issue_type=:kind AND ST_DWithin(c.location,centre.pt,150)) matched,
          (SELECT count(*) FROM wardwatch.campaign_members WHERE campaign_id=c.id) supporter_count,
          EXISTS(SELECT FROM wardwatch.campaign_members WHERE campaign_id=c.id AND user_id=:u) is_member,
          (c.status='repair_submitted' AND EXISTS(SELECT FROM wardwatch.photos WHERE campaign_id=c.id
            AND kind='repair' AND owner_id<>:u) AND EXISTS(SELECT FROM wardwatch.campaign_members
            WHERE campaign_id=c.id AND user_id=:u)) can_confirm,
          (SELECT extract(epoch FROM min(e.created_at)-c.created_at)::float
             FROM wardwatch.campaign_events e WHERE e.campaign_id=c.id AND e.to_status='acknowledged' AND e.action<>'demo_progress') elapsed
        FROM wardwatch.campaigns c CROSS JOIN centre
        WHERE c.workspace_id=:w ORDER BY distance_m,c.id
    """), {'lat': latitude, 'lng': longitude, 'kind': issue_type, 'u': actor.user_id,
           'w': WORKSPACE_ID}).mappings().all()
    items, matches, times = [], [], []
    for row in rows:
        item = dict(row)
        elapsed = item.pop('elapsed')
        if elapsed is not None:
            times.append(elapsed)
        if item.pop('matched'):
            matches.append(item)
        items.append(item)
    closed = sum(item['status'] == 'resolved' for item in items)
    return dict(items=items, matches=matches, active=len(items)-closed, resolved=closed,
                mean_response_seconds=sum(times)/len(times) if times else None)
