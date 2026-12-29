# Gateway model, service and binding registries

From the repository root with Python 3.10 or later, install the Gateway dependency.

```sh
python -m pip install -r daedalus/gateway/requirements.txt
```

Run any of the three Python examples from the same directory. The model, service and binding registries load independently, offline and without credentials. Each returns a read-only snapshot and lists records as a tuple in ascending ID order.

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

## Bindings

A [model binding](../../memory/design/integration/integration-overview.md#local-model-binding) describes one way to call a model through a service. Store one `.yaml` file per binding directly in [bindings/](./bindings/). The explicit `id` identifies the whole configuration and stays the same if you rename the file. We suggest `{model}-{service}[-{variant}]` as a naming convention. Several bindings can share a model and service if each has a unique ID.

```python
from daedalus.gateway import load_binding_registry

registry = load_binding_registry()
print(registry.list_bindings())
print(registry.get_binding("qwen3-1.7b-llama-cpp"))
```

`get_binding()` returns `None` for an unknown ID. All six fields in the [llama.cpp example](./bindings/qwen3-1.7b-llama-cpp.yaml) must be non-blank strings. The loader rejects duplicate YAML keys and duplicate binding IDs. It does not read the model or service registry, check protocol support or contact the endpoint.

The [PowerShell experiment](#local-inference-with-llamacpp) below used `qwen3-local` as the request's `model`. The binding stores that alias in `service_model_id`. The Chat Completions adapter and the L4 entry point for calling a model by binding ID are future work.

## Reloading

After editing the files, call the corresponding loader again to get a new snapshot. Existing snapshots stay unchanged. Pass a directory to `load_registry(path)`, `load_service_registry(path)` or `load_binding_registry(path)` to read a separate collection. Invalid registrations raise `ValueError` with the source location.

## Local inference with llama.cpp

**Requires PowerShell 7+** for the `-StatusCodeVariable` parameter of `Invoke-RestMethod`.

- **Windows / PowerShell — Verified** on Windows 11 x64, PowerShell 7.6.9 and llama.cpp `b13728` (Vulkan, `1.2.0-dev`, commit `3aac6b710`).
- **macOS — Pending verification**

This experiment calls the [llama.cpp HTTP server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) directly from PowerShell. Gateway currently provides offline registry lookups.

Install [llama.cpp with WinGet](https://github.com/ggml-org/llama.cpp/blob/master/docs/install.md) once, then open a new PowerShell window to pick up the updated PATH.

```powershell
winget show --id ggml.llamacpp --exact --source winget
winget install --id ggml.llamacpp --exact --source winget
```

**Terminal 1.** Start with port 9931 free and no existing llama service. The first run downloads [Qwen3-1.7B-Q8_0.gguf](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/blob/main/Qwen3-1.7B-Q8_0.gguf). Repeat the same `llama serve` command to reuse the cache.

```powershell
llama version
llama service status
llama serve -hf Qwen/Qwen3-1.7B-GGUF:Q8_0 --host 127.0.0.1 --port 9931 --alias qwen3-local --ctx-size 4096 --parallel 1
```

**Terminal 2.** Wait for the model-ready message in Terminal 1. The router can return `ok` from `/health` while the model is still loading. Check the loaded ID and quantization in `/v1/models`, then use the listed alias `qwen3-local` for both requests.

```powershell
$base = 'http://127.0.0.1:9931'
$alias = 'qwen3-local'
$health = Invoke-RestMethod "$base/health" -TimeoutSec 5
$target = (Invoke-RestMethod "$base/v1/models" -TimeoutSec 10).data |
    Where-Object { $_.aliases -contains $alias }
$target | Select-Object id, aliases
if ($health.status -ne 'ok' -or $target.status.value -ne 'loaded' -or
    $target.id -ne 'Qwen/Qwen3-1.7B-GGUF:Q8_0' -or $target.meta.ftype -ne 'Q8_0') {
    throw 'Expected Qwen3-1.7B Q8_0 to be ready'
}

$questions = @(
    'What is 17 plus 25? Reply with the number only. /no_think'
    '中国的首都是哪个城市？只回答城市名。 /no_think'
)
foreach ($question in $questions) {
    $body = @{
        model = $alias
        messages = @(@{ role = 'user'; content = $question })
        stream = $false
        temperature = 0
    } | ConvertTo-Json -Depth 5
    $result = Invoke-RestMethod -Method Post -Uri "$base/v1/chat/completions" `
        -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) `
        -TimeoutSec 180 -StatusCodeVariable code -ErrorAction Stop
    $answer = $result.choices[0].message.content
    if ([string]::IsNullOrWhiteSpace($answer)) { throw 'No final answer received' }
    "HTTP $code $($answer.Trim())"
}
```

Both requests returned HTTP 200 with non-empty final answers. The arithmetic answer was correct (`42`), and the UTF-8 Chinese question returned the correct city (`北京`). Both results repeated after restarting from the cache.

**Stop.** This build keeps a background service after Ctrl+C releases the model. In Terminal 2, stop the service only if you started it for this run and it is still dedicated to this experiment.

```powershell
llama service status
llama service stop
llama service status
```

The final status should be `service is not running`.
