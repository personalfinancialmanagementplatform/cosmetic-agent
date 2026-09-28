from types import SimpleNamespace

import pytest

import app.repositories.knowledge_graph_repository as repository_module
from app.repositories.knowledge_graph_repository import (
    DEFAULT_NEO4J_URI,
    KnowledgeGraphRepository,
)


def test_from_env_preserves_connection_defaults(monkeypatch) -> None:
    calls = []
    driver = SimpleNamespace()

    def fake_driver(uri, **kwargs):
        calls.append((uri, kwargs))
        return driver

    monkeypatch.setattr(
        repository_module.GraphDatabase,
        "driver",
        fake_driver,
    )

    repository = KnowledgeGraphRepository.from_env(
        {
            "NEO4J_USER": " user ",
            "NEO4J_PASSWORD": " password ",
        }
    )

    assert repository.uri == DEFAULT_NEO4J_URI
    assert repository.user == "user"
    assert repository.password == "password"
    assert repository.driver is driver
    assert calls == [
        (
            DEFAULT_NEO4J_URI,
            {
                "auth": ("user", "password"),
                "keep_alive": True,
            },
        )
    ]


def test_from_env_reports_all_missing_required_credentials() -> None:
    with pytest.raises(RuntimeError) as exc_info:
        KnowledgeGraphRepository.from_env({})

    assert str(exc_info.value) == (
        "缺少必要的 Neo4j 環境變數："
        "NEO4J_USER, NEO4J_PASSWORD"
    )


def test_session_and_close_delegate_to_driver() -> None:
    session = object()
    events = []
    driver = SimpleNamespace(
        session=lambda: session,
        close=lambda: events.append("closed"),
    )
    repository = KnowledgeGraphRepository(
        uri="neo4j://example",
        user="user",
        password="password",
        driver=driver,
    )

    assert repository.session() is session
    repository.close()
    assert events == ["closed"]
