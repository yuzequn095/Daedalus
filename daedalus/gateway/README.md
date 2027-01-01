# Gateway registries and model access

Use [`Gateway.list_chat_options`](#offline-chat-options) to discover direct Chat options and [`Gateway.chat`](#gateway-chat-by-binding-id) to call a model by binding ID. You can also inspect registrations offline or [call the L3 adapter directly](#python-chat-completions-adapter).

From the repository root with Python 3.10 or later, install the Gateway dependencies. The registries use PyYAML. Only the [Chat Completions adapter](#python-chat-completions-adapter) imports HTTPX.

```sh
python -m pip install -r daedalus/gateway/requirements.txt
```

Run the examples below from the same directory. The model, service and binding registries load independently, offline and without credentials. Each returns a read-only snapshot and lists records as a tuple in ascending ID order.

## Offline Chat options

Run this in Python without starting a model server. The query reads registrations locally. It never loads credentials, imports HTTPX or probes a service.

```python
from daedalus.gateway import ChatOption, Gateway

gateway = Gateway()
options: tuple[ChatOption, ...] = gateway.list_chat_options()
for option in options:
    print(option.binding_id, option.family_name, option.model_name, option.service_name)
```

Each frozen `ChatOption` has seven non-blank string fields. The current registration returns a one-item tuple containing this record.

```python
ChatOption(
    binding_id="qwen3-1.7b-llama-cpp",
    family_id="qwen/qwen3",
    family_name="Qwen3",
    model_id="qwen/qwen3-1.7b",
    model_name="Qwen3-1.7B",
    service_id="llama-cpp",
    service_name="llama.cpp",
)
```

The tuple contains one entry per binding in ascending `binding_id` order, even when bindings share a model. The query skips unsupported protocols and missing model, family or service references. Only `openai-chat-completions` is supported today. Valid registries with no matches yield `()`. Invalid YAML, duplicate IDs and missing registry directories still raise `ValueError`. Bearer bindings appear even without credentials. The seven fields omit authentication settings and give no guarantee of connectivity, authorization or account balance.

Display the names and keep the user's selected `binding_id` exactly as returned. Treat all IDs as opaque. The option omits the endpoint, protocol, service model ID, secrets and local paths. When the user sends a message, pass the selected ID and the full conversation in order to the same Gateway instance. This step requires a running service.

```python
reply = gateway.chat(binding_id=selected_binding_id, messages=messages)
print(reply.content, reply.finish_reason)
```

Gateway never chooses a default, substitutes another binding or changes the target on failure.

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

`get_binding()` returns `None` for an unknown ID. All six fields in the [llama.cpp example](./bindings/qwen3-1.7b-llama-cpp.yaml) must be non-blank strings. The optional `auth` field accepts exactly `none` or `bearer`. Omitting it in YAML or Python defaults to `none`. Null, blank or unknown modes are errors. The loader rejects duplicate YAML keys, duplicate binding IDs and credential settings such as `api_key`, `credential_ref` and `trusted_origin`. It does not read credentials or the other registries, check protocol support or contact the endpoint.

The local binding stores the llama.cpp alias `qwen3-local` in `service_model_id`. Pass the binding ID `qwen3-1.7b-llama-cpp` to Gateway. The adapter uses the alias in the request to llama.cpp.

## Authentication

Both `Gateway.chat` and [direct L3 calls](#python-chat-completions-adapter) use the same adapter. The binding selects the mode.

| Binding | Behavior on send |
|---|---|
| `auth: none` or omitted | Skip credential lookup and send no Authorization header. The registered Qwen3-1.7B binding uses this mode over loopback HTTP. |
| `auth: bearer` | Read the selected service's API key, verify the final HTTPS destination and set the Bearer header on that request only. A failed local check stops the call. |

**Private file.** Only Bearer calls read `~/.daedalus/credentials.yaml` (`%USERPROFILE%\.daedalus\credentials.yaml` on Windows). This UTF-8 YAML file holds plaintext keys. Limit file and directory access to the current user. Keep them outside version control and sync folders. Never paste keys into bindings, URLs, chat messages, logs or bug reports. Gateway never creates or edits the file.

**Example only.** A future binding with `service_id: openrouter` and `auth: bearer` would use this private entry. The placeholder is intentionally invalid. OpenRouter has no registration here. We tested Bearer calls with temporary files and HTTPX MockTransport only.

```yaml
openrouter:
  api_key: "<YOUR_OPENROUTER_API_KEY>"
  trusted_origin: "https://openrouter.ai"
```

Choose the trusted origin independently from the public binding. Use an HTTPS hostname or IP address and an optional port, with at most a trailing slash. Use ASCII domain names and brackets around IPv6 addresses. The request may add an API path. The scheme, hostname and effective port must match. Hostname case and an explicit default port of 443 make no difference. Bearer URLs cannot include credentials, queries or fragments. TLS verification stays enabled and the adapter follows no redirects.

**Troubleshooting**

- For a local `CredentialError`, check file permissions, UTF-8, unique YAML keys and the exact `service_id`. Avoid YAML merges. Provide a single [Bearer token](https://www.rfc-editor.org/rfc/rfc6750#section-2.1) without a prefix or whitespace. For an origin mismatch, verify the provider's destination independently before changing either file.
- For HTTP 401 or 403, check the provider's key and account permissions. These are remote responses. Bearer errors preserve the HTTP status without passing the original headers or response body to the caller. The adapter rejects replies that echo the key and never retries or falls back to anonymous access.
- Each Bearer call rereads the file, so a rotated key takes effect on the next call. Models sharing a service use the same entry. There is no environment variable or default account fallback.

## Reloading

After editing the files, call the corresponding loader again to get a new snapshot. Existing snapshots stay unchanged. Pass a directory to `load_registry(path)`, `load_service_registry(path)` or `load_binding_registry(path)` to read a separate collection. Invalid registrations raise `ValueError` with the source location.

Each `Gateway()` loads the default binding registry once, offline, without importing HTTPX. Both methods reuse this snapshot. Create a new instance to pick up binding edits. Each `list_chat_options()` call reads the current model and service registrations to resolve IDs and names. Construction and direct `chat()` calls need neither registry.

## Local inference with llama.cpp

Start the [llama.cpp HTTP server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) once and check that the model is ready. Choose [direct PowerShell requests](#direct-powershell-requests), the [L3 adapter](#python-chat-completions-adapter) or [L4 Gateway chat](#gateway-chat-by-binding-id). Each example sends the same two questions independently.

- **Windows / PowerShell — Verified** on Windows 11 x64, PowerShell 7.6.9 and llama.cpp `b13728` (Vulkan, `1.2.0-dev`, commit `3aac6b710`).
- **Windows / Python — Verified** for both L3 and L4 with Python 3.10.11, HTTPX 0.29.0 and the same llama.cpp build using the cached Qwen3-1.7B Q8_0 weights.
- **macOS — Pending verification** for all three paths.

### Start and verify the local server

**Requires PowerShell 7+** for the `-StatusCodeVariable` parameter of `Invoke-RestMethod` in the direct requests.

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

**Terminal 2.** Wait for the model-ready message in Terminal 1. The router can return `ok` from `/health` while the model is still loading. Check the loaded ID, quantization and alias in `/v1/models` before using any of the three paths.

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
```

### Direct PowerShell requests

Continue in Terminal 2 with the same `$base` and `$alias`. This path calls llama.cpp directly and sets `temperature = 0`.

```powershell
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

### Python Chat Completions adapter

With the verified server still running and the Gateway dependencies installed, start `python -X utf8` from the repository root. Paste the following example and finish the loop with a blank line.

```python
from daedalus.gateway import load_binding_registry
from daedalus.gateway.adapters.openai_chat_completions import chat_completions

binding = load_binding_registry().get_binding("qwen3-1.7b-llama-cpp")
if binding is None:
    raise RuntimeError("Missing local Qwen3 binding")

for question in (
    "What is 17 plus 25? Reply with the number only. /no_think",
    "中国的首都是哪个城市？只回答城市名。 /no_think",
):
    reply = chat_completions(binding, [{"role": "user", "content": question}])
    print(repr(reply.content), repr(reply.finish_reason))
```

The adapter checks for `openai-chat-completions` and sends one synchronous POST per call. With this binding the URL is `http://127.0.0.1:9931/v1/chat/completions` and the request's `model` is `qwen3-local`. The other two fields are the original `messages` and `stream: false`. Each question starts a fresh conversation. The prompts supply `/no_think` and llama.cpp supplies its default sampling settings.

The immutable `ChatResponse` preserves the first choice's final text in `content`. Its `finish_reason` is `None` when absent or null. A reason of `length` indicates truncation and the response keeps the partial text. Missing or blank final text raises `ValueError`, even if the server returned reasoning.

HTTPX allows 180 seconds to wait for the next chunk of response data and 5 seconds each for connection, write and pool timeouts. Transport errors and unsuccessful HTTP statuses raise exceptions without retries.

Both Windows calls returned non-empty final text that matched the expected answers exactly.

| Question | HTTP | `repr(reply.content)` | `repr(reply.finish_reason)` |
|---|---|---|---|
| 17 plus 25 | 200 | `'42'` | `'stop'` |
| Capital of China, asked in Chinese | 200 | `'北京'` | `'stop'` |

### Gateway chat by binding ID

With the [local server ready](#start-and-verify-the-local-server), run `python -X utf8` from the repository root. This L4 example uses one Gateway instance for two independent calls. Gateway runs in the caller's Python process and opens no listening port.

```python
from daedalus.gateway import Gateway

gateway = Gateway()

for question in (
    "What is 17 plus 25? Reply with the number only. /no_think",
    "中国的首都是哪个城市？只回答城市名。 /no_think",
):
    reply = gateway.chat(
        binding_id="qwen3-1.7b-llama-cpp",
        messages=[{"role": "user", "content": question}],
    )
    print(repr(reply.content), repr(reply.finish_reason))
```

`chat()` looks up the exact ID in the [instance's snapshot](#reloading) and calls the adapter for the binding's protocol once. Only `openai-chat-completions` is supported. The caller supplies the full message list for each call. Gateway keeps no conversation history and returns the adapter's original `ChatResponse`, including its `content` and `finish_reason`.

An unknown binding ID or unsupported protocol raises `ValueError` naming the ID or protocol before the adapter runs. Gateway propagates adapter errors without retrying or selecting another binding.

The Windows L4 run used the server's default sampling settings. Both calls completed successfully. The answers matched exactly.

| Question | `repr(reply.content)` | `repr(reply.finish_reason)` | Expected answer matched |
|---|---|---|---|
| 17 plus 25 | `'42'` | `'stop'` | Yes |
| Capital of China, asked in Chinese | `'北京'` | `'stop'` | Yes |

### Stop the local server

If you used the Python interpreter, run `exit()` to return to PowerShell.

**Stop.** This build keeps a background service after Ctrl+C releases the model. In Terminal 2, stop the service only if you started it for this run and it is still dedicated to this experiment.

```powershell
llama service status
llama service stop
llama service status
```

The final status should be `service is not running`.
