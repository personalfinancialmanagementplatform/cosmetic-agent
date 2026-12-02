"""Compatibility entry point; configuration is owned by backend startup."""

from app.clients.terra_completion_client import TerraCompletionClient

MODEL_NAME = TerraCompletionClient.DEFAULT_MODEL
_adapter = TerraCompletionClient(model=MODEL_NAME)


def ask_model(user_query: str):
    """
    傳送使用者問題給 OpenAI 模型
    """

    response = _adapter.client.responses.create(
        model=MODEL_NAME,
        input=user_query,
        store=False,
    )

    return response.output_text
