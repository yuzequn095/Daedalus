import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from daedalus.memory.structured_documents import initialize
from daedalus.memory.structured_documents.logs import append_log


class LogTests(unittest.TestCase):
    def setUp(self):
        project = TemporaryDirectory()
        self.addCleanup(project.cleanup)
        self.root = Path(project.name).resolve()
        self.logs = self.root / "memory/logs"
        self.month = self.logs / "2026/logs-2026-12.md"
        self.assertFalse(initialize(self.root).conflicts)

    def append(self, date="2026-12-23", entry="Tried a smaller fixture."):
        return append_log(self.root, date=date, entry=entry)

    def test_first_append_creates_only_the_requested_month(self):
        self.assertEqual(list(self.logs.iterdir()), [self.logs / "logs-rules.md"])
        path = self.append()
        self.assertEqual(path, self.month)
        self.assertEqual(
            path.read_bytes(),
            b"# December 2026\n\n## 2026-12-23\n\n- Tried a smaller fixture.\n",
        )
        self.assertEqual(set(self.logs.rglob("logs-????-??.md")), {path})
        self.assertFalse(initialize(self.root).created)

    def test_repeat_activity_and_unicode_link_share_one_section(self):
        entry = "验证了[解析器](../../design/parser.md#fixture)的输入。"
        path = self.append(entry=entry)
        before = path.read_bytes()
        self.assertEqual(self.append(entry=entry), path)
        self.assertEqual(path.read_bytes(), before + f"- {entry}\n".encode())

    def test_corrections_and_late_reports_use_the_recording_day(self):
        path = self.append()
        original = path.read_bytes()
        self.append("2026-12-24", "Corrected the 2026-12-23 result after a rerun.")
        self.append("2026-12-24", "On 2026-12-22 the parser also failed on blank input.")
        self.assertEqual(
            path.read_bytes(),
            original + b"\n## 2026-12-24\n\n"
            b"- Corrected the 2026-12-23 result after a rerun.\n"
            b"- On 2026-12-22 the parser also failed on blank input.\n",
        )

    def test_month_and_year_boundaries_only_touch_the_target_month(self):
        previous = self.append("2026-11-30")
        before = previous.read_bytes()
        self.append("2026-12-31")
        december = self.month.read_bytes()
        january = self.append("2027-01-01")
        self.assertEqual(january, self.logs / "2027/logs-2027-01.md")
        self.assertTrue(january.read_bytes().startswith(b"# January 2027\n"))
        self.assertEqual(previous.read_bytes(), before)
        self.assertEqual(self.month.read_bytes(), december)
        # A later or malformed month elsewhere cannot block this month's append.
        january.write_bytes(b"Unrelated damage")
        self.append("2026-12-31")
        self.assertEqual(january.read_bytes(), b"Unrelated damage")
        self.assertEqual(previous.read_bytes(), before)

    def test_leap_day_and_strict_dates(self):
        for day in (
            "2026-02-29", "2024-2-29", "20240229", "2024-02-29\n", "0000-01-01",
            "2026-12-32", "../2026-12-23", None, 20241223,
        ):
            with self.subTest(day=day), self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
                self.append(day)
        self.assertEqual(list(self.logs.iterdir()), [self.logs / "logs-rules.md"])
        path = self.append("2024-02-29")
        self.assertEqual(path, self.logs / "2024/logs-2024-02.md")
        self.assertTrue(path.read_bytes().startswith(b"# February 2024\n\n## 2024-02-29\n"))

    def test_invalid_entry_never_starts_a_file_or_changes_one(self):
        invalid = (
            None, 3, "", "  \t", "\n", "Injected\n## 2026-12-25", "Line\r- Another",
            "Entry\r\n", "First\u2028Second", "First\u0085Second", "NUL\0byte",
            "- Already a bullet", "  * Prefixed", "+ Prefixed", "1. Prefixed",
        )
        for entry in invalid:
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                self.append(entry=entry)
        self.assertFalse(self.month.parent.exists())
        before = self.append().read_bytes()
        with self.assertRaises(ValueError):
            self.append("2026-12-24", "One\nTwo")
        self.assertEqual(self.month.read_bytes(), before)

    def test_preserves_original_bytes_and_line_endings(self):
        self.month.parent.mkdir()
        for newline in (b"\n", b"\r\n", b"\r"):
            for trailing in (b"", newline, newline * 2):
                with self.subTest(newline=newline, trailing=trailing):
                    original = newline.join([
                        b"\xef\xbb\xbf# December 2026", b"", b"## 2026-12-23", b"", b"- First.  ",
                    ]) + trailing
                    self.month.write_bytes(original)
                    self.append(entry="Second.")
                    expected = original + (b"" if trailing else newline) + b"- Second." + newline
                    self.assertEqual(self.month.read_bytes(), expected)
                    self.month.write_bytes(original)
                    self.append("2026-12-24", "Third.")
                    expected = original + newline * (2 - trailing.count(newline))
                    expected += newline.join([b"## 2026-12-24", b"", b"- Third.", b""])
                    self.assertEqual(self.month.read_bytes(), expected)

    def test_rejects_backdating_including_an_existing_earlier_section(self):
        self.append("2026-12-21")
        before = self.append().read_bytes()
        for day in ("2026-12-21", "2026-12-22"):
            with self.subTest(day=day), self.assertRaisesRegex(ValueError, "recording date"):
                self.append(day)
        self.assertEqual(self.month.read_bytes(), before)

    def test_damaged_month_is_never_repaired_by_appending(self):
        self.month.parent.mkdir()
        valid = "# December 2026\n\n## 2026-12-22\n\n- First.\n"
        for text in (
            "", "# December 2026\n", "# December 2026\n- Orphan\n",
            valid.replace("December", "November"), valid.replace("12-22", "11-22"),
            valid.replace("12-22", "12-32"), valid.replace("12-22", "12-2"),
            valid + "## 2026-12-22\n- Duplicate date\n",
            valid + "## 2026-12-20\n- Out of order\n",
            valid + "## 2026-12-23\n", valid + "### Extra heading\n",
            valid + "## 2026-12-23\n## 2026-12-24\n- Missing bullet\n",
            valid + "-   \n", valid + "Unexpected continuation\n",
            valid.replace("\n", "\u2028"),
        ):
            with self.subTest(text=text):
                self.month.write_bytes(text.encode())
                with self.assertRaises(ValueError):
                    self.append("2026-12-25")
                self.assertEqual(self.month.read_bytes(), text.encode())

    def test_flat_log_requires_explicit_migration_even_if_both_exist(self):
        flat = self.logs / self.month.name
        flat.write_bytes(b"Historical log")
        with self.assertRaisesRegex(ValueError, "migrate"):
            self.append()
        self.assertFalse(self.month.parent.exists())
        self.month.parent.mkdir()
        self.month.write_bytes(b"Second copy")
        with self.assertRaisesRegex(ValueError, "migrate"):
            self.append()
        self.assertEqual(flat.read_bytes(), b"Historical log")
        self.assertEqual(self.month.read_bytes(), b"Second copy")

    def test_uninitialized_project_and_path_conflicts(self):
        empty = self.root / "empty"
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, "initialize"):
            append_log(empty, date="2026-12-23", entry="Tried.")
        self.assertFalse(list(empty.iterdir()))
        self.month.parent.write_bytes(b"File in the way")
        with self.assertRaisesRegex(ValueError, "directory"):
            self.append()
        self.assertEqual(self.month.parent.read_bytes(), b"File in the way")
        blocked = self.logs / "2027/logs-2027-01.md"
        blocked.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.append("2027-01-01")
        self.assertTrue(blocked.is_dir())

    def test_rejects_redirected_year_directory(self):
        external = self.root / "external"
        external.mkdir()
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(external), str(self.month.parent))
        else:
            self.month.parent.symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "refusing to follow"):
            self.append()
        self.assertFalse(list(external.iterdir()))

    def test_refuses_hard_link_to_another_file(self):
        external = self.root / "external.md"
        original = b"# December 2026\n\n## 2026-12-23\n\n- First.\n"
        external.write_bytes(original)
        self.month.parent.mkdir()
        self.month.hardlink_to(external)
        with self.assertRaisesRegex(ValueError, "hard link"):
            self.append()
        self.assertEqual(external.read_bytes(), original)

    def interrupted_write(self, limit, stage="write", after_close=None):
        """Persist the first bytes on disk and fail at the requested I/O boundary."""
        original_open = Path.open

        def open_stream(path, mode="r", *args, **kwargs):
            stream = original_open(path, mode, *args, **kwargs)
            if path != self.month or mode not in ("ab", "xb"):
                return stream

            def write(content):
                count = stream.write(content[:limit])
                stream.flush()
                if stage == "write":
                    raise OSError("injected write failure")
                return count if stage == "short" else len(content)

            def close(*args):
                stream.close()
                if after_close:
                    after_close()
                if stage == "close":
                    raise OSError("injected close failure")

            writer = MagicMock(wraps=stream)
            writer.__enter__.return_value = writer
            writer.__exit__.side_effect = close
            writer.write.side_effect = write
            if stage == "flush":
                writer.flush.side_effect = OSError("injected flush failure")
            return writer

        return patch.object(Path, "open", open_stream)

    def test_failed_partial_appends_restore_bytes_before_retry(self):
        self.month.parent.mkdir()
        original = (
            b"\xef\xbb\xbf# December 2026\r\n\r\n## 2026-12-23\r\n\r\n"
            + "- 已记录。  \r\n".encode()
        )
        heading = b"\r\n## 2026-12-24\r\n\r\n"
        for stage, day, limit, prefix in (
            ("write", "2026-12-23", 4, b""),
            ("short", "2026-12-23", 4, b""),
            ("flush", "2026-12-24", len(heading), heading),
            ("close", "2026-12-23", 4, b""),
            ("close", "2026-12-24", len(heading), heading),
        ):
            with self.subTest(stage=stage, day=day):
                self.month.write_bytes(original)
                with self.interrupted_write(limit, stage):
                    with self.assertRaisesRegex(OSError, stage):
                        self.append(day, "验证")
                self.assertEqual(self.month.read_bytes(), original)
                self.assertFalse(list(self.logs.glob("*.lock")))
                self.append(day, "验证")
                self.assertEqual(self.month.read_bytes(), original + prefix + "- 验证\r\n".encode())

    def test_failed_first_write_removes_only_its_own_file(self):
        with self.interrupted_write(5, "close"):
            with self.assertRaisesRegex(OSError, "injected close failure"):
                self.append()
        self.assertFalse(self.month.exists())
        self.assertFalse(list(self.logs.glob("*.lock")))
        self.assertEqual(self.append().read_bytes().count(b"- Tried"), 1)

    def test_replaced_file_is_never_truncated_or_deleted(self):
        def replace_month():
            replacement = self.month.with_suffix(".replacement")
            replacement.write_bytes(self.month.read_bytes())
            replacement.replace(self.month)

        for new in (True, False):
            with self.subTest(new=new):
                before = b"" if new else self.append().read_bytes()
                with self.interrupted_write(4, after_close=replace_month):
                    with self.assertRaisesRegex(OSError, "manual") as caught:
                        self.append(entry="Second.")
                self.assertIn(str(self.month), str(caught.exception))
                self.assertIn("injected write failure", str(caught.exception))
                expected = b"# De" if new else before + b"- Se"
                self.assertEqual(self.month.read_bytes(), expected)
                self.month.unlink()

    def test_foreign_changes_prevent_rollback(self):
        original = self.append().read_bytes()
        for changed in (original + b"- SeOther", original.replace(b"Tried", b"Tweak") + b"- Se"):
            with self.subTest(changed=changed):
                self.month.write_bytes(original)
                with self.interrupted_write(4, after_close=lambda: self.month.write_bytes(changed)):
                    with self.assertRaisesRegex(OSError, "manual") as caught:
                        self.append(entry="Second.")
                self.assertIn("injected write failure", str(caught.exception))
                self.assertEqual(self.month.read_bytes(), changed)

    def test_rollback_failure_reports_both_errors_and_path(self):
        original = self.append().read_bytes()
        with self.interrupted_write(4), patch(
            "os.ftruncate", side_effect=OSError("injected rollback failure")
        ):
            with self.assertRaisesRegex(OSError, "manual") as caught:
                self.append(entry="Second.")
        message = str(caught.exception)
        self.assertIn(str(self.month), message)
        self.assertIn("injected write failure", message)
        self.assertIn("injected rollback failure", message)
        self.assertEqual(self.month.read_bytes(), original + b"- Se")
        self.assertFalse(list(self.logs.glob("*.lock")))

    def test_lock_cleanup_failure_preserves_completed_entry(self):
        original = self.append().read_bytes()
        with patch.object(Path, "unlink", side_effect=OSError("lock cleanup failed")):
            with self.assertRaisesRegex(OSError, "written"):
                self.append(entry="Second.")
        self.assertEqual(self.month.read_bytes(), original + b"- Second.\n")
        self.assertTrue((self.logs / ".logs-2026-12.lock").exists())

    def test_stale_lock_blocks_only_its_month_until_manual_recovery(self):
        lock = self.logs / ".logs-2026-12.lock"
        lock.write_bytes(b"existing lock")
        with self.assertRaises(FileExistsError) as caught:
            self.append()
        self.assertIn(str(lock), str(caught.exception))
        self.assertIn("README.md#recovering-an-interrupted-append", str(caught.exception))
        self.assertTrue(self.append("2027-01-01").exists())
        self.assertEqual(lock.read_bytes(), b"existing lock")
        self.assertFalse(self.month.exists())
        lock.unlink()
        self.assertEqual(self.append().read_bytes().count(b"- Tried"), 1)

    def test_overlapping_writers_retry_only_for_the_same_month(self):
        original_open = Path.open

        def overlap(path, mode="r", *args, **kwargs):
            if path == self.month and mode == "xb":
                with self.assertRaisesRegex(FileExistsError, "Retry"):
                    self.append(entry="Second.")
                self.append("2026-11-30", "Other month.")
            return original_open(path, mode, *args, **kwargs)

        with patch.object(Path, "open", overlap):
            self.append(entry="First.")
        self.append(entry="Second.")
        self.assertEqual(
            self.month.read_bytes(),
            b"# December 2026\n\n## 2026-12-23\n\n- First.\n- Second.\n",
        )
        self.assertFalse(list(self.logs.glob("*.lock")))
