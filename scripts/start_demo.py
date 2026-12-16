"""Start the local demo from a configured checkout without changing hosted settings."""
import shutil
import subprocess
import sys
from pathlib import Path

from api.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


def main():
    settings = Settings()
    if settings.environment != "development" or settings.supabase_url or settings.supabase_publishable_key:
        raise SystemExit("Demo requires development settings without Supabase credentials.")
    from sqlalchemy.engine import make_url
    if not settings.database_url:
        raise SystemExit("Run python scripts/init_local_env.py in an unconfigured checkout first.")
    url = make_url(settings.database_url.get_secret_value())
    if (url.host != "127.0.0.1" or url.port != 55432 or url.database != "wardwatch_test" or url.query):
        raise SystemExit("Use the default local wardwatch_test configuration.")
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("Install Node.js with npm before starting the demo.")
    if subprocess.run(["docker", "info"], capture_output=True).returncode:
        subprocess.run(["docker", "desktop", "start"], check=True)
    subprocess.run(["docker", "compose", "up", "-d", "--wait", "db"], check=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    web = ROOT / "web"
    if not (web / "node_modules" / "vite").exists():
        subprocess.run([npm, "ci", "--ignore-scripts"], cwd=web, check=True)
    subprocess.run([npm, "run", "build"], cwd=web, check=True)
    print("Open http://127.0.0.1:8091/ after startup. Stop with Ctrl+C.", flush=True)
    from scripts.local_demo import main as serve
    serve()


if __name__ == "__main__":
    main()
