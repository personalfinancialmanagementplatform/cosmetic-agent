"""New installer guards only: fake wheels, no network, subprocess or training."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import install_training_py311_rocm64 as entry


class InstallerGuards(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.block = patch.object(entry.subprocess, "run", side_effect=AssertionError("Subprocess forbidden in offline checks"))
        self.block.start()
        self.addCleanup(self.block.stop)

    def wheel(self, version="1.0", dependency=None):
        cache = self.root / "cache"
        cache.mkdir(exist_ok=True)
        filename = f"example-{version}-py3-none-any.whl"
        wheel = cache / filename
        info = f"Name: example\nVersion: {version}\nRequires-Python: >=3.11\n"
        if dependency:
            info += "Requires-Dist: " + dependency + "\n"
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr(f"example-{version}.dist-info/METADATA", info)
            archive.writestr(f"example-{version}.dist-info/WHEEL", "Wheel-Version: 1.0\nTag: py3-none-any\n")
            archive.writestr("example/__init__.py", "raise RuntimeError('must never import target package')")
        return cache, {"example": {"version": version, "filename": filename, "sha256": entry.sha(wheel)}}

    def test_default_is_read_only_and_never_calls_install_or_host(self):
        stream = io.StringIO()
        with patch.object(entry, "install_fresh", side_effect=AssertionError("must not install")), \
             patch.object(entry, "check_host", side_effect=AssertionError("must not probe host")), \
             patch.object(Path, "mkdir", side_effect=AssertionError("must not create directories")), \
             patch.object(Path, "write_text", side_effect=AssertionError("must not write")), \
             contextlib.redirect_stdout(stream):
            self.assertEqual(entry.main([]), 0)
        result = json.loads(stream.getvalue())
        self.assertEqual(result["mode"], "check_only")
        self.assertFalse(result["installation_performed"])
        self.assertEqual(result["verified_cached_wheels"], 0)

    def test_install_without_both_explicit_acknowledgements_stops_before_host_or_writes(self):
        with patch.object(entry, "check_host", side_effect=AssertionError("must not proceed")):
            for args in (["--install"], ["--install", "--confirm-profile", entry.PROFILE_ID],
                         ["--install", "--host-reviewed", "--confirm-profile", "wrong"]):
                with self.subTest(args=args), self.assertRaisesRegex(ValueError, "requires exact"):
                    entry.main(args)

    def test_changed_lock_is_rejected(self):
        folder = self.root / "profile"
        folder.mkdir()
        for file in entry.PROFILE_DIR.iterdir():
            if file.is_file():
                (folder / file.name).write_bytes(file.read_bytes())
        with (folder / "requirements.lock").open("a") as stream:
            stream.write("# changed\n")
        with self.assertRaisesRegex(ValueError, "Approved lock changed"):
            entry.load_profile(folder)

    def test_existing_empty_nonempty_and_broken_symlink_targets_are_rejected(self):
        parent = self.root / "envs"
        parent.mkdir()
        for kind in ("empty", "nonempty", "broken"):
            target = parent / kind
            if kind == "broken":
                target.symlink_to(self.root / "missing")
            else:
                target.mkdir()
                if kind == "nonempty":
                    (target / "keep").write_text("original")
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                entry.fresh_target(target, parent)
        self.assertEqual((parent / "nonempty/keep").read_text(), "original")
        self.assertEqual(entry.fresh_target(parent / "fresh", parent), parent / "fresh")
        self.assertFalse((parent / "fresh").exists())

    def test_verified_fake_wheel_reads_metadata_without_import(self):
        cache, pins = self.wheel()
        self.assertEqual(len(entry.check_cache(cache, pins, "3.11.1")), 1)

    def test_hash_tamper_missing_and_extra_wheel_rejected(self):
        cache, pins = self.wheel()
        altered = {"example": pins["example"] | {"sha256": "0" * 64}}
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            entry.check_cache(cache, altered, "3.11.1")
        (cache / "extra.whl").write_bytes(b"not approved")
        with self.assertRaisesRegex(ValueError, "exactly"):
            entry.check_cache(cache, pins, "3.11.1")
        (cache / "extra.whl").unlink()
        (cache / pins["example"]["filename"]).unlink()
        with self.assertRaisesRegex(ValueError, "exactly"):
            entry.check_cache(cache, pins, "3.11.1")

    def test_symlink_cache_artifact_is_rejected(self):
        cache, pins = self.wheel()
        wheel = cache / pins["example"]["filename"]
        moved = self.root / wheel.name
        wheel.rename(moved)
        wheel.symlink_to(moved)
        with self.assertRaisesRegex(ValueError, "symlink"):
            entry.check_cache(cache, pins, "3.11.1")

    def test_wrong_python_and_missing_dependency_rejected(self):
        cache, pins = self.wheel(dependency="missing>=1")
        with self.assertRaisesRegex(ValueError, "Requires-Python"):
            entry.check_cache(cache, pins, "3.10.9")
        with self.assertRaisesRegex(ValueError, "Unresolved dependency"):
            entry.check_cache(cache, pins, "3.11.1")

    def test_wrong_host_fails_without_subprocess(self):
        with patch.object(entry.sys, "platform", "darwin"), self.assertRaisesRegex(ValueError, "Linux x86_64"):
            entry.check_host("3.11.1", self.root, self.root / "fresh")

    def test_install_command_cannot_use_source_urls_or_old_cache(self):
        command = entry.install_command(self.root / "bin/python", self.root)
        for flag in ("--no-index", "--no-deps", "--require-hashes", "--only-binary=:all:", "--no-cache-dir"):
            self.assertIn(flag, command)
        self.assertNotIn("sources.lock", " ".join(command))
        self.assertFalse(any(x.startswith("http") for x in command))
        self.assertIn(str(self.root / "wheelhouse"), command)

    def test_child_environment_drops_existing_credentials_and_library_paths(self):
        with patch.dict(os.environ, {"PIP_INDEX_URL": "secret-index", "OPENAI_API_KEY": "fake", "LD_LIBRARY_PATH": "old-rocm", "PYTHONPATH": "old-python"}):
            env = entry.clean_environment(self.root / "scratch")
        for name in ("OPENAI_API_KEY", "LD_LIBRARY_PATH", "PYTHONPATH", "PIP_INDEX_URL"):
            self.assertNotIn(name, env)
        self.assertEqual(env["PIP_NO_INDEX"], "1")
        self.assertEqual(env["TRITON_CACHE_DIR"], str(self.root / "scratch/triton"))

    def test_explicit_install_dispatch_requires_cache_and_host_success(self):
        with patch.object(entry, "check_host", return_value={"verified": True}), \
             patch.object(entry, "check_cache", return_value=[]), \
             patch.object(entry, "install_fresh") as install, contextlib.redirect_stdout(io.StringIO()):
            entry.main(["--install", "--confirm-profile", entry.PROFILE_ID, "--host-reviewed",
                        "--python-version", "3.11.18", "--wheelhouse", str(self.root)])
            install.assert_called_once()

    def test_staged_corruption_stops_before_any_subprocess(self):
        cache, pins = self.wheel()
        target = self.root / "fresh"
        corrupt = {"example": pins["example"] | {"sha256": "0" * 64}}
        with patch.object(entry, "fresh_target", return_value=target), \
             self.assertRaisesRegex(ValueError, "changed while staging"):
            entry.install_fresh(target, cache, corrupt, b"fixture", {})
        self.assertTrue((target / "installation-failed.json").is_file())

    def test_mocked_install_has_no_gpu_command_and_no_runtime_ready_claim(self):
        cache, pins = self.wheel()
        target = self.root / "fresh"
        with patch.object(entry, "fresh_target", return_value=target), \
             patch.object(entry.subprocess, "run", side_effect=[None, None, None,
                          SimpleNamespace(stdout='[["example", "1.0"]]')]) as commands:
            entry.install_fresh(target, cache, pins, b"fixture", {"fake_host": True})
        self.assertEqual(commands.call_count, 4)
        for call in commands.call_args_list:
            text = " ".join(call.args[0])
            self.assertNotIn("import torch", text)
            self.assertNotIn("cuda", text)
            self.assertNotIn("sources.lock", text)
            self.assertIn("timeout", call.kwargs)
        result = json.loads((target / "installation-record.json").read_text())
        self.assertEqual(result["status"], "dependencies_installed_not_training_validated")
        self.assertFalse(result["gpu_probed"])

    def test_install_failure_records_once_without_retry_or_deleting_cache(self):
        cache, pins = self.wheel()
        target = self.root / "fresh"
        with patch.object(entry, "fresh_target", return_value=target), \
             patch.object(entry.subprocess, "run", side_effect=entry.subprocess.TimeoutExpired("fake venv", 120)) as command, \
             self.assertRaises(entry.subprocess.TimeoutExpired):
            entry.install_fresh(target, cache, pins, b"fixture", {})
        command.assert_called_once()
        self.assertTrue((cache / pins["example"]["filename"]).is_file())
        self.assertEqual(json.loads((target / "installation-failed.json").read_text())["status"], "failed_no_retry")


if __name__ == "__main__":
    unittest.main()
