"""No SDK, socket, database or model is used by these regression checks."""
import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LazyClientTests(unittest.TestCase):
    def setUp(self):
        sdk = ModuleType("openai")
        self.factory = sdk.OpenAI = Mock()
        self.sdk_patch = patch.dict("sys.modules", {"openai": sdk})
        self.sdk_patch.start()
        self.addCleanup(self.sdk_patch.stop)
        self.module = load("offline_terra", "app/clients/terra_completion_client.py")

    def test_no_key_or_client_required_for_construction(self):
        with patch.dict("os.environ", {}, clear=True):
            adapter = self.module.TerraCompletionClient.from_env()
            self.factory.assert_not_called()
            self.assertIsNone(adapter._client)

    def test_default_clients_reuse_one_sdk_on_first_access(self):
        first = self.module.TerraCompletionClient()
        second = self.module.TerraCompletionClient()
        self.assertIs(first.client, second.client)
        self.assertIs(first.client, second.client)
        self.factory.assert_called_once()

    def test_explicit_key_stays_lazy_and_injected_client_remains_supported(self):
        adapter = self.module.TerraCompletionClient(api_key="fixture")
        self.factory.assert_not_called()
        _ = adapter.client
        self.assertEqual(self.factory.call_args.kwargs["api_key"], "fixture")
        injected = self.module.TerraCompletionClient.__new__(self.module.TerraCompletionClient)
        injected.client = object()
        self.assertIsNotNone(injected.client)

    def test_complete_retains_timeout_no_retry_and_private_response(self):
        adapter = self.module.TerraCompletionClient()
        fake = Mock()
        fake.with_options.return_value = fake
        fake.responses.create.return_value = SimpleNamespace(output_text=" answer ")
        adapter.client = fake
        self.assertEqual(adapter.complete(messages=[], timeout_seconds=3), "answer")
        fake.with_options.assert_called_once_with(timeout=3, max_retries=0)
        self.assertIs(fake.responses.create.call_args.kwargs["store"], False)

    def test_legacy_import_does_not_create_sdk_and_ask_reuses_shared_policy(self):
        with patch.dict("sys.modules", {"app.clients.terra_completion_client": self.module}):
            legacy = load("offline_legacy", "chatgpt/openai_client.py")
        self.factory.assert_not_called()
        self.factory.return_value.responses.create.return_value = SimpleNamespace(output_text="fixture")
        self.assertEqual(legacy.ask_model("fixture"), "fixture")
        self.factory.assert_called_once()
        self.assertIs(self.factory.return_value.responses.create.call_args.kwargs["store"], False)


if __name__ == "__main__":
    unittest.main()
