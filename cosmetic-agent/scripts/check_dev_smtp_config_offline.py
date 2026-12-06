"""Bounded SMTP configuration checks; no network, mail or real .env access."""
from __future__ import annotations

from contextlib import redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).with_name("configure_dev_smtp.py")
spec = importlib.util.spec_from_file_location("smtp_config_under_test", SOURCE)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {}, clear=True)
        self.environment.start()
        self.network = patch("socket.getaddrinfo", side_effect=AssertionError("Network forbidden"))
        self.network.start()
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / ".env"

    def tearDown(self):
        self.temp.cleanup()
        self.network.stop()
        self.environment.stop()

    def test_existing_env_identity_preserves_explicit_sender_alias(self):
        values = module._settings('SMTP_USERNAME="sender@example.test"\nSMTP_FROM_EMAIL=alias@example.test\n')
        self.assertEqual(module._sender_identity(values), ("sender@example.test", "alias@example.test"))

    def test_process_overrides_and_sender_fallback(self):
        with patch.dict(os.environ, {"SMTP_USERNAME": "process@example.test"}):
            values = module._settings("SMTP_USERNAME=file@example.test\n")
        self.assertEqual(module._sender_identity(values), ("process@example.test", "process@example.test"))

    def test_missing_or_injected_identity_stops_before_prompt_or_network(self):
        with patch.object(module, "ENV_PATH", self.path), patch.object(module.getpass, "getpass", side_effect=AssertionError("Must not prompt")):
            with self.assertRaises(SystemExit):
                module.main()
        with self.assertRaises(SystemExit):
            module._sender_identity({"SMTP_USERNAME": "sender@example.test", "SMTP_FROM_EMAIL": "sender@example.test\nBcc: x@example.test"})
        self.assertFalse(self.path.exists())

    def test_mock_login_updates_only_mail_config_and_preserves_reset_secret(self):
        original = "SMTP_USERNAME=sender@example.test\nSMTP_FROM_EMAIL=alias@example.test\nPASSWORD_RESET_SECRET=offline-fixture-existing-signing-secret\nUNRELATED_SETTING=keep\n"
        self.path.write_text(original)
        with patch.object(module, "ENV_PATH", self.path), patch.object(module.getpass, "getpass", return_value="offlinefixtureappsecret"), patch.object(module, "IPv4SMTPSSL") as client, redirect_stdout(io.StringIO()):
            module.main()
        client.return_value.__enter__.return_value.login.assert_called_once_with("sender@example.test", "offlinefixtureappsecret")
        result = module._settings(self.path.read_text())
        self.assertEqual(result["SMTP_FROM_EMAIL"], "alias@example.test")
        self.assertEqual(result["PASSWORD_RESET_SECRET"], "offline-fixture-existing-signing-secret")
        self.assertEqual(result["UNRELATED_SETTING"], "keep")
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_mock_login_failure_does_not_write(self):
        original = "SMTP_USERNAME=sender@example.test\n"
        self.path.write_text(original)
        with patch.object(module, "ENV_PATH", self.path), patch.object(module.getpass, "getpass", return_value="offlinefixtureappsecret"), patch.object(module, "IPv4SMTPSSL", side_effect=RuntimeError("fixture refusal")), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                module.main()
        self.assertEqual(self.path.read_text(), original)

    def test_concurrent_env_edit_is_not_overwritten(self):
        self.path.write_text("SMTP_USERNAME=sender@example.test\n")
        with patch.object(module, "ENV_PATH", self.path), patch.object(module.getpass, "getpass", return_value="offlinefixtureappsecret"), patch.object(module, "IPv4SMTPSSL") as client, redirect_stdout(io.StringIO()):
            client.return_value.__enter__.return_value.login.side_effect = lambda *_: self.path.write_text("changed-by-user\n")
            with self.assertRaises(SystemExit):
                module.main()
        self.assertEqual(self.path.read_text(), "changed-by-user\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
