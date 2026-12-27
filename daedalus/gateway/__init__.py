"""Load and query independent model and service registrations."""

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


@dataclass(frozen=True)
class Service:
    id: str
    name: str
    type: str


@dataclass(frozen=True)
class ServiceRegistry:
    """A read-only snapshot of service types ordered by ID."""

    _services: tuple[Service, ...]

    def list_services(self) -> tuple[Service, ...]:
        return self._services

    def get_service(self, service_id: str) -> Service | None:
        return next((service for service in self._services if service.id == service_id), None)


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


def _registrations(root: str | Path, kind: str):
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"Expected a {kind} directory at {root}")

    for path in sorted(root.rglob("*.yaml")):
        try:
            record = yaml.load(path.read_text(encoding="utf-8"), Loader=_RegistrationLoader)
        except (yaml.YAMLError, UnicodeError) as error:
            raise ValueError(f"{path}: invalid YAML: {error}") from error
        yield path, record


def load_registry(root: str | Path = Path(__file__).with_name("models")) -> ModelRegistry:
    """Read each family YAML file under root and reject invalid registrations."""
    families = []
    models = []
    family_sources = {}
    model_sources = {}
    for path, family in _registrations(root, "model"):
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


def load_service_registry(
    root: str | Path = Path(__file__).with_name("services"),
) -> ServiceRegistry:
    """Load service definitions without reading the model registry."""
    services = []
    sources = {}
    for path, record in _registrations(root, "service"):
        service_id, name = _identity(record, f"{path}: service", sources)
        service_type = record.get("type")
        if service_type not in ("managed", "self-hosted"):
            raise ValueError(
                f"{path}: service {service_id!r}: type must be 'managed' or 'self-hosted'"
            )
        services.append(Service(service_id, name, service_type))

    services.sort(key=lambda service: service.id)
    return ServiceRegistry(tuple(services))
