# Structured Document Memory

## Initialization

Run from the source repository root with Python 3.10 or later. The initializer uses only the standard library.

```sh
python -m daedalus.memory.structured_documents init --root . --dry-run
python -m daedalus.memory.structured_documents init --root .
```

Replace `.` with any existing project directory. Preview lists missing files as pending. Initialization creates up to seven documents and `memory/.gitignore`. It skips existing files, so update existing navigation and move older records manually.

A conflict returns a nonzero exit code. Resolve path conflicts or merge a missing `/drafts/` rule manually and rerun. Preflight conflicts prevent writes. An I/O failure during creation can leave earlier files in place.

```python
from daedalus.memory.structured_documents import initialize

result = initialize(".", dry_run=True)
print(result.pending, result.created, result.skipped, result.conflicts)
```

## Decision records

Install the optional Decisions dependency from the source root.

```sh
python -m pip install -r daedalus/memory/structured_documents/decisions/requirements.txt
```

Run this example in an initialized project where Python can import Daedalus and the Decisions dependency is installed. Use a temporary project to try it out, since it writes a real decision record in the current project.

```python
from daedalus.memory.structured_documents.decisions import create_decision, load_decision

_, record = create_decision(".", {
    "title": "Parser fixture format",
    "decision": "Store parser fixtures as plain text.",
    "rationale": "Reviewers can inspect fixture changes in Git.",
})
print(load_decision(".", record["id"])["decision"])
```

When a choice changes, call `supersede_decision(".", old_id, new_record)` with the previous ID and the new content. Replacement updates two files. If interrupted, check both records and confirm the writer has stopped before removing a stale `.decisions-write.lock`.

## Project logs

Run this example in an initialized temporary project where Python can import Daedalus. Logs use only the standard library. Pass the project's local recording date and one line of text without a bullet prefix.

```python
from daedalus.memory.structured_documents.logs import append_log

append_log(".", date="2026-12-23", entry="Tested a smaller parser fixture.")
```

This appends one bullet to `memory/logs/2026/logs-2026-12.md`. For corrections, use the recording date and mention the earlier date in the text. If a writer holds the monthly lock, retry after it finishes. Migrate any flat file for the same month before appending.

## Tests

Run the tests from the source root with `python -m unittest discover -s tests -v`.
