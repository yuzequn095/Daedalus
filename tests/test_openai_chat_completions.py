import json
import tempfile
import traceback
import unittest
from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict, replace
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

import httpx
import yaml

from daedalus.gateway import (
    Binding,
    ChatOption,
    Gateway,
    credentials,
    load_binding_registry,
    load_service_registry,
)
from daedalus.gateway.adapters.openai_chat_completions import ChatResponse, chat_completions


# Each binding has its own family, local model, remote ID and ordered native efforts.
OPENROUTER_MODELS = {
    "deepseek-v4.1-flash-1214-openrouter": (
        "deepseek/deepseek-v4", "DeepSeek V4",
        "deepseek/deepseek-v4.1-flash-1214", "DeepSeek V4.1 Flash 1214",
        "deepseek/deepseek-v4.1-flash-1214", ("none", "low", "high", "max"),
    ),
    "minimax-m4-openrouter": (
        "minimax/minimax-m", "MiniMax M", "minimax/minimax-m4", "MiniMax M4",
        "minimax/minimax-m4", ("low", "medium", "high", "xhigh", "max"),
    ),
    "kimi-k3.1-pro-openrouter": (
        "moonshotai/kimi-k3", "Kimi K3", "moonshotai/kimi-k3.1-pro", "Kimi K3.1 Pro",
        "moonshotai/kimi-k3.1-pro", ("none", "low", "high", "max"),
    ),
    "glm-5.4-openrouter": (
        "zai/glm-5", "GLM-5", "zai/glm-5.4", "GLM-5.4", "z-ai/glm-5.4",
        ("low", "high", "max"),
    ),
    "qwen4-35b-a3b-openrouter": (
        "qwen/qwen4", "Qwen4", "qwen/qwen4-35b-a3b", "Qwen4-35B-A3B",
        "qwen/qwen4-35b-a3b", ("none", "low", "high", "xhigh"),
    ),
}


class ChatCompletionsTests(unittest.TestCase):
    binding = Binding(
        id="alternate",
        model_id="example/text",
        service_id="custom-service",
        endpoint="https://inference.example.invalid/api/v2///",
        protocol="openai-chat-completions",
        service_model_id="server-alias",
    )

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        home = patch.object(Path, "home", return_value=self.root)
        self.home = home.start()
        self.addCleanup(home.stop)
        self.path = self.root / ".daedalus" / "credentials.yaml"
        self.path.parent.mkdir()
        self.key = "fixture-" + uuid4().hex
        self.entry = {"api_key": self.key, "trusted_origin": "https://openrouter.ai"}
        self.bearer = replace(
            self.binding,
            service_id="openrouter",
            auth="bearer",
            endpoint="https://OpenRouter.AI:443/api/v1///",
        )
        self.messages = [{"role": "user", "content": "Private question"}]
        self.send = Mock()
        client_class = httpx.Client

        def make_client(**kwargs):
            self.client = client_class(transport=httpx.MockTransport(self.send), **kwargs)
            return self.client

        patcher = patch.object(httpx, "Client", make_client)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_credentials(self, entries):
        self.path.write_text(yaml.safe_dump(entries), encoding="utf-8")

    def test_registered_chat_options_resolve_offline_without_credentials(self):
        options = {option.binding_id: option for option in Gateway().list_chat_options()}
        self.home.assert_not_called()
        self.send.assert_not_called()
        self.assertLessEqual(set(OPENROUTER_MODELS) | {"qwen3-1.7b-llama-cpp"}, options.keys())
        self.assertEqual(options["qwen3-1.7b-llama-cpp"].service_id, "llama-cpp")
        self.assertEqual(options["qwen3-1.7b-llama-cpp"].supported_efforts, ())
        self.assertEqual(load_service_registry().get_service("openrouter").type, "managed")
        bindings = load_binding_registry()
        for binding_id, expected in OPENROUTER_MODELS.items():
            with self.subTest(binding_id=binding_id):
                family_id, family_name, model_id, model_name, remote_id, efforts = expected
                self.assertEqual(
                    options[binding_id],
                    ChatOption(
                        binding_id, family_id, family_name, model_id, model_name,
                        "openrouter", "OpenRouter", efforts,
                    ),
                )
                binding = bindings.get_binding(binding_id)
                self.assertEqual(binding.endpoint, "https://openrouter.ai/api/v1")
                self.assertEqual(binding.protocol, "openai-chat-completions")
                self.assertEqual(binding.auth, "bearer")
                self.assertEqual(binding.service_model_id, remote_id)
                self.assertEqual(binding.supported_efforts, efforts)

    def test_registered_openrouter_requests_with_every_native_effort_and_default(self):
        self.write_credentials({"openrouter": self.entry})
        gateway = Gateway()
        url = "https://openrouter.ai/api/v1/chat/completions"
        choice = {"message": {"content": "ok"}, "finish_reason": "stop"}
        self.send.side_effect = lambda _: httpx.Response(200, json={"choices": [choice]})
        messages = [
            {"role": "user", "content": "first"},
            {"role": "assistant", "content": "reply"},
            {"role": "user", "content": "  next question  "},
        ]
        original = deepcopy(messages)
        for binding_id, (*_, remote_id, efforts) in OPENROUTER_MODELS.items():
            for effort in (*efforts, None):
                with self.subTest(binding_id=binding_id, effort=effort):
                    self.send.reset_mock()
                    kwargs = {} if effort is None else {"effort": effort}
                    reply = gateway.chat(binding_id, messages, **kwargs)

                    self.assertEqual(reply, ChatResponse("ok", "stop"))
                    self.assertEqual(messages, original)
                    self.send.assert_called_once()
                    request = self.send.call_args.args[0]
                    self.assertEqual(request.method, "POST")
                    self.assertEqual(str(request.url), url)
                    self.assertEqual(
                        request.headers.get_list("Authorization"), [f"Bearer {self.key}"]
                    )
                    expected = {"model": remote_id, "messages": original, "stream": False}
                    if effort is not None:
                        expected["reasoning"] = {"effort": effort}
                    payload = json.loads(request.content)
                    self.assertEqual(payload, expected)
                    self.assertIs(payload["stream"], False)

    def test_registered_llama_cpp_keeps_its_anonymous_request(self):
        choice = {"message": {"content": "ok"}}
        self.send.return_value = httpx.Response(200, json={"choices": [choice]})
        Gateway().chat("qwen3-1.7b-llama-cpp", self.messages)
        self.send.assert_called_once()
        self.home.assert_not_called()
        request = self.send.call_args.args[0]
        self.assertFalse(self.client.trust_env)
        self.assertNotIn("Authorization", request.headers)
        self.assertEqual(str(request.url), "http://127.0.0.1:9931/v1/chat/completions")
        self.assertEqual(
            json.loads(request.content),
            {"model": "qwen3-local", "messages": self.messages, "stream": False},
        )

    def test_effort_does_not_carry_over_to_the_next_request(self):
        self.write_credentials({"openrouter": self.entry})
        gateway = Gateway()
        binding_id = "deepseek-v4.1-flash-1214-openrouter"
        choice = {"message": {"content": "ok"}}
        self.send.side_effect = lambda _: httpx.Response(200, json={"choices": [choice]})

        gateway.chat(binding_id, self.messages, effort="high")
        gateway.chat(binding_id, self.messages)
        gateway.chat(binding_id, self.messages, effort="none")
        gateway.chat(binding_id, self.messages, effort=None)

        base = {
            "model": "deepseek/deepseek-v4.1-flash-1214",
            "messages": self.messages,
            "stream": False,
        }
        self.assertEqual(
            [json.loads(call.args[0].content) for call in self.send.call_args_list],
            [
                base | {"reasoning": {"effort": "high"}},
                base,
                base | {"reasoning": {"effort": "none"}},
                base,
            ],
        )

    def test_direct_adapter_preserves_a_custom_binding_effort(self):
        binding = replace(self.binding, supported_efforts=("Native-V2",))
        choice = {"message": {"content": "answer", "reasoning": "ignored"}}
        self.send.return_value = httpx.Response(200, json={"choices": [choice]})
        reply = chat_completions(binding, self.messages, effort="Native-V2")
        self.assertEqual(reply, ChatResponse("answer", None))
        self.send.assert_called_once()
        self.assertEqual(
            json.loads(self.send.call_args.args[0].content),
            {
                "model": binding.service_model_id,
                "messages": self.messages,
                "stream": False,
                "reasoning": {"effort": "Native-V2"},
            },
        )

    def test_invalid_efforts_fail_before_credentials_or_http_in_both_entry_points(self):
        gateway = Gateway()
        registry = load_binding_registry()
        cases = {
            "deepseek-v4.1-flash-1214-openrouter": (
                "medium", "HIGH", " high", "high ", "", False, 0, [], {}, "default", self.key,
            ),
            "minimax-m4-openrouter": ("none",),
            "glm-5.4-openrouter": ("none",),
            "qwen3-1.7b-llama-cpp": ("none", "high"),
        }
        error = "^Unsupported effort for this binding$"
        with (
            patch.object(credentials, "get_api_key") as resolve,
            patch.object(httpx, "Client") as client,
        ):
            for binding_id, efforts in cases.items():
                binding = registry.get_binding(binding_id)
                for invoke, target in ((gateway.chat, binding_id), (chat_completions, binding)):
                    with self.assertRaises(TypeError):
                        invoke(target, self.messages, "high")
                    for effort in efforts:
                        with (
                            self.subTest(binding=binding_id, entry=invoke.__name__, effort=effort),
                            self.assertRaisesRegex(ValueError, error),
                        ):
                            invoke(target, self.messages, effort=effort)
            resolve.assert_not_called()
            client.assert_not_called()
        self.home.assert_not_called()
        self.send.assert_not_called()

    def test_direct_binding_cannot_bypass_effort_validation(self):
        with (
            patch.object(credentials, "get_api_key") as resolve,
            patch.object(httpx, "Client") as client,
        ):
            with self.assertRaisesRegex(ValueError, "Unsupported effort"):
                chat_completions(self.bearer, self.messages, effort="high")
            for declared in (
                None, "high", ["high"], ("high", "high"), ("high", "Default"),
                ("high", 0), ("high", ""), ("high", " low"),
            ):
                with self.subTest(declared=declared):
                    binding = replace(self.bearer, supported_efforts=declared)
                    with self.assertRaisesRegex(ValueError, "supported_efforts"):
                        chat_completions(binding, self.messages, effort="high")
            resolve.assert_not_called()
            client.assert_not_called()
        self.send.assert_not_called()

    def test_gateway_sends_one_authenticated_request_to_the_checked_url(self):
        self.write_credentials(
            {"other": dict(self.entry, api_key="other-" + uuid4().hex), "openrouter": self.entry}
        )
        (self.root / "binding.yaml").write_text(
            yaml.safe_dump(asdict(self.bearer)), encoding="utf-8"
        )
        with patch(
            "daedalus.gateway.load_binding_registry",
            side_effect=lambda: load_binding_registry(self.root),
        ):
            gateway = Gateway()
        self.home.assert_not_called()
        messages = [
            {"role": "user", "content": "first"},
            {"role": "assistant", "content": "answer"},
            {"role": "user", "content": "next"},
        ]
        choice = {"message": {"content": "  result\n"}, "finish_reason": "length"}
        self.send.return_value = httpx.Response(200, json={"choices": [choice]})
        with patch.object(credentials, "get_api_key", wraps=credentials.get_api_key) as resolve:
            reply = gateway.chat(binding_id=self.bearer.id, messages=messages)

        self.send.assert_called_once()
        request = self.send.call_args.args[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(str(request.url), "https://openrouter.ai/api/v1/chat/completions")
        resolve.assert_called_once_with("openrouter", request_url=str(request.url))
        self.assertEqual(request.headers.get_list("Authorization"), [f"Bearer {self.key}"])
        self.assertNotIn("Authorization", self.client.headers)
        self.assertFalse(self.client.follow_redirects)
        self.assertTrue(self.client.trust_env)
        self.assertEqual(
            json.loads(request.content),
            {"model": "server-alias", "messages": messages, "stream": False},
        )
        self.assertEqual(reply, ChatResponse("  result\n", "length"))

    def test_direct_calls_share_by_service_and_reload_keys_after_rotation(self):
        second = replace(self.bearer, id="second", model_id="other", service_model_id="other")
        other = replace(self.bearer, id="third", service_id="another-service")
        second_key = "other-" + uuid4().hex
        rotated = "rotated-" + uuid4().hex
        entries = {"openrouter": self.entry, "another-service": dict(self.entry, api_key=second_key)}
        self.write_credentials(entries)
        self.send.side_effect = lambda _: httpx.Response(
            200, json={"choices": [{"message": {"content": "ok"}}]}
        )
        for binding in (self.bearer, second, other):
            chat_completions(binding, self.messages)
        self.write_credentials(dict(entries, openrouter=dict(self.entry, api_key=rotated)))
        chat_completions(self.bearer, self.messages)
        self.assertEqual(
            [call.args[0].headers["Authorization"] for call in self.send.call_args_list],
            [f"Bearer {key}" for key in (self.key, self.key, second_key, rotated)],
        )

    def test_anonymous_calls_never_read_or_send_credentials(self):
        self.send.side_effect = lambda _: httpx.Response(
            200, json={"choices": [{"message": {"content": "ok"}}]}
        )
        local = replace(self.binding, endpoint="http://127.0.0.1:9931/v1", auth="none")
        chat_completions(self.binding, self.messages)
        self.path.write_text("broken: [", encoding="utf-8")
        chat_completions(local, self.messages)
        self.write_credentials({local.service_id: self.entry})
        chat_completions(local, self.messages)
        self.home.assert_not_called()
        self.assertEqual(self.send.call_count, 3)
        for call in self.send.call_args_list:
            self.assertNotIn("Authorization", call.args[0].headers)
        self.assertFalse(self.client.trust_env)

    def test_invalid_direct_auth_or_implicit_basic_auth_never_sends(self):
        for mode in (None, False, [], "basic", "BEARER", "bearer "):
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "auth"):
                chat_completions(replace(self.binding, auth=mode), self.messages)
        endpoint = "https://user:private-marker@example.invalid/v1"
        with self.assertRaises(ValueError) as error:
            chat_completions(replace(self.binding, endpoint=endpoint), self.messages)
        self.assertNotIn("private-marker", str(error.exception))
        self.home.assert_not_called()
        self.send.assert_not_called()

    def assert_credential_failure(self, binding):
        with self.assertNoLogs(level="DEBUG"):
            try:
                chat_completions(binding, self.messages)
            except credentials.CredentialError:
                report = traceback.format_exc()
                self.assertNotIn(self.key, report)
                self.assertNotIn("private-marker", report)
                self.assertNotIn("Authorization:", report)
            else:
                self.fail("Expected local credential rejection")
        self.send.assert_not_called()

    def test_local_credential_failures_never_send_or_fall_back(self):
        self.assert_credential_failure(self.bearer)
        with patch.object(Path, "read_text", side_effect=PermissionError(self.key)):
            self.assert_credential_failure(self.bearer)
        for data in (
            b"\xff", f"openrouter: {{api_key: {self.key}, broken: [}}".encode(),
            f"openrouter: {{api_key: {self.key}, api_key: duplicate}}".encode(),
        ):
            self.path.write_bytes(data)
            self.assert_credential_failure(self.bearer)
        for entries in (
            {"other": self.entry},
            {"openrouter": {"api_key": self.key}},
            {"openrouter": {"trusted_origin": self.entry["trusted_origin"]}},
            {"openrouter": dict(self.entry, api_key=self.key + "\r\nInjected: unsafe")},
            {"openrouter": dict(self.entry, trusted_origin="https://openrouter.ai/api")},
        ):
            self.write_credentials(entries)
            self.assert_credential_failure(self.bearer)

    def test_untrusted_or_ambiguous_endpoints_never_send(self):
        self.write_credentials({"openrouter": self.entry})
        for endpoint in (
            "http://openrouter.ai/api", "https://other.invalid", "https://xopenrouter.ai",
            "https://openrouter.ai.other.invalid", "https://openrouter.ai:8443",
            "https://user:private-marker@openrouter.ai", "https://@openrouter.ai",
            "https://openrouter.ai:", "https://openrouter.ai:+443", "https://[::1",
            "https://openrouter.ai:private-marker", "https://openrouter.ai?key=private-marker",
            "https://openrouter.ai#private-marker", "https://openrouter.ai\\@other.invalid",
            "https://xn--a.example", "https://openrouter.ai/" + "x" * 65536,
        ):
            with self.subTest(endpoint=endpoint[:64]):
                self.assert_credential_failure(replace(self.bearer, endpoint=endpoint))

    def test_bearer_transport_error_keeps_its_type_without_request_secrets(self):
        self.write_credentials({"openrouter": self.entry})
        self.send.side_effect = httpx.ReadTimeout(f"private-marker {self.key}")
        try:
            chat_completions(self.bearer, self.messages)
        except httpx.ReadTimeout as error:
            self.assertNotIn(self.key, traceback.format_exc())
            self.assertNotIn("Authorization", error.request.headers)
        else:
            self.fail("Expected a timeout")
        self.send.assert_called_once()

    def test_bearer_response_cannot_echo_the_key_to_the_caller(self):
        self.write_credentials({"openrouter": self.entry})
        for choice in (
            {"message": {"content": f"Bearer {self.key}"}},
            {"message": {"content": "ok"}, "finish_reason": self.key},
        ):
            self.send.return_value = httpx.Response(200, json={"choices": [choice]})
            with self.assertRaisesRegex(ValueError, "echoed a credential") as error:
                chat_completions(self.bearer, self.messages)
            self.assertNotIn(self.key, str(error.exception))

    def test_bearer_status_errors_exclude_private_data_and_never_redirect_or_retry(self):
        self.write_credentials({"openrouter": self.entry})
        for status in (301, 307, 401, 403):
            with self.subTest(status=status):
                self.send.reset_mock()
                self.send.return_value = httpx.Response(
                    status, headers={"Location": f"https://other.invalid/{self.key}"},
                    text=f"private-marker {self.key}",
                )
                with self.assertLogs("httpx", level="INFO") as logs:
                    try:
                        chat_completions(self.bearer, self.messages)
                    except httpx.HTTPStatusError as error:
                        self.assertEqual(error.response.status_code, status)
                        self.assertIn(str(status), str(error))
                        self.assertNotIn("Authorization", error.request.headers)
                        report = traceback.format_exc()
                    else:
                        self.fail("Expected an HTTP status error")
                self.send.assert_called_once()
                for text in (report, *logs.output):
                    self.assertNotIn(self.key, text)
                    self.assertNotIn("private-marker", text)
                    self.assertNotIn("Authorization:", text)

    def test_trust_env_depends_on_the_request_host(self):
        cases = [
            ("http://localhost:9931/v1", False),
            ("http://LOCALHOST/v1", False),
            ("https://localhost./v1", False),
            ("http://127.0.0.1:9931/v1", False),
            ("http://127.23.45.67/v1", False),
            ("http://[::1]:9931/v1", False),
            ("https://inference.example.invalid/v1", True),
            ("http://192.168.1.5/v1", True),
            ("http://[2001:db8::1]/v1", True),
            ("http://localhost.example.invalid/v1", True),
            ("http://127.0.0.1.example.invalid/v1", True),
            ("https://inference.example.invalid/localhost/v1", True),
        ]
        for endpoint, expected in cases:
            with self.subTest(endpoint=endpoint):
                self.send.return_value = httpx.Response(
                    200, json={"choices": [{"message": {"content": "ok"}}]}
                )
                chat_completions(replace(self.binding, endpoint=endpoint), self.messages)
                self.assertIs(self.client.trust_env, expected)

    def test_posts_one_request_and_preserves_messages_and_first_reply(self):
        messages = [
            {"role": "system", "content": "请用中文回答。"},
            {"role": "user", "content": "第一行\n第二行"},
            {"role": "assistant", "content": "好的。"},
            {"role": "user", "content": "  再来一次。 "},
        ]
        original = deepcopy(messages)
        choices = [
            {
                "message": {"content": "  最终回复\n", "reasoning_content": "ignored"},
                "finish_reason": "stop",
            },
            {"message": {"content": "second"}, "finish_reason": "length"},
        ]
        self.send.return_value = httpx.Response(200, json={"choices": choices})
        reply = chat_completions(self.binding, messages)

        self.send.assert_called_once()
        request = self.send.call_args.args[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(
            str(request.url), "https://inference.example.invalid/api/v2/chat/completions"
        )
        payload = json.loads(request.content)
        self.assertEqual(
            payload, {"model": "server-alias", "messages": original, "stream": False}
        )
        self.assertIs(payload["stream"], False)
        self.assertEqual(request.extensions["timeout"], httpx.Timeout(5.0, read=180.0).as_dict())
        self.assertEqual(messages, original)
        self.assertEqual(reply, ChatResponse("  最终回复\n", "stop"))
        with self.assertRaises(FrozenInstanceError):
            reply.content = "changed"

    def test_length_and_optional_finish_reason(self):
        binding = replace(self.binding, endpoint="http://other.invalid/v1")
        for fields in ({"finish_reason": "length"}, {"finish_reason": None}, {}):
            with self.subTest(fields=fields):
                choice = {"message": {"content": "partial"}, **fields}
                self.send.return_value = httpx.Response(200, json={"choices": [choice]})
                reply = chat_completions(binding, self.messages)
                self.assertEqual(reply, ChatResponse("partial", fields.get("finish_reason")))
                request = self.send.call_args.args[0]
                self.assertEqual(str(request.url), "http://other.invalid/v1/chat/completions")

    def test_protocol_mismatch_makes_no_request(self):
        binding = replace(self.binding, protocol="other")
        with self.assertRaisesRegex(ValueError, "openai-chat-completions"):
            chat_completions(binding, self.messages)
        self.send.assert_not_called()

    def test_non_text_messages_make_no_request(self):
        for message in ({"content": "missing role"}, {"role": "user", "content": []}):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, "messages"):
                chat_completions(self.binding, [message])
        self.send.assert_not_called()

    def test_connection_failure_and_timeout_are_not_retried(self):
        for error in (httpx.ConnectError, httpx.ReadTimeout):
            with self.subTest(error=error):
                self.send.reset_mock()
                self.send.side_effect = error("Transport failure")
                with self.assertRaises(error):
                    chat_completions(self.binding, self.messages)
                self.send.assert_called_once()

    def test_http_errors_report_status_without_bodies_or_redirects(self):
        for status in (307, 503):
            with self.subTest(status=status):
                self.send.reset_mock()
                self.send.return_value = httpx.Response(
                    status, headers={"Location": "/redirect"}, text="Private response"
                )
                with self.assertRaises(httpx.HTTPStatusError) as error:
                    chat_completions(self.binding, self.messages)
                self.send.assert_called_once()
                self.assertIn(str(status), str(error.exception))
                self.assertNotIn("Private", str(error.exception))

    def test_invalid_json_reports_format_without_response_body(self):
        self.send.return_value = httpx.Response(200, text="Private response")
        with self.assertRaisesRegex(ValueError, "JSON") as error:
            chat_completions(self.binding, self.messages)
        self.assertNotIn("Private", str(error.exception))

    def test_invalid_response_identifies_failed_field(self):
        cases = [
            ([], "choices"),
            ({}, "choices"),
            ({"choices": []}, "choices"),
            ({"choices": {}}, "choices"),
            ({"choices": [None]}, "choices[0].message"),
            ({"choices": [{}]}, "choices[0].message"),
            ({"choices": [{"message": {"reasoning_content": "Private"}}]}, "message.content"),
            ({"choices": [{"message": {"content": None}}]}, "message.content"),
            ({"choices": [{"message": {"content": " \n"}}]}, "message.content"),
            ({"choices": [{"message": {"content": ["Private"]}}]}, "message.content"),
            (
                {"choices": [{"message": {"content": "Private"}, "finish_reason": 1}]},
                "finish_reason",
            ),
        ]
        for data, field in cases:
            with self.subTest(data=data):
                self.send.return_value = httpx.Response(200, json=data)
                with self.assertRaises(ValueError) as error:
                    chat_completions(self.binding, self.messages)
                self.assertIn(field, str(error.exception))
                self.assertNotIn("Private", str(error.exception))
