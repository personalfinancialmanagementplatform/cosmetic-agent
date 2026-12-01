"""Exercise the deployment dispatcher in a temporary tree, with no services."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class OfflineVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        runtime = self.root / "ops/runtime"
        runtime.mkdir(parents=True)
        self.script = runtime / "verify_platform.sh"
        shutil.copyfile(Path(__file__).with_name("verify_platform.sh"), self.script)
        backend = self.root / "cosmetic-agent"
        (backend / "scripts").mkdir(parents=True)
        (backend / "scripts/catalog_source_api.py").write_text("print('offline-index')\n")
        (backend / ".env").write_text("echo ENV_MUST_NOT_BE_SOURCED; exit 99\n")
        (runtime / "status-production.sh").write_text("echo explicit-status-stub\n")

    def run_script(self, *args):
        return subprocess.run(
            ["/bin/bash", str(self.script), *args],
            env={"PATH": os.defpath, "BACKEND_PYTHON": sys.executable},
            capture_output=True, text=True, timeout=5,
        )

    def test_default_stays_offline_and_does_not_certify_release(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("offline-index", result.stdout)
        self.assertNotIn("ENV_MUST_NOT_BE_SOURCED", result.stdout)
        self.assertNotIn("explicit-status-stub", result.stdout)

    def test_status_requires_explicit_option(self):
        result = self.run_script("--status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "explicit-status-stub")

    def test_unknown_or_extra_options_do_not_run_checks(self):
        for args in [("--live",), ("--offline", "--status")]:
            result = self.run_script(*args)
            self.assertEqual(result.returncode, 64)
            self.assertEqual(result.stdout, "")

    def test_local_validation_cannot_accidentally_run_full_suite(self):
        script = Path(__file__).with_name("validate-platform.sh")
        result = subprocess.run(
            ["/bin/bash", str(script), "--full-ci"],
            env={"PATH": os.defpath}, capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(result.returncode, 64)
        self.assertIn("local default is bounded mocks", result.stderr)


if __name__ == "__main__":
    unittest.main()
