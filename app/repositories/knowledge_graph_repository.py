"""Neo4j connection boundary for Knowledge graph retrieval."""

from __future__ import annotations

import os
from typing import Any, Mapping

from neo4j import GraphDatabase


DEFAULT_NEO4J_URI = "neo4j+s://d0b78ab0.databases.neo4j.io"


class KnowledgeGraphRepository:
    """Own the Knowledge graph driver and its connection lifecycle."""

    def __init__(
        self,
        *,
        uri: str,
        user: str,
        password: str,
        driver: Any,
    ) -> None:
        self.uri = uri
        self.user = user
        self.password = password
        self.driver = driver

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> "KnowledgeGraphRepository":
        values = os.environ if environ is None else environ
        uri = values.get("NEO4J_URI", DEFAULT_NEO4J_URI)
        user = values.get("NEO4J_USER", "").strip()
        password = values.get("NEO4J_PASSWORD", "").strip()
        missing = [
            name
            for name, value in (
                ("NEO4J_URI", uri),
                ("NEO4J_USER", user),
                ("NEO4J_PASSWORD", password),
            )
            if not value
        ]
        if missing:
            raise RuntimeError(
                "缺少必要的 Neo4j 環境變數：" + ", ".join(missing)
            )
        driver = GraphDatabase.driver(
            uri,
            auth=(user, password),
            keep_alive=True,
        )
        return cls(
            uri=uri,
            user=user,
            password=password,
            driver=driver,
        )

    def session(self):
        return self.driver.session()

    def close(self) -> None:
        self.driver.close()
