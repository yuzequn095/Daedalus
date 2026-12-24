# Project State

Last updated: 2026-12-24

## Current Focus

- Evaluate [structured documents](./design/memory/memory-structured-documents.md) for long-running project memory. The current phase is [Representation and Storage](./design/memory/memory-overview.md#memory-lifecycle). Work on Formation and Writing has yet to begin.
- Explore [Model & Agent Integration](./design/integration/integration-overview.md) through direct model calls and tasks delegated to agents.

## Progress

- The initial definitions cover how to store, update and cite all [seven memory types](./design/memory/memory-structured-documents.md#memory-types).
- The [initializer](../daedalus/memory/structured_documents/README.md#initialization) creates missing project documents. The Python APIs support creating and superseding decisions, appending dated log entries, and creating, reading and updating knowledge. Unit tests cover all four components.

## Next Steps

Review Representation and Storage across all seven types. Use the findings to refine formats, granularity, organization and reference conventions. Adjust the initializer output and existing APIs as needed and address any portability issues.

## Open Questions

Can a new agent infer the formats and citation conventions for each memory type from an initialized project alone?
