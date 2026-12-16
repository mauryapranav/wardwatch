"""Run the process-local, two-resident WardWatch browser demo."""
import secrets
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import uvicorn
from fastapi import Request
from sqlalchemy import text
from sqlalchemy.engine import make_url
from starlette.responses import JSONResponse

from api.identity import Actor
from api.main import create_app
from api.schema import SCHEMA_REVISION
from api.settings import Settings

WORKSPACE_ID = uuid5(NAMESPACE_URL, 'wardwatch:local-browser-demo')
RESIDENTS = (
    ('Resident 1', uuid5(NAMESPACE_URL, 'wardwatch:local-browser-demo:resident-1')),
    ('Resident 2', uuid5(NAMESPACE_URL, 'wardwatch:local-browser-demo:resident-2')),
)


class LocalTokens:
    def __init__(self):
        self.tokens = {secrets.token_urlsafe(32): user_id for _, user_id in RESIDENTS}

    def verify(self, token):
        user_id = self.tokens.get(token)
        if user_id is None:
            from api.identity import invalid_token
            raise invalid_token()
        return Actor(user_id)


def validate_settings(settings):
    if settings.environment != 'development' or settings.supabase_url or settings.supabase_publishable_key:
        raise ValueError('Local demo requires development mode and no hosted identity settings')
    if not settings.database_url:
        raise ValueError('Local demo requires WARDWATCH_DATABASE_URL for wardwatch_test')
    database = make_url(settings.database_url.get_secret_value())
    if database.host not in {'127.0.0.1', 'localhost'} or database.database != 'wardwatch_test' or database.query:
        raise ValueError('Refusing a non-local or non-wardwatch_test database')
    photo_dir = settings.local_photo_dir
    if photo_dir is None or photo_dir.resolve() == Path.cwd().resolve():
        raise ValueError('Set WARDWATCH_LOCAL_PHOTO_DIR to a dedicated private directory')
    if any(origin not in {'http://127.0.0.1:8091', 'http://localhost:8091'} for origin in settings.cors_origins):
        raise ValueError('Local demo CORS origins must use port 8091')
    return database


def provision(connection):
    connection.execute(text("""INSERT INTO wardwatch.workspaces(id,name,is_demo)
        VALUES (:w,'Local synthetic browser demo',true) ON CONFLICT(id) DO NOTHING"""), {'w': WORKSPACE_ID})
    if connection.scalar(text('SELECT is_demo FROM wardwatch.workspaces WHERE id=:w'), {'w': WORKSPACE_ID}) is not True:
        raise ValueError('Refusing to modify an existing non-demo workspace')
    for label, user_id in RESIDENTS:
        connection.execute(text("""INSERT INTO wardwatch.profiles(user_id,display_name)
            VALUES (:u,:name) ON CONFLICT(user_id) DO UPDATE SET display_name=EXCLUDED.display_name"""),
            {'u': user_id, 'name': label})
        connection.execute(text("""INSERT INTO wardwatch.workspace_roles(workspace_id,user_id,role)
            VALUES (:w,:u,'citizen') ON CONFLICT(workspace_id,user_id) DO UPDATE SET role='citizen'"""),
            {'w': WORKSPACE_ID, 'u': user_id})


def build_app(settings):
    validate_settings(settings)
    app = create_app(settings)
    from scripts.demo_area import router
    app.include_router(router)
    from scripts.demo_progress import router as progress_router
    app.include_router(progress_router)
    tokens = LocalTokens()
    app.state.token_verifier = tokens
    app.state.demo_tokens = tokens
    @app.middleware('http')
    async def local_boundary(request: Request, call_next):
        host = request.headers.get('host', '').split(':', 1)[0].lower()
        origin = request.headers.get('origin')
        allowed_origins = {'http://127.0.0.1:8091', 'http://localhost:8091'}
        if host not in {'127.0.0.1', 'localhost'} or (origin and origin not in allowed_origins):
            return JSONResponse({'detail': 'Local demo only'}, status_code=403)
        response = await call_next(request)
        if request.url.path == '/api/v1/client-config':
            return JSONResponse(headers={'Cache-Control':'no-store'}, content={'configured': False, 'demo': True, 'journey': True,
                'residents': [{'label': label, 'token': token}
                              for (label, _), token in zip(RESIDENTS, tokens.tokens)]})
        if request.url.path == '/api/v1/status':
            return JSONResponse({'stage': 'demo', 'reporting_enabled': True, 'analysis_enabled': False})
        return response
    return app


def main():
    settings = Settings(local_photo_dir=Settings().local_photo_dir or Path('.local-data/browser-demo'),
                        cors_origins=['http://127.0.0.1:8091', 'http://localhost:8091'])
    validate_settings(settings)
    # Verify the local target and schema before creating demo records.
    app = build_app(settings)
    engine = app.state.engine
    try:
        with engine.begin() as connection:
            revision = connection.scalar(text('SELECT version_num FROM alembic_version'))
            if revision != SCHEMA_REVISION:
                raise ValueError('wardwatch_test schema is not at the reporting revision')
            provision(connection)
            from scripts.demo_seed import seed
            seed(connection, app.state.photo_store, WORKSPACE_ID, RESIDENTS[1][1])
    finally:
        engine.dispose()
    uvicorn.run(app, host='127.0.0.1', port=8091, access_log=False)


if __name__ == '__main__':
    main()
