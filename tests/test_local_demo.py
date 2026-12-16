

import pytest
from pydantic import SecretStr

from api.identity import Actor
from api.settings import Settings
from scripts.local_demo import LocalTokens, RESIDENTS, build_app, validate_settings


def test_tokens_are_random_process_local_and_map_to_two_users():
    first, second = LocalTokens(), LocalTokens()
    assert len(first.tokens) == 2
    assert set(first.tokens).isdisjoint(second.tokens)
    for token, user_id in first.tokens.items():
        assert first.verify(token) == Actor(user_id)
    with pytest.raises(Exception):
        first.verify('invalid')


def test_refuses_hosted_or_remote_database():
    base = dict(_env_file=None, database_url=SecretStr('postgresql+psycopg://u:p@127.0.0.1/db'),
                local_photo_dir='/tmp/wardwatch-demo-photos')
    with pytest.raises(ValueError):
        validate_settings(Settings(**base))
    remote = dict(base, database_url=SecretStr('postgresql+psycopg://u:p@example.com/wardwatch_test'))
    with pytest.raises(ValueError):
        validate_settings(Settings(**remote))
    valid = dict(base, database_url=SecretStr('postgresql+psycopg://u:p@127.0.0.1/wardwatch_test'))
    assert validate_settings(Settings(**valid)).database == 'wardwatch_test'


def test_config_has_two_ephemeral_accounts_and_boundary_blocks_other_hosts(tmp_path):
    from fastapi.testclient import TestClient
    app = build_app(Settings(_env_file=None, environment='development', local_photo_dir=tmp_path, database_url='postgresql+psycopg://u:p@127.0.0.1/wardwatch_test'))
    with TestClient(app, base_url='http://127.0.0.1:8091') as client:
        config = client.get('/api/v1/client-config').json()
        assert config['configured'] is False and config['demo'] is True
        assert [item['label'] for item in config['residents']] == [label for label, _ in RESIDENTS]
        assert client.get('/health', headers={'host': 'example.com'}).status_code == 403
