"""Pure mocks: no process execution, PostgreSQL, network or model access."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

MODULE = Path(__file__).with_name("postgres-backup.py")
spec = importlib.util.spec_from_file_location("postgres_backup", MODULE)
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


class FakeRunner:
    def __init__(self, *, users=4, fail=None):
        self.calls = []
        self.users = users
        self.fail = fail

    def run(self, args, env, *, capture=False):
        self.calls.append((args, env))
        if args[0] == self.fail:
            raise backup.BackupError("simulated_failure")
        if args[0] == "pg_dump":
            Path(args[args.index("--file") + 1]).write_bytes(b"PGDMP-mock")
        elif args[0] == "age":
            output = Path(args[args.index("--output") + 1])
            source = Path(args[-1]).read_bytes()
            output.write_bytes(b"encrypted:" + source if "--encrypt" in args else source.removeprefix(b"encrypted:"))
        elif capture:
            return str(self.users if "public.users" in args[-1] else 2)
        return ""


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.url = ("postgresql://member:" + "secret%21@example.invalid:5432/blinkai?sslmode=verify-full")

    def tearDown(self):
        self.tmp.cleanup()

    def fixture(self):
        runner = FakeRunner()
        result = backup.backup(self.url, self.root / "private", "age1publicexample", runner)
        identity = self.root / "identity.txt"
        identity.write_text("mock-identity")
        identity.chmod(0o600)
        return Path(result["archive"]), Path(result["manifest"]), identity, runner

    def test_backup_encrypts_and_never_places_password_in_args_or_manifest(self):
        archive, manifest, _, runner = self.fixture()
        self.assertTrue(archive.read_bytes().startswith(b"encrypted:"))
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
        self.assertEqual(manifest.stat().st_mode & 0o777, 0o600)
        self.assertFalse(json.loads(manifest.read_text())["restore_verified"])
        self.assertNotIn("secret", manifest.read_text())
        for args, _ in runner.calls:
            self.assertNotIn("secret", " ".join(args))
        self.assertEqual(runner.calls[0][1]["PGPASSWORD"], "secret!")
        self.assertEqual(sorted(p.suffix for p in archive.parent.iterdir()), [".age", ".json"])

    def test_encryption_failure_never_publishes_plaintext(self):
        with self.assertRaises(backup.BackupError):
            backup.backup(self.url, self.root / "private", "age1publicexample", FakeRunner(fail="age"))
        self.assertEqual(list((self.root / "private").iterdir()), [])

    def test_restore_really_runs_pg_restore_and_counts_then_drops_scratch(self):
        archive, manifest, identity, _ = self.fixture()
        runner = FakeRunner()
        result = backup.restore_verify(archive, manifest, identity,
                                       ("postgresql://test:" + "secret@127.0.0.1:55432/postgres"), 1, runner)
        self.assertEqual(result["status"], "restore_verified")
        self.assertEqual(result["counts"]["users"], 4)
        restore = next(args for args, _ in runner.calls if args[0] == "pg_restore")
        self.assertIn("--single-transaction", restore)
        self.assertTrue(runner.calls[-1][0][-1].startswith('DROP DATABASE "blink_restore_verify_'))
        self.assertNotIn("postgresql://", " ".join(restore))

    def test_restore_failure_cleans_only_generated_database(self):
        archive, manifest, identity, _ = self.fixture()
        runner = FakeRunner(fail="pg_restore")
        with self.assertRaises(backup.BackupError):
            backup.restore_verify(archive, manifest, identity,
                                  "postgresql://test@127.0.0.1:55432/postgres", 1, runner)
        self.assertTrue(runner.calls[-1][0][-1].startswith('DROP DATABASE "blink_restore_verify_'))

    def test_empty_user_database_is_not_claimed_recovered(self):
        archive, manifest, identity, _ = self.fixture()
        with self.assertRaisesRegex(backup.BackupError, "below_required"):
            backup.restore_verify(archive, manifest, identity,
                                  "postgresql://test@127.0.0.1:55432/postgres", 1, FakeRunner(users=0))

    def test_unsafe_restore_targets_and_tampered_archives_rejected_before_process(self):
        archive, manifest, identity, _ = self.fixture()
        for url in (self.url, "postgresql://test@127.0.0.1:5432/postgres"):
            runner = FakeRunner()
            with self.assertRaisesRegex(backup.BackupError, "isolated_loopback"):
                backup.restore_verify(archive, manifest, identity, url, 1, runner)
            self.assertEqual(runner.calls, [])
        archive.write_bytes(b"tampered")
        runner = FakeRunner()
        with self.assertRaisesRegex(backup.BackupError, "manifest_mismatch"):
            backup.restore_verify(archive, manifest, identity,
                                  "postgresql://test@127.0.0.1:55432/postgres", 1, runner)
        self.assertEqual(runner.calls, [])

    def test_world_readable_output_directory_is_rejected(self):
        folder = self.root / "public"
        folder.mkdir(mode=0o755)
        folder.chmod(0o755)
        with self.assertRaisesRegex(backup.BackupError, "private_0700"):
            backup.backup(self.url, folder, "age1publicexample", FakeRunner())

    def test_connection_config_rejects_options_and_keeps_tls(self):
        self.assertEqual(backup.connection_env(self.url)["PGSSLMODE"], "verify-full")
        with self.assertRaises(backup.BackupError):
            backup.connection_env(self.url + "&options=-c%20foo")


if __name__ == "__main__":
    unittest.main()
