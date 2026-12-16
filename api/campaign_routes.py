from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query

from api import campaign_service
from api.access import database
from api.campaign_models import CampaignCreate
from api.identity import Actor, current_actor

router = APIRouter(prefix='/api/v1/campaigns')


@router.post('', status_code=201)
def create_report(report: CampaignCreate, idempotency_key: UUID = Header(alias='Idempotency-Key'),
                  actor: Actor = Depends(current_actor), connection=Depends(database, scope='function')):
    return campaign_service.create(connection, actor, report, idempotency_key)


@router.get('/nearby')
def nearby_reports(workspace_id: UUID, latitude: float = Query(ge=-90, le=90, allow_inf_nan=False),
                   longitude: float = Query(ge=-180, le=180, allow_inf_nan=False), radius: int = Query(default=500, ge=100, le=2000),
                   cursor: UUID | None = None, limit: int = Query(default=20, ge=1, le=50),
                   actor: Actor = Depends(current_actor), connection=Depends(database, scope='function')):
    return campaign_service.nearby(connection, actor, workspace_id, latitude, longitude, radius, cursor, limit)


@router.get('/{campaign_id}')
def report_detail(campaign_id: UUID, actor: Actor = Depends(current_actor), connection=Depends(database, scope='function')):
    return campaign_service.detail(connection, actor, campaign_id)


@router.post('/{campaign_id}/join')
def join_report(campaign_id: UUID, actor: Actor = Depends(current_actor), connection=Depends(database, scope='function')):
    return campaign_service.join(connection, actor, campaign_id)
