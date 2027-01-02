# Gateway registries and model access

Use [`Gateway.list_chat_options`](#offline-chat-options) to discover direct Chat options and [`Gateway.chat`](#gateway-chat-by-binding-id) to call a model by binding ID. You can also inspect registrations offline or [call the L3 adapter directly](#python-chat-completions-adapter).

From the repository root with Python 3.10 or later, install the Gateway dependencies. The registries use PyYAML. Only the [Chat Completions adapter](#python-chat-completions-adapter) imports HTTPX.

```sh
python -m pip install -r daedalus/gateway/requirements.txt
```

Run the examples below from the same directory. The model, service and binding registries load independently, offline and without credentials. Each returns a read-only snapshot and lists records as a tuple in ascending ID order.

## Offline Chat options

Run this free, offline example from the repository root. It needs no key or model server. The query reads registrations locally without importing HTTPX or contacting a service.

```python
from daedalus.gateway import ChatOption, Gateway

gateway = Gateway()
options: tuple[ChatOption, ...] = gateway.list_chat_options()
for option in options:
    print(option.binding_id, option.supported_efforts)
```

The current registrations yield six options. The first five OpenRouter models share one managed service.

| Model | Binding ID | OpenRouter API model ID | Native efforts in display order |
|---|---|---|---|
| DeepSeek V4.1 Flash 1214 | `deepseek-v4.1-flash-1214-openrouter` | `deepseek/deepseek-v4.1-flash-1214` | `none`, `low`, `high`, `max` |
| MiniMax M4 | `minimax-m4-openrouter` | `minimax/minimax-m4` | `low`, `medium`, `high`, `xhigh`, `max` |
| Kimi K3.1 Pro | `kimi-k3.1-pro-openrouter` | `moonshotai/kimi-k3.1-pro` | `none`, `low`, `high`, `max` |
| GLM-5.4 | `glm-5.4-openrouter` | `z-ai/glm-5.4` | `low`, `high`, `max` |
| Qwen4-35B-A3B | `qwen4-35b-a3b-openrouter` | `qwen/qwen4-35b-a3b` | `none`, `low`, `high`, `xhigh` |

Each frozen `ChatOption` keeps its seven non-blank string fields and appends `supported_efforts: tuple[str, ...] = ()`. Existing seven-argument constructors still work. The remaining option, local llama.cpp, offers no effort selection.

```python
ChatOption(
    binding_id="qwen3-1.7b-llama-cpp",
    family_id="qwen/qwen3",
    family_name="Qwen3",
    model_id="qwen/qwen3-1.7b",
    model_name="Qwen3-1.7B",
    service_id="llama-cpp",
    service_name="llama.cpp",
    supported_efforts=(),
)
```

The result contains one entry per binding in ascending `binding_id` order, even when bindings share a model and declare different efforts. The query skips unsupported protocols and missing model, family or service references. Only `openai-chat-completions` is supported today. Valid registries with no matches yield `()`. Invalid YAML, duplicate IDs and missing registry directories still raise `ValueError`. Bearer bindings appear even without credentials. Discovery gives no guarantee of connectivity, authorization or account balance.

For the Nebula bridge, map `list(getattr(option, "supported_efforts", ()))` to `supportedEfforts`. Preserve the declared order. This yields an empty array for an older Gateway. A bridge that reads only the original seven fields can still list options but cannot advertise efforts.

Display the names and keep the user's selected `binding_id` exactly as returned. Treat all IDs as opaque. The option omits the endpoint, protocol, service model ID, secrets and local paths. Send the conversation in order on the same Gateway instance with the selected binding ID and [optional effort](#chat-effort). Gateway never chooses a default binding or substitutes another one. See [one potentially billable request](#one-openrouter-request) for a separate example.

## Chat effort

Both `gateway.chat(binding_id, messages, *, effort=None)` and `chat_completions(binding, messages, *, effort=None)` accept a keyword-only override for one request. Existing two-argument calls and the `ChatResponse(content, finish_reason)` result are unchanged.

| Client choice | Bridge request | Python call | OpenRouter payload |
|---|---|---|---|
| Choosing, unconfirmed | No send | No call | No request |
| Default | Omit `effort` | `gateway.chat(binding_id, messages)` | Omit `reasoning` |
| None (disable reasoning) | `"effort": "none"` | `gateway.chat(binding_id, messages, effort="none")` | `"reasoning": {"effort": "none"}` |
| High | `"effort": "high"` | `gateway.chat(binding_id, messages, effort="high")` | `"reasoning": {"effort": "high"}` |
| No declared choices | Omit `effort` | `gateway.chat(binding_id, messages)` | Omit `reasoning` |

Python `None` also leaves the service in control. The string `"none"` explicitly disables reasoning and must appear in the selected binding's tuple. For example, DeepSeek allows it and MiniMax requires reasoning. Default is a client label. Never send `"default"`.

The adapter accepts an exact declared string or Python `None`. An unsupported value raises `ValueError("Unsupported effort for this binding")` before credential lookup or HTTP client creation. The adapter never substitutes a nearby level. Only an explicit valid value adds the nested `reasoning.effort` field. A later call without the keyword uses the service default again.

**Nebula contract.** When choices exist, the client must wait for explicit confirmation of Default or a native value before sending. Changing the selection sends nothing. After a deliberate model switch in the same chat, pass the full ordered history on the next send. Keep effort out of the messages. Client controls and end-to-end verification are separate work.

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

### Declaring effort options

Add an ordered YAML list to the binding, for example the [DeepSeek declaration](./bindings/deepseek-v4.1-flash-1214-openrouter.yaml).

```yaml
supported_efforts: ["none", "low", "high", "max"]
```

Omitting the field or supplying `[]` gives an empty tuple. The loader preserves order and spelling. It rejects null, non-lists, non-string entries, empty values, leading or trailing whitespace, exact duplicates and the reserved word `default` in any case.

When maintaining OpenRouter registrations, match `service_model_id` to the exact `data[].id` in the [public catalog](https://openrouter.ai/api/v1/models). Check [`reasoning.supported_efforts` and `reasoning.mandatory`](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens) together. Record confirmed levels from low to high. Include `"none"` only when the service allows disabling reasoning. A generic reasoning capability does not establish which values work. Gateway uses the local snapshot without a catalog lookup.

## Authentication

Both `Gateway.chat` and [direct L3 calls](#python-chat-completions-adapter) use the same adapter. The binding selects the mode.

| Binding | Behavior on send |
|---|---|
| `auth: none` or omitted | Skip credential lookup and send no Authorization header. The registered Qwen3-1.7B binding uses this mode over loopback HTTP. |
| `auth: bearer` | Read the selected service's API key, verify the final HTTPS destination and set the Bearer header on that request only. A failed local check stops the call. |

### Set up OpenRouter on Windows

All five OpenRouter bindings use `service_id: openrouter` and share one private entry. Only Bearer calls read `%USERPROFILE%\.daedalus\credentials.yaml` (`~/.daedalus/credentials.yaml`). Gateway never creates or edits it.

1. Open [OpenRouter API Keys](https://openrouter.ai/settings/keys), choose **Create Key**, name a regular inference key and consider a small [credit limit](https://openrouter.ai/docs/api_reference/authentication). Copy the key when it appears. Keep it out of shell commands and history, chat, Git, URLs, logs and bug reports.
2. Run this block in PowerShell. It opens the exact filename in Notepad and creates an empty file only if it is missing. An existing file keeps its contents.

```powershell
$dir = Join-Path -Path $HOME -ChildPath '.daedalus'
New-Item -ItemType Directory -Path $dir -Force -ErrorAction Stop | Out-Null
$file = Join-Path -Path $dir -ChildPath 'credentials.yaml'
if (-not (Test-Path -LiteralPath $file)) {
    New-Item -ItemType File -Path $file -ErrorAction Stop | Out-Null
}
notepad.exe $file
```

3. Before saving any key, check **Properties → Security** for the folder and file. Limit plaintext access to your own Windows account. Keep both outside repositories and synced folders.
4. In Notepad, add the following top-level entry once. If `openrouter` already exists, edit that entry in place. Keep other services intact. Replace only the invalid placeholder between the quotes with the key, without a `Bearer` prefix, spaces or line breaks.

```yaml
openrouter:
  api_key: "<YOUR_OPENROUTER_API_KEY>"
  trusted_origin: "https://openrouter.ai"
```

5. Save as UTF-8 using **Ctrl+S**. Check that the filename is `credentials.yaml` and has no extra `.txt` extension. Use spaces for indentation. The trusted origin is exactly `https://openrouter.ai`. The binding supplies `/api/v1` and the adapter appends `/chat/completions`. Neither path belongs in the private entry.

### Rotate a key

Create a new inference key on the [keys page](https://openrouter.ai/settings/keys). Reopen the same file with the PowerShell block above. Replace only the `api_key` value under `openrouter`, preserve `trusted_origin` and all other entries, then save. The next Bearer call reads the new key immediately. No restart or registration change is needed. Confirm the new key works before revoking the old one. Offline discovery cannot validate a key.

### Troubleshoot authentication

| Signal | What to check |
|---|---|
| Local `CredentialError` | No request was sent. Check the path, read access, UTF-8, YAML indentation, exact service ID, unique keys and token format. Avoid YAML merges. There is no environment or account fallback. |
| Origin mismatch | Verify the destination independently against the [provider's Chat Completions URL](https://openrouter.ai/docs/api/api-reference/chat/create-a-chat-completion). Never change `trusted_origin` just to silence an error. |
| HTTP 401 / 403 | Check for an invalid or revoked key (401), access restrictions or a policy block (403). |
| HTTP 402 | Check available credits and any applicable key or spending limits. |
| HTTP 429 | Check the rate limit and allow time for it to reset. |

Gateway compares the HTTPS scheme, hostname and effective port. Hostname case and an explicit default port of 443 make no difference. Bearer URLs cannot include user information, queries or fragments. TLS verification stays enabled. Bearer errors preserve the [HTTP status](https://openrouter.ai/docs/api_reference/errors-and-debugging) while omitting original headers and response bodies. The adapter rejects replies that echo the key and never follows redirects, retries or switches to anonymous access.

## One OpenRouter request

**This example can incur charges.** After [setting up a key](#set-up-openrouter-on-windows), run it from the repository root only when you intend to send a single new message. Check the [current prices](https://openrouter.ai/api/v1/models) first. Gateway and Nebula do not apply the temporary 4096-token limit used in the [integration experiment](../../memory/design/integration/integration-overview.md#first-five-openrouter-models).

```python
from daedalus.gateway import Gateway

gateway = Gateway()
if input("Type SEND for one potentially billable request: ") == "SEND":
    reply = gateway.chat(
        binding_id="deepseek-v4.1-flash-1214-openrouter",
        messages=[{"role": "user", "content": "Reply with only the ASCII text DAEDALUS_OK"}],
    )
    print(reply.content == "DAEDALUS_OK", reply.finish_reason)
```

The first value reports an exact marker match. A formatting difference can still leave a valid non-empty reply. A finish reason of `length` indicates truncation.

### Manual Nebula check

1. Point Nebula at this checkout and reopen the model picker to refresh the options. Check the five OpenRouter models and local Qwen3-1.7B.
2. Start a **new conversation** and select the intended family and model. Check the displayed name before sending any text.
3. If you intend to incur a charge, send one synthetic message without prior history. Confirm a non-empty final reply from the selected model and record any truncation. Stop on an error and note its category without copying sensitive details.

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
