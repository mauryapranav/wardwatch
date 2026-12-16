"""No network is needed to verify independent lazy secret loading."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SecretStoreTests(unittest.TestCase):
    def store(self, loader):
        from api.secret_store import Secrets
        return Secrets(loader=loader)

    def test_one_secret_does_not_require_unrelated_credentials(self):
        calls = []

        def loader(name):
            calls.append(name)
            if name != "maps-api-key":
                raise RuntimeError("Unrelated secret unavailable")
            return "canary-value"

        store = self.store(loader)
        self.assertEqual(calls, [])
        self.assertEqual(store.MAPS_API_KEY, "canary-value")
        self.assertEqual(store.MAPS_API_KEY, "canary-value")
        self.assertEqual(calls, ["maps-api-key"])

    def test_failure_is_not_cached_forever(self):
        results = iter([RuntimeError("temporary"), "recovered"])

        def loader(name):
            result = next(results)
            if isinstance(result, Exception):
                raise result
            return result

        store = self.store(loader)
        with self.assertRaises(RuntimeError):
            _ = store.GEMINI_API_KEY
        self.assertEqual(store.GEMINI_API_KEY, "recovered")

    def test_imports_do_not_make_network_calls_and_stdlib_secrets_is_not_shadowed(self):
        result = subprocess.run(
            [sys.executable, "-B", "-c", "import secrets; print(len(secrets.token_hex(8))); import secret_store"],
            cwd=ROOT / "api", capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "16")


if __name__ == "__main__":
    unittest.main()
