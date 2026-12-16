import json
import time
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from api.identity import TokenVerifier
from api.errors import ServiceError
from api.main import create_app
from api.settings import Settings

ISSUER = 'https://auth-test.supabase.co/auth/v1'


@pytest.fixture
def signing():
    key = ec.generate_private_key(ec.SECP256R1())
    public = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(key.public_key()))
    public.update(kid='test-key', alg='ES256', use='sig')
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(200, json={'keys': [public]})

    verifier = TokenVerifier(ISSUER, transport=httpx.MockTransport(respond))

    def token(**changes):
        claims = dict(sub=str(uuid4()), iss=ISSUER, aud='authenticated', role='authenticated',
                      iat=int(time.time()), exp=int(time.time()) + 300)
        claims.update(changes)
        return jwt.encode(claims, key, algorithm='ES256', headers={'kid': 'test-key'})
    return verifier, token, calls


def test_verified_subject_comes_from_signature_and_keys_are_cached(signing):
    verifier, token, calls = signing
    user_id = uuid4()
    assert verifier.verify(token(sub=str(user_id))).user_id == user_id
    verifier.verify(token())
    assert len(calls) == 1
    assert str(calls[0].url) == ISSUER + '/.well-known/jwks.json'


def test_modified_signature_is_rejected(signing):
    verifier, token, _ = signing
    parts = token().split('.')
    parts[2] = ('A' if parts[2][0] != 'A' else 'B') + parts[2][1:]
    with pytest.raises(ServiceError) as denied:
        verifier.verify('.'.join(parts))
    assert denied.value.status == 401


def test_key_rotation_refresh_and_expiry_use_bounded_cache():
    private = [ec.generate_private_key(ec.SECP256R1()) for _ in range(2)]
    public = [json.loads(jwt.algorithms.ECAlgorithm.to_jwk(key.public_key())) for key in private]
    for index, key in enumerate(public):
        key.update(kid=f'key-{index}', alg='ES256')
    now, active, calls = [0], [public[0]], []

    def response(request):
        calls.append(request)
        return httpx.Response(200, json={'keys': active})

    def token(index):
        claims = dict(sub=str(uuid4()), iss=ISSUER, aud='authenticated', role='authenticated',
                      iat=int(time.time()), exp=int(time.time()) + 300)
        return jwt.encode(claims, private[index], algorithm='ES256', headers={'kid': f'key-{index}'})

    verifier = TokenVerifier(ISSUER, transport=httpx.MockTransport(response), clock=lambda: now[0])
    verifier.verify(token(0))
    active[:] = [public[1]]
    now[0] = 11
    verifier.verify(token(1))
    assert len(calls) == 2
    with pytest.raises(ServiceError):
        verifier.verify(token(0))
    assert len(calls) == 2
    now[0] = 312
    verifier.verify(token(1))
    assert len(calls) == 3


@pytest.mark.parametrize('changes', [
    {'iss': 'https://attacker.invalid'}, {'aud': 'another-app'}, {'exp': 1},
    {'sub': 'not-a-user-id'}, {'role': 'service_role'}, {'is_anonymous': True},
    {'iat': int(time.time()) + 3600}, {'exp': None},
])
def test_invalid_or_privileged_tokens_are_rejected(signing, changes):
    verifier, token, _ = signing
    with pytest.raises(ServiceError) as denied:
        verifier.verify(token(**changes))
    assert denied.value.status == 401


def test_symmetric_tokens_are_rejected_before_network(signing):
    verifier, _, calls = signing
    with pytest.raises(ServiceError):
        verifier.verify(jwt.encode({'sub': str(uuid4())}, 'attacker-secret-with-at-least-32-bytes', algorithm='HS256'))
    assert calls == []


def test_unknown_keys_cannot_trigger_unbounded_refresh(signing):
    verifier, token, calls = signing
    valid = token()
    verifier.verify(valid)
    parts = valid.split('.')
    parts[0] = jwt.utils.base64url_encode(json.dumps({'alg': 'ES256', 'kid': 'unknown'}).encode()).decode()
    for _ in range(8):
        with pytest.raises(ServiceError):
            verifier.verify('.'.join(parts))
    assert len(calls) == 1


def test_key_service_failure_is_unavailable_without_echoing_response():
    verifier = TokenVerifier(ISSUER, transport=httpx.MockTransport(
        lambda request: httpx.Response(503, text='PRIVATE_RESPONSE_CANARY')))
    key = ec.generate_private_key(ec.SECP256R1())
    token = jwt.encode({'sub': str(uuid4())}, key, algorithm='ES256', headers={'kid': 'test'})
    with pytest.raises(ServiceError) as denied:
        verifier.verify(token)
    assert denied.value.status == 503
    assert 'PRIVATE_RESPONSE_CANARY' not in str(denied.value)


def test_missing_auth_and_unconfigured_auth_fail_closed():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        assert client.get('/api/v1/me').status_code == 401
        assert client.get('/api/v1/me', headers={'Authorization': 'Bearer untrusted'}).status_code == 503
