"""Only the newly introduced NFS receipt boundary; no network or subprocess."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import install_training_py311_rocm64 as entry


class MappedOwnerChecks(unittest.TestCase):
    def setUp(self):
        self.cache = entry.ROOT / "blink-runtime/src/fixture/wheelhouse"
        self.mode = SimpleNamespace(st_dev=243, st_ino=123, st_uid=65534)
        self.mount = {"source": entry.EXPECTED_NFS, "target": str(entry.ROOT), "fstype": "nfs4"}
        self.record = {"schema_version": 1, "profile": entry.PROFILE_ID, "caller_euid": 0,
                       "cache_path": str(self.cache), "cache_device": 243, "cache_inode": 123,
                       "cache_uid": 65534, "probe_uid": 65534, "cache_mode": 0o700,
                       "read_write_rename_delete_ok": True, "mount_source": entry.EXPECTED_NFS,
                       "mount_target": str(entry.ROOT), "mount_fstype": "nfs4",
                       "created_utc": datetime.now(timezone.utc).isoformat()}

    def test_bound_mapping_receipt_accepted(self):
        entry.validate_mapped_owner(self.record, self.cache, self.mode, self.mount, 0)

    def test_no_blanket_anonymous_uid_allowlist(self):
        for key, value in (("probe_uid", 0), ("caller_euid", 501), ("read_write_rename_delete_ok", False)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                entry.validate_mapped_owner(self.record | {key: value}, self.cache, self.mode, self.mount, 0)

    def test_receipt_cannot_move_to_another_directory_or_mount(self):
        for key, value in (("cache_inode", 124), ("cache_device", 999), ("cache_path", "/elsewhere"),
                           ("mount_source", "other:/volume"), ("mount_fstype", "ext4")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                entry.validate_mapped_owner(self.record | {key: value}, self.cache, self.mode, self.mount, 0)

    def test_expired_and_future_receipts_rejected(self):
        for delta in (timedelta(days=-2), timedelta(hours=1)):
            changed = self.record | {"created_utc": (datetime.now(timezone.utc) + delta).isoformat()}
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                entry.validate_mapped_owner(changed, self.cache, self.mode, self.mount, 0)

    def test_mapped_cache_needs_explicit_evidence(self):
        mode = SimpleNamespace(st_mode=0o40700, st_uid=65534)
        with patch.object(Path, "stat", return_value=mode), patch.object(entry.os, "geteuid", return_value=0):
            with self.assertRaisesRegex(ValueError, "explicit"):
                entry.check_cache_owner(self.cache, self.mount)

    def test_world_readable_cache_is_rejected_even_for_direct_uid(self):
        mode = SimpleNamespace(st_mode=0o40755, st_uid=0)
        with patch.object(Path, "stat", return_value=mode), patch.object(entry.os, "geteuid", return_value=0):
            with self.assertRaisesRegex(ValueError, "0700"):
                entry.check_cache_owner(self.cache, self.mount)

    def test_download_redirects_cannot_leave_official_https(self):
        from prepare_training_py311_wheels import approved_url
        approved_url("https://download-r2.pytorch.org/whl/test.whl")
        for url in ("http://download.pytorch.org/test.whl", "https://example.com/file.whl", "https://user:password@files.pythonhosted.org/file.whl"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                approved_url(url)


if __name__ == "__main__":
    unittest.main()
