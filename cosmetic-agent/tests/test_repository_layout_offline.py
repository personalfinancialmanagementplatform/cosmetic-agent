"""Filesystem-only repository hygiene checks; no app imports or external services."""

from pathlib import Path
import importlib.util
import sys

SOURCE = Path(__file__).resolve().parents[1] / "scripts/check_repository_layout.py"
spec = importlib.util.spec_from_file_location("repository_layout", SOURCE)
layout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layout)


def test_reports_credential_location_without_value(tmp_path):
    folder = tmp_path / "cosmetic-agent"
    folder.mkdir()
    # Assemble a fake fixture so it cannot be mistaken for a committed credential.
    value = "fc-" + "a" * 32
    (folder / "bad.py").write_text("API_KEY = " + repr(value))
    problems = layout.inspect_paths(tmp_path, ["cosmetic-agent/bad.py"])
    assert len(problems) == 1
    assert "bad.py:1" in problems[0]
    assert value not in "\n".join(problems)


def test_rejects_root_prototypes_and_backups_but_allows_sources(tmp_path):
    (tmp_path / "prototype.py").write_text("")
    folder = tmp_path / "frontend"
    folder.mkdir()
    (folder / "page.tsx.bak").write_text("")
    (folder / "page.tsx").write_text("")
    problems = layout.inspect_paths(
        tmp_path,
        ["prototype.py", "frontend/page.tsx.bak", "frontend/page.tsx", "removed.py"],
    )
    assert len(problems) == 2
    assert any("Root file" in problem for problem in problems)
    assert any("backup artifact" in problem for problem in problems)


def test_manual_scraper_import_has_no_network_or_credentials(monkeypatch):
    script = SOURCE.parent / "ingredients/scrape.py"
    spec = importlib.util.spec_from_file_location("ingredient_scrape", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("No network request expected")

    monkeypatch.setattr(module, "urlopen", forbidden)
    import pytest

    with pytest.raises(SystemExit) as caught:
        module.main(["https://example.invalid/ingredient"])
    assert caught.value.code == 2


def test_parser_rejects_corruption_and_does_not_assert_low_risk(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "ingredient_parse", SOURCE.parent / "ingredients/parse.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path = tmp_path / "source.json"
    path.write_text("{broken")
    import pytest

    with pytest.raises(ValueError):
        module.IngredientParser(path)
    path.write_text('{"content_raw": "# Glycerin", "scraped_at": "fixture"}')
    assert module.IngredientParser(path).parse_to_master_table()["常見風險"] == "未評估"


def test_database_credentials_and_private_keys_are_redacted(tmp_path):
    folder = tmp_path / "cosmetic-agent"
    folder.mkdir()
    for scheme in ["mongodb+srv", "mongodb", "postgresql", "neo4j+s", "redis"]:
        value = scheme + "://fixture_user:" + "fixture_secret@db.invalid/test"
        path = folder / "example.md"
        path.write_text(value)
        problems = layout.inspect_paths(tmp_path, ["cosmetic-agent/example.md"])
        assert len(problems) == 1
        assert "example.md:1" in problems[0]
        assert "fixture_secret" not in str(problems)
    assert layout.contains_credential_literal(
        "-----BEGIN " + "OPENSSH PRIVATE KEY-----"
    )
    assert layout.contains_credential_literal("fc-" + "z" * 32)
    assert not layout.contains_credential_literal(
        "mongodb+srv" + "://<user>:<password>@db.invalid"
    )
    assert not layout.contains_credential_literal(
        "postgresql" + "://user:${DB_PASSWORD}@db.invalid"
    )
    assert not layout.contains_credential_literal("mongodb" + "://localhost:27017/test")


def test_legacy_mongo_tools_fail_before_sdk_or_model_import(monkeypatch):
    import builtins
    import pytest

    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in {"pymongo", "FlagEmbedding", "torch"}:
            raise AssertionError(
                "External adapter must not load before configuration validation"
            )
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    for name in ["fix_categories", "inspect_mongo_search"]:
        script = SOURCE.parent / "commerce" / (name + ".py")
        spec = importlib.util.spec_from_file_location(name, script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        monkeypatch.delenv("MONGODB_URI", raising=False)
        with pytest.raises(SystemExit, match="MONGODB_URI is required"):
            module.main()
        monkeypatch.setenv("MONGODB_URI", "invalid-fixture-secret")
        with pytest.raises(SystemExit) as caught:
            module.main()
        assert "invalid-fixture-secret" not in str(caught.value)


def test_staged_scan_reads_index_not_clean_worktree(tmp_path):
    import subprocess

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    path = tmp_path / "credential.txt"
    secret = "fc-" + "x" * 32
    path.write_text(secret)
    subprocess.run(["git", "add", "credential.txt"], cwd=tmp_path, check=True)
    path.write_text("clean working copy")
    problems = layout.inspect_staged(tmp_path)
    assert len(problems) == 1
    assert "credential.txt:1" in problems[0]
    assert secret not in str(problems)
    subprocess.run(["git", "add", "credential.txt"], cwd=tmp_path, check=True)
    assert layout.inspect_staged(tmp_path) == []
    (tmp_path / ".env").write_text("DUMMY=fixture")
    subprocess.run(["git", "add", ".env"], cwd=tmp_path, check=True)
    assert any("Private environment" in p for p in layout.inspect_staged(tmp_path))
