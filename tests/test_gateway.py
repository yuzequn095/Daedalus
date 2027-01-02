import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict, replace
from functools import partial
from pathlib import Path
from unittest.mock import call, patch

import yaml

from daedalus.gateway import (
    Binding,
    ChatOption,
    Gateway,
    ModelRegistry,
    load_binding_registry,
    load_registry,
    load_service_registry,
)


class RegistryTestCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, filename, text):
        path = self.root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class ModelRegistryTests(RegistryTestCase):
    def test_registered_qwen_model(self):
        registry = load_registry()
        families = {family.id: family.name for family in registry.list_families()}
        self.assertEqual(families["qwen/qwen3"], "Qwen3")
        model = registry.get_model("qwen/qwen3-1.7b")
        self.assertIsNotNone(model)
        self.assertEqual(model.name, "Qwen3-1.7B")
        self.assertEqual(model.family_id, "qwen/qwen3")
        self.assertIn(model, registry.list_models("qwen/qwen3"))

    def test_lists_by_id_and_filters_by_membership(self):
        self.write("first/one.yaml", """\
id: beta
name: Beta
models:
  - {id: small, name: Small}
  - {id: large, name: Large}
""")
        self.write("second/two.yaml", """\
id: alpha
name: Alpha
models:
  - {id: beta-mini, name: Mini}
""")
        registry = load_registry(self.root)
        self.assertEqual([family.id for family in registry.list_families()], ["alpha", "beta"])
        self.assertEqual(
            [model.id for model in registry.list_models()], ["beta-mini", "large", "small"]
        )
        self.assertEqual(
            [model.id for model in registry.list_models("beta")], ["large", "small"]
        )
        self.assertEqual(registry.get_model("beta-mini").family_id, "alpha")
        self.assertEqual(registry.list_models("missing"), ())
        self.assertIsNone(registry.get_model("missing"))

    def test_reload_preserves_ids_after_move_and_display_name_change(self):
        source = self.write("first/old.yaml", """\
id: series
name: Series
models:
  - {id: item, name: Original}
""")
        before = load_registry(self.root)
        text = source.read_text(encoding="utf-8")
        source.unlink()
        self.write("second/new.yaml", text.replace("Original", "Updated"))
        after = load_registry(self.root)
        self.assertEqual(before.get_model("item").name, "Original")
        self.assertEqual(after.get_model("item").name, "Updated")
        self.assertEqual(after.get_model("item").family_id, "series")
        self.assertEqual(after.list_families(), before.list_families())

    def test_invalid_records_identify_the_file_and_available_ids(self):
        family = "id: series\nname: Series\n"
        cases = [
            ("models: [", "invalid yaml"),
            ("[]", "mapping"),
            ("name: Series\nmodels: []", "id"),
            ("id: '  '\nname: Series\nmodels: []", "id"),
            ("id: series\nmodels: []", "name", "series"),
            (family, "models", "series"),
            (family + "models: {}", "models", "series"),
            (family + "models: [null]", "mapping", "series"),
            (family + "models: [{name: Small}]", "id", "series"),
            (family + "models: [{id: ' ', name: Small}]", "id", "series"),
            (family + "models: [{id: item}]", "name", "item"),
            (family + "models: [{id: item, name: ' '}]", "name", "item"),
        ]
        for text, *details in cases:
            with self.subTest(text=text):
                self.write("dev/broken.yaml", text)
                with self.assertRaises(ValueError) as error:
                    load_registry(self.root)
                message = str(error.exception).lower()
                self.assertIn("broken.yaml", message)
                for detail in details:
                    self.assertIn(detail, message)

    def test_duplicate_models_key_reports_second_occurrence(self):
        path = self.write("dev/family.yaml", """\
id: example
name: Example
models:
  - {id: first, name: First}
models:
  - {id: second, name: Second}
""")
        with self.assertRaises(ValueError) as error:
            load_registry(self.root)
        self.assertIn(str(path), str(error.exception))
        self.assertIn("duplicate key 'models' at line 5", str(error.exception))

    def test_duplicate_key_in_inline_model_reports_location(self):
        path = self.write("dev/family.yaml", """\
id: example
name: Example
models:
  - {id: first, id: second, name: Second}
""")
        with self.assertRaises(ValueError) as error:
            load_registry(self.root)
        self.assertIn(str(path), str(error.exception))
        self.assertIn("duplicate key 'id' at line 4", str(error.exception))

    def test_duplicate_ids_across_files_report_both_sources(self):
        self.write("dev/one.yaml", "id: series\nname: Series\nmodels: [{id: item, name: One}]")
        cases = [
            ("series", "other", "series"),
            ("next", "item", "item"),
        ]
        for family, model, duplicate in cases:
            with self.subTest(duplicate=duplicate):
                self.write(
                    "dev/two.yaml",
                    f"id: {family}\nname: Second\nmodels: [{{id: {model}, name: Two}}]",
                )
                with self.assertRaises(ValueError) as error:
                    load_registry(self.root)
                for detail in ["one.yaml", "two.yaml", duplicate]:
                    self.assertIn(detail, str(error.exception))

    def test_duplicate_model_in_one_file(self):
        self.write("dev/duplicate.yaml", """\
id: series
name: Series
models:
  - {id: item, name: First}
  - {id: item, name: Second}
""")
        with self.assertRaises(ValueError) as error:
            load_registry(self.root)
        self.assertIn("duplicate.yaml", str(error.exception))
        self.assertIn("item", str(error.exception))


class ServiceRegistryTests(RegistryTestCase):
    def test_registered_llama_cpp_service(self):
        registry = load_service_registry()
        service = registry.get_service("llama-cpp")
        self.assertIsNotNone(service)
        self.assertEqual(service.name, "llama.cpp")
        self.assertEqual(service.type, "self-hosted")
        self.assertIn(service, registry.list_services())

    def test_services_are_sorted_and_queried_by_explicit_id(self):
        self.write("first.yaml", "id: beta\nname: Beta\ntype: self-hosted")
        self.write("second.yaml", "id: alpha\nname: Alpha\ntype: managed")
        registry = load_service_registry(self.root)
        self.assertEqual([service.id for service in registry.list_services()], ["alpha", "beta"])
        self.assertEqual(registry.get_service("alpha").type, "managed")
        self.assertIsNone(registry.get_service("second"))

    def test_invalid_service_reports_file_and_field(self):
        cases = [
            ("name: Sample\ntype: managed", "id"),
            ("id: ' '\nname: Sample\ntype: managed", "id"),
            ("id: 1\nname: Sample\ntype: managed", "id"),
            ("id: sample\ntype: managed", "name"),
            ("id: sample\nname: ' '\ntype: managed", "name"),
            ("id: sample\nname: 1\ntype: managed", "name"),
            ("id: sample\nname: Sample", "type"),
            ("id: sample\nname: Sample\ntype: local", "type"),
            ("id: sample\nname: Sample\ntype: [managed]", "type"),
            (
                "id: sample\nname: Sample\ntype: managed\ntype: self-hosted",
                "duplicate key 'type' at line 4",
            ),
        ]
        for text, detail in cases:
            with self.subTest(text=text):
                path = self.write("broken.yaml", text)
                with self.assertRaises(ValueError) as error:
                    load_service_registry(self.root)
                self.assertIn(str(path), str(error.exception))
                self.assertIn(detail, str(error.exception))

    def test_duplicate_service_id_reports_both_sources(self):
        first = self.write("one.yaml", "id: shared\nname: One\ntype: managed")
        second = self.write("two.yaml", "id: shared\nname: Two\ntype: self-hosted")
        with self.assertRaises(ValueError) as error:
            load_service_registry(self.root)
        for detail in (str(first), str(second), "shared"):
            self.assertIn(detail, str(error.exception))

    def test_malformed_yaml_only_affects_its_own_registry(self):
        gateway = Path(__file__).resolve().parents[1] / "daedalus/gateway"
        read_text = Path.read_text

        def read_registration(path, *args, **kwargs):
            if gateway / broken in path.parents:
                reads.append(path)
                return "invalid: ["
            return read_text(path, *args, **kwargs)

        for broken, affected, independent in [
            ("models", load_registry, load_service_registry),
            ("services", load_service_registry, load_registry),
        ]:
            with self.subTest(broken=broken), patch.object(Path, "read_text", read_registration):
                reads = []
                independent()
                self.assertEqual(reads, [])
                with self.assertRaisesRegex(ValueError, "invalid YAML"):
                    affected()


class BindingRegistryTests(RegistryTestCase):
    sample = {
        "id": "beta",
        "model_id": "unregistered-model",
        "service_id": "unregistered-service",
        "endpoint": "http://example.invalid/v1",
        "protocol": "unregistered-protocol",
        "service_model_id": "sample",
    }

    def test_registered_qwen_binding(self):
        registry = load_binding_registry()
        expected = Binding(
            id="qwen3-1.7b-llama-cpp",
            model_id="qwen/qwen3-1.7b",
            service_id="llama-cpp",
            endpoint="http://127.0.0.1:9931/v1",
            protocol="openai-chat-completions",
            service_model_id="qwen3-local",
        )
        self.assertEqual(registry.get_binding(expected.id), expected)
        self.assertIn(expected, registry.list_bindings())

    def test_loads_unregistered_model_service_and_protocol_offline(self):
        self.write("custom.yaml", yaml.safe_dump(self.sample))
        self.write("nested/ignored.yaml", "invalid: [")
        registry = load_binding_registry(str(self.root))
        self.assertEqual(registry.get_binding("beta"), Binding(**self.sample))
        self.assertIsNone(registry.get_binding("custom"))

    def test_missing_auth_defaults_to_none_and_explicit_modes_are_preserved(self):
        self.write("legacy.yaml", yaml.safe_dump(self.sample))
        self.write("anonymous.yaml", yaml.safe_dump(dict(self.sample, id="local", auth="none")))
        self.write("remote.yaml", yaml.safe_dump(dict(self.sample, id="remote", auth="bearer")))
        registry = load_binding_registry(self.root)
        self.assertEqual(Binding(**self.sample).auth, "none")
        self.assertEqual(registry.get_binding("beta").auth, "none")
        self.assertEqual(registry.get_binding("local").auth, "none")
        self.assertEqual(registry.get_binding("remote").auth, "bearer")

    def test_invalid_auth_never_defaults_to_anonymous_access(self):
        for auth in (None, False, 0, [], {}, "", " ", "NONE", "Bearer", "bearer ", "basic"):
            with self.subTest(auth=auth):
                self.write("bad.yaml", yaml.safe_dump(dict(self.sample, auth=auth)))
                with self.assertRaisesRegex(ValueError, "bad.yaml.*auth"):
                    load_binding_registry(self.root)

    def test_efforts_default_to_an_empty_tuple_and_round_trip_in_order(self):
        legacy = Binding(*self.sample.values(), "bearer")
        self.assertEqual(legacy.supported_efforts, ())
        self.write("legacy.yaml", yaml.safe_dump(self.sample))
        self.write("empty.yaml", yaml.safe_dump(asdict(replace(legacy, id="empty"))))
        custom = replace(legacy, id="custom", supported_efforts=("Next", "low", "next"))
        self.write("custom.yaml", yaml.safe_dump(asdict(custom)))

        registry = load_binding_registry(self.root)
        self.assertEqual(registry.get_binding("beta").supported_efforts, ())
        self.assertEqual(registry.get_binding("empty"), replace(legacy, id="empty"))
        loaded = registry.get_binding("custom")
        self.assertEqual(loaded, custom)
        with self.assertRaises(TypeError):
            loaded.supported_efforts[0] = "changed"

    def test_invalid_effort_declarations_report_the_binding(self):
        for efforts in (
            None, "high", {"high": True}, False, 0, [None], [False], [0], [[]], [{}],
            [""], [" "], [" low"], ["high\t"], ["low", "high", "low"],
            ["default"], ["low", "DeFaUlT"],
        ):
            with self.subTest(efforts=efforts):
                record = dict(self.sample, supported_efforts=efforts)
                self.write("bad.yaml", yaml.safe_dump(record))
                with self.assertRaisesRegex(ValueError, "bad.yaml.*beta.*supported_efforts"):
                    load_binding_registry(self.root)

    def test_bindings_cannot_supply_credential_settings(self):
        for field in ("api_key", "credential_ref", "trusted_origin"):
            with self.subTest(field=field):
                self.write("bad.yaml", yaml.safe_dump(self.sample | {field: "private-marker"}))
                with self.assertRaisesRegex(ValueError, "credential settings") as error:
                    load_binding_registry(self.root)
                self.assertNotIn("private-marker", str(error.exception))

    def test_lists_multiple_bindings_for_one_model_and_service_by_id(self):
        other = dict(self.sample, id="alpha", endpoint="http://other.invalid/v1")
        self.write("first.yaml", yaml.safe_dump(self.sample))
        self.write("second.yaml", yaml.safe_dump(other))
        registry = load_binding_registry(self.root)
        self.assertEqual(registry.list_bindings(), (Binding(**other), Binding(**self.sample)))
        self.assertEqual(registry.get_binding("alpha").endpoint, other["endpoint"])
        self.assertIsNone(registry.get_binding("missing"))

    def test_reload_after_rename_preserves_id_and_original_snapshot(self):
        source = self.write("old.yaml", yaml.safe_dump(self.sample))
        before = load_binding_registry(self.root)
        renamed = source.rename(self.root / "new.yaml")
        updated = dict(self.sample, service_model_id="updated")
        renamed.write_text(yaml.safe_dump(updated), encoding="utf-8")
        after = load_binding_registry(self.root)
        self.assertEqual(before.get_binding("beta").service_model_id, "sample")
        self.assertEqual(after.get_binding("beta").service_model_id, "updated")
        with self.assertRaises(FrozenInstanceError):
            after.get_binding("beta").service_model_id = "changed"

    def test_invalid_binding_document_reports_source(self):
        for text, detail in [("[]", "mapping"), ("id: [", "invalid YAML")]:
            with self.subTest(text=text):
                path = self.write("broken.yaml", text)
                with self.assertRaises(ValueError) as error:
                    load_binding_registry(self.root)
                self.assertIn(str(path), str(error.exception))
                self.assertIn(detail, str(error.exception))

    def test_all_binding_fields_require_non_blank_strings(self):
        for field in self.sample:
            missing = self.sample.copy()
            del missing[field]
            for record in (missing, self.sample | {field: "  "}, self.sample | {field: 1}):
                with self.subTest(field=field, record=record):
                    path = self.write("broken.yaml", yaml.safe_dump(record))
                    with self.assertRaises(ValueError) as error:
                        load_binding_registry(self.root)
                    message = str(error.exception)
                    self.assertIn(str(path), message)
                    self.assertIn(f"{field} must be a non-blank string", message)
                    if field != "id":
                        self.assertIn("beta", message)

    def test_duplicate_binding_key_reports_second_occurrence(self):
        path = self.write("broken.yaml", "id: first\nid: second\n")
        with self.assertRaises(ValueError) as error:
            load_binding_registry(self.root)
        self.assertIn(str(path), str(error.exception))
        self.assertIn("duplicate key 'id' at line 2", str(error.exception))

    def test_duplicate_binding_id_reports_both_sources(self):
        first = self.write("one.yaml", yaml.safe_dump(self.sample))
        second = self.write("two.yaml", yaml.safe_dump(dict(self.sample, protocol="other")))
        with self.assertRaises(ValueError) as error:
            load_binding_registry(self.root)
        for detail in (str(first), str(second), "duplicate id 'beta'"):
            self.assertIn(detail, str(error.exception))


class ChatOptionTests(RegistryTestCase):
    def setUp(self):
        super().setUp()
        for folder, loader in (
            ("models", load_registry),
            ("services", load_service_registry),
            ("bindings", load_binding_registry),
        ):
            root = self.root / folder
            root.mkdir()
            redirect = patch(f"daedalus.gateway.{loader.__name__}", partial(loader, root))
            redirect.start()
            self.addCleanup(redirect.stop)

    def write_registrations(self, model="Small", service="Local"):
        self.write("models/one.yaml", f"""\
id: series
name: Series
models:
  - {{id: text/A, name: {model}}}
""")
        self.write("services/one.yaml", f"id: host\nname: {service}\ntype: self-hosted\n")

    def write_binding(self, filename, binding_id, **overrides):
        record = {
            "id": binding_id,
            "model_id": "text/A",
            "service_id": "host",
            "endpoint": "https://example.invalid/v1",
            "protocol": "openai-chat-completions",
            "service_model_id": "private-alias",
        }
        self.write(f"bindings/{filename}", yaml.safe_dump(record | overrides))

    def test_read_only_options_keep_each_binding_in_id_order(self):
        self.write_registrations()
        self.write("models/two.yaml", """\
id: other
name: Other
models:
  - {id: mini, name: Mini}
""")
        self.write("services/two.yaml", "id: cloud\nname: Managed\ntype: managed\n")
        self.write_binding("first.yaml", "zulu", auth="bearer", supported_efforts=["low", "Max"])
        self.write_binding("second.yaml", "alpha", model_id="mini", service_id="cloud")
        self.write_binding(
            "third.yaml", "middle", service_model_id="another-alias", supported_efforts=["high"]
        )

        options = Gateway().list_chat_options()
        expected = {
            "binding_id": "zulu",
            "family_id": "series",
            "family_name": "Series",
            "model_id": "text/A",
            "model_name": "Small",
            "service_id": "host",
            "service_name": "Local",
            "supported_efforts": ("low", "Max"),
        }
        local = ChatOption(**expected)
        self.assertEqual(
            options,
            (
                ChatOption("alpha", "other", "Other", "mini", "Mini", "cloud", "Managed"),
                replace(local, binding_id="middle", supported_efforts=("high",)),
                local,
            ),
        )
        self.assertEqual(asdict(options[-1]), expected)
        self.assertEqual(tuple(asdict(options[-1])), tuple(expected))
        self.assertEqual(options[0].supported_efforts, ())
        with self.assertRaises(FrozenInstanceError):
            options[0].binding_id = "changed"
        with self.assertRaises(FrozenInstanceError):
            options[-1].supported_efforts = ()
        with self.assertRaises(TypeError):
            options[-1].supported_efforts[0] = "changed"

    def test_skips_unresolved_references_and_unsupported_protocols(self):
        self.write_registrations()
        self.write_binding("one.yaml", "wrong-model", model_id="text/a")
        self.write_binding("two.yaml", "wrong-service", service_id="HOST")
        self.write_binding("three.yaml", "unsupported", protocol="other")
        self.write_binding("four.yaml", "valid")
        gateway = Gateway()
        self.assertEqual([option.binding_id for option in gateway.list_chat_options()], ["valid"])
        with patch.object(ModelRegistry, "list_families", return_value=()):
            self.assertEqual(gateway.list_chat_options(), ())

    def test_empty_registries_and_no_matching_bindings_return_empty_tuples(self):
        self.assertEqual(Gateway().list_chat_options(), ())
        self.write_binding("one.yaml", "unresolved")
        self.assertEqual(Gateway().list_chat_options(), ())

    def test_registry_errors_propagate_even_with_no_bindings(self):
        gateway = Gateway()
        (self.root / "models").rmdir()
        with self.assertRaisesRegex(ValueError, "Expected a model directory"):
            gateway.list_chat_options()
        self.write_registrations()
        self.write("services/two.yaml", "id: [")
        with self.assertRaisesRegex(ValueError, "invalid YAML"):
            gateway.list_chat_options()
        self.write("services/two.yaml", "id: host\nname: Another\ntype: managed\n")
        with self.assertRaisesRegex(ValueError, "duplicate id 'host'"):
            gateway.list_chat_options()

    def test_query_refreshes_display_names_but_reuses_binding_snapshot(self):
        self.write_registrations()
        self.write_binding("one.yaml", "original", supported_efforts=["low"])
        gateway = Gateway()
        (before,) = gateway.list_chat_options()
        self.write_binding("one.yaml", "edited", supported_efforts=["none", "high"])
        self.write_registrations(model="Renamed", service="Updated")
        refreshed = replace(before, model_name="Renamed", service_name="Updated")
        self.assertEqual(gateway.list_chat_options(), (refreshed,))
        self.assertEqual(refreshed.supported_efforts, ("low",))
        edited = replace(refreshed, binding_id="edited", supported_efforts=("none", "high"))
        self.assertEqual(Gateway().list_chat_options(), (edited,))


class GatewayTests(RegistryTestCase):
    binding = Binding(
        id="blue",
        model_id="example/text",
        service_id="example-service",
        endpoint="https://blue.example.invalid/v1",
        protocol="openai-chat-completions",
        service_model_id="first-alias",
    )

    def setUp(self):
        super().setUp()
        self.write("one.yaml", yaml.safe_dump(asdict(self.binding)))
        loader = patch(
            "daedalus.gateway.load_binding_registry",
            side_effect=lambda: load_binding_registry(self.root),
        )
        self.load = loader.start()
        self.addCleanup(loader.stop)
        adapter = patch("daedalus.gateway.adapters.openai_chat_completions.chat_completions")
        self.adapter = adapter.start()
        self.addCleanup(adapter.stop)

    def test_selects_exact_binding_and_passes_messages_and_replies_unchanged(self):
        from daedalus.gateway.adapters.openai_chat_completions import ChatResponse

        other = replace(
            self.binding,
            id="green",
            endpoint="https://green.example.invalid/v1",
            service_model_id="second-alias",
        )
        self.write("two.yaml", yaml.safe_dump(asdict(other)))
        first = [{"role": "user", "content": "  first question  "}]
        second = [{"role": "user", "content": "第二个问题"}]
        original = deepcopy((first, second))
        partial = ChatResponse(" partial\n", "length")
        complete = ChatResponse("回答", None)
        self.adapter.side_effect = [partial, complete]

        gateway = Gateway()
        self.load.assert_called_once_with()
        self.assertIs(gateway.chat(binding_id="green", messages=first), partial)
        self.assertIs(gateway.chat(binding_id="blue", messages=second), complete)
        self.assertEqual(
            self.adapter.call_args_list, [call(other, first), call(self.binding, second)]
        )
        self.assertIs(self.adapter.call_args_list[0].args[1], first)
        self.assertIs(self.adapter.call_args_list[1].args[1], second)
        self.assertEqual((first, second), original)
        self.load.assert_called_once_with()

    def test_only_a_new_instance_reads_binding_edits(self):
        before = Gateway()
        updated = replace(self.binding, service_model_id="updated", supported_efforts=("high",))
        self.write("one.yaml", yaml.safe_dump(asdict(updated)))
        after = Gateway()
        self.assertEqual(self.load.call_count, 2)

        messages = [{"role": "user", "content": "Hello"}]
        after.chat("blue", messages, effort="high")
        after.chat("blue", messages, effort=None)
        before.chat("blue", messages)
        self.assertEqual(
            self.adapter.call_args_list,
            [
                call(updated, messages, effort="high"),
                call(updated, messages),
                call(self.binding, messages),
            ],
        )
        self.assertEqual(self.load.call_count, 2)

    def test_unknown_id_and_unsupported_protocol_fail_before_dispatch(self):
        other = replace(self.binding, id="other", protocol="unsupported-api")
        self.write("two.yaml", yaml.safe_dump(asdict(other)))
        gateway = Gateway()
        messages = [{"role": "user", "content": "Private question"}]
        with self.assertRaisesRegex(ValueError, "Unknown binding ID 'BLUE'") as missing:
            gateway.chat("BLUE", messages)
        unsupported = "Unsupported protocol 'unsupported-api'"
        with self.assertRaisesRegex(ValueError, unsupported) as invalid:
            gateway.chat("other", messages)
        for error in (missing, invalid):
            self.assertNotIn("Private question", str(error.exception))
        self.adapter.assert_not_called()

    def test_propagates_adapter_error_without_retry(self):
        failure = RuntimeError("Adapter failed")
        self.adapter.side_effect = failure
        messages = [{"role": "user", "content": "Hello"}]
        with self.assertRaises(RuntimeError) as error:
            Gateway().chat("blue", messages)
        self.assertIs(error.exception, failure)
        self.adapter.assert_called_once_with(self.binding, messages)

    def test_initialization_and_chat_do_not_load_models_or_services(self):
        messages = [{"role": "user", "content": "Hello"}]
        with (
            patch("daedalus.gateway.load_registry") as models,
            patch("daedalus.gateway.load_service_registry") as services,
        ):
            Gateway().chat(binding_id="blue", messages=messages)
        models.assert_not_called()
        services.assert_not_called()
        self.adapter.assert_called_once_with(self.binding, messages)

    def test_import_initialization_and_option_listing_stay_offline_in_a_fresh_process(self):
        binding = replace(self.binding, auth="bearer", supported_efforts=("none", "High"))
        self.write("one.yaml", yaml.safe_dump(asdict(binding)))
        self.write("models/one.yaml", """\
id: series
name: Series
models:
  - {id: example/text, name: Text}
""")
        self.write("services/one.yaml", "id: example-service\nname: Hosted\ntype: managed\n")
        code = """\
import sys
from pathlib import Path
from unittest.mock import patch

def require_offline(event, args):
    if event.startswith("socket."):
        raise AssertionError(event)
    if event == "open" and str(args[0]).casefold().endswith("credentials.yaml"):
        raise AssertionError("Read credentials")

sys.addaudithook(require_offline)
with patch("pathlib.Path.read_text", side_effect=AssertionError("Read during import")):
    import daedalus.gateway as gateway

root = Path(sys.argv[1])
gateway.Gateway().list_chat_options()
bindings = gateway.load_binding_registry(root)
assert bindings.get_binding("blue").auth == "bearer"
with (
    patch.object(Path, "home", side_effect=AssertionError("Looked for credentials")),
    patch.object(gateway, "load_registry", return_value=gateway.load_registry(root / "models")),
    patch.object(gateway, "load_service_registry",
                 return_value=gateway.load_service_registry(root / "services")),
    patch.object(gateway, "load_binding_registry", return_value=bindings),
):
    assert gateway.Gateway().list_chat_options() == (
        gateway.ChatOption("blue", "series", "Series", "example/text", "Text",
                           "example-service", "Hosted", ("none", "High")),
    )
assert "daedalus.gateway.adapters.openai_chat_completions" not in sys.modules
assert "httpx" not in sys.modules
"""
        subprocess.run(
            [sys.executable, "-B", "-c", code, str(self.root)],
            cwd=Path(__file__).resolve().parents[1],
            check=True,
        )
