"""Create an ignored local test database configuration without printing secrets."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
path = root / ".env"
if path.exists():
    raise SystemExit(".env already exists; leave it unchanged and configure it manually")
password = secrets.token_hex(24)
url = f"postgresql+psycopg://wardwatch:{password}@127.0.0.1:55432/wardwatch_test"
with path.open("x", encoding="utf-8") as handle:
    handle.write(
        f"WARDWATCH_DEV_DB_PASSWORD={password}\nWARDWATCH_DATABASE_URL={url}\n"
        f"WARDWATCH_TEST_DATABASE_URL={url}\nWARDWATCH_ENVIRONMENT=development\n"
    )
print("Created ignored .env for the loopback-only wardwatch_test database. No secrets printed.")
