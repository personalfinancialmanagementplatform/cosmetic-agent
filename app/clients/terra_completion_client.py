"""Shared Terra text-completion adapter for existing agents."""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

from openai import OpenAI


class TerraCompletionClient:
    """Expose a small complete API backed by OpenAI Responses."""

    DEFAULT_MODEL = "gpt-5.6-terra"

    def __init__(self, *, api_key: str | None = None, model: str | None = None) -> None:
        self.model = model or os.getenv("TERRA_MODEL", self.DEFAULT_MODEL)
        self.client = OpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))

    @classmethod
    def from_env(cls) -> "TerraCompletionClient":
        return cls()

    def complete(
        self,
        *,
        messages: Sequence[dict[str, Any]],
        model: str | None = None,
        max_tokens: int = 600,
        temperature: float | None = None,
        timeout_seconds: float | None = None,
    ) -> str:
        # Keep temperature for call-site compatibility; Responses does not need it.
        del temperature
        client = self.client
        if timeout_seconds is not None:
            client = client.with_options(timeout=timeout_seconds)
        response = client.responses.create(
            model=model or self.model,
            input=list(messages),
            max_output_tokens=max_tokens,
        )
        text = str(getattr(response, "output_text", "") or "").strip()
        if not text:
            raise RuntimeError("Terra returned an empty response")
        return text

