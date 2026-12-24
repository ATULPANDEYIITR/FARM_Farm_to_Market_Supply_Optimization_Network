import os
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CliSafetyTests(unittest.TestCase):
    def test_non_loopback_bind_requires_explicit_opt_in(self):
        env = dict(os.environ)
        env.pop("FARM_ALLOW_REMOTE", None)
        result = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), "serve", "--host", "0.0.0.0", "--port", "8765"],
            cwd=ROOT, env=env, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Refusing remote binding", result.stderr)

    def test_invalid_port_is_rejected(self):
        env = dict(os.environ)
        env.pop("FARM_ALLOW_REMOTE", None)
        result = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), "serve", "--host", "127.0.0.1", "--port", "70000"],
            cwd=ROOT, env=env, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("between 1 and 65535", result.stderr)


if __name__ == "__main__":
    unittest.main()
