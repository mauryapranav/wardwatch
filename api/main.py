"""Active app factory. Legacy Firebase routes are not mounted."""
import logging
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, text
from starlette.exceptions import HTTPException

from api.logging_config import configure_logging
from api.settings import Settings
from api.errors import ServiceError
from api.identity import TokenVerifier
from api.profile_routes import router as profile_router
from api.photo_routes import router as photo_router
from api.images import LocalPhotoStore
from api.body_limit import BodyLimitMiddleware
from api.campaign_routes import router as campaign_router
from api.schema import SCHEMA_REVISION

VERSION = "0.1.0"
logger = logging.getLogger("wardwatch.api")


def error(request, code, message, status):
    return JSONResponse(
        {"code": code, "message": message, "request_id": request.state.request_id}, status_code=status,
    )


def create_app(settings: Settings | None = None):
    settings = settings or Settings()
    configure_logging()
    engine = None
    if settings.database_url:
        engine = create_engine(settings.database_url.get_secret_value(), pool_pre_ping=True, hide_parameters=True,
                               connect_args={"connect_timeout": 3}, pool_size=3, max_overflow=2)

    @asynccontextmanager
    async def lifespan(application):
        yield
        if engine is not None:
            engine.dispose()

    application = FastAPI(
        title="WardWatch", version=VERSION, lifespan=lifespan,
        docs_url=None,
        redoc_url=None, openapi_url="/openapi.json" if settings.environment == "development" else None,
    )
    application.state.settings = settings
    application.state.engine = engine
    application.state.token_verifier = TokenVerifier(settings.supabase_url + '/auth/v1') if settings.supabase_url else None
    application.include_router(profile_router)
    application.include_router(photo_router)
    application.include_router(campaign_router)
    application.state.photo_store = LocalPhotoStore(settings.local_photo_dir) if settings.local_photo_dir else None
    application.add_middleware(BodyLimitMiddleware)
    application.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE"], allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    @application.middleware("http")
    async def request_boundary(request: Request, call_next):
        request.state.request_id = uuid4().hex
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error("Request failed error_type=%s request_id=%s", type(exc).__name__, request.state.request_id)
            response = error(request, "internal_error", "The request could not be completed.", 500)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data: blob:; connect-src 'self' " + (settings.supabase_url or '') +
            "; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        response.headers["Cache-Control"] = "no-store"
        if settings.environment == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @application.exception_handler(HTTPException)
    async def http_error(request, exc):
        code = "not_found" if exc.status_code == 404 else "request_failed"
        message = "The requested resource was not found." if exc.status_code == 404 else "Request rejected."
        return error(request, code, message, exc.status_code)

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        return error(request, "invalid_request", "Request fields are invalid.", 422)

    @application.exception_handler(ServiceError)
    async def service_error(request, exc):
        response = error(request, exc.code, exc.message, exc.status)
        if exc.status == 401:
            response.headers['WWW-Authenticate'] = 'Bearer'
        return response

    @application.get("/health")
    def health():
        return {"status": "healthy", "version": VERSION}

    @application.get("/ready")
    def ready(request: Request):
        if engine is None:
            return error(request, "database_not_configured", "Workspace storage is not connected.", 503)
        try:
            with engine.connect() as connection:
                revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
                if revision != SCHEMA_REVISION:
                    return error(request, "database_migration_required", "Workspace storage needs an upgrade.", 503)
        except Exception:
            return error(request, "database_unavailable", "Workspace storage is unavailable.", 503)
        return {"status": "ready"}

    @application.get("/api/v1/status")
    def status():
        return {"stage": "reporting", "reporting_enabled": bool(
            settings.database_url and settings.supabase_publishable_key and application.state.token_verifier and application.state.photo_store),
            "analysis_enabled": False}

    @application.get('/api/v1/client-config')
    def client_config():
        configured = bool(settings.supabase_url and settings.supabase_publishable_key)
        return {'configured': configured, 'supabase_url': settings.supabase_url if configured else None,
                'publishable_key': settings.supabase_publishable_key if configured else None}

    assets = settings.web_dist / "assets"
    if assets.is_dir():
        application.mount("/assets", StaticFiles(directory=assets), name="assets")

    def serve_web(request):
        index = settings.web_dist / "index.html"
        if not index.is_file():
            return error(request, "web_unavailable", "The web interface has not been built yet.", 503)
        return FileResponse(index)

    @application.get("/", include_in_schema=False)
    def home(request: Request):
        return serve_web(request)

    @application.get("/{page}", include_in_schema=False)
    def web_page(page: str, request: Request):
        if page not in {"login", "report", "nearby", "review"}:
            return error(request, "not_found", "The requested resource was not found.", 404)
        return serve_web(request)

    return application
