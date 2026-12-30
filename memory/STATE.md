# Project State

Last updated: 2026-12-29

## Current Focus

- For [Consolidation and Review](./design/memory/memory-structured-documents.md#consolidation-and-review), observe which lessons [human reviewers](./decisions/entries/DEC-project-memory-review.yaml) would keep and whether agents revisit records on their own as they finish tasks.
- For [Retrieval and Use](./design/memory/memory-structured-documents.md#retrieval-and-use), test whether agents can find relevant decisions and knowledge through the indexes and check the original records before using them.
- For [Model & Agent Integration](./design/integration/integration-overview.md), explore how direct model access works across configurations while keeping [agent access independent](./decisions/entries/DEC-gateway-access.yaml).

## Progress

We completed the first round of [Representation and Storage](./design/memory/memory-overview.md#memory-lifecycle). The [initializer](../daedalus/memory/structured_documents/README.md#initialization) now includes empty [agent-maintained indexes](./decisions/entries/DEC-project-memory-indexes.yaml) and entry directories for Decisions and Knowledge.

Gateway's L1 model, L2 service and [L3 binding](./decisions/entries/DEC-model-binding.yaml) registries load independently offline. L4 now accepts a [binding ID](./decisions/entries/DEC-gateway-binding-selection.yaml) and messages through `Gateway.chat`. Each instance uses [one binding snapshot](./decisions/entries/DEC-gateway-binding-snapshot.yaml) and dispatches by protocol. Callers can still use the [L3 adapter](./decisions/entries/DEC-model-adapter.yaml) directly.

In the [Windows L4 trial](../daedalus/gateway/README.md#gateway-chat-by-binding-id), one Gateway instance made two independent calls to Qwen3-1.7B through llama.cpp. Both answers matched. macOS verification is pending.

## Next Steps

Watch for missed or redundant updates despite the [standing reminder](./decisions/entries/DEC-project-memory-writing.yaml). Track whether agents keep indexes current and repair omissions on their own or after a human reminder.

Use [additional models and provider APIs](./design/integration/integration-overview.md#proposed-development-order) to test which bindings and adapters can be reused. The only live configuration verified so far is `qwen3-1.7b-llama-cpp` on Windows.
