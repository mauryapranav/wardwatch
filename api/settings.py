"""Typed configuration. Credentials are redacted in representations."""
from pathlib import Path
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WARDWATCH_", env_file=".env", extra="ignore", hide_input_in_errors=True,
    )
    environment: Literal['development', 'test', 'production'] = "development"
    database_url: SecretStr | None = None
    supabase_url: str | None = None
    supabase_publishable_key: str | None = None
    local_photo_dir: Path | None = None
    cors_origins: list[str] = Field(default_factory=list)
    web_dist: Path = Path(__file__).resolve().parents[1] / "web" / "dist"

    @model_validator(mode='after')
    def private_development_storage(self):
        if self.local_photo_dir is not None:
            if self.environment == 'production':
                raise ValueError('Local photo storage is development-only')
            root = self.local_photo_dir.resolve()
            web = Path(__file__).resolve().parents[1] / 'web'
            if root.is_relative_to(web) or root.is_relative_to(self.web_dist.resolve()):
                raise ValueError('Photo storage must be outside public web directories')
        return self

    @field_validator('supabase_url')
    @classmethod
    def trusted_auth_origin(cls, value):
        if value is not None:
            parsed = urlsplit(value)
            if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                    or parsed.port is not None or parsed.path not in ('', '/') or parsed.query or parsed.fragment
                    or any(character.isspace() for character in value)
                    or not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', parsed.hostname)):
                raise ValueError('Use the HTTPS origin of the trusted Supabase project')
            return 'https://' + parsed.hostname
        return value

    @field_validator('supabase_publishable_key')
    @classmethod
    def public_key_only(cls, value):
        if value is not None and (not value.startswith('sb_publishable_') or len(value) > 300):
            raise ValueError('Use a Supabase publishable key, never a secret or service-role key')
        return value

    @field_validator("database_url")
    @classmethod
    def postgres_only(cls, value):
        if value is not None and not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("Use a PostgreSQL psycopg connection URL")
        return value

    @field_validator("cors_origins")
    @classmethod
    def explicit_origins(cls, values):
        if any(value == "*" or not value.startswith(("http://", "https://")) for value in values):
            raise ValueError("CORS requires explicit HTTP(S) origins")
        return values
