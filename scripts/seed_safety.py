"""Legacy fixtures may only write to a loopback Firebase demo emulator."""

import os
import re


def require_demo_emulator():
    project = os.environ.get("PROJECT_ID", "")
    host = os.environ.get("FIRESTORE_EMULATOR_HOST", "")
    match = re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\]):([0-9]{1,5})", host)
    if not re.fullmatch(r"demo-[a-z0-9-]+", project) or not match or not 1 <= int(match[1]) <= 65535:
        raise SystemExit(
            "Legacy seeding refused. Set PROJECT_ID to an explicit demo- project and "
            "FIRESTORE_EMULATOR_HOST to a loopback host:port. Cloud seeding is disabled."
        )
    return project
