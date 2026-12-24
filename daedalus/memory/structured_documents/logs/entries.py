"""Append one project activity at a time to monthly Markdown logs."""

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


def _suffix(path: Path, date: str, title: str, entry: str) -> bytes:
    text = path.read_bytes().decode("utf-8-sig")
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


@contextmanager
def _month_lock(path: Path):
    try:
        path.touch(exist_ok=False)
    except FileExistsError:
        raise FileExistsError(f"log lock exists at {path}. Retry after the writer finishes.") from None
    try:
        yield
    finally:
        path.unlink()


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
            if path.stat().st_nlink > 1:
                raise ValueError(f"refusing to append through a hard link at {path}")
            content = _suffix(path, date, title, entry)
            with path.open("ab") as stream:
                stream.write(content)
        else:
            content = f"{title}\n\n## {date}\n\n- {entry}\n".encode("utf-8")
            path.parent.mkdir(exist_ok=True)
            _check_path(root, relative)
            stream = path.open("xb")
            try:
                with stream:
                    stream.write(content)
            except OSError:
                path.unlink()
                raise
    return path
