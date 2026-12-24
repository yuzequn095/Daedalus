import os
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

from daedalus.memory.structured_documents import initialize
from daedalus.memory.structured_documents.decisions import (
    create_decision,
    load_decision,
    supersede_decision,
    validate_decision,
)


DESIGN_PATH = (
    Path(__file__).resolve().parents[1]
    / "memory/design/memory/memory-structured-documents.md"
)
PYTHON = {
    "title": "Choose the example CLI language",
    "decision": "Implement the example CLI in Python.",
    "rationale": "The prototype uses the standard library.",
}
RUST = {
    "title": "Package the example CLI as a native binary",
    "decision": "Implement the example CLI in Rust.",
    "rationale": "Distribute it as a standalone native binary.",
}


class DecisionTests(unittest.TestCase):
    def setUp(self):
        project = TemporaryDirectory()
        self.addCleanup(project.cleanup)
        self.root = Path(project.name)
        self.directory = self.root / "memory/decisions"
        self.assertFalse(initialize(self.root).conflicts)

    def snapshot(self):
        return {
            path.relative_to(self.directory): path.read_bytes()
            for path in self.directory.rglob("*")
            if path.is_file()
        }

    def test_minimal_decision_round_trip(self):
        path, record = create_decision(self.root, PYTHON)
        self.assertEqual(path.parent, self.directory.resolve())
        self.assertEqual(path.suffix, ".yaml")
        decision_id = record["id"]
        self.assertTrue(decision_id.startswith("DEC-"))
        self.assertEqual(UUID(decision_id[4:]).version, 4)
        self.assertEqual(record, {**PYTHON, "id": decision_id, "status": "active"})
        self.assertEqual(load_decision(self.root, decision_id), record)

    def test_full_decision_keeps_utf8_multiline_values_and_direction(self):
        record = {
            "id": "DEC-manual",
            "title": "示例命令行工具",
            "decision": "用 Python 实现。\n先保留现有参数。\n",
            "rationale": "便于维护。\n需要兼容旧调用。",
            "status": "active",
            "scope": "示例工具的解析模块",
            "decided_on": "2024-02-29",
            "references": [
                {"relation": "based_on", "target": "../design/cli.md#constraints"},
                {"relation": "led_to", "target": "DEC-another"},
                {"relation": "recorded_in", "target": "../logs/2026/logs-2026-12.md"},
                {"relation": "related_to", "target": "DEC-context"},
            ],
        }
        path, created = create_decision(self.root, record, filename="cli.yaml")
        self.assertEqual(created, record)
        self.assertIn("示例命令行工具", path.read_text(encoding="utf-8"))
        self.assertEqual(load_decision(self.root, "DEC-manual"), record)

    def test_validation_rejects_missing_empty_and_invalid_fields(self):
        valid = {**PYTHON, "id": "DEC-test", "status": "active"}
        invalid = []
        for field in valid:
            missing = dict(valid)
            missing.pop(field)
            invalid.append(missing)
            invalid.append({**valid, field: " \n "})
        invalid.extend([
            [],
            {**valid, "title": 42},
            {**valid, "scope": None},
            {**valid, "status": "pending"},
            {**valid, "decided_on": "2023-02-29"},
            {**valid, "decided_on": "2024-2-29"},
            {**valid, "decided_on": 20240229},
            {**valid, "expires_on": "2026-12-21"},
            {**valid, "references": {"relation": "based_on", "target": "DEC-other"}},
            {**valid, "references": ["DEC-other"]},
            {**valid, "references": [{"relation": "based_on"}]},
            {**valid, "references": [{"relation": "based_on", "target": " "}]},
            {**valid, "references": [{"relation": 1, "target": "DEC-other"}]},
            {**valid, "references": [{"relation": "related_to", "target": "DEC-test"}]},
            {**valid, "references": [{"relation": "superseded_by", "target": "DEC-other"}]},
        ])
        for record in invalid:
            with self.subTest(record=record), self.assertRaises(ValueError):
                validate_decision(record)
        before = self.snapshot()
        with self.assertRaises(ValueError):
            create_decision(self.root, {**PYTHON, "title": ""})
        self.assertEqual(self.snapshot(), before)

    def test_create_rejects_duplicate_ids_targets_and_traversal(self):
        path, record = create_decision(self.root, PYTHON, filename="python.yaml")
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "duplicate decision ID"):
            create_decision(self.root, record, filename="duplicate.yaml")
        with self.assertRaises(FileExistsError):
            create_decision(self.root, RUST, filename=path.name)
        (self.directory / "blocked.yaml").mkdir()
        with self.assertRaisesRegex(ValueError, "expected a regular file"):
            create_decision(self.root, RUST, filename="blocked.yaml")
        for name in ("../escape.yaml", r"..\escape.yaml", r"C:\escape.yaml", "file:ads.yaml"):
            with self.subTest(filename=name), self.assertRaisesRegex(ValueError, "basename"):
                create_decision(self.root, RUST, filename=name)
        self.assertFalse((self.root / "memory/escape.yaml").exists())
        self.assertEqual(self.snapshot(), before)

    def test_rejects_unsafe_yaml_duplicate_keys_and_multiple_documents(self):
        path = self.directory / "invalid.yaml"
        failures = (
            "title: !!python/tuple [unsafe]\n",
            "title: One\ntitle: Two\n",
            "---\ntitle: One\n---\ntitle: Two\n",
        )
        for content in failures:
            with self.subTest(content=content):
                path.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "invalid decision"):
                    load_decision(self.root, "DEC-absent")

    def decision_example(self, design):
        heading = re.search(r"^### Decisions[ \t]*$", design, re.MULTILINE)
        self.assertIsNotNone(heading, "Missing '### Decisions' in the memory design")
        section = re.split(
            r"^#{1,3}[ \t]+", design[heading.end():], maxsplit=1, flags=re.MULTILINE
        )[0]
        example = re.search(
            r"^```yaml[ \t]*\n(.*?)^```[ \t]*$", section, re.MULTILINE | re.DOTALL
        )
        self.assertIsNotNone(example, "Missing YAML example in '### Decisions'")
        return example.group(1)

    def test_decision_example_ignores_earlier_yaml(self):
        design = DESIGN_PATH.read_text(encoding="utf-8")
        unrelated = "### Other records\n\n```yaml\nid: unrelated\n```\n\n"
        modified = design.replace("### Decisions", unrelated + "### Decisions", 1)
        source = self.decision_example(modified)
        (self.directory / "sample.yaml").write_text(source, encoding="utf-8")
        self.assertEqual(load_decision(self.root, "DEC-example")["id"], "DEC-example")

    def test_reads_design_example_and_plain_iso_date(self):
        source = self.decision_example(DESIGN_PATH.read_text(encoding="utf-8"))
        path = self.directory / "sample.yaml"
        path.write_text(source, encoding="utf-8")
        original = load_decision(self.root, "DEC-example")
        self.assertEqual(len(original), 8)
        self.assertEqual(original["decided_on"], "2026-12-21")
        path.write_text(source.replace('"2026-12-21"', "2026-12-21"), encoding="utf-8")
        self.assertEqual(load_decision(self.root, original["id"]), original)

    def test_rejects_symlink_or_junction_outside_the_store(self):
        external = self.root / "external"
        external.mkdir()
        link = self.directory / "redirect"
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(external), str(link))
        else:
            link.symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "refusing to follow"):
            create_decision(self.root, PYTHON)
        self.assertEqual(list(external.iterdir()), [])

    def test_rejects_uninitialized_directory(self):
        root = self.root / "empty"
        root.mkdir()
        with self.assertRaisesRegex(ValueError, "initialize the project first"):
            create_decision(root, PYTHON)
        self.assertEqual(list(root.iterdir()), [])

    def test_supersedes_by_id_after_rename_and_checks_persisted_records(self):
        path, original = create_decision(self.root, {
            **PYTHON,
            "decided_on": "2026-12-21",
            "references": [{"relation": "based_on", "target": "DEC-prototype"}],
        }, filename="python.yaml")
        archive = self.directory / "cli"
        archive.mkdir()
        moved = path.rename(archive / "renamed.yaml")
        old_id = original["id"]
        self.assertEqual(load_decision(self.root, old_id), original)
        with self.assertRaisesRegex(ValueError, "duplicate decision ID"):
            create_decision(self.root, original)

        new_path, successor = supersede_decision(self.root, old_id, RUST, filename="rust.yaml")
        self.assertEqual(set(self.directory.resolve().rglob("*.yaml")), {moved, new_path})
        self.assertNotEqual(old_id, successor["id"])
        self.assertEqual(load_decision(self.root, old_id), {**original, "status": "inactive"})
        new = load_decision(self.root, successor["id"])
        self.assertEqual(new["decision"], RUST["decision"])
        self.assertEqual(new["status"], "active")
        self.assertEqual(new["references"], [{"relation": "supersedes", "target": old_id}])

    def test_rejects_invalid_supersessions_without_changes(self):
        _, existing = create_decision(self.root, PYTHON, filename="python.yaml")
        _, retired = create_decision(self.root, {**RUST, "status": "inactive"})
        _, other = create_decision(self.root, RUST)
        old_id = existing["id"]
        before = self.snapshot()
        direct = {**RUST, "references": [{"relation": "supersedes", "target": old_id}]}
        with self.assertRaisesRegex(ValueError, "use supersede_decision"):
            create_decision(self.root, direct)
        with self.assertRaisesRegex(ValueError, "use supersede_decision"):
            supersede_decision(self.root, old_id, direct)
        with self.assertRaises(KeyError):
            supersede_decision(self.root, "DEC-missing", RUST)
        with self.assertRaisesRegex(ValueError, "already inactive"):
            supersede_decision(self.root, retired["id"], RUST)
        with self.assertRaisesRegex(ValueError, "own ID"):
            supersede_decision(self.root, old_id, {**RUST, "id": old_id})
        with self.assertRaisesRegex(ValueError, "duplicate decision ID"):
            supersede_decision(self.root, old_id, other)
        with self.assertRaisesRegex(ValueError, "successor must be active"):
            supersede_decision(self.root, old_id, {**RUST, "status": "inactive"})
        with self.assertRaises(FileExistsError):
            supersede_decision(self.root, old_id, RUST, filename="python.yaml")
        self.assertEqual(self.snapshot(), before)

    def test_rolls_back_successor_when_old_file_cannot_be_replaced(self):
        old_path, old = create_decision(self.root, PYTHON, filename="python.yaml")
        before = self.snapshot()
        new_path = self.directory / "rust.yaml"

        def fail_after_create(staged, destination):
            self.assertEqual(old_path, destination)
            self.assertTrue(staged.is_file())
            self.assertTrue(new_path.is_file())
            raise OSError("injected replacement failure")

        with patch(
            "daedalus.memory.structured_documents.decisions.records.os.replace",
            side_effect=fail_after_create,
        ):
            with self.assertRaisesRegex(OSError, "injected replacement failure"):
                supersede_decision(self.root, old["id"], RUST, filename="rust.yaml")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(load_decision(self.root, old["id"]), old)

    def test_rejects_overlapping_writes(self):
        lock = self.directory / ".decisions-write.lock"
        lock.touch()
        before = self.snapshot()
        with self.assertRaises(FileExistsError):
            create_decision(self.root, PYTHON)
        self.assertEqual(self.snapshot(), before)
