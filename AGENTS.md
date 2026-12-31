# Daedalus Agent Instructions

## Project

Daedalus is an evolving intelligence infrastructure built through research-driven development. Its architecture is intentionally open to change.

Before finishing each task, use the Project Memory section of [OVERVIEW.md](./OVERVIEW.md) to check which records need updating, especially state and decisions. Follow the relevant guides and update only affected records and indexes.

## Engineering Principles

- **Atomicity:** Give each module a clear, cohesive capability boundary.
- **Independence:** Enable capabilities to be developed, tested, and evaluated without requiring the entire system.
- **Composability:** Design capabilities for reuse across different systems and workflows.
- **Replaceability:** Separate public contracts from implementation details.
- **Evaluability:** Define measurable success criteria and appropriate verification for reusable capabilities.
- **Portability:** Isolate model-specific, provider-specific, and environment-specific dependencies from reusable core logic.
- **Simplicity:** Avoid premature abstraction, unnecessary dependencies, and speculative infrastructure.
