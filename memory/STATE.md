# Project State

Last updated: 2027-01-02

## Current Focus

- Use [structured documents](./design/memory/memory-structured-documents.md) in daily work, with [people leading reviews](./decisions/entries/DEC-project-memory-review.yaml) of what to keep or revise.
- For [Model & Agent Integration](./design/integration/integration-overview.md), verify live inference for the [first five OpenRouter models](./design/integration/integration-overview.md#first-five-openrouter-models). The shared credential now passes local checks. Keep [agent access independent](./decisions/entries/DEC-gateway-access.yaml).

## Progress

We completed the initial design for all four [memory lifecycle activities](./design/memory/memory-overview.md#memory-lifecycle). Daedalus and [new projects](../daedalus/memory/structured_documents/README.md#initialization) now use a [handoff reminder](./decisions/entries/DEC-project-memory-handoff.yaml). Agents decide what to update. Automated review remains a design option.

Gateway's L1 model, L2 service and [L3 binding](./decisions/entries/DEC-model-binding.yaml) registries load independently offline. L4 now accepts a [binding ID](./decisions/entries/DEC-gateway-binding-selection.yaml) and messages through `Gateway.chat`. Each instance uses [one binding snapshot](./decisions/entries/DEC-gateway-binding-snapshot.yaml) and dispatches by protocol. Callers can still use the [L3 adapter](./decisions/entries/DEC-model-adapter.yaml) directly.

[`Gateway.list_chat_options()`](../daedalus/gateway/README.md#offline-chat-options) resolves that snapshot against L1 and L2 offline. Gateway and the Nebula bridge discovered all six [read-only options](./decisions/entries/DEC-gateway-chat-options.yaml) with matching seven-field records. Five use OpenRouter and one uses local llama.cpp.

In the earlier [Windows L4 trial](../daedalus/gateway/README.md#gateway-chat-by-binding-id), one Gateway instance made two independent calls to Qwen3-1.7B through llama.cpp. Both answers matched. The user also reported a successful local conversation through Nebula's original fixed mapping. [Nebula PR #4](https://github.com/yuzequn095/Nebula/pull/4) has since merged. The client now queries Gateway dynamically, manages history and sends the chosen binding ID. The updated client has offline verification only.

The Chat Completions adapter supports [anonymous and Bearer authentication](./design/integration/integration-overview.md#credentials-and-authentication). Registering the five OpenRouter models required only production YAML changes. Each registered binding passed a simulated Gateway call with one shared fixture key.

An empty credentials file caused the first DeepSeek `CredentialError`. After the configuration was saved, an [offline recheck](./logs/2027/logs-2027-01.md#openrouter-credential-recheck) confirmed that all five bindings share the same service and endpoint. Gateway validated the shared credential locally using the DeepSeek binding. No inference request reached OpenRouter. Provider authentication, live cloud inference and macOS remain unverified.

Gateway now exposes [native Chat efforts](./design/integration/integration-overview.md#reasoning-effort) as an eighth option field. Direct L3 and L4 calls accept a keyword-only override for one request. All 20 explicit OpenRouter combinations and five service-default requests [passed offline](./logs/2027/logs-2027-01.md#native-chat-effort). Local Qwen3 stays anonymous with no choices. Agent effort discovery remains planned for the active session.

## Next Steps

Watch for missed or redundant updates. Check whether agents find the right records, confirm they still apply and keep the [decision and knowledge indexes](./decisions/entries/DEC-project-memory-indexes.yaml) current.

The local Nebula bridge still returned only the original seven fields during the offline check. Verify [effort discovery and confirmation](../daedalus/gateway/README.md#chat-effort) separately with the updated client, including history after a deliberate model switch.

Start the next authorized live Gateway trial with DeepSeek V4.1 Flash 1214. Keep Qwen3-1.7B and its binding until DeepSeek completes a [fresh conversation in Nebula](../daedalus/gateway/README.md#manual-nebula-check). Handle removal separately.

At the [integration review](./design/integration/integration-overview.md#possible-nebula-interactions), address history safety when reassigning binding IDs, Nebula's 256-character field limit, the client's classification of `CredentialError` and HTTP 401/403, and context-limit errors that lose their distinguishing text after Bearer error redaction.
