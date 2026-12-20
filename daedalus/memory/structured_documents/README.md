# Structured document initialization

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

Run the tests from the source root with `python -m unittest discover -s tests -v`.
