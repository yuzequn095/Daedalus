# Structured Document Memory

Daedalus provides starter documents for software projects. A planned Nebula integration would offer them by default when creating a project.

## Initialization

Initialize at project creation or on explicit request. Opening a project uses its existing layout.

People and agents edit the files directly. They can change formats, add or remove directories, and merge or delete records. We will observe how projects maintain these documents before deciding which tools to add.

Run from the source repository root with Python 3.10 or later. Only the standard library is needed.

```sh
python -m daedalus.memory.structured_documents init --root . --dry-run
python -m daedalus.memory.structured_documents init --root .
```

Replace `.` with an existing project directory. The preview lists missing files and directories without writing. Initialization stops before writing if preflight finds conflicts.

For Decisions and Knowledge, initialization adds an empty `INDEX.md` and an `entries/` directory wherever missing. It preserves existing files, leaves records in place and never builds indexes from their contents.

## Recovering an interrupted append

For projects that used the earlier log writer, see the [archived recovery instructions](https://github.com/yuzequn095/Daedalus/blob/32413374d93ee7c243414931f227c8842033aa9c/daedalus/memory/structured_documents/README.md#recovering-an-interrupted-append).

## Tests

From the repository root, run the structured document tests using only the Python standard library.

```sh
python -m unittest discover -s tests -p "test_structured_documents.py" -v
```
