"""Initialize a project's structured document memory from bundled templates."""

import stat
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path


_TARGETS = (
    "README.md",
    "AGENTS.md",
    "OVERVIEW.md",
    "memory/STATE.md",
    "memory/.gitignore",
    "memory/design/design-guide.md",
    "memory/decisions/decisions-guide.md",
    "memory/decisions/INDEX.md",
    "memory/decisions/entries/",
    "memory/logs/logs-guide.md",
    "memory/knowledge/knowledge-guide.md",
    "memory/knowledge/INDEX.md",
    "memory/knowledge/entries/",
)


@dataclass
class InitializationResult:
    """Paths are relative to the requested root. Directory targets end in '/'."""

    pending: list[str] = field(default_factory=list)
    created: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    conflicts: dict[str, str] = field(default_factory=dict)


def _check_path(root: Path, relative: str) -> bool:
    """Check whether a target exists, rejecting redirects and type conflicts."""
    path = root
    parts = Path(relative).parts
    for index, part in enumerate(parts):
        path = path / part
        try:
            info = path.lstat()
        except FileNotFoundError:
            return False
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError(f"refusing to follow a link or reparse point at {path}")
        if index < len(parts) - 1 or relative.endswith("/"):
            if not stat.S_ISDIR(info.st_mode):
                raise ValueError(f"expected a directory at {path}")
        elif not stat.S_ISREG(info.st_mode):
            raise ValueError(f"expected a regular file at {path}")
    return True


def initialize(project_root: str | Path, *, dry_run: bool = False) -> InitializationResult:
    """Plan all targets first. Any preflight conflict prevents all writes."""
    root = Path(project_root)
    result = InitializationResult()
    if not root.is_dir():
        result.conflicts["."] = f"expected an existing project directory at {root}"
        return result

    templates = files(__package__) / "templates"
    contents = {}
    for relative in _TARGETS:
        target = root / relative
        try:
            if _check_path(root, relative):
                result.skipped.append(relative)
            elif relative.endswith("/"):
                contents[relative] = None
            else:
                template = templates / (target.name + ".tmpl")
                contents[relative] = template.read_text(encoding="utf-8")
        except (OSError, ValueError) as error:
            result.conflicts[relative] = str(error)

    result.pending = list(contents)
    if dry_run or result.conflicts:
        return result

    for relative, content in contents.items():
        target = root / relative
        try:
            _check_path(root, relative)
            if content is None:
                target.mkdir(parents=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("x", encoding="utf-8", newline="\n") as stream:
                    stream.write(content)
        except (OSError, ValueError) as error:
            result.conflicts[relative] = str(error)
            break
        result.created.append(relative)
        result.pending.remove(relative)
    return result
