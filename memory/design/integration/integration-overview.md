# Model & Agent Integration

## Research Objective

Daedalus aims to support both direct model calls and tasks delegated to agents. We want to use existing agents and experiment with our own execution loops. Our initial focus is on large language models (LLMs).

## Integration Map

Both examples use the same [Project Memory](../memory/memory-overview.md#memory-lifecycle) task.

> Which memory activities will Daedalus study first, and where is that recorded?

Read down either column to follow a path from model to result. Read across a row to compare one concept. The numbers help us refer to choices in discussion. Runtime order can vary.

| Concept | What it means | A · Direct model call | B · Delegated agent task |
|---|---|---|---|
| 01 Model type and identity | What kind of model does the work, and who developed it? | LLM · Anthropic [Claude Sonnet 4.6](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-4-6.html) | LLM · OpenAI [gpt-oss-20b](https://openai.com/index/introducing-gpt-oss/) |
| 02 Weight access | Can the operator obtain the model weights? | Closed weights | Open weights under Apache 2.0 |
| 03 Inference | What runs the model weights? | Bedrock manages the inference engine | We run [vLLM](https://developers.openai.com/cookbook/articles/gpt-oss/run-vllm) |
| 04 Deployment | Where do inference and task execution run? | AWS runs inference. The caller runs locally. | A self-hosted GPU server runs inference. Codex runs locally. |
| 05 Service provider | Who supplies the model endpoint? | Amazon Bedrock | We operate the endpoint |
| 06 Model API | How does the model client request inference? | Bedrock Converse | Responses API served by vLLM |
| 07 Authentication | How does the client authenticate to that endpoint? | [AWS credentials](https://docs.aws.amazon.com/sdkref/latest/guide/standardized-credentials.html) | An API key configured for the model endpoint |
| 08 Execution control | Who selects context and decides what to do next? | Daedalus supplies the relevant excerpt and calls once | Codex finds the document using read-only tools and decides when to answer |
| 09 Caller interface | What does Daedalus invoke directly? | An AWS SDK method | The Codex CLI via [`codex exec --json`](https://developers.openai.com/codex/noninteractive/) |
| 10 Observable results | What can the caller inspect afterward? | The response and reported usage | The answer and emitted events, including tool activity |

These examples illustrate possible configurations. We have yet to test either path in Daedalus. Path B depends on [Codex and vLLM](https://docs.vllm.ai/en/latest/serving/integrations/codex/) supporting the required tool calls with the chosen model.

## Using the Map

- **Change the model.** [gpt-oss-20b on Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-oss-20b.html) changes rows 01 and 02 in A while keeping the provider and Converse API in rows 05 and 06.
- **Change the client.** Calling [Converse through the AWS CLI](https://docs.aws.amazon.com/cli/latest/reference/bedrock-runtime/converse.html) changes row 09 in A. Daedalus still controls the task in row 08.

## Gateway Architecture

**Gateway** provides an in-process Python entry point for direct model calls. The design keeps [direct model calls and agent sessions independent](../../decisions/entries/DEC-gateway-access.yaml). Agent access is still planned.

Read upward to see what each layer makes available. Solid arrows show implemented paths. Dotted arrows show proposals. Earlier Windows trials verified Qwen3-1.7B through llama.cpp, the Chat Completions adapter and `Gateway.chat`. The user also reported a successful conversation through Nebula's earlier bridge. The [first five OpenRouter models](#first-five-openrouter-models) passed discovery and simulated sends. Their shared credential now passes local checks. Live OpenRouter inference remains unverified.

```mermaid
flowchart BT
    subgraph L1["L1 · Model"]
        Closed["Closed weights"]
        Open["Open weights"]
    end
    subgraph L2["L2 · Serving"]
        Managed["Managed services (OpenRouter)"]
        Self["Self-hosted services (llama.cpp)"]
    end
    subgraph L3["L3 · Integration"]
        Models["Model bindings with auth mode"]
        Keys["Private service key and trusted origin"]
        API["Model API adapters"]
        Agents["Agent adapters"]
    end
    subgraph L4["L4 · Access"]
        Direct["Chat by binding ID"]
        Options["Offline Chat options (L1 and L2 names)"]
        Session["Agent access"]
        G["Gateway"]
    end
    Closed -.-> Managed
    Open -.-> Managed
    Open --> Self
    Managed --> Models
    Self --> Models
    Models --> API
    Keys -->|Bearer only| API
    API --> Direct
    Models --> Options
    Options --> G
    External["External agents"] -.-> Agents
    Agents -.-> Session
    Direct --> G
    Session -.-> G
    G --> B["Python bridge"] --> N["Nebula (dynamic selection)"]
    G --> E["Python experiments"]
```

### L1 · Model

**Which model is it?** Identify the developer, family, version and native capabilities (rows 01–02). Claude Sonnet 4.6 has closed weights. Qwen3-1.7B has open weights. A custom model we train or adapt can stay private or be released with open weights.

#### Model registration

A **Model Family** groups related models. A **Model** is an individual member that callers can reference by its own ID. L1 stores [one YAML file per family](../../decisions/entries/DEC-model-registration.yaml) under the model developer's directory. The Qwen3 family lives in `daedalus/gateway/models/qwen/qwen3.yaml`.

```yaml
id: qwen/qwen3
name: Qwen3
models:
  - id: qwen/qwen3-1.7b
    name: Qwen3-1.7B
```

[Qwen3-1.7B-GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) is a distribution of Qwen3-1.7B and shares its registration.

To add a family, create a YAML file under its developer's directory. To add a model, append its `id` and `name` to that family's `models` list. Reload the registry after editing. Paths organize files. Keep each explicit `id` stable when moving a file or changing a display name.

The developer identifies the model's origin. L1 records identities locally. L3 bindings refer to models by ID. Local registration does not guarantee that a service is available.

### L2 · Serving

**Who runs inference, and where?** A managed service can be a first-party API from the model developer or a third-party platform such as Amazon Bedrock (rows 03–05). For self-hosting, we can run llama.cpp on a laptop or vLLM on a GPU server. One model can be available through several services.

#### Service registration

L2 [registers service types](../../decisions/entries/DEC-service-registration.yaml) so callers can list the inference services Gateway recognizes. Registration does not indicate whether a service is running or reachable.

| Approach | What one record represents | Trade-off |
|---|---|---|
| A · Service Type (current) | One definition of llama.cpp shared by a laptop and a GPU server. | Avoids repeated service details but cannot distinguish deployments. |
| B · Service Instance (open for discussion) | One deployment, with separate llama.cpp records for the laptop and the GPU server. | Revisit when callers need to select or manage deployments. An endpoint is one possible field. Instance fields and ownership remain open. |

Each service has an explicit `id` and a display `name`. The `type` field describes only who operates the service. An external provider runs a `managed` service such as Amazon Bedrock or the OpenAI API. We run a `self-hosted` service such as llama.cpp or vLLM, locally or remotely.

Store one YAML file per service type under `daedalus/gateway/services/` and reload the registry after adding or editing a file. For example, `llama-cpp.yaml` registers llama.cpp.

```yaml
id: llama-cpp
name: llama.cpp
type: self-hosted
```

L1 registers models and L2 registers services independently. Matching a model to a service belongs to L3.

### L3 · Integration

**How can Daedalus reach a specific deployment or agent?** L3 connects a service configuration to the protocol used by the caller (rows 06 and 09). The Chat Completions adapter handles both anonymous and Bearer calls (row 07). Only the anonymous local path has run against a live service.

- Callers can independently load the L1 model registry, L2 service registry and L3 binding registry.
- An L3 **Binding** describes one way to reach a model through a service. Callers can [list bindings and look one up by ID offline](../../../daedalus/gateway/README.md#bindings).
- A [model adapter](../../decisions/entries/DEC-model-adapter.yaml) translates messages and results for one protocol. A direct L3 caller chooses the adapter explicitly. At L4, Gateway selects it from the binding's protocol. The first implementation supports synchronous, non-streaming text calls over Chat Completions.
- Future agent adapters could exchange session messages through the Agent Client Protocol (ACP) or an agent's native interface.

These two possible bindings for the same model would need different adapters. Neither path has been tested here.

```mermaid
flowchart LR
    M["gpt-oss-20b"] --> B["Amazon Bedrock"]
    M --> V["Self-hosted vLLM"]
    B --> C["Converse"]
    V --> R["Responses"]
```

#### Local model binding

Each binding combines six connection and model settings with an optional list of [native efforts](#reasoning-effort). The caller selects the configuration by ID.

**Binding = Model + Service + Endpoint + Protocol + Service Model ID + Authentication Mode + Supported Efforts**

Store one YAML file per Binding directly in `daedalus/gateway/bindings/`. The [Qwen3-1.7B binding](../../../daedalus/gateway/bindings/qwen3-1.7b-llama-cpp.yaml) records the configuration used in the [verified PowerShell request to llama.cpp](../../../daedalus/gateway/README.md#local-inference-with-llamacpp).

```yaml
id: qwen3-1.7b-llama-cpp
model_id: qwen/qwen3-1.7b
service_id: llama-cpp
endpoint: http://127.0.0.1:9931/v1
protocol: openai-chat-completions
service_model_id: qwen3-local
```

The explicit `id` must be unique. We suggest `{model}-{service}[-{variant}]` for readability. The loader treats IDs as opaque strings and ignores filenames when identifying bindings. Two bindings can share `model_id` and `service_id` and use different endpoints or aliases.

Here, `model_id` refers to the L1 model and `service_id` to the L2 service. The binding registry checks only the structure of each binding, including the supported authentication modes. It stores the IDs and `protocol` as strings without checking either registry or adapter support. Looking up a binding needs no credentials or network access.

**Where to declare authentication.** The [L3 binding](../../decisions/entries/DEC-binding-auth.yaml) accepts `auth: none` or `auth: bearer`. Omission in YAML or Python keeps existing bindings anonymous, including the example above. Invalid modes fail before dispatch. Missing credentials on a Bearer call mean configuration is incomplete and cannot authorize an anonymous fallback.

Declaring authentication on the L2 service type would force all deployments to share the same policy. A loopback server can allow anonymous requests while a remote deployment of the same software requires a key. Keeping the choice on each binding can repeat an endpoint and mode across models. Revisit a shared Connection or [Service Instance](#service-registration) record if that duplication becomes hard to maintain.

#### Credentials and authentication

**Storage.** Gateway reads API keys from [a dedicated user directory](../../decisions/entries/DEC-credential-storage.yaml).

| Storage option | Benefit | Cost |
|---|---|---|
| Environment variables | No application file to manage | A desktop process may inherit a different environment from the terminal. |
| A · Single file in the user's home directory | One simple path | General settings would have to share the secret file or add more files at the top level. |
| **B · Dedicated user directory** | One predictable location with separate permissions for secrets and future settings | The user must protect a plaintext file. |
| System credential manager | Can use OS protection for secrets | Requires platform-specific integration. Revisit if plaintext storage is unacceptable. |

The only file is `~/.daedalus/credentials.yaml` (`%USERPROFILE%\.daedalus\credentials.yaml` on Windows). Gateway uses PyYAML to read UTF-8, rejects duplicate keys and merges, and never writes this file. Introduce `config.yaml` only when there are general settings to store. Restrict plaintext access to the owning user. Keep the file out of version control and synced folders. Keep keys out of clients and logs.

The five registered OpenRouter bindings share one [private entry](../../../daedalus/gateway/README.md#authentication). The placeholder below is intentionally invalid.

```yaml
openrouter:
  api_key: "<YOUR_OPENROUTER_API_KEY>"
  trusted_origin: "https://openrouter.ai"
```

**Association.** With [option A, lookup by service ID](../../decisions/entries/DEC-service-credentials.yaml), Gateway matches the binding's exact `service_id` to one private entry. Models on that service share a key. Public bindings contain no secrets. Option B would add a `credential_ref` to maintain per binding. Revisit it when one service needs multiple accounts.

**Ownership and timing.** The [adapter resolves credentials at send time](../../decisions/entries/DEC-credential-resolution.yaml). It constructs the final HTTPX URL and passes its serialized value and the service ID to [`credentials.py`](../../../daedalus/gateway/credentials.py). Reading the file on every Bearer call costs a local read but allows immediate key rotation. Resolving in L4 would leave direct L3 callers responsible for secrets. An internal Gateway module keeps file parsing and trust checks reusable across adapters. Consider extracting it if another subsystem needs the same policy.

**Destination.** We chose [B, a private trusted origin per service](../../decisions/entries/DEC-credential-origin.yaml). Trusting an endpoint from the public binding itself would let a registration edit redirect a key. A provider allowlist in code (A) would require code changes for new services. Revisit central policy if operators need to control multiple approved origins for a service.

The module compares the [scheme, host and effective port](https://www.rfc-editor.org/rfc/rfc6454#section-4). Only HTTPS qualifies. Hostname case and an explicit port 443 make no difference. The private origin permits only an optional root slash. The request may include an API path. Ambiguous authorities, user information, queries and fragments fail the check. Only a match releases the selected key. The adapter sends it in one [Bearer header](https://www.rfc-editor.org/rfc/rfc6750#section-2.1) to that same URL, with TLS verification and no redirects.

**Failures.** Invalid credentials or an untrusted destination raise `CredentialError` before any request. Errors omit private YAML and sensitive URL details. Remote 401 and 403 errors retain their HTTP status while dropping the request headers and response body. The adapter rejects replies that echo the key. It does not retry or switch authentication modes. Bedrock's AWS SDK credential chain and Codex's own login remain separate plans.

#### Chat Completions adapter

For direct L3 access, the caller looks up a binding and passes it to [`chat_completions(binding, messages)`](../../../daedalus/gateway/adapters/openai_chat_completions.py). The function checks `binding.protocol` for `openai-chat-completions` before making a request. It needs no model or service registry. The OpenRouter and llama.cpp bindings share this adapter. Only local llama.cpp with Qwen3-1.7B on Windows has completed a live call so far.

The adapter uses HTTPX to send one POST to the binding's endpoint with `/chat/completions` appended. The anonymous example skips the credentials module, keeps the `/v1` prefix and uses the alias `qwen3-local` from `service_model_id` as the request's `model`. The caller supplies all `messages` in order. The adapter sets `stream` to `false` and retains no conversation history. Only bindings with [declared efforts](#reasoning-effort) opt into the `reasoning.effort` extension. Revisit protocol mapping when a deployment needs a different wire format.

The immutable `ChatResponse` contains the final text from `choices[0].message.content` and the same choice's `finish_reason`. A `length` result preserves the text generated before truncation. The adapter raises an error if the first choice lacks final text.

The [Python experiment](../../../daedalus/gateway/README.md#python-chat-completions-adapter) used the same two prompts as the [direct PowerShell requests](../../../daedalus/gateway/README.md#direct-powershell-requests). Python used the server's default sampling settings. PowerShell set `temperature = 0`. Both Python calls returned HTTP 200 with the expected answers (`42` and `北京`) and a finish reason of `stop`.

### L4 · Access

**What does the caller control?** The caller selects a binding and supplies the complete message list for each call. [`Gateway.chat(binding_id, messages, *, effort=None)`](../../../daedalus/gateway/README.md#chat-effort) looks up that exact ID and calls the L3 adapter for the binding's protocol once. It retains neither history nor an effort selection. The choice of configuration and the lifetime of the registry are independent decisions.

#### How callers select a configuration

| Approach | Caller supplies | Trade-off |
|---|---|---|
| **A · Binding ID (Preferred)** | `binding_id` | Selects exactly one configuration even when several bindings share a model and service. The caller must know the ID. |
| B · Model ID | `model_id` | Gateway could choose a deployment. Multiple bindings would require a selection policy. |
| C · Model + Service | `model_id` and `service_id` | The caller chooses a service. Gateway would still need to resolve differences in endpoints or aliases. |

For example, `qwen3-1.7b-llama-cpp` uses `http://127.0.0.1:9931/v1` and the alias `qwen3-local`. A second, hypothetical binding `qwen3-1.7b-llama-cpp-lab` could use `https://lab.example.invalid/v1` and `qwen3-lab`. Both would refer to `qwen/qwen3-1.7b` and `llama-cpp`. Only the first is registered.

An [explicit binding ID](../../decisions/entries/DEC-gateway-binding-selection.yaml) removes this ambiguity. Revisit B when Gateway needs to select deployments automatically, or C when callers need to specify a model and a service together.

#### How callers use Gateway

| Approach | Example | Trade-off |
|---|---|---|
| A · Function | `chat(binding_id, messages)` | A standalone function can reload on each call. This keeps the interface small but repeats file reads. |
| **B · Instance (Preferred)** | `gateway.chat(binding_id, messages)` | Each instance owns a stable snapshot. Its explicit lifetime keeps configuration management easy to follow and extend. Create a new instance after edits. |

`Gateway()` loads [one binding snapshot per instance](../../decisions/entries/DEC-gateway-binding-snapshot.yaml) offline. Direct `chat()` calls reuse it without consulting L1 or L2. Revisit a standalone function if callers need the latest files on every call and repeated reads are acceptable.

An unknown ID or an unsupported protocol raises `ValueError` before dispatch. There is no default or fallback binding. The adapter retains responsibility for HTTPX, loopback proxy isolation, timeouts and response parsing. Its exceptions propagate to the caller.

**Response.** Gateway returns the adapter's existing `ChatResponse` directly. This preserves `content` and `finish_reason`, including `length` and `None`. Consider a separate public response type or wrapper when real adapters produce different result structures. Agent sessions may expose progress, tool activity, approval requests and cancellation, so their results can evolve independently.

**Transport.** Nebula's Python bridge imports Gateway in process. Gateway opens no listening port. The separate llama.cpp server handles inference.

#### Possible Nebula interactions

**Current Chat.** [Nebula PR #4](https://github.com/yuzequn095/Nebula/pull/4) replaced the fixed `modelId` mapping with dynamic selection. Nebula manages history and displays the names returned by Gateway. Its bridge validates the selected binding ID against the same instance it uses to send the ordered messages. The earlier Windows conversation reported by the user used the fixed mapping.

**Offline discovery in Gateway.** [`Gateway.list_chat_options()`](../../../daedalus/gateway/README.md#offline-chat-options) returns a tuple of [read-only options](../../decisions/entries/DEC-gateway-chat-options.yaml) in binding ID order. Each option contains a binding ID, the IDs and names of its family, model and service, and the ordered `supported_efforts` tuple from the binding snapshot. Daedalus remains the single source of registrations. A client can present choices without knowing endpoints, protocols or service-specific aliases.

Each query resolves the instance's binding snapshot against fresh L1 and L2 registrations by exact ID. It skips bindings with missing references or unsupported protocols, keeping one option per eligible binding even if several share a model. No matches yield `()`. Registry errors still propagate. The query neither reads credentials nor contacts services, so it cannot establish reachability, authorization or balance.

**Client boundary.** The existing bridge calls `gateway.chat(binding_id=selected_binding_id, messages=messages)` and preserves `content` and `finish_reason`. Nebula supplies no endpoint, request template or credential. Anonymous and Bearer bindings expose the same option fields. The bridge contract adds `supportedEfforts` as a string array in declaration order. A missing attribute on older Gateways means an empty array. L4 leaves credential lookup to the adapter.

**Open integration risks**

- Reassigning a stable binding ID to another target could send existing conversation history there after a reload. Origin checks protect the key, but they cannot confirm where the user intended to send history. Avoid reusing IDs for different targets while we consider how to require reselection.
- Nebula limits each option field to 256 characters. Gateway requires non-blank strings without a maximum. A registration can therefore pass Gateway checks and fail in Nebula. Agree on a shared limit or client behavior separately.
- At the integration review, distinguish local `CredentialError` from HTTP 401 and 403 in Nebula. The current bridge reports the former as a bridge failure and both remote statuses as service unavailability.
- Review context-limit reporting without exposing private responses. Nebula can classify 413 by status, but its checks for context errors on 400, 422 and 500 rely on body text that Bearer error redaction removes.

| Mode | Selection in Nebula | How the request runs |
|---|---|---|
| Chat | Model family → model → confirm effort if offered | The selected option identifies a binding. Gateway dispatches by protocol. Effort controls are separate client work. |
| Agent (planned) | Agent → model if selectable → optional effort | An agent session controls the provider and available models. Skip model selection for a fixed model. |

#### Reasoning effort

Chat can discover native choices offline. Agent options depend on the active session and remain planned.

| Source | Trade-off | Decision |
|---|---|---|
| A · Fixed L1 model property | Easy to share, but different ways to access the same model may expose different options. | Revisit only if support proves independent of access. |
| B · L3 Binding declaration | Available offline and specific to a service and protocol. Revisit runtime discovery if declarations frequently go stale. | [Chat](../../decisions/entries/DEC-chat-effort.yaml) uses the selected binding. |
| C · Runtime discovery | Reflects the active session but requires a live exchange and updates. | [Agent](../../decisions/entries/DEC-agent-effort.yaml) will read [session options](https://agentclientprotocol.com/protocol/session-config-options) and refresh them when the model changes. |

**Maintenance.** On 2027-01-01 we matched the five exact service model IDs against the [OpenRouter catalog](https://openrouter.ai/api/v1/models). The [reasoning metadata](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens) confirmed 20 choices across the five bindings. MiniMax and GLM require reasoning. DeepSeek, Kimi and Qwen4 allow `none`. We reversed each catalog list once for [low-to-high display](../../../daedalus/gateway/README.md#offline-chat-options). The loader preserves the order and spelling in YAML. Checking the catalog during maintenance keeps discovery and calls independent of catalog availability, at the cost of possible drift.

**One request.** Both [entry points](../../../daedalus/gateway/README.md#chat-effort) accept a keyword-only `effort`. Omission or Python `None` leaves out the entire `reasoning` object, so service defaults can change without a registration edit. The native string `"none"` requests reasoning off. The adapter validates an exact match against the selected binding before credential lookup or HTTP. An unsupported value raises `ValueError`. A valid override adds only `reasoning.effort` and never changes the messages or final response type.

**Nebula handoff.** For a binding with choices, the client must wait for explicit confirmation of a native value or the UI-only Default. A binding without choices keeps the original send flow. Selection alone sends nothing. When the user deliberately switches models within one chat, the next request carries the full ordered conversation. Effort stays outside history. Gateway callers can always omit the keyword. Client implementation and verification are separate.

| Alternative deferred | Reason |
|---|---|
| Automatically inherit the previous effort | A value may be unavailable or have a different meaning on the new binding. |
| Automatically reset to the service default | This would silently choose a reasoning policy for the user. |
| Use one shared effort scale | MiniMax offers `medium` and `xhigh`. DeepSeek offers neither. There is no verified nearest equivalent. |

**Offline verification.** HTTPX MockTransport received 20 explicit combinations and five service-default requests. A single Gateway handled High, Default, explicit `"none"` and Python `None` in sequence. Invalid selections stopped before credential lookup and HTTP client creation in both L3 and L4. The local bridge listed the original seven fields. [These checks](../../logs/2027/logs-2027-01.md#native-chat-effort) leave client selection and live service behavior unverified.

### Execution paths and control

Here the arrows follow a request. Solid arrows show implemented and exercised paths, with a mock transport for Bearer verification. Dotted arrows show unverified live delivery and future integrations. A custom agent could reuse the same bindings as Chat. An external agent such as Codex could manage its own provider without registering the underlying model in Gateway.

```mermaid
flowchart TD
    E["Python caller"] --> G["Gateway"]
    N["Nebula (history)"] --> B["Python bridge"]
    B -->|List options or send by binding ID| G
    G -->|List Chat options| O["Registered IDs, names and native efforts (offline)"]
    G -->|Chat by binding ID| L["Binding lookup and protocol dispatch"]
    L --> M["Adapter validates effort and builds final URL"]
    D["Direct L3 caller with binding"] --> M
    M -->|none| Local["Local llama.cpp server"]
    M -->|bearer| C["Credentials check service ID and final HTTPS origin"]
    C -->|Rejected| F["CredentialError before sending"]
    C -->|Selected key| T["Adapter sets one Bearer header"]
    T --> Test["MockTransport (offline tests)"]
    T -.-> Cloud["OpenRouter (live delivery unverified)"]
    G -. Custom agent .-> H["Custom harness"]
    H -.-> M
    G -. External agent .-> A["ACP client"]
    A -.-> X["codex-acp"]
    X -.-> S["Codex App Server"]
    S -.-> P["Codex-configured model service"]
```

| Control | Direct model | External agent | Custom agent |
|---|---|---|---|
| Model selection | The selected binding identifies the model | Agent offers choices or fixes the model | Harness chooses per task or step |
| Provider selection | Caller supplies a binding ID | Agent configuration determines the provider | Harness selects a binding |
| Context | Caller assembles the input | Agent manages session context | Harness builds context for each step |
| Tool calls | Caller handles requested tools | Agent runs tools subject to permissions | Harness dispatches tools and enforces permissions |
| Execution loop | Caller decides whether to call again | Agent decides the next step | Harness defines the loop and stopping rules |
| Long-term memory | Caller reads and writes memory explicitly | Access depends on agent features and available tools | Harness decides when to retrieve or save memory |

For the Project Memory question above, a direct caller supplies the excerpt. Codex can search the workspace with permission. A custom harness could retrieve the excerpt through a Memory module and pass it to the same model binding as the direct caller.

### Initial direct models and first agent

We selected these eight direct models. The five OpenRouter configurations are registered. The other three paths remain plans. Decision and Execution are temporary usage labels with no routing semantics. Keep them out of L1.

| Use | Model | Service |
|---|---|---|
| Decision | GPT-6.3 Astra | OpenAI API |
| Decision | Claude Opus 5.6 | Amazon Bedrock |
| Decision | Gemini 4 Carbon | Google's official API |
| Execution | DeepSeek V4.1 Flash 1214 | OpenRouter |
| Execution | MiniMax M4 | OpenRouter |
| Execution | Kimi K3.1 Pro | OpenRouter |
| Execution | GLM-5.4 | OpenRouter |
| Execution | Qwen4-35B-A3B | OpenRouter |

**First agent.** Codex is a separate path from direct GPT calls through the OpenAI API. One candidate connects an ACP client through [codex-acp](https://github.com/agentclientprotocol/codex-acp) to [Codex App Server](https://developers.openai.com/codex/app-server/), as shown above. This differs from the CLI example in the [Integration Map](#integration-map). Keep Codex's dynamic model list in the session and avoid duplicating it as Chat registrations.

### First five OpenRouter models

We originally planned to integrate DeepSeek first, then add the other four models. Registering the five together tests whether one managed service, protocol and authentication policy work across developers without changing production Python. It also exercises the actual client catalog with multiple families. A shared credential problem can block all five live checks, so we tested discovery and request construction independently.

On 2027-01-01 the public [model catalog](https://openrouter.ai/api/v1/models) listed all five exact [API IDs](../../../daedalus/gateway/README.md#offline-chat-options), the [Chat Completions endpoint](https://openrouter.ai/docs/api/api-reference/chat/create-a-chat-completion) and `max_tokens`. We used `data[].id` for each service model ID and kept the local identities explicit. For example, local `zai/glm-5.4` maps to `z-ai/glm-5.4`. Qwen4 and Qwen3 belong to separate families.

| Check | Result |
|---|---|
| Production registration | Five L1 family files, one L2 managed service and five L3 Bearer bindings. No production Python, dependency or public contract changes. |
| Gateway discovery | Five OpenRouter bindings and the original anonymous Qwen3 binding appeared offline without a key. |
| Simulated calls | Each registered binding produced one POST to `https://openrouter.ai/api/v1/chat/completions` with its exact API ID, the same fixture credential, ordered messages and `stream=false`. All five returned the expected `ChatResponse` through MockTransport. |
| Initial live Gateway trial | An empty credentials file triggered `CredentialError` on DeepSeek before HTTP. We skipped the other four calls because they share the same entry. No inference request reached OpenRouter. |
| [Offline credential recheck](../../logs/2027/logs-2027-01.md#openrouter-credential-recheck) | All five bindings shared the same service, endpoint, protocol and Bearer mode. Using the DeepSeek binding, Gateway verified the saved service entry, trusted origin and token format. The check stopped before HTTP client creation. |
| Nebula | The bridge returned all six options with all seven fields matching Gateway. An empty fixture reproduced the reported desktop error offline. A successful OpenRouter conversation in Nebula remains unverified. |

**Cost controls.** A temporary process restricted the experiment to one synthetic user message per model, in the order above, with at most one attempt each. Its HTTPX wrapper could add only `max_tokens=4096` to the five exact targets at the checked URL. We tested it with fake responses and removed it after the experiment. The limit does not apply to ordinary Gateway or Nebula calls.

For budgeting we allowed 256 input tokens and the full 4096 output tokens at the highest observed public endpoint rates for each model. The [five-call estimate](../../logs/2027/logs-2027-01.md#2027-01-01) was about USD 0.162 against a local USD 0.25 stop threshold. Prices can change and the platform does not enforce this estimate. No billable POST occurred. Per-model [`usage.cost`](https://openrouter.ai/docs/cookbook/administration/usage-accounting), returned model, marker match, finish reason and truncation remain unknown.

**Conclusion.** YAML alone was enough for registration, offline discovery and simulated calls. The local setup now passes validation. A fresh, authorized live trial is needed to establish whether OpenRouter accepts the key and serves each model. Check each returned model against the requested ID or its documented canonical version. Require non-empty final text and record exact marker agreement separately from transport success.

### Proposed development order

1. **Local path complete on Windows.** Direct llama.cpp requests, offline binding lookup, the Chat Completions adapter and [L4 calls](../../../daedalus/gateway/README.md#gateway-chat-by-binding-id) worked with Qwen3-1.7B. One Gateway instance returned `42` and `北京` on independent calls, both with `stop`. The user reports successful Nebula Chat. macOS remains unverified.
2. **Dynamic selection integrated.** The initial registrations yielded one option for `qwen3-1.7b-llama-cpp`. All seven fields matched the [bridge contract](../../../daedalus/gateway/README.md#offline-chat-options). Nebula PR #4 reports real offline discovery and simulated sends. Live inference through the updated client remains unverified.
3. **Bearer verified offline.** Temporary registrations and keys exercised both direct L3 calls and L4 through HTTPX MockTransport. Checks covered key rotation, service isolation, origin rejection, redirects and HTTP errors. No live cloud call was made.
4. **Five OpenRouter models registered.** Verify live Gateway calls starting with DeepSeek V4.1 Flash 1214. Complete a [fresh Nebula conversation](../../../daedalus/gateway/README.md#manual-nebula-check) with DeepSeek before retiring Qwen3-1.7B and its binding in a separate change. Preserve the local trial results.
5. **Verify Chat effort in Nebula.** Check discovery, explicit confirmation and per-request forwarding when the client controls are available.
6. **Review the integration.** Revisit [client error reporting, field limits and history safety](#possible-nebula-interactions). Follow with the Codex integration and the three flagship direct APIs. Adjust the order as results come in.

Defer the same-model, multiple-binding experiment and selector until a real choice of deployments needs testing. Revisit automatic llama.cpp startup when managing a local service becomes necessary.

As Integration evolves, update the relevant sections here with new decisions, alternatives, costs and verification results. Keep stable choices in [Decisions](../../decisions/INDEX.md) and append dated evidence to the [logs](../../logs/logs-guide.md).
