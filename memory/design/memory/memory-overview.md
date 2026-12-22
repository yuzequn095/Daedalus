# Memory Architecture

## Overview

Memory is a fundamental research direction within Daedalus.

It explores how AI systems can retain, organize, and utilize accumulated knowledge and experience over time, enabling past interactions to meaningfully influence future behavior.

## Motivation

Long-running AI-assisted projects face recurring challenges as information accumulates and context changes.

- Loss of previously established requirements and constraints.
- Repeated investigations and discussions.
- Inconsistent understanding across sessions, agents, and models.
- Loss of historical decisions and their rationale.
- Increasing context consumption.

Effective memory capabilities are essential to maintaining continuity and supporting the long-term evolution of intelligence systems.

## Long-Term Vision

Daedalus aims to support intelligence systems that accumulate knowledge, experience, and an evolving understanding of their users throughout their lifetime.

As underlying models, providers, frameworks, and interaction paradigms change, accumulated memory should remain accessible and meaningful.

The long-term objective is to preserve continuity while allowing intelligence itself to evolve.

## Current Research Objective

The initial research focus is **Project Memory**.

The objective is to enable AI agents to maintain a consistent understanding of long-running projects, including their requirements, designs, decisions, development history, and current progress.

Daedalus itself will serve as an initial experimental environment.

## Memory Lifecycle

We study four recurring activities. New evidence or feedback can prompt a review of earlier memories at any time.

| Activity | Research questions |
|---|---|
| Formation and Writing | Which experiences, corrections, and decisions are worth keeping? When should an agent create or update a record? |
| Representation and Storage | What is the smallest useful unit for each memory type? How should its format and structure preserve scope, sources, and relationships? |
| Consolidation and Review | How should agents reconcile conflicting records, correct errors, and decide what to retain, retire, or delete? |
| Retrieval and Use | Which memories still apply to the current task? How should they guide the agent's next action? |

Evaluation spans the lifecycle. Can a future agent recover a decision and its rationale, recognize when it no longer applies, and act accordingly?

We will first study how agents write and store project memories. We favor letting each kind of memory document use a structure suited to how it is updated. Specific file formats and any shared fields remain open questions.

## Approaches Under Consideration

- [Structured Documents](./memory-structured-documents.md) — Organizing and maintaining project memory through structured, interconnected documents.

## References

- [Memory in the Age of AI Agents](https://arxiv.org/abs/2512.13564)
- [LongMemEval](https://arxiv.org/abs/2410.10813)
- [Effective Context Engineering for AI Agents — Anthropic](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
