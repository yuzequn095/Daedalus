# Structured Document Memory

## Initialization

Run from the source repository root with Python 3.10 or later. The initializer uses only the standard library.

```sh
python -m daedalus.memory.structured_documents init --root . --dry-run
python -m daedalus.memory.structured_documents init --root .
```

Replace `.` with any existing project directory. Preview lists missing files as pending. Initialization creates up to seven documents and `memory/.gitignore`. It skips existing files, so update existing navigation and move older records manually.

A conflict returns a nonzero exit code. Resolve path conflicts or merge a missing `/drafts/` rule manually and rerun. Preflight conflicts prevent writes. An I/O failure during creation can leave earlier files in place.

For existing projects, copy any missing lock rules from the [ignore template](./templates/.gitignore.tmpl) into `memory/.gitignore`. Initialization preserves your existing rules.

```python
from daedalus.memory.structured_documents import initialize

result = initialize(".", dry_run=True)
print(result.pending, result.created, result.skipped, result.conflicts)
```

## Decision records

Install the optional PyYAML dependency shared by Decisions and Knowledge from the source root.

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

This appends one bullet to `memory/logs/2026/logs-2026-12.md`. For corrections, use the recording date and mention the earlier date in the text.

### Migrating flat monthly logs

Pause writes and back up the logs. If both paths exist, compare and reconcile the files before moving anything. Move `memory/logs/logs-YYYY-MM.md` to `memory/logs/YYYY/logs-YYYY-MM.md` and update relative links to and from the file.

Check the UTF-8 encoding, English month heading (e.g. `# December 2026`), ascending `## YYYY-MM-DD` sections and single-line `- ` bullets. Older files may lack the month heading. Review and convert incompatible formatting by hand, preserving all entries in order. Neither initialization nor `append_log` migrates old logs automatically.

### Recovering an interrupted append

If a live writer holds the monthly lock, leave it in place and retry after the writer finishes. Lock age alone cannot establish that a writer has stopped.

After an interruption or missing confirmation, pause writes to that month, confirm the original process has stopped and compare the file's tail with the intended event.

- If the entry is **complete**, keep it and skip the retry. Repeating the call would add another entry.
- If the entry is **missing**, retry once the file is consistent and the stale lock is cleared.
- If the entry is **partial**, back up the file before repairing only the bytes you can attribute to the failed append. If uncertain, stop and report the discrepancy.

Remove only the confirmed stale `memory/logs/.logs-YYYY-MM.lock` for that month after verifying the file is consistent.

## Project knowledge

Use the [PyYAML installation command](#decision-records) above. Run this example once in an initialized temporary project where Python can import Daedalus.

```python
from daedalus.memory.structured_documents.knowledge import (
    create_knowledge, load_knowledge, update_knowledge,
)

note = create_knowledge(
    ".", "report-tests",
    title="Record a test run",
    description="Use when a test run has a designated design section.",
    body="Check the target section and link the raw results.\n",
)
entry = load_knowledge(".", note.id)
print(entry.path, entry.metadata["title"], entry.body)
update_knowledge(".", entry.id, body=entry.body + "Review the diff.\n")
```

The first call creates `memory/knowledge/report-tests.md`. To start with a resource folder, pass `folder=True` when creating the entry. Place scripts, templates and examples beside `report-tests/KNOWLEDGE.md` or in its subdirectories. Storage never runs them.

To convert a note, move the file to the folder's `KNOWLEDGE.md`, keep its ID and check relative links. Lookup scans both layouts by ID. To retire an entry, call `update_knowledge(".", entry.id, status="inactive")`. You can still load it. Editing metadata rewrites the YAML formatting. Body-only edits preserve the original front matter.

Creating entries requires a filesystem that supports hard links to publish a complete file without overwriting an existing one. If a write is interrupted, confirm the writer has stopped and inspect the entry before removing a stale `memory/knowledge/.knowledge-write.lock`.

## Tests

Run the tests from the source root with `python -m unittest discover -s tests -v`.
