"""Knowledge explorer orchestration with Terra-first, reversible explanations."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from typing import Any, Callable

import httpx

from app.clients.terra_completion_client import TerraCompletionClient
from app.repositories.knowledge_explorer_repository import KnowledgeExplorerRepository
from app.repositories.knowledge_seed_repository import KnowledgeSeedRepository


_VALID_EXPLAINER_PROVIDERS = {"terra", "taide", "off"}
_EXPLAINER_SYSTEM_PROMPT = (
    "你是 BLINK AI 的臺灣藥妝知識轉譯器。只能轉述 supplied_graph_evidence 中明確提供的事實，"
    "用繁體中文寫一到兩句一般民眾容易理解的說明。不得新增節點、藥名、療效、診斷、用量、"
    "建議或因果關係；不得把導覽關係說成治療效果。遇到 needs-review 或 ontology-review 時，"
    "必須明說尚待人工複核。資料不足時直接說資料不足。不要輸出節點 ID 或關係 ID，引用由系統附加。"
)


def env_enabled(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def explanation_provider() -> str:
    provider = os.getenv("KNOWLEDGE_EXPLAINER_PROVIDER", "terra").strip().lower()
    return provider if provider in _VALID_EXPLAINER_PROVIDERS else "invalid"


def explanation_model(provider: str) -> str | None:
    if provider == "terra":
        return (
            os.getenv(
                "KNOWLEDGE_TERRA_MODEL",
                os.getenv("TERRA_MODEL", TerraCompletionClient.DEFAULT_MODEL),
            ).strip()
            or TerraCompletionClient.DEFAULT_MODEL
        )
    if provider == "taide":
        return os.getenv("KNOWLEDGE_TAIDE_MODEL", "taide-12b").strip() or "taide-12b"
    return None


class KnowledgeExplorerService:
    def __init__(
        self,
        repository: KnowledgeExplorerRepository | None = None,
        *,
        seed_repository: KnowledgeSeedRepository | None = None,
        client_factory: Callable[..., Any] = httpx.AsyncClient,
        terra_client_factory: Callable[[], Any] = TerraCompletionClient.from_env,
    ) -> None:
        self.repository = repository or KnowledgeExplorerRepository()
        self.seed_repository = seed_repository or KnowledgeSeedRepository()
        self._taide_client_factory = client_factory
        self._terra_client_factory = terra_client_factory
        concurrency = os.getenv(
            "KNOWLEDGE_EXPLAINER_MAX_CONCURRENCY",
            os.getenv("KNOWLEDGE_TAIDE_MAX_CONCURRENCY", "2"),
        )
        self._semaphore = asyncio.Semaphore(max(1, int(concurrency)))
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._cache_lock = asyncio.Lock()

    def status(self) -> dict[str, Any]:
        provider = explanation_provider()
        return {
            "ok": True,
            "feature_enabled": env_enabled("KNOWLEDGE_GRAPH_ENABLED"),
            "provider": provider,
            "model": explanation_model(provider),
            "taide_enabled": env_enabled("KNOWLEDGE_TAIDE_ENABLED"),
            "taide_experimental": True,
            "seed": self.seed_repository.status(),
        }

    def search(self, query: str, *, limit: int = 12) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 30))
        seed_nodes = self.seed_repository.search(query, limit=safe_limit)
        try:
            live_nodes = self.repository.search(query, limit=safe_limit)
        except Exception:
            live_nodes = []
        merged: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for node in [*seed_nodes, *live_nodes]:
            properties = dict(node.get("properties") or {})
            identity = str(
                properties.get("normalized_name")
                or properties.get("mongo_id")
                or node.get("name")
                or node.get("id")
            ).casefold()
            key = (str(node.get("type") or "Knowledge"), identity)
            if key not in seen:
                merged.append(node)
                seen.add(key)
            if len(merged) >= safe_limit:
                break
        return merged

    def neighborhood(
        self,
        node_id: str,
        *,
        depth: int = 2,
        limit: int = 60,
    ) -> dict[str, Any] | None:
        seed_graph = self.seed_repository.neighborhood(
            node_id, depth=depth, limit=limit
        )
        if seed_graph is not None:
            return seed_graph
        return self.repository.neighborhood(node_id, limit=min(limit, 30))

    def explore(
        self,
        query: str,
        *,
        depth: int = 2,
        limit: int = 60,
    ) -> dict[str, Any] | None:
        seed_graph = self.seed_repository.explore(query, depth=depth, limit=limit)
        if seed_graph is not None:
            return seed_graph
        matches = self.repository.search(query, limit=1)
        if not matches:
            return None
        graph = self.repository.neighborhood(matches[0]["id"], limit=min(limit, 30))
        if graph is not None:
            graph["resolution"] = {
                "query": str(query).strip(),
                "canonical_node_id": matches[0]["id"],
                "matched_alias": None,
                "strategy": "live-graph-text",
            }
        return graph

    @staticmethod
    def _citations(graph: dict[str, Any]) -> dict[str, Any]:
        edges = list(graph.get("edges") or [])[:12]
        node_ids = {str(graph["center"]["id"])}
        for edge in edges:
            node_ids.add(str(edge.get("source") or ""))
            node_ids.add(str(edge.get("target") or ""))
        return {
            "node_ids": sorted(node_id for node_id in node_ids if node_id),
            "edge_ids": [str(edge.get("id")) for edge in edges if edge.get("id")],
            "evidence_statuses": sorted(
                {
                    str(edge.get("evidence_status"))
                    for edge in edges
                    if edge.get("evidence_status")
                }
            ),
        }

    @classmethod
    def _fallback(cls, graph: dict[str, Any], *, reason: str) -> dict[str, Any]:
        center = graph["center"]
        description = str(center.get("description") or "").strip()
        if description:
            explanation = description
        elif graph.get("edges"):
            relations = "、".join(
                sorted({str(edge.get("relation_label") or edge.get("relation") or "相關") for edge in graph["edges"]})[:3]
            )
            explanation = center["name"] + "在知識圖譜中具有「" + relations + "」等關係。"
        else:
            explanation = center["name"] + "目前只有基本資料，尚未建立足夠的關係說明。"
        return {
            "ok": True,
            "node_id": center["id"],
            "explanation": cls._ensure_required_notice(explanation[:400], graph),
            "citations": cls._citations(graph),
            "provider": "graph-fallback",
            "model": None,
            "fallback": True,
            "reason": reason,
            "latency_ms": 0,
        }

    @staticmethod
    def _evidence(graph: dict[str, Any]) -> dict[str, Any]:
        center = graph["center"]
        node_names = {node["id"]: node["name"] for node in graph.get("nodes", [])}
        relations = []
        for edge in graph.get("edges", [])[:12]:
            relations.append({
                "edge_id": edge.get("id"),
                "source_id": edge.get("source"),
                "source_name": node_names.get(edge["source"], edge["source"]),
                "relation": edge["relation"],
                "relation_label": edge.get("relation_label"),
                "target_id": edge.get("target"),
                "target_name": node_names.get(edge["target"], edge["target"]),
                "evidence_status": edge.get("evidence_status"),
                "evidence_reference": edge.get("evidence_reference"),
            })
        return {
            "term": center["name"],
            "node_id": center["id"],
            "type": center["type"],
            "description": center.get("description", ""),
            "properties": center.get("properties", {}),
            "relations": relations,
        }

    @staticmethod
    def _clean_model_text(value: str) -> str:
        text = re.sub(r"\s+", " ", str(value or "")).strip()
        text = text.replace("根據提供的資料，", "").strip()
        sentences = [item for item in re.split(r"(?<=[。！？])", text) if item.strip()]
        if len(sentences) > 2:
            text = "".join(sentences[:2]).strip()
        return text[:400]

    @staticmethod
    def _ensure_required_notice(text: str, graph: dict[str, Any]) -> str:
        statuses = {
            str(edge.get("evidence_status") or "")
            for edge in graph.get("edges", [])
        }
        suffixes = []
        if statuses & {"needs-review", "ontology-review", "derived-review"}:
            if "尚待人工複核" not in text:
                suffixes.append("部分關係尚待人工複核。")
        if "derived" in statuses and "不代表療效" not in text:
            suffixes.append("這是圖譜導覽關係，不代表療效或個人建議。")
        return (text + (" " if text and suffixes else "") + "".join(suffixes))[:400]

    @staticmethod
    def _messages(graph: dict[str, Any]) -> list[dict[str, str]]:
        evidence = json.dumps(
            KnowledgeExplorerService._evidence(graph),
            ensure_ascii=False,
            separators=(",", ":"),
        )[:8_000]
        return [
            {"role": "system", "content": _EXPLAINER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": "supplied_graph_evidence=" + evidence,
            },
        ]

    async def _explain_with_terra(
        self,
        graph: dict[str, Any],
        *,
        model: str,
    ) -> str:
        timeout = max(
            1.0,
            float(os.getenv("KNOWLEDGE_TERRA_TIMEOUT_SECONDS", "20")),
        )
        max_tokens = max(
            80,
            int(os.getenv("KNOWLEDGE_TERRA_MAX_OUTPUT_TOKENS", "220")),
        )
        client = self._terra_client_factory()
        return await asyncio.to_thread(
            client.complete,
            messages=self._messages(graph),
            model=model,
            max_tokens=max_tokens,
            temperature=0,
            timeout_seconds=timeout,
        )

    async def _explain_with_taide(
        self,
        graph: dict[str, Any],
        *,
        model: str,
    ) -> str:
        base_url = os.getenv(
            "KNOWLEDGE_TAIDE_BASE_URL",
            "http://127.0.0.1:8200/v1",
        ).strip().rstrip("/")
        timeout = max(1.0, float(os.getenv("KNOWLEDGE_TAIDE_TIMEOUT_SECONDS", "8")))
        headers = {"Content-Type": "application/json"}
        api_key = os.getenv("KNOWLEDGE_TAIDE_API_KEY", "").strip()
        if api_key:
            headers["Authorization"] = "Bearer " + api_key
        payload = {
            "model": model,
            "messages": self._messages(graph),
            "temperature": 0,
            "max_tokens": 160,
            "stream": False,
        }
        async with self._taide_client_factory(timeout=timeout) as client:
            response = await client.post(
                base_url + "/chat/completions",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            body = response.json()
        return body["choices"][0]["message"]["content"]

    async def explain(self, node_id: str) -> dict[str, Any] | None:
        graph = self.neighborhood(node_id, limit=12)
        if graph is None:
            return None

        provider = explanation_provider()
        if provider == "invalid":
            return self._fallback(graph, reason="invalid_provider")
        if provider == "off":
            return self._fallback(graph, reason="explainer_off")
        if provider == "taide" and not env_enabled("KNOWLEDGE_TAIDE_ENABLED"):
            return self._fallback(graph, reason="taide_disabled")

        model = explanation_model(provider)
        if model is None:
            return self._fallback(graph, reason="model_not_configured")
        cache_key = ":".join((provider, model, str(graph["center"]["id"])))
        ttl = max(
            30,
            int(
                os.getenv(
                    "KNOWLEDGE_EXPLAINER_CACHE_TTL_SECONDS",
                    os.getenv("KNOWLEDGE_TAIDE_CACHE_TTL_SECONDS", "86400"),
                )
            ),
        )
        async with self._cache_lock:
            cached = self._cache.get(cache_key)
            if cached and time.monotonic() - cached[0] < ttl:
                return dict(cached[1])

        try:
            await asyncio.wait_for(self._semaphore.acquire(), timeout=0.25)
        except asyncio.TimeoutError:
            return self._fallback(graph, reason=provider + "_busy")

        started = time.perf_counter()
        try:
            if provider == "terra":
                raw_text = await self._explain_with_terra(graph, model=model)
                public_provider = "terra"
            else:
                raw_text = await self._explain_with_taide(graph, model=model)
                public_provider = "taide-vllm"
            explanation = self._clean_model_text(raw_text)
            if not explanation:
                raise ValueError(provider + " returned an empty explanation")
            result = {
                "ok": True,
                "node_id": graph["center"]["id"],
                "explanation": self._ensure_required_notice(explanation, graph),
                "citations": self._citations(graph),
                "provider": public_provider,
                "model": model,
                "fallback": False,
                "reason": None,
                "latency_ms": round((time.perf_counter() - started) * 1_000, 1),
            }
            async with self._cache_lock:
                if len(self._cache) >= 500:
                    oldest = min(self._cache, key=lambda key: self._cache[key][0])
                    self._cache.pop(oldest, None)
                self._cache[cache_key] = (time.monotonic(), result)
            return dict(result)
        except Exception:
            result = self._fallback(graph, reason=provider + "_unavailable")
            result["latency_ms"] = round((time.perf_counter() - started) * 1_000, 1)
            return result
        finally:
            self._semaphore.release()
