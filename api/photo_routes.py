from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import text

from api.access import database, workspace_role
from api.errors import ServiceError
from api.identity import Actor, current_actor
from api.images import MAX_UPLOAD, sanitize_image

router = APIRouter(prefix='/api/v1')


def photo_store(request):
    store = request.app.state.photo_store
    if store is None:
        raise ServiceError(503, 'storage_not_configured', 'Private photo storage is not configured.')
    return store


@router.post('/photos', status_code=201)
def upload_photo(request: Request, workspace_id: UUID, file: UploadFile = File(...),
                 actor: Actor = Depends(current_actor), connection=Depends(database, scope='function')):
    workspace_role(connection, actor, workspace_id)
    store = photo_store(request)
    pending = connection.scalar(text('''SELECT count(*) FROM wardwatch.photos
        WHERE owner_id=:u AND campaign_id IS NULL'''), {'u': actor.user_id})
    if pending >= 20:
        raise ServiceError(429, 'photo_limit_reached', 'You have too many unattached photos. Use an existing upload.')
    clean = sanitize_image(file.file.read(MAX_UPLOAD + 1))
    photo_id = uuid4()
    key = f'{workspace_id}/{photo_id}.jpg'
    store.write(key, clean.data)
    try:
        connection.execute(text('''INSERT INTO wardwatch.photos
            (id,workspace_id,owner_id,object_key,kind,state,sha256,byte_size,width,height)
            VALUES (:id,:w,:u,:key,'initial','ready',:hash,:size,:width,:height)'''),
            {'id': photo_id, 'w': workspace_id, 'u': actor.user_id, 'key': key,
             'hash': clean.sha256, 'size': len(clean.data), 'width': clean.width, 'height': clean.height})
    except Exception:
        store.remove(key)
        raise
    return {'photo_id': photo_id, 'state': 'ready', 'width': clean.width, 'height': clean.height}


@router.get('/photos/{photo_id}')
def read_photo(photo_id: UUID, request: Request, actor: Actor = Depends(current_actor),
               connection=Depends(database, scope='function')):
    photo = connection.execute(text('''SELECT workspace_id,owner_id,campaign_id,object_key
        FROM wardwatch.photos WHERE id=:id AND state='ready' ''').bindparams(id=photo_id)).mappings().first()
    if photo is None:
        raise ServiceError(404, 'not_found', 'The requested photo was not found.')
    role = workspace_role(connection, actor, photo['workspace_id'])
    member = photo['campaign_id'] and connection.scalar(text('''SELECT true FROM wardwatch.campaign_members
        WHERE campaign_id=:c AND user_id=:u'''), {'c': photo['campaign_id'], 'u': actor.user_id})
    if actor.user_id != photo['owner_id'] and role not in {'reviewer', 'admin'} and not member:
        raise ServiceError(404, 'not_found', 'The requested photo was not found.')
    try:
        data = photo_store(request).read(photo['object_key'])
    except FileNotFoundError:
        raise ServiceError(503, 'photo_unavailable', 'This photo is temporarily unavailable.') from None
    return Response(data, media_type='image/jpeg', headers={'Content-Disposition': 'inline; filename="evidence.jpg"'})
