from fastapi import APIRouter, Depends
from sqlalchemy import text

from api.access import active_profile, database
from api.identity import Actor, current_actor

router = APIRouter(prefix='/api/v1')


@router.get('/me')
def me(actor: Actor = Depends(current_actor), connection=Depends(database, scope='function')):
    profile = active_profile(connection, actor)
    workspaces = connection.execute(text("""SELECT w.id,w.name,w.is_demo,r.role
        FROM wardwatch.workspace_roles r JOIN wardwatch.workspaces w ON w.id=r.workspace_id
        WHERE r.user_id=:u ORDER BY w.name,w.id LIMIT 100"""), {'u': actor.user_id}).mappings().all()
    return {'user_id': profile['user_id'], 'display_name': profile['display_name'],
            'workspaces': [dict(row) for row in workspaces]}
