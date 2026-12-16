"""Local demo-only resident report progress actions."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from api import campaign_service
from api.access import database
from api.errors import ServiceError
from api.identity import Actor, current_actor

router = APIRouter(prefix='/api/v1/demo')
_NEXT = {
    'open': 'acknowledged',
    'acknowledged': 'in_progress',
    'in_progress': 'repair_submitted',
    'repair_submitted': 'resolved',
}


class ProgressRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal['acknowledged', 'in_progress', 'repair_submitted', 'resolved']
    photo_id: UUID | None = None


def advance(connection, actor: Actor, campaign_id: UUID, request: ProgressRequest):
    # Import locally so importing the normal API never enables demo behavior.
    from scripts.local_demo import WORKSPACE_ID

    row = campaign_service.case_row(connection, campaign_id, lock=True)
    if row['workspace_id'] != WORKSPACE_ID:
        raise ServiceError(404, 'not_found', 'The requested report was not found.')
    workspace_member = connection.scalar(text('''SELECT true FROM wardwatch.workspace_roles
        WHERE workspace_id=:w AND user_id=:u AND role='citizen' FOR SHARE'''),
        {'w': WORKSPACE_ID, 'u': actor.user_id}) is True
    supporter = connection.scalar(text('''SELECT true FROM wardwatch.campaign_members
        WHERE campaign_id=:c AND user_id=:u FOR SHARE'''), {'c': campaign_id, 'u': actor.user_id}) is True
    if not workspace_member or not supporter:
        raise ServiceError(403, 'demo_forbidden', 'Join this demo report before changing its progress.')
    expected = _NEXT.get(row['status'])
    if request.status != expected:
        raise ServiceError(409, 'invalid_progress_step', 'Choose the next available report status.')

    if request.status == 'repair_submitted':
        if request.photo_id is None:
            raise ServiceError(422, 'repair_photo_required', 'Attach a ready repair photo.')
        photo = connection.execute(text('''SELECT owner_id,workspace_id,campaign_id,state
            FROM wardwatch.photos WHERE id=:p FOR UPDATE'''), {'p': request.photo_id}).mappings().first()
        if (photo is None or photo['owner_id'] != actor.user_id or photo['workspace_id'] != WORKSPACE_ID
                or photo['campaign_id'] is not None or photo['state'] != 'ready'):
            raise ServiceError(404, 'not_found', 'The requested repair photo was not found.')
        connection.execute(text("""UPDATE wardwatch.photos SET campaign_id=:c,kind='repair' WHERE id=:p"""),
                           {'c': campaign_id, 'p': request.photo_id})
    elif request.photo_id is not None:
        raise ServiceError(422, 'unexpected_photo', 'A photo is accepted only with repair_submitted.')

    if request.status == 'resolved':
        repair_actor = connection.scalar(text('''SELECT actor_id FROM wardwatch.campaign_events
            WHERE campaign_id=:c AND to_status='repair_submitted' ORDER BY created_at DESC,id DESC LIMIT 1'''),
            {'c': campaign_id})
        if repair_actor is None or repair_actor == actor.user_id:
            raise ServiceError(403, 'independent_confirmation_required',
                               'A different supporting resident must confirm the repair.')

    connection.execute(text('''UPDATE wardwatch.campaigns SET status=:status,version=version+1,updated_at=now()
        WHERE id=:c'''), {'status': request.status, 'c': campaign_id})
    connection.execute(text('''INSERT INTO wardwatch.campaign_events
        (campaign_id,actor_id,action,from_status,to_status,campaign_version)
        VALUES (:c,:u,:action,:from_status,:to_status,:version)'''),
        {'c': campaign_id, 'u': actor.user_id, 'action': request.status,
         'from_status': row['status'], 'to_status': request.status, 'version': row['version'] + 1})
    return campaign_service.detail(connection, actor, campaign_id)


@router.post('/{campaign_id}/progress')
def progress(campaign_id: UUID, request: ProgressRequest, actor: Actor = Depends(current_actor),
             connection=Depends(database, scope='function')):
    return advance(connection, actor, campaign_id, request)
