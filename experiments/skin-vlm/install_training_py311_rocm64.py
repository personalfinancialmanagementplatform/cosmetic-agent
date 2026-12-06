"""Check the independent training profile; install only with explicit opt-in.

No downloads, package/model imports, GPU probes, service operations or retries.
Default invocation reads configuration only and reports remaining prerequisites.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email import message_from_bytes
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import zipfile

HERE = Path(__file__).resolve().parent
PROFILE_DIR = HERE / "training-profiles/py311-rocm64"
PROFILE_ID = "training-py311-rocm64-pillow13-filelock433"
ROOT = Path("/mnt/goodagents")
ENV_PARENT = ROOT / "blink-runtime/envs"
EXPECTED_NFS = "192.168.57.211:/AMD_vol/pvc-fa442967-d832-4eaa-a341-8d46317d8c11"
LOCK_HASHES = {
    "requirements.lock": "94a74a2e299cc26245aa07c0b30a425bed88cc1740fa1d3e9c600ac6c31d236e",
    "sources.lock": "073cc6475c1bc40763f921efd1f69cf3590fb1a4a13b11fc1323f72e503a9333",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def load_profile(folder: Path = PROFILE_DIR) -> tuple[dict, dict, bytes]:
    profile = json.loads((folder / "profile.json").read_text())
    require(profile["profile"] == PROFILE_ID and profile["schema_version"] == 1, "Wrong profile")
    require(profile["target"]["python_minor"] == "3.11"
            and profile["target"]["rocm_hip_major_minor"] == "6.4", "Unexpected Python/ROCm target")
    pins, artifacts = {}, {}
    for filename, expected in LOCK_HASHES.items():
        path = folder / filename
        require(sha(path) == expected, f"Approved lock changed: {filename}")
        require(profile["files"][filename] == {"path": filename, "sha256": expected}, "Profile digest mismatch")
        for line in path.read_text().splitlines():
            if not line or line.startswith(("#", "--")):
                continue
            pattern = (r"([a-z0-9-]+)==(\S+) --hash=sha256:([a-f0-9]{64})" if filename == "requirements.lock"
                       else r"([a-z0-9-]+) @ (https://\S+) --hash=sha256:([a-f0-9]{64})")
            match = re.fullmatch(pattern, line)
            require(match is not None, "Invalid lock entry")
            name, value, digest = match.groups()
            destination = pins if filename == "requirements.lock" else artifacts
            require(name not in destination, "Duplicate lock entry")
            destination[name] = (value, digest)
    require(len(pins) == 48 and set(pins) == set(artifacts), "Incomplete profile")
    records = {}
    for name, (version, digest) in pins.items():
        url, upstream_digest = artifacts[name]
        parsed = urlsplit(url)
        require(parsed.hostname in {"files.pythonhosted.org", "download.pytorch.org", "download-r2.pytorch.org"}
                and not (parsed.username or parsed.password or parsed.query or parsed.fragment), "Unapproved source")
        filename = unquote(parsed.path.rsplit("/", 1)[-1])
        require(filename.endswith(".whl") and "/" not in filename and "\\" not in filename
                and digest == upstream_digest, "Invalid artifact")
        records[name] = {"version": version, "sha256": digest, "filename": filename}
    declared = profile["preserved_native_versions"] | profile["required_data_versions"]
    require(all(records[n]["version"] == v for n, v in declared.items()), "Profile version declarations disagree with locks")
    require(profile["paths"]["persistent_root"] == str(ROOT)
            and profile["paths"]["venv_parent"] == str(ENV_PARENT)
            and profile["paths"]["venv_name"] == PROFILE_ID, "Unexpected target path policy")
    require(not any(profile["install"][key] for key in ("automatic_retry", "source_builds", "network",
            "post_install_torch_import", "gpu_probe", "model_download", "training")), "Unsafe installation policy")
    return profile, records, (folder / "requirements.lock").read_bytes()


def packaging_helpers():
    # Only metadata parsers, never any of the target training packages.
    try:
        from packaging.requirements import Requirement
        from packaging.specifiers import SpecifierSet
        from packaging.tags import sys_tags
    except ImportError:
        try:
            from pip._vendor.packaging.requirements import Requirement
            from pip._vendor.packaging.specifiers import SpecifierSet
            from pip._vendor.packaging.tags import sys_tags
        except ImportError as exc:
            raise ValueError("Metadata checking needs existing packaging or pip; nothing will be installed") from exc
    return Requirement, SpecifierSet, sys_tags


def check_cache(cache: Path, records: dict, python_version: str, host_tags: bool = False) -> list[dict]:
    require(cache.is_dir() and not cache.is_symlink(), "Wheelhouse must be an existing real directory")
    wanted = {record["filename"] for record in records.values()}
    require({p.name for p in cache.iterdir()} == wanted, f"Wheelhouse must contain exactly the {len(records)} approved wheels")
    Requirement, SpecifierSet, sys_tags = packaging_helpers()
    tags = {str(t) for t in sys_tags()} if host_tags else None
    marker_env = {"python_version": "3.11", "python_full_version": python_version, "os_name": "posix",
                  "sys_platform": "linux", "platform_machine": "x86_64", "platform_system": "Linux",
                  "platform_python_implementation": "CPython", "implementation_name": "cpython",
                  "implementation_version": python_version, "extra": "", "platform_release": "", "platform_version": ""}
    verified = []
    for name, record in records.items():
        path = cache / record["filename"]
        require(path.is_file() and not path.is_symlink(), "Wheel must be a regular file, not a symlink")
        require(sha(path) == record["sha256"], f"Wheel hash mismatch: {name}")
        with zipfile.ZipFile(path) as archive:
            metadata = {}
            for kind in ("METADATA", "WHEEL"):
                members = [i for i in archive.infolist() if i.filename.endswith(".dist-info/" + kind)
                           and i.filename.count("/") == 1]
                require(len(members) == 1 and members[0].file_size <= 1024 * 1024, "Invalid wheel metadata")
                metadata[kind] = message_from_bytes(archive.read(members[0]))
        info = metadata["METADATA"]
        require(normalize(info.get("Name", "")) == name and info.get("Version") == record["version"], "Wrong wheel identity")
        require(python_version in SpecifierSet(info.get("Requires-Python", "")), "Incompatible Requires-Python")
        if tags is not None:
            require(bool(tags.intersection(metadata["WHEEL"].get_all("Tag", []))), "Wheel unsupported on this interpreter/host")
        for value in info.get_all("Requires-Dist", []):
            dependency = Requirement(value)
            if dependency.marker and not dependency.marker.evaluate(marker_env):
                continue
            selected = records.get(normalize(dependency.name))
            require(not dependency.url and not dependency.extras and selected is not None
                    and selected["version"] in dependency.specifier, f"Unresolved dependency: {name}: {value}")
        verified.append({"name": name, **record})
    return verified


def fresh_target(path: Path, parent: Path = ENV_PARENT) -> Path:
    path = path.absolute()
    require(path.parent == parent and path.resolve() == path, "Target must be directly in the real approved env directory")
    require(parent.is_dir() and parent.resolve() == parent, "Approved parent must already exist, without symlinks")
    require(not os.path.lexists(path), "Refuse any existing target, even an empty directory or broken symlink")
    return path


def validate_mapped_owner(record: dict, cache: Path, mode, mount: dict, euid: int, profile_id: str = PROFILE_ID) -> None:
    require(euid == 0 and record.get("caller_euid") == euid, "Mapped ownership needs the same reviewed root identity")
    require(record.get("schema_version") == 1 and record.get("profile") == profile_id, "Wrong NFS evidence profile")
    require(record.get("cache_path") == str(cache) and record.get("cache_device") == mode.st_dev
            and record.get("cache_inode") == mode.st_ino, "NFS evidence belongs to a different directory")
    require(record.get("cache_uid") == record.get("probe_uid") == mode.st_uid
            and record.get("cache_mode") == 0o700 and record.get("read_write_rename_delete_ok") is True,
            "NFS ownership probe did not verify this private directory")
    require(record.get("mount_source") == mount.get("source") == EXPECTED_NFS
            and record.get("mount_target") == mount.get("target") == str(ROOT)
            and record.get("mount_fstype") == mount.get("fstype") and mount.get("fstype") in {"nfs", "nfs4"},
            "NFS evidence mount mismatch")
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(record["created_utc"])).total_seconds()
    require(0 <= age <= 86400, "NFS ownership evidence expired; obtain a new scoped probe")


def check_cache_owner(cache: Path, mount: dict, evidence: Path | None = None, profile_id: str = PROFILE_ID) -> dict:
    mode = cache.stat()
    require(stat.S_IMODE(mode.st_mode) == 0o700, "Wheelhouse must have private mode 0700")
    if mode.st_uid == os.geteuid():
        return {"kind": "direct_uid", "uid": mode.st_uid}
    require(evidence is not None, "NFS mapped owner needs explicit --nfs-owner-evidence; do not relax permissions")
    evidence = evidence.absolute()
    require(evidence.resolve() == evidence and evidence.parent == cache.parent and evidence.is_file(),
            "Owner evidence must be a real sibling file in the preparation directory")
    es, ps = evidence.stat(), cache.parent.stat()
    require(es.st_size <= 16384 and stat.S_IMODE(es.st_mode) == 0o600
            and es.st_uid == ps.st_uid == mode.st_uid and stat.S_IMODE(ps.st_mode) == 0o700,
            "Owner evidence and preparation directory must remain private with matching ownership")
    record = json.loads(evidence.read_text())
    validate_mapped_owner(record, cache, mode, mount, os.geteuid(), profile_id)
    require(os.access(cache, os.R_OK | os.W_OK | os.X_OK), "Private cache is not accessible to the caller")
    return {"kind": "verified_nfs_mapping", "caller_euid": os.geteuid(), "mapped_uid": mode.st_uid,
            "evidence_sha256": sha(evidence), "cache_inode": mode.st_ino,
            "limitation": "Filesystem identity mapping, not isolation from other clients mapped to the same UID"}


def check_host(python_version: str, cache: Path, target: Path, owner_evidence: Path | None = None,
               profile_id: str = PROFILE_ID) -> dict:
    require(platform.python_implementation() == "CPython" and sys.platform == "linux"
            and platform.machine() == "x86_64", "Requires CPython on Linux x86_64; container was not changed")
    require(re.fullmatch(r"3\.11\.\d+", python_version or "") is not None
            and platform.python_version() == python_version, "Use the explicitly reviewed Python 3.11 micro version")
    libc, version = platform.libc_ver()
    require(libc == "glibc" and tuple(map(int, version.split(".")[:2])) >= (2, 28), "Requires glibc>=2.28; no system upgrade attempted")
    require(all(p.resolve().is_relative_to(ROOT) for p in (Path(sys.executable), Path(sys.base_prefix), HERE)),
            "Interpreter, standard library and installer must be on persistent storage")
    require(cache.absolute() == cache.resolve() and cache.resolve().is_relative_to(ROOT), "Cache must remain on persistent storage, without symlinks")
    result = subprocess.run(["findmnt", "-J", "-T", str(ROOT)], check=True, capture_output=True, text=True, timeout=10)
    mount = json.loads(result.stdout)["filesystems"][0]
    require(mount.get("target") == str(ROOT) and mount.get("source") == EXPECTED_NFS
            and mount.get("fstype") in {"nfs", "nfs4"} and "rw" in mount.get("options", "").split(","), "Wrong persistent mount")
    ownership = check_cache_owner(cache, mount, owner_evidence, profile_id)
    fresh_target(target)
    return {"python": python_version, "executable": str(Path(sys.executable).resolve()),
            "executable_sha256": sha(Path(sys.executable)), "glibc": version, "mount": mount, "ownership": ownership,
            "rocm_driver_and_library_review": "operator acknowledgement required; no GPU probe performed"}


def clean_environment(scratch: Path) -> dict[str, str]:
    return {"PATH": os.defpath, "LANG": "C.UTF-8", "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1",
            "PIP_CONFIG_FILE": os.devnull, "PIP_NO_INDEX": "1", "PIP_NO_INPUT": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "TMPDIR": str(scratch / "tmp"),
            **{key: str(scratch / directory) for key, directory in
               {"HF_HOME": "huggingface", "TORCH_HOME": "torch", "TORCH_EXTENSIONS_DIR": "torch-extensions",
                "TRITON_CACHE_DIR": "triton", "XDG_CACHE_HOME": "xdg"}.items()}}


def install_command(py: Path, target: Path) -> list[str]:
    return [str(py), "-I", "-B", "-m", "pip", "install", "--disable-pip-version-check", "--no-index", "--no-deps",
            "--only-binary=:all:", "--require-hashes", "--no-cache-dir", "--find-links", str(target / "wheelhouse"),
            "-r", str(target / "approved-requirements.lock"), "--report", str(target / "install-report.json")]


def install_fresh(target: Path, cache: Path, records: dict, lock: bytes, host: dict, *,
                  profile_id: str = PROFILE_ID, lock_hashes: dict | None = None,
                  installer_path: Path = Path(__file__)) -> None:
    # All checks precede mutation; mkdir(exist_ok=False) also closes a target-creation race.
    fresh_target(target)
    needed = sum((cache / r["filename"]).stat().st_size for r in records.values()) * 3 + 512 * 1024**2
    require(shutil.disk_usage(target.parent).free >= needed, "Insufficient disk space for isolated staged wheels and environment")
    target.mkdir(mode=0o700)
    try:
        scratch = target / "scratch"
        for name in ("tmp", "huggingface", "torch", "torch-extensions", "triton", "xdg"):
            (scratch / name).mkdir(parents=True, mode=0o700)
        staged = target / "wheelhouse"
        staged.mkdir(mode=0o700)
        for record in records.values():
            source = cache / record["filename"]
            require(not source.is_symlink(), "Cache changed to a symlink")
            destination = staged / source.name
            shutil.copyfile(source, destination)  # Never hardlink into the original cache/runtime.
            require(sha(destination) == record["sha256"], "Cached artifact changed while staging")
        (target / "approved-requirements.lock").write_bytes(lock)
        env = clean_environment(scratch)
        subprocess.run([sys.executable, "-I", "-B", "-m", "venv", str(target)], check=True, env=env, timeout=120)
        py = target / "bin/python"
        command = install_command(py, target)
        subprocess.run(command, check=True, env=env, timeout=1200)
        subprocess.run([str(py), "-I", "-B", "-m", "pip", "check"], check=True, env=env, timeout=60)
        code = "import importlib.metadata as m,json;print(json.dumps([(d.metadata['Name'],d.version) for d in m.distributions()]))"
        result = subprocess.run([str(py), "-I", "-B", "-c", code], check=True, env=env, capture_output=True, text=True, timeout=30)
        installed = json.loads(result.stdout)
        require(len(installed) == len(records) and {normalize(n): v for n, v in installed}
                == {n: r["version"] for n, r in records.items()}, "Installed distributions differ from exact profile")
        status = ("dependencies_installed_not_training_validated" if profile_id == PROFILE_ID
                  else "dependencies_installed_not_runtime_validated")
        provenance = {"status": status, "profile": profile_id, "host": host,
                      "installer_sha256": sha(installer_path), "lock_hashes": LOCK_HASHES if lock_hashes is None else lock_hashes,
                      "wheels": records, "install_argv": command, "installed": installed,
                      "gpu_probed": False, "models_loaded": False, "training_started": False}
        (target / "installation-record.json").write_text(json.dumps(provenance, indent=2) + "\n")
    except Exception as exc:
        (target / "installation-failed.json").write_text(json.dumps({"status": "failed_no_retry", "error_type": type(exc).__name__}) + "\n")
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheelhouse", type=Path, help="Read and verify an already downloaded, complete cache")
    parser.add_argument("--check-host", action="store_true", help="Also check this host, without GPU probes or writes")
    parser.add_argument("--python-version", help="Explicitly reviewed full version, e.g. 3.11.x (no automatic selection)")
    parser.add_argument("--nfs-owner-evidence", type=Path, help="Explicit private receipt from a scoped NFS create/read/rename/delete probe")
    parser.add_argument("--venv", type=Path, default=ENV_PARENT / PROFILE_ID)
    parser.add_argument("--install", action="store_true", help="Explicit opt-in; never the default")
    parser.add_argument("--confirm-profile", help="For installation, repeat the exact profile ID")
    parser.add_argument("--host-reviewed", action="store_true", help="Acknowledge separate OS/C++/ROCm/baseline review; does not probe GPU")
    args = parser.parse_args(argv)
    profile, records, lock = load_profile()
    if args.install:
        require(args.confirm_profile == PROFILE_ID and args.host_reviewed, "Installation requires exact --confirm-profile and --host-reviewed")
    host = None
    if args.check_host or args.install:
        require(args.wheelhouse is not None, "Host checking requires an explicit complete --wheelhouse")
        host = check_host(args.python_version, args.wheelhouse, args.venv, args.nfs_owner_evidence)
    verified = check_cache(args.wheelhouse, records, args.python_version or "3.11.0", bool(host)) if args.wheelhouse else []
    if args.install:
        install_fresh(args.venv, args.wheelhouse, records, lock, host)
    print(json.dumps({"profile": profile["profile"], "mode": "installed" if args.install else "check_only",
                      "configuration_valid": True, "packages": len(records), "verified_cached_wheels": len(verified),
                      "host_checked": host is not None, "gpu_probed": False,
                      "runtime_validated": False, "installation_performed": args.install,
                      "remaining": ["separate runtime acceptance"] if args.install else ["explicit install authorization", "reviewed Python/host identity and complete verified cache", "separate runtime acceptance"]}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
        print(f"STOP: {error}", file=sys.stderr)
        raise SystemExit(2)
