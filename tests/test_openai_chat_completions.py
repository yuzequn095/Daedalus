import json
import unittest
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from unittest.mock import Mock, patch

import httpx

from daedalus.gateway import Binding
from daedalus.gateway.adapters.openai_chat_completions import ChatResponse, chat_completions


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
        self.messages = [{"role": "user", "content": "Private question"}]
        self.send = Mock()
        client_class = httpx.Client

        def make_client(**kwargs):
            self.client = client_class(transport=httpx.MockTransport(self.send), **kwargs)
            return self.client

        patcher = patch.object(httpx, "Client", make_client)
        patcher.start()
        self.addCleanup(patcher.stop)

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
