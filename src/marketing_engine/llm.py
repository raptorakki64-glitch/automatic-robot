import json
import os
from dataclasses import dataclass, field
from typing import Any

import anthropic
from dotenv import load_dotenv

load_dotenv()

DEFAULT_MODEL = "claude-opus-4-7"
FAST_MODEL = "claude-haiku-4-5"


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read: int = 0
    cache_write: int = 0


@dataclass
class LLMResponse:
    text: str
    usage: Usage
    parsed: Any = None


class LLM:
    def __init__(self, model: str = DEFAULT_MODEL):
        self.client = anthropic.Anthropic()
        self.model = model
        self.total = Usage()

    def call(
        self,
        *,
        user: str,
        system: str | None = None,
        cached_system: str | None = None,
        max_tokens: int = 16000,
        thinking: bool = False,
        json_schema: dict | None = None,
    ) -> LLMResponse:
        system_blocks = []
        if cached_system:
            system_blocks.append(
                {
                    "type": "text",
                    "text": cached_system,
                    "cache_control": {"type": "ephemeral"},
                }
            )
        if system:
            system_blocks.append({"type": "text", "text": system})

        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": user}],
        }
        if system_blocks:
            kwargs["system"] = system_blocks
        if thinking:
            kwargs["thinking"] = {"type": "adaptive"}
            kwargs["output_config"] = {"effort": "high"}
        if json_schema is not None:
            kwargs.setdefault("output_config", {})
            kwargs["output_config"]["format"] = {
                "type": "json_schema",
                "schema": json_schema,
            }

        response = self.client.messages.create(**kwargs)
        text = next((b.text for b in response.content if b.type == "text"), "")
        usage = Usage(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cache_read=response.usage.cache_read_input_tokens or 0,
            cache_write=response.usage.cache_creation_input_tokens or 0,
        )
        self._accumulate(usage)

        parsed = None
        if json_schema is not None and text:
            parsed = json.loads(text)

        return LLMResponse(text=text, usage=usage, parsed=parsed)

    def _accumulate(self, u: Usage):
        self.total.input_tokens += u.input_tokens
        self.total.output_tokens += u.output_tokens
        self.total.cache_read += u.cache_read
        self.total.cache_write += u.cache_write

    def cost_estimate(self) -> float:
        if self.model == DEFAULT_MODEL:
            in_rate, out_rate = 5.0 / 1e6, 25.0 / 1e6
        elif self.model == FAST_MODEL:
            in_rate, out_rate = 1.0 / 1e6, 5.0 / 1e6
        else:
            in_rate, out_rate = 3.0 / 1e6, 15.0 / 1e6
        billed_input = self.total.input_tokens + int(self.total.cache_read * 0.1) + int(self.total.cache_write * 1.25)
        return billed_input * in_rate + self.total.output_tokens * out_rate
