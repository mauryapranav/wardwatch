"""Real, rollback-isolated PostGIS fixtures and locally signed identity tokens."""

import json
import os
import time
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from api.access import database
from api.identity import TokenVerifier
from api.main import create_app
from api.settings import Settings


@pytest.fixture
def connection():
    url = os.environ.get('WARDWATCH_TEST_DATABASE_URL') or dotenv_values('.env').get('WARDWATCH_TEST_DATABASE_URL')
    if not url:
        pytest.fail('Configure the dedicated local PostGIS test database')
    parsed = make_url(url)
    if parsed.host not in {'127.0.0.1', 'localhost'} or parsed.database != 'wardwatch_test':
        pytest.fail('Refusing integration writes outside a local wardwatch_test database')
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                yield connection
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


@pytest.fixture
def signed_client(connection):
    key = ec.generate_private_key(ec.SECP256R1())
    public = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(key.public_key()))
    public.update(kid='integration-key', alg='ES256')
    issuer = 'https://integration.supabase.co/auth/v1'
    app = create_app(Settings(_env_file=None, database_url=None, supabase_url='https://integration.supabase.co'))
    app.state.token_verifier = TokenVerifier(issuer, transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={'keys': [public]})))
    def request_transaction():
        with connection.begin_nested():
            yield connection
    app.dependency_overrides[database] = request_transaction

    def headers(user_id=None, **changes):
        claims = dict(sub=str(user_id or uuid4()), iss=issuer, aud='authenticated', role='authenticated',
                      iat=int(time.time()), exp=int(time.time()) + 300)
        claims.update(changes)
        token = jwt.encode(claims, key, algorithm='ES256', headers={'kid': 'integration-key'})
        return {'Authorization': 'Bearer ' + token}

    with TestClient(app) as client:
        yield client, headers


@pytest.fixture
def workspace(connection):
    result = {key: uuid4() for key in ('id', 'owner', 'member', 'reviewer', 'outsider')}
    connection.execute(text("INSERT INTO wardwatch.workspaces(id,name) VALUES (:id,'Synthetic test workspace')"), result)
    for key in ('owner', 'member', 'reviewer', 'outsider'):
        connection.execute(text("INSERT INTO wardwatch.profiles(user_id,display_name) VALUES (:u,'Fixture')"),
                           {'u': result[key]})
        if key != 'outsider':
            connection.execute(text('INSERT INTO wardwatch.workspace_roles VALUES (:w,:u,:role)'),
                {'w': result['id'], 'u': result[key], 'role': 'reviewer' if key == 'reviewer' else 'citizen'})
    return result
