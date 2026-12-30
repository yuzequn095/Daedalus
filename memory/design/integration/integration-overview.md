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

**Gateway** provides an in-process Python entry point for direct model calls. The design keeps [direct model calls and agent sessions independent](../../decisions/entries/DEC-gateway-access.yaml). Agent access and Nebula integration are planned separately.

Read upward to see what each layer makes available. The diagram includes proposed integrations. The verified path uses Qwen3-1.7B, self-hosted llama.cpp, the Chat Completions adapter and `Gateway.chat` on Windows.

```mermaid
flowchart BT
    subgraph L1["L1 · Model"]
        Closed["Closed weights"]
        Open["Open weights"]
    end
    subgraph L2["L2 · Serving"]
        Managed["Managed services"]
        Self["Self-hosted services"]
    end
    subgraph L3["L3 · Integration"]
        Models["Model bindings"]
        API["Model API adapters"]
        Agents["Agent adapters (proposed)"]
    end
    subgraph L4["L4 · Access"]
        Direct["Chat by binding ID"]
        Session["Agent access (proposed)"]
        G["Gateway"]
    end
    Closed --> Managed
    Open --> Managed
    Open --> Self
    Managed --> Models
    Self --> Models
    Models --> API
    API --> Direct
    External["External agents"] --> Agents
    Agents --> Session
    Direct --> G
    Session --> G
    G --> N["Nebula (proposed)"]
    G --> E["Experiments"]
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

**How can Daedalus reach a specific deployment or agent?** L3 connects a service configuration to the protocol used by the caller (rows 06 and 09). The first local model call needs no credentials. Authentication in row 07 remains future work.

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

Each Binding combines five parts into one configuration that a caller can select by ID.

**Binding = Model + Service + Endpoint + Protocol + Service Model ID**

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

Here, `model_id` refers to the L1 model and `service_id` to the L2 service. The binding registry checks only the structure of each Binding. It stores these IDs and `protocol` as strings without checking either registry or adapter support. Looking up a Binding makes no network requests and says nothing about model readiness.

#### Chat Completions adapter

For direct L3 access, the caller looks up a Binding and passes it to [`chat_completions(binding, messages)`](../../../daedalus/gateway/adapters/openai_chat_completions.py). The function checks `binding.protocol` for `openai-chat-completions` before making a request. It needs no model or service registry. Other services that implement the same protocol could reuse this adapter. So far we have verified only local llama.cpp with Qwen3-1.7B on Windows.

The adapter uses HTTPX to send one POST to the binding's endpoint with `/chat/completions` appended. The example keeps the `/v1` prefix and uses the alias `qwen3-local` from `service_model_id` as the request's `model`. The caller supplies all `messages` in order. The adapter sets `stream` to `false` and retains no conversation history.

The immutable `ChatResponse` contains the final text from `choices[0].message.content` and the same choice's `finish_reason`. A `length` result preserves the text generated before truncation. The adapter raises an error if the first choice lacks final text.

The [Python experiment](../../../daedalus/gateway/README.md#python-chat-completions-adapter) used the same two prompts as the [direct PowerShell requests](../../../daedalus/gateway/README.md#direct-powershell-requests). Python used the server's default sampling settings. PowerShell set `temperature = 0`. Both Python calls returned HTTP 200 with the expected answers (`42` and `北京`) and a finish reason of `stop`.

### L4 · Access

**What does the caller control?** The caller selects a binding and supplies the complete message list for each call. [`Gateway.chat(binding_id, messages)`](../../../daedalus/gateway/README.md#gateway-chat-by-binding-id) looks up that exact ID and calls the L3 adapter for the binding's protocol once. It keeps no conversation history. The choice of configuration and the lifetime of the registry are independent decisions.

#### How callers select a configuration

| Approach | Caller supplies | Trade-off |
|---|---|---|
| **A · Binding ID (Preferred)** | `binding_id` | Selects exactly one configuration even when several bindings share a model and service. The caller must know the ID. |
| B · Model ID | `model_id` | Gateway could choose a deployment. Multiple bindings would require a selection policy. |
| C · Model + Service | `model_id` and `service_id` | The caller chooses a service. Gateway would still need to resolve differences in endpoints or aliases. |

For example, `qwen3-1.7b-llama-cpp` uses `http://127.0.0.1:9931/v1` and the alias `qwen3-local`. A second, hypothetical binding `qwen3-1.7b-llama-cpp-lab` could use `https://lab.example.invalid/v1` and `qwen3-lab`. Both would refer to `qwen/qwen3-1.7b` and `llama-cpp`. Only the first is registered.

An [explicit binding ID](../../decisions/entries/DEC-gateway-binding-selection.yaml) removes this ambiguity. Revisit B when Gateway needs to select deployments automatically, or C when callers need to specify a model and a service together. Nebula could map a user's selection to a binding ID. The UI design can wait.

#### How callers use Gateway

| Approach | Example | Trade-off |
|---|---|---|
| A · Function | `chat(binding_id, messages)` | A standalone function can reload on each call. This keeps the interface small but repeats file reads. |
| **B · Instance (Preferred)** | `gateway.chat(binding_id, messages)` | Each instance owns a stable snapshot. Its explicit lifetime keeps configuration management easy to follow and extend. Create a new instance after edits. |

`Gateway()` loads [one binding snapshot per instance](../../decisions/entries/DEC-gateway-binding-snapshot.yaml) offline. Calls reuse it without consulting L1 or L2. Revisit a standalone function if callers need the latest files on every call and repeated reads are acceptable.

An unknown ID or an unsupported protocol raises `ValueError` before dispatch. There is no default or fallback binding. The adapter retains responsibility for HTTPX, loopback proxy isolation, timeouts and response parsing. Its exceptions propagate to the caller.

**Response.** We prefer to return the adapter's existing `ChatResponse` directly. This preserves `content` and `finish_reason`, including `length` and `None`. Consider a separate public response type or wrapper when real adapters produce different result structures. Agent sessions may expose progress, tool activity, approval requests and cancellation, so their results can evolve independently.

**Transport.** We prefer an in-process Python library. Gateway opens no listening port. The separate llama.cpp server handles inference. If Nebula needs to call Gateway from another process, we can compare HTTP with other forms of interprocess communication (IPC).

#### Possible Nebula interactions

Nebula could offer two modes. Each selector depends on the preceding choice.

| Mode | Selection in Nebula | How the request runs |
|---|---|---|
| Chat | Model family → model → optional effort | Nebula could pass the selected binding ID and messages to Gateway. |
| Agent | Agent → supported model (if selectable) → optional effort | Gateway could open a session through ACP or a native interface. The agent may use Bedrock through its own configuration. |

If several bindings serve the same model, Nebula could show the active binding and let the user switch. It could limit reasoning effort options to those the selected binding or [agent session](https://agentclientprotocol.com/protocol/session-config-options) exposes and skip the model selector for agents with a fixed model.

### Execution paths and control

Here the arrows follow a request. Solid arrows show the verified Python path. Dotted arrows show possible extensions. A custom agent could reuse the same bindings as Chat. An external agent such as Codex could manage its own provider without registering the underlying model in Gateway.

```mermaid
flowchart TD
    E["Python caller"] --> G["Gateway"]
    N["Nebula"] -.-> G
    G -->|Chat by binding ID| M["Binding lookup and model adapter"]
    G -. Custom agent .-> H["Custom harness"]
    H -.-> M
    M -.-> Cloud["Cloud service"]
    M --> Local["Local llama.cpp server"]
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

### Proposed development order

1. Verify local inference directly with Qwen3-1.7B and llama.cpp. Both the English and Chinese prompts produced correct final answers on Windows. macOS verification is pending.
2. Register a local Binding and look it up offline by ID. This works now for Qwen3-1.7B on llama.cpp. Cross-registry reference validation is deferred.
3. Verify the Chat Completions adapter with the same two requests. Both passed on Windows using the registered local Binding.
4. Call the model by binding ID through L4. In the [Windows Gateway run](../../../daedalus/gateway/README.md#gateway-chat-by-binding-id), one instance handled both independent calls. They returned `42` and `北京` with `finish_reason` equal to `stop`. Both answers matched.
5. Add models and provider APIs to test which bindings and adapters we can reuse.

Coordinate Nebula integration separately. Initially, Nebula would keep conversation history in memory and pass the messages to Gateway with each request.

Continue studying Codex over ACP independently through [codex-acp](https://github.com/agentclientprotocol/codex-acp) and [Codex App Server](https://developers.openai.com/codex/app-server/). This path uses a different interface from the CLI in example B.
