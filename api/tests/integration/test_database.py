"""Requires a dedicated migrated test database; never uses SQLite."""

from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from api.settings import Settings
from api.main import create_app
from api.schema import SCHEMA_REVISION

pytestmark = pytest.mark.integration


@pytest.fixture
def campaign(connection):
    user_id, workspace_id, campaign_id = (uuid4() for _ in range(3))
    connection.execute(text("INSERT INTO wardwatch.profiles (user_id,display_name) VALUES (:u,'Fixture')"),
                       {"u": user_id})
    connection.execute(text("INSERT INTO wardwatch.workspaces (id,name) VALUES (:w,'Synthetic fixture')"),
                       {"w": workspace_id})
    connection.execute(text("""INSERT INTO wardwatch.campaigns
        (id,workspace_id,creator_id,title,description,issue_type,location)
        VALUES (:c,:w,:u,'Fixture pothole','Synthetic issue','pothole',
                ST_SetSRID(ST_MakePoint(72.85,19.10),4326)::geography)"""),
        {"c": campaign_id, "w": workspace_id, "u": user_id})
    return user_id, workspace_id, campaign_id


def test_postgresql_postgis_and_migration_version_are_real(connection):
    assert connection.scalar(text("SELECT current_setting('server_version_num')::int")) >= 170000
    assert connection.scalar(text("SELECT postgis_version()"))
    assert connection.scalar(text("SELECT version_num FROM alembic_version")) == SCHEMA_REVISION


def test_duplicate_membership_is_rejected_by_database(connection, campaign):
    user_id, _, campaign_id = campaign
    insert = text("INSERT INTO wardwatch.campaign_members (campaign_id,user_id) VALUES (:c,:u)")
    connection.execute(insert, {"c": campaign_id, "u": user_id})
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(insert, {"c": campaign_id, "u": user_id})
    assert connection.scalar(text("SELECT count(*) FROM wardwatch.campaign_members WHERE campaign_id=:c"),
                             {"c": campaign_id}) == 1


def test_same_user_cannot_vote_twice_in_one_review_round(connection, campaign):
    user_id, _, campaign_id = campaign
    insert = text("""INSERT INTO wardwatch.verification_votes (campaign_id,user_id,review_round,outcome)
        VALUES (:c,:u,1,'needs_review')""")
    connection.execute(insert, {"c": campaign_id, "u": user_id})
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(insert, {"c": campaign_id, "u": user_id})


def test_geography_radius_uses_meters_and_does_not_scan_an_arbitrary_first_batch(connection, campaign):
    user_id, workspace_id, campaign_id = campaign
    connection.execute(text("""INSERT INTO wardwatch.campaigns
        (workspace_id,creator_id,title,description,issue_type,location)
        SELECT :w,:u,'Far away fixture','Synthetic issue','pothole',
            ST_SetSRID(ST_MakePoint(73.85,19.10),4326)::geography FROM generate_series(1,250)"""),
        {"w": workspace_id, "u": user_id})
    rows = connection.execute(text("""SELECT id FROM wardwatch.campaigns
        WHERE workspace_id=:w AND ST_DWithin(location,
        ST_SetSRID(ST_MakePoint(72.8501,19.1001),4326)::geography,50)"""), {"w": workspace_id}).scalars().all()
    assert rows == [campaign_id]
    assert connection.scalar(text("""SELECT ST_DWithin(location,
        ST_SetSRID(ST_MakePoint(73.85,19.10),4326)::geography,2000)
        FROM wardwatch.campaigns WHERE id=:c"""), {"c": campaign_id}) is False
    assert connection.scalar(text("""SELECT count(*) FROM pg_indexes WHERE schemaname='wardwatch'
        AND tablename='campaigns' AND indexdef ILIKE '%using gist%'""")) == 1


def test_browser_role_cannot_bypass_api_with_direct_private_table_access(connection):
    assert connection.scalar(text("SELECT to_regclass('wardwatch.campaigns')")) is not None
    role = "browser_test_" + uuid4().hex
    connection.exec_driver_sql(f'CREATE ROLE "{role}" NOLOGIN')
    connection.exec_driver_sql(f'SET LOCAL ROLE "{role}"')
    with pytest.raises(ProgrammingError) as denied, connection.begin_nested():
        connection.execute(text("SELECT * FROM wardwatch.campaigns"))
    assert denied.value.orig.sqlstate == "42501"  # Insufficient privilege, not a missing table.
    connection.exec_driver_sql("RESET ROLE")


def test_ready_checks_the_actual_migrated_database(connection):
    settings = Settings(_env_file=None, database_url=connection.engine.url.render_as_string(hide_password=False))
    with TestClient(create_app(settings)) as client:
        response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_photo_cannot_be_attached_to_a_different_workspace(connection, campaign):
    user_id, _, campaign_id = campaign
    workspace_id = uuid4()
    connection.execute(text("INSERT INTO wardwatch.workspaces (id,name) VALUES (:w,'Another fixture')"),
                       {"w": workspace_id})
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(text("""INSERT INTO wardwatch.photos
            (workspace_id,owner_id,campaign_id,object_key,kind)
            VALUES (:w,:u,:c,:k,'initial')"""),
            {"w": workspace_id, "u": user_id, "c": campaign_id, "k": str(uuid4())})


def test_ready_photo_requires_complete_sanitized_metadata(connection, campaign):
    user_id, workspace_id, campaign_id = campaign
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(text("""INSERT INTO wardwatch.photos
            (workspace_id,owner_id,campaign_id,object_key,kind,state)
            VALUES (:w,:u,:c,:k,'initial','ready')"""),
            {"w": workspace_id, "u": user_id, "c": campaign_id, "k": str(uuid4())})
