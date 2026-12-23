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
python -m pip install -r daedalus/memory/structured_documents/requirements-decisions.txt
```

The API takes an initialized project root with a real `memory/decisions/` directory. It searches the YAML files under that directory by ID, including records in topic subdirectories. Creation writes directly into the decisions directory. Pass a plain `.yaml` filename to choose the name. The API generates `DEC-` plus a UUID4 when the input has no ID and defaults the status to `active`. Creation and replacement return the new file path and record.

Run this example with Python from the source root. It uses a temporary project and simulates a language change for an example CLI.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from daedalus.memory.structured_documents import initialize
from daedalus.memory.structured_documents.decisions import (
    create_decision, load_decision, supersede_decision, validate_decision,
)

with TemporaryDirectory() as directory:
    root = Path(directory)
    assert not initialize(root).conflicts

    python_path, original = create_decision(root, {
        "title": "Choose the example CLI language",
        "decision": "Implement the example CLI in Python.",
        "rationale": "The prototype uses the standard library.",
        "scope": "Example CLI prototype",
    }, filename="python.yaml")
    old_id = original["id"]
    assert load_decision(root, old_id) == original

    rust_path, successor = supersede_decision(root, old_id, {
        "title": "Package the example CLI as a native binary",
        "decision": "Implement the example CLI in Rust.",
        "rationale": "Distribute it as a standalone native binary.",
    }, filename="rust.yaml")

    old = load_decision(root, old_id)
    new = load_decision(root, successor["id"])
    validate_decision(old)
    validate_decision(new)
    assert old == {**original, "status": "inactive"}
    assert new["status"] == "active"
    assert new["references"] == [{"relation": "supersedes", "target": old_id}]

    for path in (python_path, rust_path):
        print(path.name)
        print(path.read_text(encoding="utf-8"), end="")
    print("Both records validated. The successor points to the inactive decision.")
```

Validation checks record fields and reference structure. The API resolves the old ID during replacement. It reports malformed records and duplicate IDs found on disk, and raises `KeyError` when a requested ID is missing. General reference targets are recorded as supplied.

Write operations use a temporary exclusive lock file to reject overlapping API writes. Replacement creates the successor and atomically replaces the old YAML file with an inactive version. The old field values are preserved, and YAML formatting and comments may change. If replacing the old file fails, the operation removes the successor. Readers can observe intermediate state because the two files are updated separately. A crash can leave a partial change or a stale `.decisions-write.lock`. Check the records and remove a stale lock only after confirming the writer has stopped. Coordinate manual edits with API writes.

Run the tests from the source root with `python -m unittest discover -s tests -v`.
