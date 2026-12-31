# Structured Document Memory

Daedalus provides starter documents for software projects. A planned Nebula integration would offer them by default when creating a project.

## Initialization

Initialize at project creation or, for existing projects, only on explicit request. Opening a project leaves its layout intact. People and agents edit the files directly.

Run the examples from the source repository root with Python 3.10 or later (standard library only). The target project directory must already exist.

### Command line

Replace `.` with the target directory. The first command previews changes without writing. The second creates missing files and directories.

```sh
python -m daedalus.memory.structured_documents init --root . --dry-run
python -m daedalus.memory.structured_documents init --root .
```

### Python API

Set `project_root` to the target directory as a `str` or `pathlib.Path`.

```python
from daedalus.memory.structured_documents import initialize

plan = initialize(project_root, dry_run=True)
print(plan.pending, plan.conflicts)
```

After reviewing the plan, call `result = initialize(project_root)` to add missing items.

`InitializationResult` lists targets still to create in `pending`, newly created paths in `created` and errors by path in `conflicts`. A path in `skipped` means only that the target already exists.

Preflight conflicts prevent all writes. A later write error can leave partial results.

### Existing projects

If initialization skips `AGENTS.md` or `OVERVIEW.md`, check that they guide agents to project memory and merge any missing guidance by hand. Verify ignore rules before using `memory/drafts/` for local drafts.

For Decisions and Knowledge, initialization adds a blank `INDEX.md` and an `entries/` directory wherever missing. It leaves existing records in place and never rebuilds indexes.

## Recovering an interrupted append

For projects that used the earlier log writer, see the [archived recovery instructions](https://github.com/yuzequn095/Daedalus/blob/32413374d93ee7c243414931f227c8842033aa9c/daedalus/memory/structured_documents/README.md#recovering-an-interrupted-append).

## Tests

From the repository root, run the structured document tests using only the Python standard library.

```sh
python -m unittest discover -s tests -p "test_structured_documents.py" -v
```
