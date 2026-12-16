"""Reproducible local checks; use --database and --security for additional gates."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_SCOPE = [
    "api/main.py", "api/settings.py", "api/logging_config.py", "api/secret_store.py",
    "api/identity.py", "api/access.py", "api/errors.py", "api/profile_routes.py",
    "api/images.py", "api/photo_routes.py", "api/body_limit.py",
    "api/schema.py", "api/campaign_models.py", "api/campaign_routes.py", "api/campaign_service.py",
    "api/tests", "tests", "scripts/upgrade_log.py", "scripts/seed_safety.py",
    "scripts/init_local_env.py", "scripts/check.py", "migrations",
    "scripts/create_demo_workspace.py", "scripts/start_demo.py", "scripts/local_demo.py",
    "scripts/demo_area.py", "scripts/demo_progress.py", "scripts/demo_seed.py",
]


def run(arguments, cwd=ROOT):
    subprocess.run(arguments, cwd=cwd, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", action="store_true", help="Run dedicated local PostGIS tests")
    parser.add_argument("--security", action="store_true", help="Include current vulnerability advisories")
    args = parser.parse_args()
    npm = shutil.which("npm")
    if not npm:
        parser.error("Install Node.js/npm before running web checks")
    try:
        run([sys.executable, "-m", "ruff", "check", *PYTHON_SCOPE])
        run([sys.executable, "-m", "pytest", "-m", "not integration", "-q"])
        run([npm, "test", "--", "--reporter=dot"], ROOT / "web")
        run([npm, "run", "build"], ROOT / "web")
        if args.database:
            run([sys.executable, "-m", "pytest", "api/tests/integration", "-q"])
        if args.security:
            run([npm, "audit", "--audit-level=low"], ROOT / "web")
            run([sys.executable, "-m", "pip_audit", "--progress-spinner", "off"])
    except subprocess.CalledProcessError as exc:
        return exc.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
