import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from daedalus.memory.structured_documents import initialize


FILES = {
    "README.md",
    "AGENTS.md",
    "OVERVIEW.md",
    "memory/STATE.md",
    "memory/design/design-guide.md",
    "memory/decisions/decisions-guide.md",
    "memory/decisions/INDEX.md",
    "memory/logs/logs-guide.md",
    "memory/knowledge/knowledge-guide.md",
    "memory/knowledge/INDEX.md",
    "memory/.gitignore",
}
ENTRY_DIRS = {"memory/decisions/entries/", "memory/knowledge/entries/"}
EXPECTED = FILES | ENTRY_DIRS


class InitializationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "example project"
        self.root.mkdir()

    def cli(self, *args):
        # Exercise resource lookup from outside the source checkout.
        source = Path(__file__).resolve().parents[1]
        return subprocess.run(
            [sys.executable, "-B", "-m", "daedalus.memory.structured_documents",
             "init", "--root", str(self.root), *args],
            cwd=self.root.parent,
            env={**os.environ, "PYTHONPATH": str(source)},
            capture_output=True,
            text=True,
        )

    def snapshot(self):
        return {
            path.relative_to(self.root).as_posix(): (
                path.read_bytes(), path.stat().st_mtime_ns
            )
            for path in self.root.rglob("*") if path.is_file()
        }

    def test_empty_project_and_repeat(self):
        first = initialize(self.root)
        self.assertEqual(first.conflicts, {})
        self.assertEqual(set(first.created), EXPECTED)
        before = self.snapshot()
        self.assertEqual(set(before), FILES)
        self.assertTrue(all(data for data, _ in before.values()))
        self.assertEqual(
            {p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_dir()},
            {"memory", "memory/design", "memory/decisions", "memory/logs", "memory/knowledge"}
            | {name.rstrip("/") for name in ENTRY_DIRS},
        )
        second = initialize(self.root)
        self.assertEqual(set(second.skipped), EXPECTED)
        self.assertFalse(second.pending or second.created or second.conflicts)
        self.assertEqual(self.snapshot(), before)

    def test_empty_indexes_and_entry_directories(self):
        initialize(self.root)
        decisions = self.root / "memory/decisions/INDEX.md"
        knowledge = self.root / "memory/knowledge/INDEX.md"
        self.assertEqual(decisions.read_bytes(), knowledge.read_bytes())
        self.assert_empty_index(decisions)
        for name in ENTRY_DIRS:
            self.assertEqual(list((self.root / name).iterdir()), [])

    def assert_empty_index(self, path):
        lines = path.read_text(encoding="utf-8").splitlines()
        rows = [line for line in lines if line.strip()]
        self.assertEqual(len(rows), 3)
        title, header, separator = rows
        self.assertTrue(title.startswith("# "))
        self.assertEqual(header.replace(" ", ""), "|Title|Status|")
        self.assertRegex(separator, r"^\|\s*-{3,}\s*\|\s*-{3,}\s*\|$")

    def test_existing_indexes_and_records_are_left_in_place(self):
        existing = {
            "memory/decisions/INDEX.md": b"# Local decisions\r\n",
            "memory/decisions/DEC-old.yaml": b"legacy: [",
            "memory/knowledge/old/KNOWLEDGE.md": b"Legacy note",
            "memory/knowledge/old/example.bin": b"\xff",
            "memory/knowledge/entries/unlisted.md": b"\xff",
        }
        for name, content in existing.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        before = self.snapshot()
        missing = EXPECTED - {"memory/decisions/INDEX.md", "memory/knowledge/entries/"}
        preview = initialize(self.root, dry_run=True)
        self.assertEqual(set(preview.pending), missing)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / "memory/decisions/entries").exists())

        result = initialize(self.root)
        self.assertEqual(result.conflicts, {})
        self.assertEqual(set(result.created), missing)
        after = self.snapshot()
        self.assertEqual(set(after), FILES | existing.keys())
        self.assertEqual({name: after[name] for name in existing}, before)
        self.assertEqual(list((self.root / "memory/decisions/entries").iterdir()), [])
        self.assert_empty_index(self.root / "memory/knowledge/INDEX.md")

    def test_custom_documents_and_ignore_file_survive(self):
        custom = {
            "AGENTS.md": "Local instructions",
            "OVERVIEW.md": "Custom navigation",
            "memory/STATE.md": "Custom status",
            "memory/knowledge/knowledge-guide.md": "Local format",
            "memory/.gitignore": "# Keep this\n/cache/\n/drafts/\n",
        }
        for name, content in custom.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(content, encoding="utf-8")
        before = self.snapshot()
        result = initialize(self.root)
        self.assertEqual(set(result.skipped), set(custom))
        self.assertEqual(set(result.created), EXPECTED - custom.keys())
        after = self.snapshot()
        self.assertEqual({key: after[key] for key in custom}, before)
        (self.root / "OVERVIEW.md").write_text("Edited", encoding="utf-8")
        edited = self.snapshot()
        self.assertEqual(set(initialize(self.root).skipped), EXPECTED)
        self.assertEqual(self.snapshot(), edited)

    def test_preview_and_external_cli(self):
        preview = initialize(self.root, dry_run=True)
        self.assertEqual(set(preview.pending), EXPECTED)
        self.assertFalse(preview.created or preview.conflicts)
        command = self.cli("--dry-run")
        self.assertEqual(command.returncode, 0, command.stderr)
        self.assertEqual(set(command.stdout.splitlines()), {f"pending: {p}" for p in EXPECTED})
        self.assertEqual(list(self.root.iterdir()), [])
        command = self.cli()
        self.assertEqual(command.returncode, 0, command.stderr)
        self.assertEqual(set(self.snapshot()), FILES)

    def test_existing_ignore_files_do_not_block_initialization(self):
        (self.root / ".gitignore").write_bytes(b"/memory/drafts/\n")
        (self.root / "memory").mkdir()
        (self.root / "memory/.gitignore").write_bytes(b"/cache/\n")
        before = self.snapshot()
        missing = EXPECTED - {"memory/.gitignore"}

        preview = initialize(self.root, dry_run=True)
        self.assertEqual(preview.conflicts, {})
        self.assertEqual(set(preview.pending), missing)
        self.assertEqual(preview.skipped, ["memory/.gitignore"])
        self.assertFalse(preview.created)
        self.assertEqual(self.snapshot(), before)

        result = initialize(self.root)
        self.assertEqual(result.conflicts, {})
        self.assertEqual(set(result.created), missing)
        self.assertEqual(result.skipped, ["memory/.gitignore"])
        after = self.snapshot()
        self.assertEqual(after.keys() - before.keys(), missing - ENTRY_DIRS)
        self.assertEqual({name: after[name] for name in before}, before)

    def test_navigation_links_to_generated_files(self):
        initialize(self.root)
        for name in ("AGENTS.md", "OVERVIEW.md"):
            body = (self.root / name).read_text(encoding="utf-8")
            targets = {Path(link).as_posix() for link in re.findall(r"\]\(([^)]+)\)", body)}
            self.assertLessEqual(targets, FILES)
            if name == "AGENTS.md":
                self.assertIn("OVERVIEW.md", targets)
            else:
                self.assertIn("memory/STATE.md", targets)
                self.assertLessEqual({p for p in FILES if p.endswith("-guide.md")}, targets)
                for category in ("decisions", "knowledge"):
                    guide = f"memory/{category}/{category}-guide.md"
                    index = f"memory/{category}/INDEX.md"
                    self.assertIn(index, targets)
                    self.assertTrue(any(
                        guide in line and index in line for line in body.splitlines()
                    ))

    @unittest.skipUnless(shutil.which("git"), "Git is required to check ignore patterns")
    def test_git_ignores_local_drafts_but_keeps_project_files(self):
        initialize(self.root)
        subprocess.run(["git", "init", "--quiet"], cwd=self.root, check=True)
        draft = "memory/drafts/example.md"
        result = subprocess.run(
            ["git", "-c", f"core.excludesFile={os.devnull}", "check-ignore", "--no-index",
             draft, "memory/design/drafts/example.md", *sorted(EXPECTED)],
            cwd=self.root,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(result.stdout.splitlines(), [draft])

    def test_missing_or_invalid_root(self):
        path = self.root / "missing"
        self.assertIn(".", initialize(path).conflicts)
        self.assertFalse(path.exists())
        path.touch()
        self.assertIn(".", initialize(path).conflicts)

    def test_file_and_directory_conflicts_block_writes(self):
        (self.root / "README.md").mkdir()
        (self.root / "memory").mkdir()
        (self.root / "memory/logs").touch()
        (self.root / "memory/decisions/INDEX.md").mkdir(parents=True)
        (self.root / "memory/knowledge").mkdir()
        (self.root / "memory/knowledge/entries").touch()
        before = self.snapshot()
        conflicts = {
            "README.md", "memory/logs/logs-guide.md",
            "memory/decisions/INDEX.md", "memory/knowledge/entries/",
        }
        for dry_run in (True, False):
            result = initialize(self.root, dry_run=dry_run)
            self.assertEqual(set(result.conflicts), conflicts)
            self.assertFalse(result.created)
        command = self.cli()
        self.assertNotEqual(command.returncode, 0)
        self.assertIn("conflict: memory/logs/logs-guide.md", command.stderr)
        self.assertFalse((self.root / "memory/decisions/entries").exists())
        self.assertEqual(self.snapshot(), before)

    def test_redirect_outside_root(self):
        external = self.root.parent / "external"
        external.mkdir()
        for name in ("memory/design", "memory/knowledge/entries"):
            link = self.root / name
            link.parent.mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                import _winapi

                _winapi.CreateJunction(str(external), str(link))
            else:
                link.symlink_to(external, target_is_directory=True)
        for dry_run in (True, False):
            result = initialize(self.root, dry_run=dry_run)
            self.assertEqual(set(result.conflicts), {
                "memory/design/design-guide.md", "memory/knowledge/entries/",
            })
            self.assertFalse(result.created)
        self.assertFalse((self.root / "README.md").exists())
        self.assertEqual(list(external.iterdir()), [])
