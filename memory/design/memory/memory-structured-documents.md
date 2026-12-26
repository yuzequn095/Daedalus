# Structured Document-Based Memory

## Overview

Structured documents are the first [Memory Architecture](./memory-overview.md) experiment in Daedalus. A new contributor should be able to recover the context behind a choice, check the evidence and resume work without the original conversation.

For [Representation and Storage](./memory-overview.md#memory-lifecycle), we use [template-based initialization](#a-template-based-initialization). Plain files give people and agents a shared starting point that travels with the project.

## Document Structure

The [initializer](../../../daedalus/memory/structured_documents/README.md#initialization) supplies missing files along the solid paths. Dotted paths are optional. Projects can change formats, reorganize folders, and combine or remove records as their needs change.

```mermaid
flowchart LR
    root["Project root"] --- readme["README.md"]
    root --- agents["AGENTS.md"]
    root --- overview["OVERVIEW.md"]
    root --- mem["memory/"]
    mem --- state["STATE.md"]
    mem --- ignore[".gitignore"]
    mem --- design["design/"] --- designGuide["design-guide.md"]
    mem --- decisions["decisions/"] --- decisionsGuide["decisions-guide.md"]
    mem --- logs["logs/"] --- logsGuide["logs-guide.md"]
    mem --- knowledge["knowledge/"] --- knowledgeGuide["knowledge-guide.md"]
    mem -.- evidence["evidence/"]
    mem -.- drafts["drafts/ (local only)"]
```

## Memory Types

These conventions illustrate how the unit of storage can differ from what a contributor edits or cites. An activity may affect only one document.

| Type | Suggested storage | Typical update | Reference |
|---|---|---|---|
| [Design](#design) | Markdown document per topic | Section or passage | Document or section |
| [Decisions](#decisions) | YAML file per choice | Clarification or successor | Stable ID |
| [Logs](#logs) | Monthly Markdown file grouped by year | One event | Date section |
| [Knowledge](#knowledge) | Markdown note or folder with resources | Part of a lesson or procedure | Stable ID |
| [State](#state) | `memory/STATE.md` | Status or task | Workstream or section |
| [Project Overview](#project-overview) | Root `OVERVIEW.md` | Navigation entry | Document or section |
| [Evidence](#evidence) | Inline material, file or collection | Individual observation or result | Location, path or link |

### Design

A [design](../design-guide.md) explains the problem, constraints and alternatives. Experiment results and useful failures help readers understand which trade-offs shaped the current approach.

### Decisions

A [decision](../../decisions/decisions-guide.md) records a choice and its rationale. Its scope and status help a reader judge whether it still applies. Links between decisions can explain how a choice changed.

### Logs

[Logs](../../logs/logs-guide.md) preserve what contributors tried, observed or left unresolved at the time. A dated account can explain how a result emerged even after the project has moved on.

### Knowledge

[Knowledge](../../knowledge/knowledge-guide.md) captures a lesson or procedure that someone else can reuse. Describing the symptoms or conditions helps readers recognize when it applies.

### State

State gives a new contributor the current goal, progress, parallel work, blockers and next steps. Keep unscheduled requests distinct from planned work. They may have no other record.

### Project Overview

The overview introduces the project and points to current work, major components, designs and guides. Whether a more detailed index would help remains open.

### Evidence

Evidence lets a reader check a conclusion. A short observation may fit beside the claim. Screenshots, test output or datasets can be stored separately or linked externally. Preserve enough context to trace the result and protect sensitive information.

## Formation and Writing

These methods can be combined. The agent decides whether an update is useful.

| Method | How it works |
|---|---|
| Direct editing | The agent edits the relevant files using the project guides. |
| Prompt-based | A standing instruction reminds the agent to review project memory before finishing a task. |
| Skill-based | The agent loads reusable guidance and examples on demand. |
| Workflow-based | The runtime triggers a memory review at a defined event, such as task completion. |

## Implementation Approaches

### A. Template-Based Initialization

**Current experiment.** At project creation or on explicit request, Daedalus supplies starter documents for a software project. People and agents then read and edit the files directly. Opening the project leaves its layout alone. We will observe real maintenance problems before deciding whether to add tools.

The following alternatives remain research options.

### B. Agent Editing + Programmatic Validation

An agent edits the documents and a validator flags inconsistencies. This could catch recurring mistakes at the cost of maintaining checks as conventions evolve.

### C. Tool-Based Memory Operations

Dedicated tools could handle frequent edits consistently. Each operation would need an interface that accommodates the ways projects organize their records.

### D. Programmatic Representation (Code as File Content)

A generator could render multiple views from a structured source. Direct edits to a generated document would need a way to survive regeneration.
