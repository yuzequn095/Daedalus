# Gateway model registry

From the repository root with Python 3.10 or later, install the Gateway dependency.

```sh
python -m pip install -r daedalus/gateway/requirements.txt
```

Run this example offline from the same directory. It reads the local [model registrations](../../memory/design/integration/integration-overview.md#model-registration) without credentials.

```python
from daedalus.gateway import load_registry

registry = load_registry()
for family in registry.list_families():
    print(f"{family.name} ({family.id})")
    for model in registry.list_models(family.id):
        print(f"  {model.name} ({model.id})")

print(registry.get_model("qwen/qwen3-1.7b"))
```

Lists are returned as tuples in ascending ID order. Call `list_models()` for all models. An unknown family ID returns an empty tuple and `get_model()` returns `None` for an unknown model ID.

Add or edit a `.yaml` file under [models/](./models/) and call `load_registry()` again to get a new snapshot. Pass a directory to `load_registry(path)` to read a separate collection. Invalid registrations raise `ValueError` with the source location.
