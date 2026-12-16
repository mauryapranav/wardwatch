from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from api.main import create_app
from api.settings import Settings
from api.access import database
from fastapi import Depends
from contextlib import contextmanager
from sqlalchemy.exc import OperationalError


def test_health_is_process_only_and_unconfigured_readiness_is_not_ready():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        assert client.get("/health").json() == {"status": "healthy", "version": "0.1.0"}
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json()["code"] == "database_not_configured"
        assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_errors_are_json_and_never_the_spa_or_a_secret(tmp_path):
    (tmp_path / "index.html").write_text("<h1>Application</h1>", encoding="utf-8")
    with TestClient(create_app(Settings(_env_file=None, web_dist=tmp_path))) as client:
        assert client.get("/").text == "<h1>Application</h1>"
        for path in ["/api/v1/unknown", "/.env", "/api/v1/unimplemented-route"]:
            response = client.get(path)
            assert response.status_code == 404
            assert response.json()["code"] == "not_found"
            assert set(response.json()) == {"code", "message", "request_id"}


def test_status_never_advertises_unimplemented_features():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        response = client.get("/api/v1/status")
        assert response.json()["reporting_enabled"] is False


def test_security_headers_and_cors_reject_unknown_origins():
    with TestClient(create_app(Settings(_env_file=None, cors_origins=["http://localhost:5173"]))) as client:
        response = client.get("/health", headers={"Origin": "https://outside.invalid"})
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Content-Security-Policy"].startswith("default-src 'self'")
        assert "Access-Control-Allow-Origin" not in response.headers
        allowed = client.options("/api/v1/status", headers={
            "Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET",
        })
        assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"


def test_settings_do_not_expose_database_credentials_in_repr():
    settings = Settings(_env_file=None, database_url="postgresql+psycopg://example:CANARY@localhost/db")
    assert "CANARY" not in repr(settings)


def test_invalid_driver_configuration_does_not_print_database_password():
    with pytest.raises(ValidationError) as invalid:
        Settings(_env_file=None, database_url="postgresql://example:CONFIG_CANARY@localhost/db")
    assert "CONFIG_CANARY" not in str(invalid.value)


def test_missing_web_build_is_reported_as_unavailable(tmp_path):
    with TestClient(create_app(Settings(_env_file=None, web_dist=tmp_path / "missing"))) as client:
        assert client.get("/").status_code == 503


@pytest.mark.parametrize("environment", ["development", "production"])
def test_docs_do_not_require_external_scripts_and_production_hides_api_schema(environment):
    with TestClient(create_app(Settings(_env_file=None, environment=environment))) as client:
        assert client.get("/openapi.json").status_code == (200 if environment == "development" else 404)
        assert client.get("/docs").status_code == 404
        response = client.get("/health")
        if environment == "production":
            assert response.headers["Strict-Transport-Security"].startswith("max-age=")
        else:
            assert "Strict-Transport-Security" not in response.headers


def test_misspelled_environment_and_wildcard_origins_are_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="prodution")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=["*"])


def test_unexpected_errors_do_not_echo_private_details(caplog):
    app = create_app(Settings(_env_file=None))

    @app.get("/api/v1/test-error")
    def fail():
        raise ValueError("PRIVATE_TEST_CANARY")

    with TestClient(app) as client:
        response = client.get("/api/v1/test-error")
    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert "PRIVATE_TEST_CANARY" not in response.text + caplog.text


def test_database_commit_failure_is_never_reported_as_a_success():
    class BrokenEngine:
        @contextmanager
        def begin(self):
            yield object()
            raise OperationalError('PRIVATE_COMMIT_CANARY', None, Exception('PRIVATE_COMMIT_CANARY'))

    app = create_app(Settings(_env_file=None))
    app.state.engine = BrokenEngine()

    @app.post('/api/v1/commit-probe')
    def commit_probe(connection=Depends(database, scope='function')):
        return {'saved': True}

    # No real engine was constructed, so its shutdown hook does not need dispose.
    with TestClient(app) as client:
        response = client.post('/api/v1/commit-probe')
    assert response.status_code == 503
    assert response.json()['code'] == 'database_unavailable'
    assert 'PRIVATE_COMMIT_CANARY' not in response.text


def test_public_config_does_not_accept_a_service_secret():
    with pytest.raises(ValidationError) as invalid:
        Settings(_env_file=None, supabase_publishable_key='sb_secret_PRIVATE_CONFIG_CANARY')
    assert 'PRIVATE_CONFIG_CANARY' not in str(invalid.value)
    with TestClient(create_app(Settings(_env_file=None))) as client:
        assert client.get('/api/v1/client-config').json() == {
            'configured': False, 'supabase_url': None, 'publishable_key': None}


@pytest.mark.parametrize('origin', ['http://project.supabase.co', 'https://user:password@project.supabase.co',
    'https://project.supabase.co/auth', 'https://project.supabase.co;script-src=*', 'https://project.supabase.co\n'])
def test_identity_origin_cannot_include_credentials_paths_or_header_directives(origin):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, supabase_url=origin)
