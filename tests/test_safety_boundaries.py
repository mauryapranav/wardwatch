"""Regression tests for the audited log leak and unsafe legacy actions."""

import io
import json
import logging
import os
import subprocess
import sys
import unittest
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


class SafetyBoundaryTests(unittest.TestCase):
    def test_http_request_logs_do_not_contain_credentials_or_exact_location(self):
        from api.logging_config import configure_logging

        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        root = logging.getLogger()
        previous = root.level
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        self.addCleanup(root.setLevel, previous)
        configure_logging()
        transport = httpx.MockTransport(lambda request: httpx.Response(200))
        with httpx.Client(transport=transport) as client:
            client.get("https://example.invalid/geocode", params={
                "key": "AUDIT_SECRET_CANARY", "latlng": "19.123456,72.654321",
            })
        logging.getLogger("wardwatch").info("Safe operational event")
        self.assertIn("Safe operational event", stream.getvalue())
        for value in ["AUDIT_SECRET_CANARY", "19.123456", "72.654321"]:
            self.assertNotIn(value, stream.getvalue())

    def test_firebase_config_cannot_publish_fake_pages_or_legacy_functions(self):
        config = json.loads((ROOT / "firebase/firebase.json").read_text())
        self.assertNotIn("hosting", config)
        self.assertNotIn("functions", config)

    def test_legacy_seeders_refuse_cloud_access_before_importing_sdks(self):
        environment = os.environ.copy()
        for name in ["FIRESTORE_EMULATOR_HOST", "PROJECT_ID"]:
            environment.pop(name, None)
        for script in ["mock_data.py", "seed_mock_data.py"]:
            with self.subTest(script=script):
                result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / script)],
                                        env=environment, capture_output=True, text=True, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("demo-", result.stderr)
                self.assertIn("FIRESTORE_EMULATOR_HOST", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_new_documentation_and_lockfiles_are_not_ignored(self):
        result = subprocess.run(
            ["git", "check-ignore", "README.md", "UPGRADE_LOG.md", "uv.lock", "web/package-lock.json"],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 1, result.stdout)


if __name__ == "__main__":
    unittest.main()
