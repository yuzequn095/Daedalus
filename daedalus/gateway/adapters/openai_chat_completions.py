"""Synchronous, non-streaming text calls using the Chat Completions protocol."""

from dataclasses import dataclass
from ipaddress import ip_address

import httpx

from daedalus.gateway import Binding, _validate_supported_efforts, credentials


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


def _request_url(binding: Binding) -> httpx.URL:
    if binding.auth == "bearer":
        # HTTPX can normalize away an empty userinfo or a malformed port.
        credentials._https_origin(binding.endpoint)
    try:
        url = httpx.URL(binding.endpoint.rstrip("/") + "/chat/completions")
        # HTTPX otherwise derives Basic authentication even for anonymous calls.
        if not url.host or url.userinfo:
            raise ValueError
    except (httpx.InvalidURL, ValueError):
        if binding.auth == "bearer":
            raise credentials.CredentialError("Invalid Bearer request URL") from None
        raise ValueError("Invalid Chat Completions endpoint") from None
    return url


def chat_completions(
    binding: Binding,
    messages: list[dict[str, str]],
    *,
    effort: str | None = None,
) -> ChatResponse:
    """Send one request with an optional native effort and return the first choice's text."""
    if binding.protocol != "openai-chat-completions":
        raise ValueError("Expected binding.protocol to be 'openai-chat-completions'")
    if binding.auth not in ("none", "bearer"):
        raise ValueError("Expected binding.auth to be 'none' or 'bearer'")
    # Direct L3 callers can construct a binding without the registry loader.
    _validate_supported_efforts(binding.supported_efforts, "binding")
    if effort is not None and (
        not isinstance(effort, str) or effort not in binding.supported_efforts
    ):
        raise ValueError("Unsupported effort for this binding")
    for index, message in enumerate(messages):
        if not isinstance(message, dict) or not all(
            isinstance(message.get(field), str) for field in ("role", "content")
        ):
            raise ValueError(f"messages[{index}] must contain a string role and content")

    url = _request_url(binding)
    key = None
    if binding.auth == "bearer":
        key = credentials.get_api_key(binding.service_id, request_url=str(url))
    headers = {"Authorization": f"Bearer {key}"} if key is not None else {}

    payload = {"model": binding.service_model_id, "messages": messages, "stream": False}
    if effort is not None:
        payload["reasoning"] = {"effort": effort}
    with httpx.Client(
        timeout=httpx.Timeout(5.0, read=180.0),
        trust_env=not _is_loopback(url.host),
        follow_redirects=False,
    ) as client:
        try:
            response = client.post(url, json=payload, headers=headers)
        except httpx.RequestError as error:
            if key is None:
                raise
            raise type(error)(
                "Authenticated Chat Completions request failed", request=httpx.Request("POST", url)
            ) from None
        if key is not None and not response.is_success:
            # Keep HTTPStatusError and the status without exposing the original
            # Authorization header, response body or redirect location.
            response = httpx.Response(response.status_code, request=httpx.Request("POST", url))
        response.raise_for_status()

    try:
        data = response.json()
    except ValueError:
        raise ValueError("Invalid JSON in Chat Completions response") from None
    reply = _parse_response(data)
    if key is not None and (key in reply.content or key in (reply.finish_reason or "")):
        raise ValueError("Chat Completions response echoed a credential")
    return reply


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
