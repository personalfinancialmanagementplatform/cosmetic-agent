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
