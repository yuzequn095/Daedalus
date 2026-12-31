# Project State

Last updated: 2026-12-30

## Current Focus

- For [Consolidation and Review](./design/memory/memory-structured-documents.md#consolidation-and-review), observe which lessons [human reviewers](./decisions/entries/DEC-project-memory-review.yaml) would keep and whether agents revisit records on their own as they finish tasks.
- For [Retrieval and Use](./design/memory/memory-structured-documents.md#retrieval-and-use), test whether agents can find relevant decisions and knowledge through the indexes and check the original records before using them.
- For [Model & Agent Integration](./design/integration/integration-overview.md), replace Nebula's fixed mapping with Chat options from Gateway while keeping [agent access independent](./decisions/entries/DEC-gateway-access.yaml).

## Progress

We completed the first round of [Representation and Storage](./design/memory/memory-overview.md#memory-lifecycle). The [initializer](../daedalus/memory/structured_documents/README.md#initialization) now includes empty [agent-maintained indexes](./decisions/entries/DEC-project-memory-indexes.yaml) and entry directories for Decisions and Knowledge.

Gateway's L1 model, L2 service and [L3 binding](./decisions/entries/DEC-model-binding.yaml) registries load independently offline. L4 now accepts a [binding ID](./decisions/entries/DEC-gateway-binding-selection.yaml) and messages through `Gateway.chat`. Each instance uses [one binding snapshot](./decisions/entries/DEC-gateway-binding-snapshot.yaml) and dispatches by protocol. Callers can still use the [L3 adapter](./decisions/entries/DEC-model-adapter.yaml) directly.

[`Gateway.list_chat_options()`](../daedalus/gateway/README.md#offline-chat-options) now resolves that snapshot against L1 and L2 offline. The current registrations returned one [read-only option](./decisions/entries/DEC-gateway-chat-options.yaml) for `qwen3-1.7b-llama-cpp`. All seven fields matched the bridge contract.

In the [Windows L4 trial](../daedalus/gateway/README.md#gateway-chat-by-binding-id), one Gateway instance made two independent calls to Qwen3-1.7B through llama.cpp. Both answers matched. The user also reports a successful local conversation on Windows through Nebula's Python bridge. Nebula manages history and uses a fixed `modelId` to binding ID mapping. macOS and cloud calls remain unverified.

We chose [local API key storage and service ID lookup](./design/integration/integration-overview.md#credentials-and-authentication) and [effort sources for Chat and Agent](./design/integration/integration-overview.md#reasoning-effort). Implementation is pending.

## Next Steps

Watch for missed or redundant updates despite the [standing reminder](./decisions/entries/DEC-project-memory-writing.yaml). Track whether agents keep indexes current and repair omissions on their own or after a human reminder.

Connect Nebula's Python bridge to the query and verify dynamic selection by binding ID. Then [design and implement authentication](./design/integration/integration-overview.md#credentials-and-authentication). Keep Qwen3-1.7B and its binding until [DeepSeek on OpenRouter works through Nebula](./design/integration/integration-overview.md#proposed-development-order).
