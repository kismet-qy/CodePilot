"""
LLM Client - OpenAI-compatible API client for CodePilot.

Supports:
  - OpenAI-compatible chat completions API
  - Mock mode (returns deterministic responses)
  - Tool calling
  - Clear error messages when API key / base URL / model are missing
  - Trace event logging for all LLM interactions
"""

from __future__ import annotations

from typing import Any, Optional

from openai import OpenAI


class LLMConfigError(Exception):
    """Raised when LLM configuration is incomplete."""
    pass


class LLMClient:
    """OpenAI-compatible chat completions client with tool calling support."""

    def __init__(
        self,
        model: str = "deepseek-chat",
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        mock_llm: bool = False,
        trace_logger: Any = None,
    ) -> None:
        self.model = model
        self.base_url = base_url
        self.api_key = api_key or "not-needed"
        self.mock_llm = mock_llm
        self.trace = trace_logger
        self._client: Optional[OpenAI] = None

    def _get_client(self) -> OpenAI:
        if self._client is None:
            kwargs: dict[str, Any] = {"api_key": self.api_key}
            if self.base_url:
                kwargs["base_url"] = self.base_url
            self._client = OpenAI(**kwargs)
        return self._client

    def validate_config(self) -> None:
        """Raise LLMConfigError if configuration is incomplete for real mode."""
        if self.mock_llm:
            self._trace("llm_config_validated", {"mode": "mock", "status": "ok"})
            return

        missing: list[str] = []

        if not self.api_key or self.api_key == "not-needed":
            missing.append("OPENAI_API_KEY or CODEPILOT_API_KEY")
        if not self.base_url:
            missing.append("OPENAI_BASE_URL or CODEPILOT_BASE_URL")
        if not self.model or self.model == "not-needed":
            missing.append("OPENAI_MODEL or CODEPILOT_MODEL")

        if missing:
            self._trace("llm_config_validated", {"mode": "real", "status": "failed", "missing": missing})
            raise LLMConfigError(
                f"Real LLM mode requires the following environment variables: "
                f"{', '.join(missing)}. "
                f"Set these or use MOCK_LLM=true for mock mode."
            )

        self._trace("llm_config_validated", {"mode": "real", "status": "ok", "model": self.model})

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]] = None,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """Send a chat completion request. Returns the response message dict."""
        if self.mock_llm:
            return self._mock_chat(messages, tools)

        self.validate_config()

        client = self._get_client()
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools

        self._trace("llm_request", {
            "model": self.model,
            "message_count": len(messages),
            "tool_count": len(tools) if tools else 0,
            "last_user_msg": str(messages[-1].get("content", ""))[:200] if messages else "",
        })

        try:
            response = client.chat.completions.create(**kwargs)
        except Exception as e:
            msg = str(e)
            self._trace("llm_error", {"error": msg[:500], "model": self.model})
            if "api_key" in msg.lower() or "authentication" in msg.lower() or "401" in msg:
                raise LLMConfigError(
                    f"LLM API authentication failed. Check OPENAI_API_KEY. "
                    f"Original error: {msg}"
                ) from e
            if "base_url" in msg.lower() or "connection" in msg.lower():
                raise LLMConfigError(
                    f"LLM API connection failed. Check OPENAI_BASE_URL. "
                    f"Original error: {msg}"
                ) from e
            raise

        choice = response.choices[0]
        result: dict[str, Any] = {
            "role": choice.message.role,
            "content": choice.message.content,
        }
        if choice.message.tool_calls:
            result["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in choice.message.tool_calls
            ]

        self._trace("llm_response", {
            "model": self.model,
            "has_content": bool(result.get("content")),
            "content_length": len(result.get("content", "") or ""),
            "tool_calls_count": len(result.get("tool_calls", [])),
        })

        return result

    def _mock_chat(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        """Return a mock response (no real LLM call)."""
        return {
            "role": "assistant",
            "content": (
                "I understand the task. In mock mode, I'll complete it using "
                "deterministic pattern matching without calling an LLM API."
            ),
        }

    def _trace(self, event_type: str, data: dict[str, Any]) -> None:
        """Log a trace event if a trace logger is attached."""
        if self.trace:
            try:
                self.trace.log_milestone(event_type, data)
            except Exception:
                pass
