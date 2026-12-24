# Structured Document-Based Memory

## Overview

Structured Document-Based Memory is the first experimental approach to [Memory Architecture](./memory-overview.md) within Daedalus.

This approach explores how a collection of structured, maintainable, and interconnected documents can support long-term project memory.

## Motivation

Software projects accumulate valuable information throughout their lifecycle, including requirements, design discussions, decisions, implementation details, and development experiences.

Much of this information is difficult to recover from source code alone.

Structured documents provide a practical foundation for preserving project knowledge in a form accessible to both humans and AI systems.

## Design Goals

- **Human Readability** — Keep project knowledge understandable, inspectable, and editable by humans.
- **Agent Accessibility** — Enable AI agents to discover, interpret, and maintain project knowledge.
- **Portability** — Support different models, providers, agents, and development environments.
- **Maintainability** — Minimize redundancy, inconsistency, and unnecessary fragmentation.
- **Traceability** — Preserve the origins, relationships, and rationale behind important information.
- **Context Efficiency** — Enable selective access to relevant information within limited context budgets.
- **Evolvability** — Allow document structures and representations to evolve as requirements change.

## Core Concepts

### Structured Documents

A structured document organizes related information around a recognizable purpose or subject.

A single document may contain multiple logical memory units.

### Document Formats

Different types of information may benefit from different representations, including Markdown, JSON, YAML, or combinations of these formats.

The appropriate representation for each type of information remains under investigation.

### Physical Organization and Logical Relationships

Physical organization determines where information is stored within the project.

Logical relationships describe how information relates to other documents, experiences, requirements, and decisions.

A document may participate in multiple logical relationships while maintaining a single physical location.

## Document Structure

This experiment starts with the layout below. It can evolve as we learn how people and agents maintain project memory. Initialization creates seven missing documents and skips existing files. Only the directories needed for those files are created.

Solid lines show paths the initializer creates if missing. Dotted lines show content and directories added as needed.

```mermaid
flowchart LR
    root["Project root"] --- readme["README.md"]
    root --- agents["AGENTS.md"]
    root --- overview["OVERVIEW.md"]
    root --- mem["memory/"]
    mem --- state["STATE.md"]
    mem --- design["design/"]
    design --- designRules["design-rules.md"]
    design -.- topics("Topic designs")
    mem --- decisions["decisions/"]
    decisions --- decisionRules["decisions-rules.md"]
    decisions -.- choices("Decision records")
    mem --- logs["logs/"]
    logs --- logRules["logs-rules.md"]
    logs -.- year["YYYY/"]
    year -.- month["logs-YYYY-MM.md"]
    mem --- ignore[".gitignore"]
    mem -.- evidence["evidence/"]
    mem -.- knowledge["knowledge/"]
    knowledge -.- note["name.md"]
    knowledge -.- folder["name/"]
    folder -.- entry["KNOWLEDGE.md"]
    folder -.- resources("Optional resources")
    mem -.- drafts["drafts/ (local only)"]
```

| Path | Responsibility | When to create |
|---|---|---|
| `README.md` | Introduce the project at the root. | Initialization |
| `AGENTS.md` | Keep long-lived instructions and engineering principles at the root and point to `OVERVIEW.md`. | Initialization |
| `OVERVIEW.md` | Introduce the project and link to its main resources in the [project overview](#project-overview). | Initialization |
| `memory/STATE.md` | Share the current [state](#state) of work across research directions, including blockers and pending work. | Initialization |
| `memory/design/` | Group [design](#design) documents by domain and maintain one document per topic. | Initialize `design-rules.md`. Add topics as needed. |
| `memory/decisions/` | Record cross-topic technical choices, collaboration practices and temporary development strategies as [decisions](#decisions). | Initialize `decisions-rules.md`. Add decisions as made. |
| `memory/logs/` | Keep [logs](#logs) in `YYYY/logs-YYYY-MM.md` under daily `YYYY-MM-DD` headings. | Initialize `logs-rules.md`. Create the year directory and monthly file on the first entry. |
| `memory/evidence/` | Store supporting [evidence](#evidence) here when it needs a separate file in the project. | As needed |
| `memory/knowledge/` | Store reusable [knowledge](#knowledge) in `<name>.md` or `<name>/KNOWLEDGE.md` with optional resources. | Add an entry when needed. |
| `memory/drafts/` | Keep temporary replies, mocks and drafts local. | Only for local work in progress |

Keep requirements and constraints in the topic design. Record hypotheses, results and reasons for failure in the relevant approach, comparison or appendix. This avoids separate `requirements/` and `experiments/` trees.

Topic-local conclusions can stay in the design. Link to the same source wherever a conclusion is used.

Describe optional areas in the overview without placeholders or links to missing paths. Initialization supplies `memory/.gitignore` with `/drafts/`. Exclude drafts from the formal index and default retrieval. Promotion to long-term memory requires explicit review.

## Memory Types

An activity does not require an update to every document. For example, a test run may add a log entry while leaving the design unchanged.

| Type | Storage unit | Update unit | Reference unit |
|---|---|---|---|
| [Design](#design) | One Markdown document per topic | Section or passage | Document or section anchor |
| [Decisions](#decisions) | One YAML file per decision | One decision, with supersession for substantive changes | Stable ID |
| [Logs](#logs) | Monthly Markdown file in a year directory | Append one bullet | Date section |
| [Knowledge](#knowledge) | Standalone file or folder with resources | Relevant parts of one entry | Stable ID |
| [State](#state) | Project-wide `memory/STATE.md` | One status item or task | Workstream or section |
| [Project Overview](#project-overview) | Root `OVERVIEW.md` | Navigation entry | Document or section |
| [Evidence](#evidence) | Inline material, file or collection | Individual piece of evidence | Location, path or link |

### Design

Organize `memory/design/` into domain folders. Maintain one evolving Markdown document per independent topic. Explain the problem and constraints for readers who missed the discussion. Describe the options, their trade-offs and what experiments revealed. Preserve useful explanations of why an approach failed.

Sections such as Problem, Options and Results are suggestions. Add, combine, reorder or omit them to suit the topic. Read the surrounding context as needed, then revise the affected section or passage. Git preserves earlier versions.

### Decisions

Store each decision that can take effect or be retired independently in its own UTF-8 `.yaml` file under `memory/decisions/`. Each file contains one YAML mapping. Create records as needed. Topic subdirectories are optional.

Cite a decision by its stable ID, which is unique within the project. Renaming or moving its file within the decisions directory preserves its identity.

| Field | Required | Meaning |
|---|---|---|
| `id` | Yes | Non-empty string that identifies the decision across file moves. |
| `title` | Yes | Non-empty, concise string that helps readers find the decision. |
| `decision` | Yes | Non-empty string that states what to do. Include temporary conditions here when they apply. |
| `rationale` | Yes | Non-empty string that gives the reasons for the choice. |
| `status` | Yes | `active` or `inactive`. Active means the decision has yet to be retired. Check its applicability to the current work. |
| `scope` | No | Non-empty string specifying a concrete boundary, such as a component or environment. Omit vague scopes such as “initial development.” |
| `decided_on` | No | Decision date in valid `YYYY-MM-DD` form. |
| `references` | No | List of mappings with two non-empty strings each, `relation` and `target`. |

This example is illustrative.

```yaml
id: DEC-example
title: Use plain text for parser fixtures
decision: Store parser fixtures as UTF-8 text.
rationale: Contributors can review input changes in a diff.
status: active
scope: Fixtures for the parser test suite
decided_on: "2026-12-21"
references:
  - relation: related_to
    target: ../design/memory/memory-structured-documents.md#decisions
```

Read each reference with the current record as its subject. Use `based_on` for a basis, `led_to` for an outcome it helped produce, `recorded_in` for where it was recorded and `related_to` for a general association. A target is another decision ID or a document path relative to the current file, optionally with an anchor.

Clarify wording in place when the decision's meaning stays the same. For a substantive change, create an active record with a new ID in a new file. In the same change, add `supersedes` to the new record pointing to the old ID and set the old record's status to `inactive`. Preserve the old decision, rationale, date and references. To trace the old record forward, find the record whose `supersedes` points to it. Derive `superseded_by` from that reference.

Review and retirement are explicit. This schema has no `expires_on`, `expires_when` or `review_when` fields or automatic expiry.

### Logs

Logs preserve the path to an outcome, including explorations that ended without a conclusion, attempts, results and blockers. They help another agent resume work. Check `STATE.md` for current progress, Decisions for applicable choices and their rationale, and Design for detailed proposals. An older entry shows what was known at the time. Verify that it still applies. The storage layer preserves historical entries regardless of age. Time-based retrieval and ranking policies remain open for future research.

The choices below define how to record an event. The [maintenance approaches](#implementation-approaches) compare who writes and checks it.

| Question | Options and trade-offs | Choice |
|---|---|---|
| How to express an event? | Natural-language Markdown is quick to write and read but harder to classify. Fixed Markdown tags aid filtering but force a category. YAML supports structured queries but adds fields to maintain. | Logs are written often and read selectively. Use short Markdown bullets with precise verbs such as discussed, proposed, confirmed, ran and verified. |
| Where to put each month? | A flat directory has shorter paths but grows crowded. Year directories group related months at the cost of one path level. | Group by year and keep the existing monthly filenames. |
| What to cite? | Date anchors are stable but can cover several events. Per-entry IDs give precision but add bookkeeping. On-demand IDs reduce that work but require choosing which events get one. | Cite the date by default. Link the original design, decision, PR or evidence within a bullet for finer detail. |
| How to correct the record? | Rewriting can simplify the account but obscures earlier understanding. Appending preserves both versions but readers must follow the correction. | Append on the recording day. For late reports and corrections, identify the earlier date and explain what was missing or changed. |

Store one UTF-8 Markdown file per month at `memory/logs/YYYY/logs-YYYY-MM.md`. Use an English month heading and a section for each project-local recording date. Append one natural-language line prefixed with `- ` at a time. Cite the daily heading, for example `logs-2026-12.md#2026-12-23`. Entries need no numbers, line references or fixed event tags.

This example illustrates an exploration and a later correction.

```markdown
# December 2026

## 2026-12-23

- Tried a smaller parser fixture and suspected that line endings caused the failure.

## 2026-12-24

- Corrected the 2026-12-23 hypothesis after reproducing the failure with both LF and CRLF. A missing field caused it.
```

### Knowledge

Knowledge captures a lesson or procedure that another agent can find and use independently. Describe the conditions that matter, such as the tool version, environment or symptom. Separate observations from verified conclusions. For example, a timeout on one runner is an observation. If you verified that increasing a specific limit fixed it, include the limit and the test you repeated.

Keep project proposals in Design and formal choices in Decisions. Knowledge can explain how to reproduce a test, diagnose a failure or use a tool. Keep closely related steps together when they solve one problem.

| Organization | Trade-off |
|---|---|
| One document per domain | Easy to browse initially, but unrelated advice becomes harder to find and cite as the document grows. |
| One file per entry | A short note is easy to read and revise. Separate supporting files can lose their connection to the note. |
| One folder per entry | Scripts, configurations, templates and examples travel with the instructions. A folder adds little value to a short note on its own. |

Both entry forms can coexist. A standalone note lives at `memory/knowledge/<name>.md`. In `memory/knowledge/<name>/`, only `KNOWLEDGE.md` is an entry. Other files, including Markdown examples and files in subdirectories, are resources. Storage leaves them untouched and never runs scripts.

Each entry starts with YAML front matter between two `---` lines, followed by free-form Markdown in UTF-8.

| Field | Required | Meaning |
|---|---|---|
| `id` | Yes | Non-empty string unique among the project's Knowledge entries, independent of the path. |
| `title` | Yes | Non-empty string naming the topic. |
| `description` | Yes | Non-empty string describing a situation, symptom or goal a reader can recognize before knowing the solution. |
| `status` | Yes | `active` means the entry has yet to be retired. Check its applicability before use. An `inactive` entry remains readable. The caller sets the status explicitly. Entries never expire automatically. |
| `references` | No | List of mappings with non-empty `relation` and `target` strings. Each points from this entry to a stable ID or a document path relative to the entry. |

For example, a short note in `report-tests.md` can describe how to record one test run in a designated design document.

```markdown
---
id: KNW-report-tests
title: Record a test run in a design document
description: Use after a test run when the caller has named the design document and section to update.
status: active
---
Confirm the target section and compare the run's inputs with the design's test conditions.
Summarize the result there, link the raw evidence and review the diff for unrelated edits.
```

To turn the note into a standard operating procedure, move it to `report-tests/KNOWLEDGE.md` and place a reviewed `summarize.py` beside it. The author can add a command such as `python summarize.py run.json` to the body and explain how to verify the generated summary against the raw results before editing the designated section.

Cite the stable ID and keep it when renaming, moving or converting the entry. Review relative links after a move because paths can change even when the ID stays the same. An agent decides whether to revise a passage, create another entry or retire one. Git tracks edits. Knowledge allows in-place revisions without requiring a successor or an append-only history.

### State

The project shares one `memory/STATE.md`, with sections by research direction when useful. A new contributor should be able to see the current goal, progress, parallel work, next steps and blockers without reconstructing them from Logs or Design.

Keep work awaiting scheduling separate from the confirmed plan. State may be the only record of a pending request. When updating it, preserve outstanding items and condense or remove details that no longer help someone resume work.

For example, 4 of 10 planned change requests are complete, CR-5 and CR-7 are underway in parallel, and a new request outside the plan awaits scheduling.

### Project Overview

The root `OVERVIEW.md` briefly introduces the project and its main components. Link to the current state, relevant designs and maintenance guidance. These main entry points are enough. A detailed index of individual memories remains an open question.

### Evidence

Evidence lets readers check a conclusion. It can be a one-sentence observation, a screenshot, a test log, a data file or a collection of raw results. Include it beside the claim, store it in `memory/evidence/` or link to an external source, whichever best fits the material.

Give readers enough context to trace the claim to the relevant observation or run. Check for sensitive information before sharing. The author chooses the format and location, with no required ID, folder structure or separate file.

## Implementation Approaches

Each example adds today's activity to the monthly log. Logs now combine template initialization from A with explicit appends from C. The caller chooses what to record and supplies the recording date. The trade-offs remain hypotheses to evaluate.

### A. Template-Based Initialization

**Overview.** The initializer supplies templates and rules. The agent reads the rules and authoritative Markdown log, checks the date and existing entries, then edits the log directly.

```mermaid
flowchart LR
    A[Initialize rules] --> B[Agent reads rules and monthly log]
    B --> C[Agent checks date and duplicates]
    C --> D[Agent adds today's bullet to Markdown]
```

- **Pros:** Easy to inspect and edit with ordinary tools.
- **Cons:** Checks depend on the agent remembering the rules.
- **Best fit:** Early experiments with changing conventions.

### B. Agent Editing + Programmatic Validation

**Overview.** The agent reads and edits the authoritative monthly Markdown log. A validator checks formatting, dates, duplicate headings and links, returning issues to the agent.

```mermaid
flowchart LR
    A[Agent reads log] --> B[Agent edits today's entry]
    B --> C{Validator finds issues?}
    C -->|Yes| B
    C -->|No| D[Keep Markdown changes]
```

- **Pros:** Repeatable checks can catch common editing mistakes.
- **Cons:** Checks require maintenance and may miss inaccurate claims.
- **Best fit:** Shared logs with stable formatting rules.

### C. Tool-Based Memory Operations

**Overview.** The agent supplies today's event to `append_log()`. The tool checks the entry and the target month, then appends to the last day or starts a later section in the authoritative Markdown log. A design edit could use `design_replace()`.

```mermaid
flowchart LR
    A[Agent calls append_log] --> B[Tool checks the target month and date]
    B --> C{Entry valid?}
    C -->|Yes| D[Tool appends Markdown]
    C -->|No| E[Return issue to agent]
```

- **Pros:** Centralizes recurring edits and checks.
- **Cons:** New editing patterns may require new operations.
- **Best fit:** Frequent, predictable updates across agents.

### D. Programmatic Representation (Code as File Content)

**Overview.** The agent reads and updates today's record in authoritative code or structured data. A generator validates the record and writes the monthly Markdown view.

```mermaid
flowchart LR
    A[Agent edits source record] --> B{Record valid?}
    B -->|No| A
    B -->|Yes| C[Generator writes monthly log]
    C --> D[Readers inspect Markdown]
```

- **Pros:** Multiple views can share a validated source.
- **Cons:** Regeneration can overwrite direct edits. Two-way editing needs reverse mapping and conflict handling to keep both representations consistent.
- **Best fit:** Projects that generate several views from stable records.
