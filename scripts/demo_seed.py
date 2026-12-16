"""Create repeatable synthetic fixtures for the isolated neighbourhood walkthrough."""
from io import BytesIO
from uuid import uuid4, uuid5

from PIL import Image, ImageDraw
from sqlalchemy import text

from api.campaign_models import CampaignCreate
from api.campaign_service import create
from api.identity import Actor
from api.images import sanitize_image

EXAMPLES = (
    ('Road damage near University Gate', 'pothole', 12.97198, 77.5946, 0),
    ('Dark crossing on Lake Road', 'streetlight', 12.9739, 77.5987, 1),
    ('Blocked drain beside the park', 'drainage', 12.9692, 77.5914, 2),
    ('Water leak by the bus stop', 'water_leak', 12.9743, 77.5898, 0),
)


def illustration(after=False):
    image = Image.new('RGB', (480, 260), '#c8e7ea')
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 80, 480, 260), '#89a876')
    for x in (25, 94, 385, 448):
        draw.rectangle((x-4, 54, x+4, 105), '#755641')
        draw.ellipse((x-26, 16, x+26, 84), '#397359')
    draw.polygon([(175, 80), (305, 80), (490, 260), (-10, 260)], '#555f68')
    for y, w in ((92, 2), (119, 3), (169, 5), (232, 8)):
        draw.rectangle((240-w, y, 240+w, y+5*w), '#ffedbd')
    if after:
        draw.polygon([(265, 157), (327, 157), (368, 212), (271, 212)], '#424951')
    else:
        draw.polygon([(270, 163),(307, 155),(339, 174),(360, 196),(319, 210),(276, 195)], '#a5937c')
        draw.ellipse((279, 166, 343, 196), '#252d32')
    draw.rectangle((0, 0, 210, 24), '#143d35')
    draw.text((8, 6), 'ILLUSTRATION / ' + ('AFTER' if after else 'BEFORE'), fill='white')
    data = BytesIO()
    image.save(data, 'PNG')
    return data.getvalue()


def seed(connection, store, workspace, owner):
    clean = sanitize_image(illustration())
    for title, kind, lat, lng, steps in EXAMPLES:
        key = uuid5(workspace, title)
        if connection.scalar(text('SELECT id FROM wardwatch.campaigns WHERE workspace_id=:w AND create_key=:k'),
                             {'w': workspace, 'k': key}):
            continue
        photo = uuid4()
        path = f'{workspace}/{photo}.jpg'
        store.write(path, clean.data)
        connection.execute(text("""INSERT INTO wardwatch.photos
            (id,workspace_id,owner_id,object_key,kind,state,sha256,byte_size,width,height)
            VALUES (:p,:w,:u,:path,'initial','ready',:hash,:size,:width,:height)"""),
            dict(p=photo,w=workspace,u=owner,path=path,hash=clean.sha256,size=len(clean.data),
                 width=clean.width,height=clean.height))
        case = create(connection, Actor(owner), CampaignCreate(workspace_id=workspace,title=title,
            description='Synthetic neighbourhood example. The image illustrates the demo workflow.',
            issue_type=kind,latitude=lat,longitude=lng,photo_id=photo), key)
        for status in ('acknowledged','in_progress')[:steps]:
            connection.execute(text("""INSERT INTO wardwatch.campaign_events
                (campaign_id,actor_id,action,from_status,to_status,campaign_version)
                SELECT id,:u,'demo_progress',status,:s,version+1 FROM wardwatch.campaigns WHERE id=:c"""),
                dict(c=case['id'],u=owner,s=status))
            connection.execute(text("""UPDATE wardwatch.campaigns SET status=:s,version=version+1
                WHERE id=:c"""), dict(c=case['id'],s=status))
