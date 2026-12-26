import tempfile
import unittest
from pathlib import Path

from daedalus.gateway import load_registry


class ModelRegistryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, filename, text):
        path = self.root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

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
