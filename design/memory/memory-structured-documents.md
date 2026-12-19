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

## Proposed Document Structure

The following structure represents an initial proposal for discussion and experimentation.

| Document or Directory | Responsibility |
|---|---|
| `README.md` | Project introduction, vision, and general information. |
| `AGENTS.md` | Global agent instructions and engineering principles. |
| `OVERVIEW.md` | Project navigation and knowledge discovery. |
| `STATE.md` | Current project status, progress, and outstanding work. |
| `design/` | Research, architecture, and design documents. |
| `decisions/` | Significant decisions and their rationale. |
| `logs/` | Historical development activities and experiences. |
| `knowledge/` | Consolidated knowledge and reusable experience. |
| `drafts/` | Temporary proposals and working materials. |

The structure is expected to be initialized and managed programmatically by the memory module.

During the initial development of Daedalus, documents will be maintained manually and subsequently migrated as the module matures.
