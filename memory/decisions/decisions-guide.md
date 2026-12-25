# Decisions Guide

Record choices that future contributors will need to understand. One YAML file per decision makes it easy to cite a stable ID even if the file moves.

```yaml
id: DEC-fixtures
title: Parser fixture format
decision: Store parser fixtures as plain text.
rationale: Reviewers can inspect input changes in Git.
status: active
```

Clarify wording in place. If the choice changes substantially, consider a new decision that links to the old ID with `supersedes`. Mark the earlier decision `inactive` to retain its rationale.
