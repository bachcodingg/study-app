"""Command line entry point. Each command lives in its own module under `register`."""

from __future__ import annotations

import argparse
import sys
from types import ModuleType

from rehearse import demo, marking_page, photos, plan, questions, report, runner
from rehearse.errors import RehearseError

COMMANDS: list[ModuleType] = [questions, plan, photos, marking_page, runner, report, demo]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rehearse", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    for module in COMMANDS:
        module.register(commands)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # Windows consoles default to a legacy code page
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.run(args) or 0
    except RehearseError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
