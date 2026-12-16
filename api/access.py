"""Database transactions and trusted workspace authorization."""

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from api.errors import ServiceError
from api.identity import Actor


def database(request: Request):
    engine = request.app.state.engine
    if engine is None:
        raise ServiceError(503, 'database_not_configured', 'Workspace storage is not connected.')
    try:
        with engine.begin() as connection:
            yield connection
    except OperationalError:
        raise ServiceError(503, 'database_unavailable', 'Workspace storage is unavailable.') from None


def active_profile(connection, actor: Actor):
    connection.execute(text("""INSERT INTO wardwatch.profiles(user_id,display_name)
        VALUES (:u,'Member') ON CONFLICT(user_id) DO NOTHING"""), {'u': actor.user_id})
    row = connection.execute(text("""SELECT user_id,display_name,deletion_state
        FROM wardwatch.profiles WHERE user_id=:u FOR UPDATE"""), {'u': actor.user_id}).mappings().one()
    if row['deletion_state'] != 'active':
        raise ServiceError(403, 'account_inactive', 'This account cannot perform that action.')
    return row


def workspace_role(connection, actor: Actor, workspace_id):
    active_profile(connection, actor)
    role = connection.scalar(text("""SELECT role FROM wardwatch.workspace_roles
        WHERE workspace_id=:w AND user_id=:u FOR SHARE"""), {'w': workspace_id, 'u': actor.user_id})
    if role is None:
        raise ServiceError(403, 'workspace_forbidden', 'You do not have access to this workspace.')
    return role
