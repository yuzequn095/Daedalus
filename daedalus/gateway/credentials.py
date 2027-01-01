"""Resolve a service key for a single HTTPS request inside Gateway."""

import re
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from . import _RegistrationLoader


class CredentialError(Exception):
    """Local credential or destination checks failed before sending a request."""


class _CredentialLoader(_RegistrationLoader):
    def flatten_mapping(self, node):
        # A merge could override a key or trusted origin without an explicit duplicate.
        if any(key.tag == "tag:yaml.org,2002:merge" for key, _ in node.value):
            raise yaml.YAMLError("Credential entries cannot merge mappings")
        super().flatten_mapping(node)


def _read_credentials() -> dict:
    try:
        path = Path.home() / ".daedalus" / "credentials.yaml"
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CredentialError("Missing credentials.yaml in the user's .daedalus directory") from None
    except UnicodeError:
        raise CredentialError("Save credentials.yaml as UTF-8") from None
    except (OSError, RuntimeError):
        raise CredentialError("Cannot read credentials.yaml. Check file access") from None

    try:
        entries = yaml.load(text, Loader=_CredentialLoader)
    except Exception:
        # Safe YAML constructors can raise non-YAML errors containing private input.
        reason = "Invalid credentials.yaml. Use valid YAML with unique keys and no merges"
    else:
        if isinstance(entries, dict):
            return entries
        reason = "Expected a service mapping in credentials.yaml"
    # Leave the handler before raising so no parser exception is chained.
    raise CredentialError(reason)


def _https_origin(value: str, *, trusted: bool = False) -> tuple[str, str, int]:
    """Accept an unambiguous HTTPS authority, optionally followed by an API path."""
    error = (
        "Invalid trusted_origin. Use https://host or https://host:port"
        if trusted
        else "Invalid Bearer request URL. Check the HTTPS endpoint"
    )
    # Reject characters a parser could strip, reinterpret or move into another component.
    if not isinstance(value, str) or not value.isprintable() or re.search(r"[\s\\?#]", value):
        raise CredentialError(error)
    try:
        parts = urlsplit(value)
        host = parts.hostname
        port = parts.port
    except ValueError:
        raise CredentialError(error) from None
    if parts.scheme != "https" or not host or port == 0 or not parts.netloc.isascii():
        raise CredentialError(error)
    if trusted and parts.path not in ("", "/"):
        raise CredentialError(error)

    # Reconstruct the entire authority to exclude userinfo, stray brackets and empty ports.
    authority = f"[{host}]" if ":" in host else host
    if port is not None:
        authority += f":{port}"
    if parts.netloc.lower() != authority or "%" in host:
        raise CredentialError(error)
    labels = host.split(".")
    if ":" in host or all(re.fullmatch(r"[0-9]+|0x[0-9a-f]+", label) for label in labels):
        # Reject abbreviated, octal and hexadecimal forms of IPv4.
        try:
            host = str(ip_address(host))
        except ValueError:
            raise CredentialError(error) from None
    elif len(host) > 253 or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in labels
    ):
        raise CredentialError(error)
    return parts.scheme, host, port or 443


def get_api_key(service_id: str, *, request_url: str) -> str:
    """Read the selected service's key only for its privately trusted origin."""
    destination = _https_origin(request_url)
    entries = _read_credentials()
    if not isinstance(service_id, str) or service_id not in entries:
        raise CredentialError("Missing credentials for the binding's service_id")
    entry = entries[service_id]
    if not isinstance(entry, dict):
        raise CredentialError("Expected a mapping for the selected service in credentials.yaml")
    if _https_origin(entry.get("trusted_origin"), trusted=True) != destination:
        raise CredentialError("Request origin does not match the service's trusted_origin")
    key = entry.get("api_key")
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", key):
        raise CredentialError("Missing or invalid api_key. Use a single Bearer token")
    return key
