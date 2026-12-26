"""Load and query local model registrations."""

from dataclasses import dataclass
from pathlib import Path

import yaml


class _RegistrationLoader(yaml.SafeLoader):
    def compose_mapping_node(self, anchor):
        # Check explicit keys before PyYAML expands merges or overwrites values.
        node = super().compose_mapping_node(anchor)
        seen = set()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode):
                continue
            field = (key.tag, key.value)
            if field in seen:
                line = key.start_mark.line + 1
                raise yaml.YAMLError(f"duplicate key {key.value!r} at line {line}")
            seen.add(field)
        return node


@dataclass(frozen=True)
class ModelFamily:
    id: str
    name: str


@dataclass(frozen=True)
class Model:
    id: str
    name: str
    family_id: str


@dataclass(frozen=True)
class ModelRegistry:
    """A read-only snapshot with families and models ordered by ID."""

    _families: tuple[ModelFamily, ...]
    _models: tuple[Model, ...]

    def list_families(self) -> tuple[ModelFamily, ...]:
        return self._families

    def list_models(self, family_id: str | None = None) -> tuple[Model, ...]:
        if family_id is None:
            return self._models
        return tuple(model for model in self._models if model.family_id == family_id)

    def get_model(self, model_id: str) -> Model | None:
        return next((model for model in self._models if model.id == model_id), None)


def _identity(record: object, location: str, sources: dict[str, str]) -> tuple[str, str]:
    if not isinstance(record, dict):
        raise ValueError(f"{location}: expected a mapping with id and name")
    identifier = record.get("id")
    if not isinstance(identifier, str) or not identifier.strip():
        raise ValueError(f"{location}: id must be a non-blank string")
    name = record.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"{location} {identifier!r}: name must be a non-blank string")
    if identifier in sources:
        raise ValueError(
            f"{location}: duplicate id {identifier!r}, first declared at {sources[identifier]}"
        )
    sources[identifier] = location
    return identifier, name


def load_registry(root: str | Path = Path(__file__).with_name("models")) -> ModelRegistry:
    """Read each family YAML file under root and reject invalid registrations."""
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"Expected a model directory at {root}")

    families = []
    models = []
    family_sources = {}
    model_sources = {}
    for path in sorted(root.rglob("*.yaml")):
        try:
            family = yaml.load(path.read_text(encoding="utf-8"), Loader=_RegistrationLoader)
        except (yaml.YAMLError, UnicodeError) as error:
            raise ValueError(f"{path}: invalid YAML: {error}") from error

        family_id, name = _identity(family, f"{path}: family", family_sources)
        entries = family.get("models")
        if not isinstance(entries, list):
            raise ValueError(f"{path}: family {family_id!r}: models must be a list")
        families.append(ModelFamily(family_id, name))
        for index, entry in enumerate(entries, start=1):
            location = f"{path}: family {family_id!r}, model {index}"
            model_id, model_name = _identity(entry, location, model_sources)
            models.append(Model(model_id, model_name, family_id))

    families.sort(key=lambda family: family.id)
    models.sort(key=lambda model: model.id)
    return ModelRegistry(tuple(families), tuple(models))
