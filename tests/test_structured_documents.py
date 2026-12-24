import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from daedalus.memory.structured_documents import initialize


EXPECTED = {
    "README.md",
    "AGENTS.md",
    "OVERVIEW.md",
    "memory/STATE.md",
    "memory/design/design-rules.md",
    "memory/decisions/decisions-rules.md",
    "memory/logs/logs-rules.md",
    "memory/.gitignore",
}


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
        self.assertEqual(set(before), EXPECTED)
        self.assertTrue(all(data for data, _ in before.values()))
        self.assertEqual(
            {p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_dir()},
            {"memory", "memory/design", "memory/decisions", "memory/logs"},
        )
        second = initialize(self.root)
        self.assertEqual(set(second.skipped), EXPECTED)
        self.assertFalse(second.pending or second.created or second.conflicts)
        self.assertEqual(self.snapshot(), before)

    def test_custom_documents_and_ignore_file_survive(self):
        custom = {
            "AGENTS.md": "Local instructions",
            "memory/STATE.md": "Custom status",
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
        self.assertIn("pending: memory/STATE.md", command.stdout)
        self.assertEqual(list(self.root.iterdir()), [])
        command = self.cli()
        self.assertEqual(command.returncode, 0, command.stderr)
        self.assertEqual(set(self.snapshot()), EXPECTED)

    def test_missing_ignore_rule_requires_merge(self):
        path = self.root / "memory/.gitignore"
        path.parent.mkdir()
        path.write_text("# /drafts/\n/cache/\n", encoding="utf-8")
        before = self.snapshot()
        for flag in (True, False):
            result = initialize(self.root, dry_run=flag)
            self.assertIn("merge", result.conflicts["memory/.gitignore"])
            self.assertEqual(self.snapshot(), before)

    def test_ignore_rules_cover_drafts_and_runtime_locks(self):
        initialize(self.root)
        ignore = self.root / "memory/.gitignore"
        self.assertEqual(ignore.read_text(encoding="utf-8").splitlines(), [
            "/drafts/",
            "/logs/.logs-[0-9][0-9][0-9][0-9]-[0-9][0-9].lock",
            "/decisions/.decisions-write.lock",
            "/knowledge/.knowledge-write.lock",
        ])
        overview = (self.root / "OVERVIEW.md").read_text(encoding="utf-8")
        self.assertIn("default retrieval", overview)
        self.assertNotIn("](./memory/drafts", overview)
        self.assertFalse((self.root / "memory/drafts").exists())

    @unittest.skipUnless(shutil.which("git"), "Git is required to check ignore patterns")
    def test_git_ignores_only_drafts_and_matching_lock_paths(self):
        initialize(self.root)
        subprocess.run(["git", "init", "--quiet"], cwd=self.root, check=True)
        ignored = [
            "memory/drafts/example.md",
            "memory/logs/.logs-2026-12.lock",
            "memory/decisions/.decisions-write.lock",
            "memory/knowledge/.knowledge-write.lock",
        ]
        tracked = [
            "memory/logs/2026/logs-2026-12.md",
            "memory/decisions/example.yaml",
            "memory/knowledge/example.md",
            "memory/knowledge/tool/KNOWLEDGE.md",
            "memory/knowledge/tool/.knowledge-write.lock",
            "memory/knowledge/other.lock",
            "memory/logs/.logs-2026-1.lock",
            "memory/logs/.logs-YYYY-MM.lock",
            "memory/logs/2026/.logs-2026-12.lock",
            "memory/decisions/other.lock",
            "other.lock",
        ]
        for relative in ignored + tracked:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        result = subprocess.run(
            ["git", "-c", f"core.excludesFile={os.devnull}", "check-ignore", "--no-index",
             *ignored, *tracked],
            cwd=self.root,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(result.stdout.splitlines(), ignored)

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
        before = self.snapshot()
        result = initialize(self.root)
        self.assertEqual(set(result.conflicts), {"README.md", "memory/logs/logs-rules.md"})
        command = self.cli()
        self.assertNotEqual(command.returncode, 0)
        self.assertIn("conflict: memory/logs/logs-rules.md", command.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_redirect_outside_root(self):
        external = self.root.parent / "external"
        external.mkdir()
        link = self.root / "memory/design"
        link.parent.mkdir()
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(external), str(link))
        else:
            link.symlink_to(external, target_is_directory=True)
        result = initialize(self.root)
        self.assertIn("memory/design/design-rules.md", result.conflicts)
        self.assertFalse(result.created)
        self.assertEqual(list(external.iterdir()), [])
