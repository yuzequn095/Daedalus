"""Command-line entry point for template initialization."""

import argparse
import sys

from . import initialize


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init"])
    parser.add_argument("--root", required=True, help="existing project directory")
    parser.add_argument("--dry-run", action="store_true", help="preview without writing")
    args = parser.parse_args()

    result = initialize(args.root, dry_run=args.dry_run)
    for path in result.pending:
        print(f"pending: {path}")
    for path in result.created:
        print(f"created: {path}")
    for path in result.skipped:
        print(f"skipped: {path}")
    for path, reason in result.conflicts.items():
        print(f"conflict: {path}: {reason}", file=sys.stderr)
    return 1 if result.conflicts else 0


if __name__ == "__main__":
    sys.exit(main())
