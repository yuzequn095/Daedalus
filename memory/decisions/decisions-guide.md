# Decisions Guide

Record each choice in `entries/<id>.yaml`. Keep its ID stable so contributors can cite it even if the file moves.

```yaml
id: DEC-fixtures
title: Parser fixture format
decision: Store parser fixtures as plain text.
rationale: Reviewers can inspect input changes in Git.
status: active
```

Clarify wording in place. If the choice changes substantially, consider a new decision that links to the old ID with `supersedes`. Mark the earlier decision `inactive` to retain its rationale.

Update [INDEX.md](./INDEX.md) when you add, move, rename or delete a decision, or change its title or status. For both active and inactive decisions, link the exact `title` to `./entries/<id>.yaml` and copy the `status`.

If the index is missing or has no match, check `entries/` directly and repair any omissions.
