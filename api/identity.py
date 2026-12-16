"""Supabase asymmetric JWT verification. No legacy Firebase initialization."""

import json
import time
from dataclasses import dataclass
from threading import Lock
from uuid import UUID

import httpx
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.errors import ServiceError

ALGORITHMS = {'ES256', 'RS256'}
bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Actor:
    user_id: UUID


def invalid_token():
    return ServiceError(401, 'authentication_required', 'Sign in again to continue.')


class TokenVerifier:
    def __init__(self, issuer: str, *, transport=None, clock=time.monotonic):
        self.issuer = issuer
        self._transport, self._clock = transport, clock
        self._keys, self._loaded_at, self._attempted_at = {}, float('-inf'), float('-inf')
        self._lock = Lock()

    def _key(self, kid, algorithm):
        with self._lock:
            now = self._clock()
            cached = self._keys.get((kid, algorithm))
            if cached is not None and now - self._loaded_at < 300:
                return cached
            if now - self._attempted_at < 10:
                if now - self._loaded_at < 300:
                    raise invalid_token()
                raise ServiceError(503, 'identity_unavailable', 'Sign-in verification is temporarily unavailable.')
            self._attempted_at = now
            try:
                with httpx.Client(timeout=5, follow_redirects=False, transport=self._transport) as client:
                    with client.stream('GET', self.issuer + '/.well-known/jwks.json') as response:
                        response.raise_for_status()
                        body = bytearray()
                        for chunk in response.iter_bytes():
                            body.extend(chunk)
                            if len(body) > 65536:
                                raise ValueError('Oversized key set')
                data = json.loads(body)
                if not isinstance(data, dict) or not isinstance(data.get('keys'), list) or len(data['keys']) > 20:
                    raise ValueError('Invalid key set')
                keys = {}
                for key in data['keys']:
                    if key.get('alg') not in ALGORITHMS or key.get('use', 'sig') != 'sig':
                        continue
                    if 'key_ops' in key and 'verify' not in key['key_ops']:
                        continue
                    key_id = key.get('kid')
                    if not isinstance(key_id, str) or not 1 <= len(key_id) <= 128:
                        continue
                    keys[(key_id, key['alg'])] = jwt.PyJWK.from_dict(key).key
                self._keys, self._loaded_at = keys, now
            except (httpx.HTTPError, ValueError, TypeError, KeyError, jwt.PyJWTError, AttributeError):
                raise ServiceError(503, 'identity_unavailable', 'Sign-in verification is temporarily unavailable.') from None
            if (kid, algorithm) not in self._keys:
                raise invalid_token()
            return self._keys[(kid, algorithm)]

    def verify(self, token: str) -> Actor:
        try:
            if len(token) > 8192:
                raise jwt.InvalidTokenError()
            header = jwt.get_unverified_header(token)
            alg, kid = header.get('alg'), header.get('kid')
            if alg not in ALGORITHMS or not isinstance(kid, str) or not 1 <= len(kid) <= 128:
                raise jwt.InvalidTokenError()
            key = self._key(kid, alg)
            claims = jwt.decode(token, key, algorithms=[alg], issuer=self.issuer, audience='authenticated',
                                options={'require': ['sub', 'iss', 'aud', 'exp', 'iat', 'role']})
            if claims['role'] != 'authenticated' or claims.get('is_anonymous', False) is not False:
                raise jwt.InvalidTokenError()
            if type(claims['exp']) is not int or type(claims['iat']) is not int:
                raise jwt.InvalidTokenError()
            return Actor(UUID(claims['sub']))
        except (jwt.PyJWTError, ValueError, TypeError, AttributeError):
            raise invalid_token() from None


def current_actor(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None:
        raise invalid_token()
    verifier = request.app.state.token_verifier
    if verifier is None:
        raise ServiceError(503, 'identity_not_configured', 'Sign-in is not configured yet.')
    return verifier.verify(credentials.credentials)
