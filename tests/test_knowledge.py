import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

from daedalus.memory.structured_documents import initialize
from daedalus.memory.structured_documents.knowledge import (
    create_knowledge,
    load_knowledge,
    update_knowledge,
)


NOTE = {
    "title": "Report a test run",
    "description": "Use when a test run has a designated design section.",
    "body": "Confirm the target section. Link the raw results.\n",
}
HEADER = "id: KNW-example\ntitle: Report tests\ndescription: After a run\nstatus: active\n"


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        project = TemporaryDirectory()
        self.addCleanup(project.cleanup)
        self.root = Path(project.name).resolve()
        self.directory = self.root / "memory/knowledge"
        self.assertFalse(initialize(self.root).conflicts)

    def snapshot(self):
        return {
            path.relative_to(self.root): path.read_bytes() if path.is_file() else None
            for path in self.root.rglob("*")
        }

    def test_note_becomes_a_procedure_and_keeps_its_id_and_resources(self):
        note = create_knowledge(self.root, "report", **NOTE)
        self.assertEqual(note.path, self.directory / "report.md")
        self.assertTrue(note.id.startswith("KNW-"))
        self.assertEqual(UUID(note.id[4:]).version, 4)
        self.assertEqual(note.metadata["status"], "active")
        self.assertEqual(load_knowledge(self.root, note.id), note)

        folder = self.directory / "report"
        folder.mkdir()
        moved = note.path.rename(folder / "KNOWLEDGE.md")
        (folder / "examples").mkdir()
        resources = {
            folder / "sample.md": moved.read_bytes(),
            folder / "examples/KNOWLEDGE.md": moved.read_bytes(),
            folder / "summarize.py": (
                b"from pathlib import Path\nPath(__file__).with_name('ran').touch()\n"
            ),
        }
        for path, data in resources.items():
            path.write_bytes(data)
        self.assertEqual(load_knowledge(self.root, note.id).path, moved)
        body = NOTE["body"] + "Review the output of `python summarize.py run.json`.\n"
        updated = update_knowledge(self.root, note.id, body=body)
        self.assertEqual(updated.metadata, note.metadata)
        retired = update_knowledge(self.root, note.id, status="inactive")
        self.assertEqual(retired.metadata, {**note.metadata, "status": "inactive"})
        self.assertEqual(retired.body, body)
        self.assertEqual(load_knowledge(self.root, note.id), retired)
        renamed = moved.rename(self.directory / "renamed.md")
        self.assertEqual(load_knowledge(self.root, note.id).path, renamed)
        self.assertFalse((folder / "ran").exists())
        self.assertEqual({path: path.read_bytes() for path in resources}, resources)

    def test_direct_folder_creation_and_reference_updates(self):
        refs = [
            {"relation": "based_on", "target": "DEC-test"},
            {"relation": "related_to", "target": "../../design/example.md#tests"},
        ]
        entry = create_knowledge(
            self.root, "测试", folder=True, id="KNW-test", references=refs, **NOTE
        )
        self.assertEqual(entry.path, self.directory / "测试/KNOWLEDGE.md")
        self.assertEqual(entry.metadata["references"], refs)
        other = create_knowledge(self.root, "another", **NOTE)
        before = other.path.read_bytes()
        renamed = entry.path.parent.rename(self.directory / "new-name")
        updated = update_knowledge(self.root, entry.id, title="写回测试结果", references=refs[:1])
        self.assertEqual(updated.path, renamed / "KNOWLEDGE.md")
        self.assertEqual(updated.body, entry.body)
        self.assertEqual(updated.metadata["title"], "写回测试结果")
        self.assertEqual(updated.metadata["references"], refs[:1])
        self.assertEqual(load_knowledge(self.root, entry.id), updated)
        self.assertEqual(other.path.read_bytes(), before)

    def test_hand_edited_front_matter_and_markdown_are_separate(self):
        self.directory.mkdir()
        path = self.directory / "manual.md"
        header = (
            "\ufeff---\n# Keep these notes\ntitle: 手工编辑\nid: KNW-manual\n"
            "description: |\n  核对测试条件\n  ---\n  汇总本轮结果\n"
            "status: active\nreferences:\n  - relation: based_on\n    target: DEC-one\n---\n"
        ).replace("\n", "\r\n").encode()
        body = "\r\n第一行。  \r\n---\n```yaml\n---\nid: other\nstatus: inactive\n---\n```\n末行"
        path.write_bytes(header + body.encode())
        entry = load_knowledge(self.root, "KNW-manual")
        self.assertEqual(entry.body, body)
        self.assertEqual(entry.metadata["description"], "核对测试条件\n---\n汇总本轮结果\n")
        edited = body + "\n通过。"
        update_knowledge(self.root, entry.id, body=edited)
        self.assertEqual(path.read_bytes(), header + edited.encode())
        update_knowledge(self.root, entry.id, status="inactive")
        self.assertTrue(path.read_bytes().endswith(edited.encode()))
        retired = load_knowledge(self.root, entry.id)
        self.assertEqual(retired.body, edited)
        self.assertEqual(retired.metadata, {**entry.metadata, "status": "inactive"})

    def test_design_example_is_a_standalone_entry(self):
        root = Path(__file__).resolve().parents[1]
        design = root / "memory/design/memory/memory-structured-documents.md"
        section = design.read_text(encoding="utf-8").split("\n### Knowledge\n", 1)[1]
        example = section.split("\n## Implementation Approaches", 1)[0].split("```markdown\n")[1]
        self.directory.mkdir()
        (self.directory / "report-tests.md").write_bytes(example.split("```")[0].encode())
        entry = load_knowledge(self.root, "KNW-report-tests")
        self.assertTrue(entry.body.strip())

    def test_reads_and_failed_validation_leave_optional_directory_absent(self):
        before = self.snapshot()
        for preview in (True, False):
            self.assertFalse(initialize(self.root, dry_run=preview).created)
        with self.assertRaises(KeyError):
            load_knowledge(self.root, "KNW-missing")
        with self.assertRaises(KeyError):
            update_knowledge(self.root, "KNW-missing", status="inactive")
        for changes in (
            {"id": " "}, {"title": 1}, {"description": ""}, {"status": "pending"},
            {"references": {}}, {"references": ["bad"]}, {"references": [{"relation": "x"}]},
            {"references": [{"relation": "x", "target": " "}]}, {"body": 42}, {"type": "test"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                create_knowledge(self.root, "note", **{**NOTE, **changes})
        self.assertFalse(self.directory.exists())
        self.assertEqual(self.snapshot(), before)
        empty = self.root / "uninitialized"
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, "initialize"):
            create_knowledge(empty, "note", **NOTE)
        self.assertFalse(list(empty.iterdir()))

    def test_invalid_persisted_entries_report_the_path_and_stay_untouched(self):
        self.directory.mkdir()
        path = self.directory / "invalid.md"
        invalid_headers = [
            "", "[item]", "title: [", HEADER + "id: KNW-other\n",
            HEADER.replace("Report tests", "!!python/tuple [unsafe]"),
            HEADER.replace("active", "unknown"), HEADER.replace("After a run", " "),
            HEADER + "references:\n  - {relation: a, target: x, target: y}\n",
            HEADER + "references: [{relation: 1, target: x}]\n",
        ]
        for line in HEADER.splitlines(keepends=True):
            invalid_headers.append(HEADER.replace(line, ""))
        invalid = [f"---\n{header}\n---\nBody".encode() for header in invalid_headers]
        invalid.extend([b"Text\n---\n" + HEADER.encode() + b"---\n", b"---\nno end", b"\xff"])
        for data in invalid:
            with self.subTest(data=data):
                path.write_bytes(data)
                with self.assertRaisesRegex(ValueError, "invalid.md"):
                    load_knowledge(self.root, "KNW-example")
                self.assertEqual(path.read_bytes(), data)

    def test_duplicate_ids_across_layouts_block_reads_and_writes(self):
        note = create_knowledge(self.root, "note", **NOTE)
        with self.assertRaisesRegex(ValueError, "duplicate knowledge ID"):
            create_knowledge(self.root, "copy", id=note.id, folder=True, **NOTE)
        folder = self.directory / "copy"
        folder.mkdir()
        duplicate = folder / "KNOWLEDGE.md"
        duplicate.write_bytes(note.path.read_bytes())
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "duplicate knowledge ID") as caught:
            load_knowledge(self.root, note.id)
        self.assertIn(str(note.path), str(caught.exception))
        self.assertIn(str(duplicate), str(caught.exception))
        with self.assertRaisesRegex(ValueError, "duplicate knowledge ID"):
            update_knowledge(self.root, note.id, status="inactive")
        self.assertEqual(self.snapshot(), before)

    def test_occupied_paths_and_traversal_do_not_change_any_files(self):
        create_knowledge(self.root, "taken", **NOTE)
        owned = self.directory / "existing"
        owned.mkdir()
        (owned / "settings.ini").write_bytes(b"local configuration")
        before = self.snapshot()
        for name, folder in (("taken", False), ("existing", True)):
            with self.subTest(name=name), self.assertRaises(FileExistsError):
                create_knowledge(self.root, name, folder=folder, **NOTE)
        for name in ("", ".", "..", "../escape", r"..\escape", r"C:\escape", "file:stream", "NUL"):
            for folder in (False, True):
                with self.subTest(name=name, folder=folder):
                    with self.assertRaisesRegex(ValueError, "basename"):
                        create_knowledge(self.root, name, folder=folder, **NOTE)
        self.assertEqual(self.snapshot(), before)

    def test_redirected_resource_folder_is_rejected(self):
        external = self.root / "external"
        external.mkdir()
        self.directory.mkdir()
        linked = self.directory / "outside"
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(external), str(linked))
        else:
            linked.symlink_to(external, target_is_directory=True)
        outside = external / "KNOWLEDGE.md"
        original = f"---\n{HEADER}---\nOriginal".encode()
        outside.write_bytes(original)
        with self.assertRaisesRegex(ValueError, "refusing to follow"):
            create_knowledge(self.root, "outside", folder=True, **NOTE)
        with self.assertRaisesRegex(ValueError, "refusing to follow"):
            update_knowledge(self.root, "KNW-example", body="Replaced")
        self.assertEqual(outside.read_bytes(), original)
        self.assertEqual(list(external.iterdir()), [outside])

    def test_hard_linked_entry_is_never_read_or_replaced(self):
        note = create_knowledge(self.root, "note", **NOTE)
        original = note.path.read_bytes()
        other = self.root / "other.md"
        other.hardlink_to(note.path)
        with self.assertRaisesRegex(ValueError, "hard link"):
            load_knowledge(self.root, note.id)
        with self.assertRaisesRegex(ValueError, "hard link"):
            update_knowledge(self.root, note.id, body="Changed")
        self.assertEqual(note.path.read_bytes(), original)
        self.assertTrue(note.path.samefile(other))

    def test_existing_writer_lock_is_preserved(self):
        note = create_knowledge(self.root, "note", **NOTE)
        lock = self.directory / ".knowledge-write.lock"
        lock.write_bytes(b"another writer")
        before = self.snapshot()
        with self.assertRaises(FileExistsError):
            create_knowledge(self.root, "blocked", **NOTE)
        with self.assertRaises(FileExistsError):
            update_knowledge(self.root, note.id, status="inactive")
        self.assertEqual(load_knowledge(self.root, note.id), note)
        self.assertEqual(self.snapshot(), before)

    def test_concurrent_creates_can_publish_only_one_copy_of_an_id(self):
        start = Barrier(2)

        def attempt(name, folder):
            start.wait(timeout=5)
            try:
                return create_knowledge(self.root, name, folder=folder, id="KNW-shared", **NOTE)
            except FileExistsError as conflict:
                self.assertIn(".knowledge-write.lock", str(conflict))
            except ValueError as duplicate:
                self.assertIn("duplicate knowledge ID", str(duplicate))

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(attempt, "file", False), pool.submit(attempt, "folder", True)]
        winners = [entry for future in results if (entry := future.result()) is not None]
        self.assertEqual(winners, [load_knowledge(self.root, "KNW-shared")])
        self.assertEqual(list(self.directory.rglob("*.md")), [winners[0].path])
        self.assertFalse(list(self.directory.glob("*.lock")))

    def test_invalid_updates_and_failed_replacement_preserve_the_entry_and_resources(self):
        entry = create_knowledge(self.root, "report", folder=True, **NOTE)
        (entry.path.parent / "sample.md").write_bytes(b"example")
        before = self.snapshot()
        for changes in (
            {"id": "KNW-changed"}, {"description": " "}, {"body": 123},
            {"status": "disabled"}, {"references": [{"target": "missing relation"}]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                update_knowledge(self.root, entry.id, **changes)
        self.assertEqual(self.snapshot(), before)
        with patch("os.replace", side_effect=OSError("replacement failed")):
            with self.assertRaisesRegex(OSError, "replacement failed"):
                update_knowledge(self.root, entry.id, body="Modified", status="inactive")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(load_knowledge(self.root, entry.id), entry)

    def test_failed_publication_removes_staged_files_and_new_resource_folder(self):
        create_knowledge(self.root, "existing", **NOTE)
        before = self.snapshot()
        for folder in (False, True):
            with self.subTest(folder=folder), patch(
                "os.link", side_effect=OSError("publish failed")
            ):
                with self.assertRaisesRegex(OSError, "publish failed"):
                    create_knowledge(self.root, "incomplete", folder=folder, **NOTE)
                self.assertEqual(self.snapshot(), before)

    def test_short_write_never_publishes_a_partial_update(self):
        entry = create_knowledge(self.root, "note", **NOTE)
        before = self.snapshot()

        def short_write(**kwargs):
            stream = NamedTemporaryFile(**kwargs)
            write = stream.write
            stream.write = lambda data: write(data[:5])
            return stream

        with patch(
            "daedalus.memory.structured_documents.knowledge.entries.NamedTemporaryFile",
            side_effect=short_write,
        ):
            with self.assertRaisesRegex(OSError, "short write"):
                update_knowledge(self.root, entry.id, body="New content")
        self.assertEqual(self.snapshot(), before)

    def test_update_preserves_manual_edit_during_staging(self):
        entry = create_knowledge(self.root, "note", **NOTE)
        edited = entry.path.read_bytes() + b"Edited manually.\n"

        def edit_during_write(**kwargs):
            entry.path.write_bytes(edited)
            return NamedTemporaryFile(**kwargs)

        with patch(
            "daedalus.memory.structured_documents.knowledge.entries.NamedTemporaryFile",
            side_effect=edit_during_write,
        ):
            with self.assertRaisesRegex(OSError, "changed during update"):
                update_knowledge(self.root, entry.id, status="inactive")
        self.assertEqual(entry.path.read_bytes(), edited)
        self.assertEqual(list(self.directory.iterdir()), [entry.path])
