# Structured Document-Based Memory

## Overview

Structured documents are the first [Memory Architecture](./memory-overview.md) experiment in Daedalus. A new contributor should be able to recover the context behind a choice, check the evidence and resume work without the original conversation.

For [Representation and Storage](./memory-overview.md#memory-lifecycle), we use [template-based initialization](#a-template-based-initialization). Plain files give people and agents a shared starting point that travels with the project.

## Formation and Writing

These methods can be combined. The agent decides whether an update is useful.

| Method | How it works |
|---|---|
| Direct editing | The agent edits the relevant files using the project guides. |
| Prompt-based | A standing instruction reminds the agent to review project memory before finishing a task. |
| Skill-based | The agent loads reusable guidance and examples on demand. |
| Workflow-based | The runtime triggers a memory review at a defined event, such as task completion. |

## Representation and Storage

Each memory type can use a format that suits its purpose. The units of storage, update and reference can differ. For example, a contributor can add a single event to a monthly Markdown log and cite the day's section.

### Document Structure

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
    decisions --- decisionsIndex["INDEX.md"]
    decisions --- decisionEntries["entries/"]
    mem --- logs["logs/"] --- logsGuide["logs-guide.md"]
    mem --- knowledge["knowledge/"] --- knowledgeGuide["knowledge-guide.md"]
    knowledge --- knowledgeIndex["INDEX.md"]
    knowledge --- knowledgeEntries["entries/"]
    mem -.- evidence["evidence/"]
    mem -.- drafts["drafts/ (local only)"]
```

### Memory Types

| Type | Suggested storage | Typical update | Reference |
|---|---|---|---|
| [Design](#design) | Markdown document per topic | Section or passage | Document or section |
| [Decisions](#decisions) | YAML file per choice | Clarification or successor | Stable ID |
| [Logs](#logs) | Monthly Markdown file grouped by year | One event | Date section |
| [Knowledge](#knowledge) | Markdown note or folder with resources | Part of a lesson or procedure | Stable ID |
| [State](#state) | `memory/STATE.md` | Status or task | Workstream or section |
| [Project Overview](#project-overview) | Root `OVERVIEW.md` | Navigation entry | Document or section |
| [Evidence](#evidence) | Inline material, file or collection | Individual observation or result | Location, path or link |

#### Design

A [design](../design-guide.md) explains the problem, constraints and alternatives. Experiment results and useful failures help readers understand which trade-offs shaped the current approach.

#### Decisions

A [decision](../../decisions/decisions-guide.md) in `memory/decisions/entries/<id>.yaml` records a choice and its rationale. Its scope and status help a reader judge whether it still applies. Links between decisions can explain how a choice changed.

#### Logs

[Logs](../../logs/logs-guide.md) preserve what contributors tried, observed or left unresolved at the time. A dated account can explain how a result emerged even after the project has moved on.

#### Knowledge

[Knowledge](../../knowledge/knowledge-guide.md) captures a reusable lesson or procedure. Under `memory/knowledge/entries/`, use `<name>.md` for a note or `<name>/KNOWLEDGE.md` for an entry with attachments. The description helps readers recognize when it applies.

#### State

State gives a new contributor the current goal, progress, parallel work, blockers and next steps. Keep unscheduled requests distinct from planned work. They may have no other record.

#### Project Overview

The overview introduces the project and points to current work, major components, designs, guides and category indexes.

#### Evidence

Evidence lets a reader check a conclusion. A short observation may fit beside the claim. Screenshots, test output or datasets can be stored separately or linked externally. Preserve enough context to trace the result and protect sensitive information.

## Consolidation and Review

Review checks whether records still apply and what future work could learn from them. A review may leave every record unchanged.

### Review Methods

These methods can overlap. For example, a scheduled review can run in the background.

| Method | How it works |
|---|---|
| Human review | A person checks the records against the work and identifies any issues. |
| On-demand review | A person asks an agent to review relevant records and correct confirmed problems. |
| Autonomous review | The agent decides when a review would help, such as when finishing a task. |
| Event-driven review | The runtime starts a review in response to an event such as a merge. |
| Periodic review | A schedule starts reviews at regular intervals. |
| Background / Dreaming | An agent revisits accumulated experience outside the active task. This may require a persistent worker or asynchronous execution. |

### Memory Operations

| Goal | Operation | Example |
|---|---|---|
| Update | Correction and revision | Correct a factual error or revise [State](#state) as work progresses. |
| Update | Forgetting | Mark obsolete advice inactive or remove information that no longer needs to be retained. |
| Organize | Consolidation and reconciliation | Combine scattered guidance. Check dates and scope before resolving apparent conflicts. |
| Organize | Distillation | Capture a reusable lesson in [Knowledge](#knowledge), weighing how often the problem recurs and how much it matters. |

[Logs](../../logs/logs-guide.md) preserve what happened at the time. Keep repeated events and earlier outcomes even when circumstances change. If a record was inaccurate at the time, append a correction under today's date and cite the original date.

## Retrieval and Use

### Retrieval Methods

Start at [OVERVIEW.md](../../../OVERVIEW.md) and follow the directory layout or the Decisions and Knowledge indexes. Agents use their existing tools to read files and search for keywords, IDs or symptoms.

Future options include indexed full-text search for terms, semantic retrieval for similar meanings, graph traversal for linked records and hybrid search combining these signals. Retrieval-augmented generation (RAG) could supply retrieved passages to a model. These options are outside this trial.

### Memory Index

Each category index links the original title to the entry and shows its status, including inactive records. The original entries are the source of truth. An index can be rebuilt from them.

| Method | How it works |
|---|---|
| Agent-Maintained | The agent updates the category's `INDEX.md` as entries change. |
| Programmatically Generated | A program would build the index from entry metadata. This option is deferred. |
| On-Demand | If the index is missing or has no match, the agent checks `entries/` directly. It can create or repair the index on its own or after a human reminder. |

This trial combines Agent-Maintained and On-Demand indexing.

### Memory Use

Read the original record before acting. Check its scope and status against the current task and follow links to later decisions. An inactive decision may explain earlier work without governing today's requirements.

## Implementation Approaches

Across writing, storage and retrieval, these approaches vary how much control stays with the agent and how much a program takes over. Agents can adapt to local conventions. Programmatic controls can make repeated operations more consistent but require explicit rules.

### A. Template-Based Initialization

**Current experiment.** At project creation or on explicit request, Daedalus supplies starter documents for a software project. People and agents then read and edit the files directly. Opening the project leaves its layout alone. We will observe real maintenance problems before deciding whether to add tools.

The following alternatives remain research options.

### B. Agent Editing + Programmatic Validation

An agent edits the documents and a validator flags inconsistencies. This could catch recurring mistakes at the cost of maintaining checks as conventions evolve.

### C. Tool-Based Memory Operations

Dedicated tools could handle frequent edits consistently. Each operation would need an interface that accommodates the ways projects organize their records.

### D. Programmatic Representation (Code as File Content)

A generator could render multiple views from a structured source. Direct edits to a generated document would need a way to survive regeneration.
