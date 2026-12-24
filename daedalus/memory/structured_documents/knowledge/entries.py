"""Store project knowledge in Markdown files with YAML front matter."""

import os
import re
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from stat import S_IMODE
from tempfile import NamedTemporaryFile
from uuid import uuid4

import yaml

from .. import _check_path


_DIRECTORY = "memory/knowledge"
_FRONT_MATTER = re.compile(
    r"\A\ufeff?---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|\Z)", re.MULTILINE | re.DOTALL
)


@dataclass(frozen=True)
class KnowledgeEntry:
    """One entry at its current location, including the original Markdown body."""

    path: Path
    metadata: dict
    body: str

    @property
    def id(self) -> str:
        return self.metadata["id"]


class _KnowledgeLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = {}
        for key, value in self.construct_pairs(node, deep=deep):
            if not isinstance(key, str) or key in result:
                raise ValueError(f"expected a unique string YAML key, got {key!r}")
            result[key] = value
        return result


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def _validate(metadata):
    if not isinstance(metadata, dict):
        raise ValueError("expected a YAML mapping")
    unknown = metadata.keys() - {"id", "title", "description", "status", "references"}
    if unknown:
        raise ValueError(f"unknown knowledge fields: {', '.join(sorted(unknown))}")
    for key in ("id", "title", "description"):
        if not _nonempty(metadata.get(key)):
            raise ValueError(f"{key} must be a non-empty string")
    if metadata.get("status") not in ("active", "inactive"):
        raise ValueError("status must be active or inactive")
    references = metadata.get("references", [])
    if not isinstance(references, list):
        raise ValueError("references must be a list")
    for index, ref in enumerate(references):
        if (not isinstance(ref, dict) or ref.keys() != {"relation", "target"}
                or not all(_nonempty(value) for value in ref.values())):
            raise ValueError(f"references[{index}] needs non-empty relation and target strings")


def _render(metadata, body, header=None):
    _validate(metadata)
    if not isinstance(body, str):
        raise ValueError("body must be Markdown text")
    if header is None:
        fields = yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False)
        header = f"---\n{fields}---\n".encode("utf-8")
    elif body and not header.endswith(b"\n"):
        header += b"\n"
    return header + body.encode("utf-8")


def _parse(path, source):
    try:
        text = source.decode("utf-8")
        match = _FRONT_MATTER.match(text)
        if not match:
            raise ValueError("expected YAML front matter between two --- lines")
        metadata = yaml.load(match[1], Loader=_KnowledgeLoader)
        _validate(metadata)
    except (yaml.YAMLError, ValueError) as error:
        raise ValueError(f"invalid knowledge entry at {path}: {error}") from error
    return KnowledgeEntry(path, metadata, text[match.end():])


def _project_root(project_root):
    root = Path(project_root).resolve()
    if not root.is_dir() or not _check_path(root, "memory/STATE.md"):
        raise ValueError(f"initialize the project first at {root}")
    return root


def _entry_paths(root):
    """Inspect only immediate .md files and one designated file per resource folder."""
    if not _check_path(root, _DIRECTORY, directory=True):
        return
    for path in sorted((root / _DIRECTORY).iterdir()):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink() or path.is_dir():
            _check_path(root, relative, directory=True)
            path = path / "KNOWLEDGE.md"
            relative += "/KNOWLEDGE.md"
        elif path.suffix != ".md":
            continue
        if _check_path(root, relative):
            if path.stat().st_nlink > 1:
                raise ValueError(f"refusing to read a hard link at {path}")
            yield path


def _find(root, knowledge_id):
    if not _nonempty(knowledge_id):
        raise ValueError("knowledge_id must be a non-empty string")
    seen = {}
    found = None
    for path in _entry_paths(root):
        source = path.read_bytes()
        entry = _parse(path, source)
        if entry.id in seen:
            raise ValueError(f"duplicate knowledge ID {entry.id!r} in {seen[entry.id]} and {path}")
        seen[entry.id] = path
        if entry.id == knowledge_id:
            found = entry, source
    return found


def _load(root, knowledge_id):
    result = _find(root, knowledge_id)
    if result is None:
        raise KeyError(knowledge_id)
    return result


def load_knowledge(project_root: str | Path, knowledge_id: str) -> KnowledgeEntry:
    """Read an active or inactive entry by ID. Missing IDs raise KeyError."""
    entry, _ = _load(_project_root(project_root), knowledge_id)
    return entry


@contextmanager
def _writer(root):
    lock = root / _DIRECTORY / ".knowledge-write.lock"
    lock.touch(exist_ok=False)
    try:
        yield
    finally:
        lock.unlink()


def _store(root, path, contents, original=None):
    """Stage beside the destination, then publish the complete file in one operation."""
    relative = path.relative_to(root).as_posix()
    _check_path(root, relative)
    stream = NamedTemporaryFile(dir=path.parent, delete=False)
    staged = Path(stream.name)
    try:
        with stream:
            if stream.write(contents) != len(contents):
                raise OSError(f"short write while staging {path}")
        exists = _check_path(root, relative)
        if original is None:
            # Linking fails if another file has claimed this name during staging.
            os.link(staged, path)
        else:
            if not exists or path.stat().st_nlink != 1 or path.read_bytes() != original:
                raise OSError(f"knowledge entry changed during update at {path}")
            if os.name != "nt":
                staged.chmod(S_IMODE(path.stat().st_mode))
            os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def create_knowledge(
    project_root: str | Path, name: str, *, body: str, folder: bool = False, **metadata
) -> KnowledgeEntry:
    """Create name.md or name/KNOWLEDGE.md from a title, description and body."""
    if (not _nonempty(name) or name.endswith((" ", "."))
            or any(char in '<>:"/\\|?*' or ord(char) < 32 for char in name)
            or PureWindowsPath(name).is_reserved()):
        raise ValueError("name must be a portable basename")
    if not isinstance(folder, bool):
        raise ValueError("folder must be a boolean")
    metadata.setdefault("id", f"KNW-{uuid4()}")
    metadata.setdefault("status", "active")
    contents = _render(metadata, body)
    root = _project_root(project_root)
    directory = root / _DIRECTORY
    if not _check_path(root, _DIRECTORY, directory=True):
        directory.mkdir(exist_ok=True)
        _check_path(root, _DIRECTORY, directory=True)
    path = directory / name / "KNOWLEDGE.md" if folder else directory / f"{name}.md"
    with _writer(root):
        existing = _find(root, metadata["id"])
        if existing:
            raise ValueError(f"duplicate knowledge ID {metadata['id']!r} at {existing[0].path}")
        if folder:
            path.parent.mkdir()
        try:
            _store(root, path, contents)
        except OSError:
            if folder:
                path.parent.rmdir()
            raise
    return KnowledgeEntry(path, metadata, body)


def update_knowledge(
    project_root: str | Path, knowledge_id: str, *, body: str | None = None, **changes
) -> KnowledgeEntry:
    """Replace supplied fields or the body while retaining the entry's ID and location."""
    if "id" in changes:
        raise ValueError("cannot change a knowledge ID")
    root = _project_root(project_root)
    if not _check_path(root, _DIRECTORY, directory=True):
        raise KeyError(knowledge_id)
    with _writer(root):
        entry, original = _load(root, knowledge_id)
        metadata = {**entry.metadata, **changes}
        if body is None:
            body = entry.body
        # Preserve hand-edited front matter, including comments, for body-only edits.
        header = None if changes else original.removesuffix(entry.body.encode("utf-8"))
        contents = _render(metadata, body, header)
        if contents != original:
            _store(root, entry.path, contents, original)
    return KnowledgeEntry(entry.path, metadata, body)
