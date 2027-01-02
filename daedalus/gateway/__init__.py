"""Query independent registries offline and call a model by binding ID."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

if TYPE_CHECKING:
    from .adapters.openai_chat_completions import ChatResponse

_CHAT_COMPLETIONS_PROTOCOL = "openai-chat-completions"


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


@dataclass(frozen=True)
class Binding:
    id: str
    model_id: str
    service_id: str
    endpoint: str
    protocol: str
    service_model_id: str
    auth: str = "none"
    supported_efforts: tuple[str, ...] = ()


@dataclass(frozen=True)
class BindingRegistry:
    """A read-only snapshot of model bindings ordered by ID."""

    _bindings: tuple[Binding, ...]

    def list_bindings(self) -> tuple[Binding, ...]:
        return self._bindings

    def get_binding(self, binding_id: str) -> Binding | None:
        return next((binding for binding in self._bindings if binding.id == binding_id), None)


def _required_string(record: dict, field: str, location: str) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{location}: {field} must be a non-blank string")
    return value


def _record_id(identifier: str, location: str, sources: dict[str, str]) -> None:
    if identifier in sources:
        raise ValueError(
            f"{location}: duplicate id {identifier!r}, first declared at {sources[identifier]}"
        )
    sources[identifier] = location


def _identity(record: object, location: str, sources: dict[str, str]) -> tuple[str, str]:
    if not isinstance(record, dict):
        raise ValueError(f"{location}: expected a mapping with id and name")
    identifier = _required_string(record, "id", location)
    name = _required_string(record, "name", f"{location} {identifier!r}")
    _record_id(identifier, location, sources)
    return identifier, name


def _registrations(root: str | Path, kind: str, *, pattern: str = "**/*.yaml"):
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"Expected a {kind} directory at {root}")

    for path in sorted(root.glob(pattern)):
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


def _validate_supported_efforts(efforts: tuple[str, ...], location: str) -> None:
    if not isinstance(efforts, tuple):
        raise ValueError(f"{location}: supported_efforts must be a tuple")
    for effort in efforts:
        if not isinstance(effort, str) or not effort or effort != effort.strip():
            raise ValueError(
                f"{location}: supported_efforts requires non-empty strings without outer whitespace"
            )
        if effort.casefold() == "default":
            raise ValueError(f"{location}: 'default' is reserved in supported_efforts")
    if len(set(efforts)) != len(efforts):
        raise ValueError(f"{location}: duplicate value in supported_efforts")


def load_binding_registry(
    root: str | Path = Path(__file__).with_name("bindings"),
) -> BindingRegistry:
    """Read local bindings independently of model and service registrations."""
    bindings = []
    sources = {}
    for path, record in _registrations(root, "binding", pattern="*.yaml"):
        location = f"{path}: binding"
        if not isinstance(record, dict):
            raise ValueError(f"{location}: expected a mapping")
        binding_id = _required_string(record, "id", location)
        _record_id(binding_id, location, sources)
        context = f"{location} {binding_id!r}"
        auth = record.get("auth", "none")
        if auth not in ("none", "bearer"):
            raise ValueError(f"{context}: auth must be 'none' or 'bearer'")
        if {"api_key", "credential_ref", "trusted_origin"}.intersection(record):
            raise ValueError(f"{context}: keep credential settings out of bindings")
        declared = record.get("supported_efforts", [])
        if not isinstance(declared, list):
            raise ValueError(f"{context}: supported_efforts must be a list")
        efforts = tuple(declared)
        _validate_supported_efforts(efforts, context)
        binding = Binding(
            id=binding_id,
            model_id=_required_string(record, "model_id", context),
            service_id=_required_string(record, "service_id", context),
            endpoint=_required_string(record, "endpoint", context),
            protocol=_required_string(record, "protocol", context),
            service_model_id=_required_string(record, "service_model_id", context),
            auth=auth,
            supported_efforts=efforts,
        )
        bindings.append(binding)

    bindings.sort(key=lambda binding: binding.id)
    return BindingRegistry(tuple(bindings))


@dataclass(frozen=True)
class ChatOption:
    """A selectable binding ID, display information and ordered native efforts."""

    binding_id: str
    family_id: str
    family_name: str
    model_id: str
    model_name: str
    service_id: str
    service_name: str
    supported_efforts: tuple[str, ...] = ()


class Gateway:
    """Use one binding snapshot for the lifetime of this instance."""

    def __init__(self) -> None:
        self._bindings = load_binding_registry()

    def list_chat_options(self) -> tuple[ChatOption, ...]:
        """List supported, fully resolved Chat bindings offline in binding ID order."""
        models = load_registry()
        services = load_service_registry()
        families = {family.id: family for family in models.list_families()}
        options = []
        for binding in self._bindings.list_bindings():
            if binding.protocol != _CHAT_COMPLETIONS_PROTOCOL:
                continue
            model = models.get_model(binding.model_id)
            service = services.get_service(binding.service_id)
            if model is None or service is None:
                continue
            family = families.get(model.family_id)
            if family is None:
                continue
            options.append(
                ChatOption(
                    binding_id=binding.id,
                    family_id=family.id,
                    family_name=family.name,
                    model_id=model.id,
                    model_name=model.name,
                    service_id=service.id,
                    service_name=service.name,
                    supported_efforts=binding.supported_efforts,
                )
            )
        return tuple(options)

    def chat(
        self,
        binding_id: str,
        messages: list[dict[str, str]],
        *,
        effort: str | None = None,
    ) -> "ChatResponse":
        """Call one binding with an optional native effort for this request only."""
        binding = self._bindings.get_binding(binding_id)
        if binding is None:
            raise ValueError(f"Unknown binding ID {binding_id!r}")

        if binding.protocol == _CHAT_COMPLETIONS_PROTOCOL:
            from .adapters.openai_chat_completions import chat_completions

            if effort is None:
                return chat_completions(binding, messages)
            return chat_completions(binding, messages, effort=effort)

        raise ValueError(f"Unsupported protocol {binding.protocol!r} for binding {binding_id!r}")
