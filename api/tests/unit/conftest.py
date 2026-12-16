"""Unit tests cannot inherit developer or CI database settings."""

import pytest


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch):
    for name in ("WARDWATCH_DATABASE_URL", "WARDWATCH_ENVIRONMENT", "WARDWATCH_CORS_ORIGINS",
                 "WARDWATCH_SUPABASE_URL", "WARDWATCH_SUPABASE_PUBLISHABLE_KEY", "WARDWATCH_LOCAL_PHOTO_DIR"):
        monkeypatch.delenv(name, raising=False)
