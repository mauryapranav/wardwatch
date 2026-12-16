import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import SecretStr

from scripts import create_demo_workspace


@pytest.mark.parametrize('environment,url', [
    ('production', 'postgresql+psycopg://test:password@localhost/wardwatch_test'),
    ('development', 'postgresql+psycopg://test:password@outside.invalid/wardwatch_test'),
    ('development', 'postgresql+psycopg://test:password@localhost/real_user_data'),
])
def test_provisioning_refuses_non_local_or_non_test_targets(monkeypatch, environment, url):
    monkeypatch.setattr(sys, 'argv', ['create_demo_workspace', '--user', str(uuid4())])
    monkeypatch.setattr(create_demo_workspace, 'Settings', lambda: SimpleNamespace(
        environment=environment, database_url=SecretStr(url)))
    monkeypatch.setattr(create_demo_workspace, 'create_engine', lambda *a, **k: pytest.fail('Must refuse before connecting'))
    with pytest.raises(SystemExit) as denied:
        create_demo_workspace.main()
    assert denied.value.code == 2
