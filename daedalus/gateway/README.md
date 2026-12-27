# Gateway model and service registries

From the repository root with Python 3.10 or later, install the Gateway dependency.

```sh
python -m pip install -r daedalus/gateway/requirements.txt
```

Run either example from the same directory. Each loads its own read-only snapshot offline, without credentials. Both registries return tuples of records in ascending ID order when listing entries.

## Models

The model registry reads [model registrations](../../memory/design/integration/integration-overview.md#model-registration) from [models/](./models/).

```python
from daedalus.gateway import load_registry

registry = load_registry()
for family in registry.list_families():
    print(f"{family.name} ({family.id})")
    for model in registry.list_models(family.id):
        print(f"  {model.name} ({model.id})")

print(registry.get_model("qwen/qwen3-1.7b"))
```

Call `list_models()` for all models. An unknown family ID returns an empty tuple and `get_model()` returns `None` for an unknown model ID.

## Services

The service registry reads [service registrations](../../memory/design/integration/integration-overview.md#service-registration) from [services/](./services/). Each record identifies a service and who operates it. Lookup does not check availability.

```python
from daedalus.gateway import load_service_registry

registry = load_service_registry()
for service in registry.list_services():
    print(f"{service.name} ({service.id})")

print(registry.get_service("llama-cpp"))
```

`get_service()` returns `None` for an unknown service ID.

## Reloading

After adding or editing a `.yaml` file, call the corresponding loader again. Pass a directory to `load_registry(path)` or `load_service_registry(path)` to read a separate collection. Invalid registrations raise `ValueError` with the source location.
