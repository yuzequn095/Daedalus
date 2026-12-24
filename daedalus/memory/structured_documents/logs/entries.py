"""Append one project activity at a time to monthly Markdown logs."""

import os
import re
from contextlib import contextmanager
from datetime import date as Date
from pathlib import Path

from .. import _check_path


_LOGS = "memory/logs"
_MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def _parse_date(value: str) -> Date:
    try:
        day = Date.fromisoformat(value)
        if day.isoformat() == value:
            return day
    except (TypeError, ValueError):
        pass
    raise ValueError(f"expected a valid YYYY-MM-DD date, got {value!r}")


def _last_date(text: str, title: str, month: str) -> str:
    """Check the target month's structure before appending to its last section."""
    lines = re.split(r"\r\n?|\n", text)
    if lines[0] != title:
        raise ValueError(f"expected the month heading {title!r} in the log for {month}")

    last = ""
    has_entry = False
    for number, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        if line.startswith("## "):
            day = line[3:]
            _parse_date(day)
            if day[:7] != month or day <= last:
                raise ValueError(f"check the month and order of date headings at line {number}: {day}")
            if last and not has_entry:
                raise ValueError(f"empty log section for {last}")
            last = day
            has_entry = False
        elif last and line.startswith("- ") and line[2:].strip():
            has_entry = True
        else:
            raise ValueError(f"expected a date heading or a log bullet at line {number}")
    if not last or not has_entry:
        raise ValueError(f"missing dated entries in the log for {month}")
    return last


def _suffix(original: bytes, date: str, title: str, entry: str) -> bytes:
    text = original.decode("utf-8-sig")
    last = _last_date(text, title, date[:7])
    if date < last:
        raise ValueError(
            f"{date} precedes {last}. Use the recording date and mention the earlier date in the entry."
        )

    newline = re.search(r"\r\n?|\n", text).group()
    suffix = "" if text.endswith(("\n", "\r")) else newline
    if date != last:
        if not text.endswith(newline * 2):
            suffix += newline
        suffix += f"## {date}{newline}{newline}"
    return f"{suffix}- {entry}{newline}".encode("utf-8")


def _rollback(
    path: Path, identity: os.stat_result, original: bytes, content: bytes, *, created: bool
) -> None:
    """Undo only an attributable suffix while the month lock is still held."""
    if not identity.st_ino or not os.path.samestat(identity, path.lstat()):
        raise OSError("cannot confirm the original file identity")
    with path.open("r+b") as stream:
        current = os.fstat(stream.fileno())
        if not os.path.samestat(identity, current) or current.st_nlink != 1:
            raise OSError("log was replaced or linked during recovery")
        data = stream.read()
        if not data.startswith(original) or not content.startswith(data[len(original):]):
            raise OSError("log contains changes outside the attempted append")
        latest = os.fstat(stream.fileno())
        if (
            latest.st_size != len(data)
            or latest.st_nlink != 1
            or not os.path.samestat(latest, path.lstat())
        ):
            raise OSError("log changed during recovery")
        if not created:
            if len(data) > len(original):
                os.ftruncate(stream.fileno(), len(original))
            return

    # Windows requires closing the file before removal. Recheck the name after close.
    named = path.lstat()
    if not os.path.samestat(identity, named) or named.st_size != len(data) or named.st_nlink != 1:
        raise OSError("new log changed during recovery")
    path.unlink()


def _write_log(
    path: Path, previous: os.stat_result | None, original: bytes, content: bytes
) -> None:
    created = previous is None
    stream = path.open("xb" if created else "ab")
    identity = None
    try:
        with stream:
            opened = os.fstat(stream.fileno())
            if previous is not None and (
                not os.path.samestat(opened, previous)
                or opened.st_nlink != 1
                or opened.st_size != len(original)
            ):
                raise OSError(f"log changed before appending to {path}")
            identity = opened
            written = stream.write(content)
            if written != len(content):
                raise OSError(f"short write to {path}: {written} of {len(content)} bytes")
            stream.flush()
    except OSError as error:
        if identity is None:
            if created:
                raise OSError(
                    f"Cannot verify newly created {path}: {error}. Check the file manually."
                ) from error
            raise
        try:
            _rollback(path, identity, original, content, created=created)
        except OSError as recovery:
            raise OSError(
                f"Failed to write {path}: {error}. Rollback failed: {recovery}. "
                "Possible partial write. Inspect the log manually before retrying."
            ) from error
        raise


@contextmanager
def _month_lock(path: Path):
    try:
        path.touch(exist_ok=False)
    except FileExistsError:
        raise FileExistsError(
            f"Log lock exists at {path}. Retry after the writer finishes. "
            "For an interrupted writer, see "
            "daedalus/memory/structured_documents/README.md#recovering-an-interrupted-append"
        ) from None
    failure = None
    try:
        yield
    except BaseException as error:
        failure = error
        raise
    finally:
        try:
            path.unlink()
        except OSError as cleanup:
            outcome = f"Append failed: {failure}" if failure else "Log entry written"
            raise OSError(
                f"{outcome}. Could not remove {path}: {cleanup}. Check the log before retrying."
            ) from cleanup


def append_log(project_root: str | Path, *, date: str, entry: str) -> Path:
    """Append one unprefixed line for the project-local recording date."""
    day = _parse_date(date)
    if (
        not isinstance(entry, str)
        or not entry.strip()
        or entry.splitlines() != [entry]
        or "\0" in entry
    ):
        raise ValueError("entry must be a non-empty single line")
    entry = entry.strip()
    if re.match(r"(?:[-+*]|\d+[.)])(?:\s|$)", entry):
        raise ValueError("supply the entry without a list prefix")

    root = Path(project_root).resolve()
    if not root.is_dir() or not _check_path(root, _LOGS, directory=True):
        raise ValueError(f"initialize the project first to create {_LOGS}/")

    month = date[:7]
    title = f"# {_MONTHS[day.month - 1]} {date[:4]}"
    name = f"logs-{month}.md"
    relative = f"{_LOGS}/{date[:4]}/{name}"
    path = root / relative
    with _month_lock(root / _LOGS / f".logs-{month}.lock"):
        if _check_path(root, f"{_LOGS}/{name}"):
            raise ValueError(f"migrate the flat log {_LOGS}/{name} to {relative} before appending")
        if _check_path(root, relative):
            previous = path.stat()
            if previous.st_nlink > 1:
                raise ValueError(f"refusing to append through a hard link at {path}")
            original = path.read_bytes()
            content = _suffix(original, date, title, entry)
            _write_log(path, previous, original, content)
        else:
            content = f"{title}\n\n## {date}\n\n- {entry}\n".encode("utf-8")
            path.parent.mkdir(exist_ok=True)
            _check_path(root, relative)
            _write_log(path, None, b"", content)
    return path
