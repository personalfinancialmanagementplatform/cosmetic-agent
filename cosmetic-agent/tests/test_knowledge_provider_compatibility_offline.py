"""Re-run only seven affected existing provider tests, with AST-only imports.

Actual provider adapters use fake clients; asyncio.to_thread executes the fake
inline. No threads, sockets, app initialization, SDK, DB, or models are loaded.
"""
import os
import signal
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import patch

# Relative imports share one harness under pytest; script execution has no package.
if __package__:
    from . import test_knowledge_grounding_contract_offline as harness
else:
    import test_knowledge_grounding_contract_offline as harness

NAMES = {
    "test_explain_uses_terra_by_default",
    "test_explain_personalizes_prompt_focus_and_cache_key",
    "test_explain_can_use_explicit_experimental_taide",
    "test_taide_requires_both_provider_and_experimental_flag",
    "test_explainer_off_uses_deterministic_fallback",
    "test_terra_failure_falls_back_without_calling_taide",
    "test_missing_node_returns_none",
}
legacy = {"pytest": SimpleNamespace(mark=SimpleNamespace(asyncio=lambda function: function))}
harness.fixtures.selected_source("tests/test_knowledge_explorer.py", NAMES | {
    "FakeRepository", "FakeTerraClient", "FailingTerraClient", "FakeTaideClient", "FakeResponse",
}, legacy)


async def inline_fake_thread(function, *args, **kwargs):
    return function(*args, **kwargs)


def build_service(**kwargs):
    service, _, _ = harness.explainer("unused")
    namespace = service.explain.__globals__
    namespace["TerraCompletionClient"] = SimpleNamespace(DEFAULT_MODEL="gpt-5.6-terra")
    harness.fixtures.selected_source("app/services/knowledge_explorer_service.py", {
        "_VALID_EXPLAINER_PROVIDERS", "explanation_provider", "explanation_model", "env_enabled",
    }, namespace)
    namespace["asyncio"].to_thread = inline_fake_thread
    service._terra_client_factory = kwargs.get("terra_client_factory", legacy["FakeTerraClient"])
    service._taide_client_factory = kwargs.get("client_factory", legacy["FakeTaideClient"])
    del service._explain_with_terra  # Use the actual adapter method with a fake client.
    service.neighborhood = legacy["FakeRepository"]().neighborhood
    async def graph_read(function, *args, **kwargs):
        return function(*args, **kwargs)
    service._graph_gate = SimpleNamespace(run=graph_read)
    return service


legacy["build_service"] = build_service


class Monkeypatch:
    def setenv(self, key, value): os.environ[key] = value
    def delenv(self, key, raising=True):
        if raising and key not in os.environ: raise KeyError(key)
        os.environ.pop(key, None)


class ExistingProviderContracts(unittest.TestCase):
    pass


def wrap(name):
    def check(self):
        with patch.dict(os.environ, {}, clear=True), \
             patch.object(socket, "socket", side_effect=AssertionError("Network prohibited")), \
             patch.object(socket, "create_connection", side_effect=AssertionError("Network prohibited")):
            harness.finish(legacy[name](Monkeypatch()))
    check.__name__ = name
    return check


for name in NAMES:
    setattr(ExistingProviderContracts, name, wrap(name))


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("Offline budget exceeded")))
    signal.alarm(25)
    unittest.main()
