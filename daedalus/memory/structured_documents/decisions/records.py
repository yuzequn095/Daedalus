"""Create, read, validate and supersede YAML decision records."""

import os
from collections.abc import Mapping
from contextlib import contextmanager
from datetime import date
from pathlib import Path, PureWindowsPath
from stat import S_IMODE
from tempfile import NamedTemporaryFile
from uuid import uuid4

import yaml

from .. import _check_path


_DIRECTORY = "memory/decisions"
_TEXT_FIELDS = ("id", "title", "decision", "rationale")
_FIELDS = (*_TEXT_FIELDS, "status", "scope", "decided_on", "references")


class _DecisionLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        pairs = self.construct_pairs(node, deep=deep)
        result = {}
        for key, value in pairs:
            if not isinstance(key, str) or key in result:
                raise ValueError(f"expected a unique string YAML key, got {key!r}")
            result[key] = value
        return result


# Treat an unquoted ISO date as text, just like a quoted date.
_DecisionLoader.yaml_implicit_resolvers = {
    char: [(tag, pattern) for tag, pattern in rules
           if tag != "tag:yaml.org,2002:timestamp"]
    for char, rules in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def validate_decision(record: Mapping) -> None:
    """Validate one record's fields and references, raising ValueError on error."""
    if not isinstance(record, Mapping):
        raise ValueError("expected a single decision mapping")
    unknown = record.keys() - set(_FIELDS)
    if unknown:
        raise ValueError(f"unknown decision fields: {', '.join(sorted(map(repr, unknown)))}")
    for field in _TEXT_FIELDS:
        if not _nonempty(record.get(field)):
            raise ValueError(f"{field} must be a non-empty string")
    if record.get("status") not in ("active", "inactive"):
        raise ValueError("status must be active or inactive")
    if "scope" in record and not _nonempty(record["scope"]):
        raise ValueError("scope must be a non-empty string")
    if "decided_on" in record:
        value = record["decided_on"]
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("decided_on must be a valid YYYY-MM-DD string") from None

    references = record.get("references", [])
    if not isinstance(references, list):
        raise ValueError("references must be a list")
    supersedes = 0
    for reference in references:
        if (not isinstance(reference, Mapping) or set(reference) != {"relation", "target"}
                or not all(_nonempty(value) for value in reference.values())):
            raise ValueError("each reference needs non-empty relation and target strings")
        if reference["target"] == record["id"]:
            raise ValueError("a decision cannot reference its own ID")
        if reference["relation"] == "superseded_by":
            raise ValueError("superseded_by is derived from supersedes")
        if reference["relation"] == "supersedes":
            supersedes += 1
    if supersedes > 1:
        raise ValueError("a decision can contain only one supersedes reference")


def _project_root(project_root):
    root = Path(project_root)
    if not root.is_dir():
        raise ValueError(f"expected an existing project directory at {root}")
    root = root.resolve()
    if not _check_path(root, _DIRECTORY, directory=True):
        raise ValueError(f"initialize the project first to create {_DIRECTORY}/")
    return root


def _read_record(path):
    try:
        record = yaml.load(path.read_text(encoding="utf-8"), Loader=_DecisionLoader)
        validate_decision(record)
    except (yaml.YAMLError, ValueError) as error:
        raise ValueError(f"invalid decision in {path}: {error}") from error
    return record


def _records(root):
    records = {}
    directories = [root / _DIRECTORY]
    while directories:
        for path in sorted(directories.pop().iterdir()):
            relative = path.relative_to(root).as_posix()
            if path.is_dir():
                _check_path(root, relative, directory=True)
                directories.append(path)
            elif path.suffix.lower() == ".yaml":
                _check_path(root, relative)
                record = _read_record(path)
                decision_id = record["id"]
                if decision_id in records:
                    raise ValueError(f"duplicate decision ID {decision_id!r} in {path}")
                records[decision_id] = (path, record)
    return records


def load_decision(project_root: str | Path, decision_id: str) -> dict:
    """Read a decision by ID, raising KeyError if it does not exist."""
    if not _nonempty(decision_id):
        raise ValueError("decision_id must be a non-empty string")
    _, record = _records(_project_root(project_root))[decision_id]
    return record


@contextmanager
def _writer(root):
    lock = root / _DIRECTORY / ".decisions-write.lock"
    with lock.open("x", encoding="utf-8"):
        pass
    try:
        yield
    finally:
        lock.unlink()


def _new_decision(record):
    if not isinstance(record, Mapping):
        raise ValueError("expected a single decision mapping")
    value = dict(record)
    if "id" not in value:
        value["id"] = f"DEC-{uuid4()}"
    value.setdefault("status", "active")
    validate_decision(value)
    if any(ref["relation"] == "supersedes" for ref in value.get("references", [])):
        raise ValueError("use supersede_decision to add a supersedes reference")
    if "references" in value:
        value["references"] = [dict(ref) for ref in value["references"]]
    return value


def _target(root, filename):
    if filename is None:
        filename = f"decision-{uuid4()}.yaml"
    if (not isinstance(filename, str) or len(filename) <= len(".yaml")
            or not filename.endswith(".yaml")
            or any(char in '<>:"/\\|?*' or ord(char) < 32 for char in filename)
            or PureWindowsPath(filename).is_reserved()):
        raise ValueError("filename must be a portable .yaml basename")
    relative = f"{_DIRECTORY}/{filename}"
    if _check_path(root, relative):
        raise FileExistsError(f"decision file already exists at {relative}")
    return root / relative


def _yaml(record):
    return yaml.safe_dump(record, allow_unicode=True, sort_keys=False).encode("utf-8")


def _write_new(path, contents):
    stream = path.open("xb")
    try:
        with stream:
            stream.write(contents)
    except OSError:
        path.unlink()
        raise


def _replace_record(path, contents):
    stream = NamedTemporaryFile(dir=path.parent, delete=False)
    staged = Path(stream.name)
    try:
        with stream:
            stream.write(contents)
        if os.name != "nt":
            staged.chmod(S_IMODE(path.stat().st_mode))
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def create_decision(
    project_root: str | Path, record: Mapping, *, filename: str | None = None
) -> tuple[Path, dict]:
    """Create a validated record and return its path and fields."""
    value = _new_decision(record)
    root = _project_root(project_root)
    with _writer(root):
        if value["id"] in _records(root):
            raise ValueError(f"duplicate decision ID {value['id']!r}")
        target = _target(root, filename)
        _write_new(target, _yaml(value))
    return target, value


def supersede_decision(
    project_root: str | Path, old_id: str, record: Mapping, *, filename: str | None = None
) -> tuple[Path, dict]:
    """Mark the old decision inactive and return the successor's path and fields."""
    if not _nonempty(old_id):
        raise ValueError("old_id must be a non-empty string")
    value = _new_decision(record)
    if value["status"] != "active":
        raise ValueError("a successor must be active")
    refs = value.setdefault("references", [])
    refs.append({"relation": "supersedes", "target": old_id})
    validate_decision(value)

    root = _project_root(project_root)
    with _writer(root):
        records = _records(root)
        old_path, old_record = records[old_id]
        if old_record["status"] != "active":
            raise ValueError(f"decision {old_id!r} is already inactive")
        if value["id"] in records:
            raise ValueError(f"duplicate decision ID {value['id']!r}")
        target = _target(root, filename)
        retired = _yaml({**old_record, "status": "inactive"})
        _write_new(target, _yaml(value))
        try:
            _replace_record(old_path, retired)
        except OSError:
            target.unlink()
            raise
    return target, value
