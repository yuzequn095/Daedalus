"""Initialize a project's structured document memory from bundled templates."""

import stat
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path


_TEMPLATE_DIRS = {
    "README.md": "templates",
    "AGENTS.md": "templates",
    "OVERVIEW.md": "templates",
    "memory/STATE.md": "templates",
    "memory/design/design-rules.md": "templates",
    "memory/decisions/decisions-rules.md": "decisions",
    "memory/logs/logs-rules.md": "logs",
    "memory/.gitignore": "templates",
}


@dataclass
class InitializationResult:
    """Paths are relative to the requested root. Pending files were not written."""

    pending: list[str] = field(default_factory=list)
    created: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    conflicts: dict[str, str] = field(default_factory=dict)


def _check_path(root: Path, relative: str, *, directory: bool = False) -> bool:
    """Check whether a target exists, rejecting redirects and type conflicts."""
    path = root
    parts = relative.split("/")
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
        if directory or index < len(parts) - 1:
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

    # Read resources from the parent package without importing optional dependencies.
    package = files(__package__)
    contents = {}
    for relative, directory in _TEMPLATE_DIRS.items():
        target = root / relative
        try:
            if _check_path(root, relative):
                if target.name == ".gitignore":
                    rules = target.read_text(encoding="utf-8-sig").splitlines()
                    if "/drafts/" not in rules:
                        raise ValueError("merge the /drafts/ rule into the existing file")
                result.skipped.append(relative)
            else:
                template = package / directory / (target.name + ".tmpl")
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
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(content)
        except (OSError, ValueError) as error:
            result.conflicts[relative] = str(error)
            break
        result.created.append(relative)
        result.pending.remove(relative)
    return result
