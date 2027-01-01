import tempfile
import traceback
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import yaml

from daedalus.gateway.credentials import CredentialError, get_api_key


class CredentialTests(unittest.TestCase):
    url = "https://openrouter.ai/api/v1/chat/completions"

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        directory = patch.object(Path, "home", return_value=Path(home.name))
        directory.start()
        self.addCleanup(directory.stop)
        self.path = Path(home.name) / ".daedalus" / "credentials.yaml"
        self.path.parent.mkdir()
        self.key = "fixture-" + uuid4().hex
        self.entry = {"api_key": self.key, "trusted_origin": "https://openrouter.ai"}

    def write(self, entries):
        self.path.write_text(yaml.safe_dump(entries), encoding="utf-8")

    def assert_rejected(self, reason, *, service="openrouter", url=url):
        with self.assertNoLogs(level="DEBUG"):
            try:
                get_api_key(service, request_url=url)
            except CredentialError as error:
                self.assertIn(reason, str(error))
                report = traceback.format_exc()
                self.assertNotIn(self.key, report)
                self.assertNotIn("private-marker", report)
                self.assertNotIn(str(self.path), report)
            else:
                self.fail("Expected credential resolution to fail")

    def test_exact_service_lookup_and_rotation_without_writes(self):
        other = "other-" + uuid4().hex
        self.write({"openrouter": self.entry, "other": dict(self.entry, api_key=other)})
        before = self.path.read_bytes()
        self.assertEqual(get_api_key("openrouter", request_url=self.url), self.key)
        self.assertEqual(get_api_key("other", request_url=self.url), other)
        self.assert_rejected("service_id", service="OpenRouter")
        self.assert_rejected("service_id", service=" openrouter")
        self.assertEqual(self.path.read_bytes(), before)
        replacement = "rotated._~+/-" + uuid4().hex + "=="
        self.write({"openrouter": dict(self.entry, api_key=replacement)})
        self.assertEqual(get_api_key("openrouter", request_url=self.url), replacement)
        self.assert_rejected("service_id", service="other")

    def test_missing_unreadable_and_non_utf8_files(self):
        with patch("os.environ", {"OPENROUTER_API_KEY": self.key}):
            self.assert_rejected("Missing credentials.yaml")
        self.assertFalse(self.path.exists())
        with patch.object(Path, "read_text", side_effect=PermissionError(self.key)):
            self.assert_rejected("file access")
        self.path.write_bytes(self.key.encode() + b"\xff")
        self.assert_rejected("UTF-8")

    def test_malformed_yaml_and_ambiguous_keys_have_private_diagnostics(self):
        for text in (
            f"openrouter: {{api_key: {self.key}, broken: [}}",
            f"openrouter: {{}}\nopenrouter: {{api_key: {self.key}}}",
            f"openrouter: {{api_key: first, api_key: {self.key}}}",
            f"openrouter: {{trusted_origin: x, trusted_origin: {self.key}}}",
            f"openrouter: {{<<: {{api_key: {self.key}}}, api_key: second}}",
            f"openrouter: !!python/object:private-marker {{api_key: {self.key}}}",
            f"openrouter: !!int {self.key}",
        ):
            with self.subTest():
                self.path.write_text(text, encoding="utf-8")
                self.assert_rejected("Invalid credentials.yaml")

    def test_required_mappings_fields_and_token_syntax(self):
        for entries, reason in (
            ([], "service mapping"),
            (None, "service mapping"),
            ({"openrouter": self.key}, "mapping"),
            ({"openrouter": {"trusted_origin": "https://openrouter.ai"}}, "api_key"),
            ({"openrouter": {"api_key": self.key}}, "trusted_origin"),
        ):
            with self.subTest(reason=reason):
                self.write(entries)
                self.assert_rejected(reason)
        for value in (
            None, False, 42, [], {}, "", " ", "a b", "trailing ", "a\tb", "a\x00b",
            "a\x7fb", "a\r\nb", "a\n", "a=b", "=abc", "token:two", "非ASCII",
        ):
            with self.subTest(value=value):
                self.write({"openrouter": dict(self.entry, api_key=value)})
                self.assert_rejected("api_key")

    def test_same_origin_allows_case_default_port_and_api_paths(self):
        for trusted, url in (
            ("HTTPS://OpenRouter.AI:443/", self.url),
            ("https://openrouter.ai", "https://OpenRouter.AI:443/v1/chat/completions"),
            ("https://localhost:8443", "https://LOCALHOST:8443/api/v2"),
            ("https://127.0.0.1", "https://127.0.0.1:443/api"),
            ("https://[::1]:9443", "https://[0:0:0:0:0:0:0:1]:9443/chat"),
        ):
            with self.subTest(trusted=trusted):
                self.write({"openrouter": dict(self.entry, trusted_origin=trusted)})
                self.assertEqual(get_api_key("openrouter", request_url=url), self.key)

    def test_rejects_invalid_trusted_origins(self):
        for value in (
            None, 443, [], "", " ", "openrouter.ai", "http://openrouter.ai", "https://",
            "https://openrouter.ai/api", "https://openrouter.ai//", "https://openrouter.ai?",
            "https://openrouter.ai#", "https://openrouter.ai/?secret=private-marker",
            "https://openrouter.ai#private-marker", "https://*.ai", "https://openrouter..ai",
            "https://user:private-marker@openrouter.ai", "https://@openrouter.ai",
            "https://openrouter.ai:", "https://openrouter.ai:0", "https://openrouter.ai:65536",
            "https://openrouter.ai:abc", "https://[::1", "https://127.1", "https://bad host",
            "https://-invalid.ai", "https://openrouter.ai\n", "https://[::1]extra",
            "https://0x7f000001", "https://0177.0.0.1",
        ):
            with self.subTest(value=value):
                self.write({"openrouter": dict(self.entry, trusted_origin=value)})
                self.assert_rejected("Invalid trusted_origin")

    def test_rejects_untrusted_and_ambiguous_request_urls(self):
        self.write({"openrouter": self.entry})
        for host in ("other.invalid", "openrouter.ai.other.invalid", "xopenrouter.ai",
                     "api.openrouter.ai", "openrouter.ai:8443"):
            with self.subTest(host=host):
                self.assert_rejected("does not match", url=f"https://{host}/v1/chat/completions")
        for url in (
            "http://openrouter.ai/v1", "//openrouter.ai", "/relative", "https:///path",
            "https://user:private-marker@openrouter.ai", "https://@openrouter.ai/v1",
            "https://openrouter.ai:bad/v1", "https://openrouter.ai:65536/v1",
            "https://openrouter.ai:0/v1", "https://openrouter.ai:/v1",
            "https://openrouter.ai:+443/v1", "https://openrouter.ai\\@other.invalid/v1",
            "https://openrouter.ai?secret=private-marker", "https://openrouter.ai/#private-marker",
            "https://openrou\ter.ai/v1", " https://openrouter.ai", "https://openrouter%2eai",
        ):
            with self.subTest(url=url):
                self.assert_rejected("Invalid Bearer request URL", url=url)
