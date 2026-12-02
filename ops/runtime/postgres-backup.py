#!/usr/bin/env python3
"""Encrypted PostgreSQL backup and bounded restore drill; never schedules/uploads."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.parse import parse_qs, unquote, urlsplit
import uuid


class BackupError(Exception):
    pass


def connection_env(url: str) -> dict[str, str]:
    """Keep credentials out of argv/logs; reject ambiguous libpq configuration."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname or not parsed.path.strip("/"):
            raise ValueError()
        query = parse_qs(parsed.query, strict_parsing=True) if parsed.query else {}
        allowed = {"sslmode": "PGSSLMODE", "sslrootcert": "PGSSLROOTCERT", "channel_binding": "PGCHANNELBINDING"}
        if set(query) - allowed.keys() or any(len(v) != 1 for v in query.values()):
            raise ValueError()
        result = {"PATH": os.environ.get("PATH", ""), "PGHOST": parsed.hostname,
                  "PGPORT": str(parsed.port or 5432), "PGDATABASE": unquote(parsed.path[1:]),
                  "PGCONNECT_TIMEOUT": "5", "PGAPPNAME": "blink-backup",
                  "PGOPTIONS": "-c statement_timeout=120000 -c lock_timeout=5000"}
        if parsed.username is not None:
            result["PGUSER"] = unquote(parsed.username)
        if parsed.password is not None:
            result["PGPASSWORD"] = unquote(parsed.password)
        result.update({allowed[k]: v[0] for k, v in query.items()})
        return result
    except (ValueError, TypeError):
        raise BackupError("invalid_database_url") from None


def digest(path: Path) -> str:
    checksum = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


class Runner:
    def __init__(self, seconds: int):
        self.deadline = time.monotonic() + seconds

    def run(self, args: list[str], env: dict[str, str], *, capture: bool = False) -> str:
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise BackupError("operation_deadline_exceeded")
        try:
            result = subprocess.run(args, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, text=True, timeout=remaining, check=True)
            return result.stdout if capture else ""
        except subprocess.TimeoutExpired:
            raise BackupError("command_timeout_no_retry") from None
        except (subprocess.CalledProcessError, OSError):
            # PostgreSQL/age errors can contain connection details; never echo them.
            raise BackupError(f"{Path(args[0]).name}_failed") from None


def private_directory(path: Path) -> None:
    if path.is_symlink():
        raise BackupError("output_directory_is_symlink")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.stat().st_mode & 0o077:
        raise BackupError("output_directory_must_be_private_0700")


def backup(url: str, output: Path, recipient: str, runner: Runner) -> dict:
    if not recipient.startswith("age1") or any(c.isspace() for c in recipient):
        raise BackupError("age_public_recipient_required")
    env = connection_env(url)
    private_directory(output)
    name = time.strftime("blink-postgres-%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    archive = output / (name + ".dump.age")
    manifest = output / (name + ".json")
    # A successful backup is published only after encryption and checksum finish.
    with tempfile.TemporaryDirectory(prefix=".backup-", dir=output) as temporary:
        stage = Path(temporary)
        raw, encrypted = stage / "database.dump", stage / "database.dump.age"
        runner.run(["pg_dump", "--format=custom", "--compress=6", "--no-password",
                    "--lock-wait-timeout=5s", "--file", str(raw)], env)
        if not raw.is_file() or raw.stat().st_size == 0:
            raise BackupError("empty_dump_file")
        os.chmod(raw, 0o600)
        runner.run(["age", "--encrypt", "--recipient", recipient, "--output", str(encrypted), str(raw)],
                   {"PATH": env["PATH"]})
        if not encrypted.is_file() or encrypted.stat().st_size == 0:
            raise BackupError("empty_encrypted_file")
        os.chmod(encrypted, 0o600)
        report = {"format_version": 1, "format": "postgres-custom+age", "archive": archive.name,
                  "encrypted_sha256": digest(encrypted), "dump_sha256": digest(raw),
                  "encrypted_bytes": encrypted.stat().st_size,
                  "restore_verified": False, "offsite_uploaded": False}
        metadata = stage / "manifest.json"
        metadata.write_text(json.dumps(report, indent=2) + "\n")
        os.chmod(metadata, 0o600)
        encrypted.replace(archive)
        metadata.replace(manifest)
    return {"status": "encrypted_local_backup_created", "archive": str(archive), "manifest": str(manifest),
            "restore_verified": False, "offsite_uploaded": False}


def restore_verify(archive: Path, manifest: Path, identity: Path, admin_url: str,
                   minimum_users: int, runner: Runner) -> dict:
    """Create a uniquely named scratch DB on a dedicated local test server only."""
    env = connection_env(admin_url)
    if env["PGHOST"] not in {"127.0.0.1", "::1"} or env["PGPORT"] == "5432":
        raise BackupError("verification_requires_isolated_loopback_nondefault_port")
    if not identity.is_file() or identity.is_symlink() or identity.stat().st_mode & 0o077:
        raise BackupError("age_identity_must_be_private_0600")
    if minimum_users < 0:
        raise BackupError("invalid_minimum_users")
    try:
        report = json.loads(manifest.read_text())
        if (report["format_version"] != 1 or report["format"] != "postgres-custom+age"
                or report["archive"] != archive.name or report["encrypted_sha256"] != digest(archive)):
            raise ValueError()
    except (KeyError, ValueError, OSError, TypeError):
        raise BackupError("archive_manifest_mismatch") from None
    name = "blink_restore_verify_" + uuid.uuid4().hex
    created = False
    cleanup_error = False
    try:
        with tempfile.TemporaryDirectory(prefix="blink-restore-") as temporary:
            raw = Path(temporary) / "database.dump"
            runner.run(["age", "--decrypt", "--identity", str(identity), "--output", str(raw), str(archive)],
                       {"PATH": env["PATH"]})
            os.chmod(raw, 0o600)
            if digest(raw) != report["dump_sha256"]:
                raise BackupError("decrypted_dump_checksum_mismatch")
            runner.run(["psql", "-X", "--no-password", "-v", "ON_ERROR_STOP=1", "-c",
                        f'CREATE DATABASE "{name}" TEMPLATE template0'], env)
            created = True
            target = {**env, "PGDATABASE": name}
            runner.run(["pg_restore", "--no-password", "--exit-on-error", "--single-transaction",
                        "--no-owner", "--no-privileges", "--dbname", name, str(raw)], target)
            counts = {}
            for table in ("users", "password_credentials", "skin_records", "auth_sessions"):
                count = runner.run(["psql", "-X", "--no-password", "-v", "ON_ERROR_STOP=1", "-At", "-c",
                                    f"SELECT count(*) FROM public.{table}"], target, capture=True)
                try:
                    counts[table] = int(count.strip())
                except ValueError:
                    raise BackupError("invalid_restore_count") from None
            if counts["users"] < minimum_users:
                raise BackupError("restored_users_below_required_minimum")
            result = {"status": "restore_verified", "counts": counts,
                      "archive_sha256": report["encrypted_sha256"], "offsite_uploaded": False}
    finally:
        if created:
            # Cleanup gets its own small deadline even if the restore timed out.
            cleanup = Runner(10) if isinstance(runner, Runner) else runner
            try:
                cleanup.run(["psql", "-X", "--no-password", "-v", "ON_ERROR_STOP=1", "-c",
                             f'DROP DATABASE "{name}"'], env)
            except BackupError:
                cleanup_error = True
            if cleanup_error:
                raise BackupError("scratch_database_cleanup_failed:" + name)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=int, default=300)
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("backup")
    create.add_argument("--output-dir", type=Path, required=True)
    create.add_argument("--recipient", required=True, help="Public age recipient, never the private identity")
    verify = commands.add_parser("verify")
    verify.add_argument("--archive", type=Path, required=True)
    verify.add_argument("--manifest", type=Path, required=True)
    verify.add_argument("--identity", type=Path, required=True)
    verify.add_argument("--minimum-users", type=int, default=1)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if not 10 <= args.timeout <= 3600:
            raise BackupError("timeout_must_be_between_10_and_3600_seconds")
        runner = Runner(args.timeout)
        if args.action == "backup":
            result = backup(os.environ.get("DATABASE_URL", ""), args.output_dir, args.recipient, runner)
        else:
            result = restore_verify(args.archive, args.manifest, args.identity,
                                    os.environ.get("BACKUP_VERIFY_ADMIN_URL", ""), args.minimum_users, runner)
        print(json.dumps(result))
        return 0
    except (BackupError, OSError) as exc:
        print(json.dumps({"status": "failed", "code": str(exc) if isinstance(exc, BackupError) else "filesystem_error"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
