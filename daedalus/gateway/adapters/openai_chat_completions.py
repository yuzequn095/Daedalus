"""Synchronous, non-streaming text calls using the Chat Completions protocol."""

from dataclasses import dataclass
from ipaddress import ip_address

import httpx

from daedalus.gateway import Binding


@dataclass(frozen=True)
class ChatResponse:
    content: str
    finish_reason: str | None


def _is_loopback(host: str) -> bool:
    if host.lower() in ("localhost", "localhost."):
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def chat_completions(
    binding: Binding,
    messages: list[dict[str, str]],
) -> ChatResponse:
    """Send one request and return the first choice's final text."""
    if binding.protocol != "openai-chat-completions":
        raise ValueError("Expected binding.protocol to be 'openai-chat-completions'")
    for index, message in enumerate(messages):
        if not isinstance(message, dict) or not all(
            isinstance(message.get(field), str) for field in ("role", "content")
        ):
            raise ValueError(f"messages[{index}] must contain a string role and content")

    url = httpx.URL(binding.endpoint.rstrip("/") + "/chat/completions")
    payload = {"model": binding.service_model_id, "messages": messages, "stream": False}
    with httpx.Client(
        timeout=httpx.Timeout(5.0, read=180.0),
        trust_env=not _is_loopback(url.host),
    ) as client:
        response = client.post(url, json=payload)
        response.raise_for_status()

    try:
        data = response.json()
    except ValueError:
        raise ValueError("Invalid JSON in Chat Completions response") from None
    return _parse_response(data)


def _parse_response(data: object) -> ChatResponse:
    choices = data.get("choices") if isinstance(data, dict) else None
    if not isinstance(choices, list) or not choices:
        raise ValueError("Expected a non-empty choices array")
    choice = choices[0]
    if not isinstance(choice, dict) or not isinstance(choice.get("message"), dict):
        raise ValueError("Expected choices[0].message to be an object")

    content = choice["message"].get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Expected choices[0].message.content to be a non-blank string")
    finish_reason = choice.get("finish_reason")
    if finish_reason is not None and not isinstance(finish_reason, str):
        raise ValueError("Expected choices[0].finish_reason to be a string or null")
    return ChatResponse(content, finish_reason)
