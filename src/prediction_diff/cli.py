"""One command for every Prediction Diff tool: ``prediction-diff SUBCOMMAND ...``.

The older ``mrf-*`` commands still work and point here, with a notice.
"""

from __future__ import annotations

import importlib
import sys

COMMANDS = {
    "import": ("prediction_diff.import_predictions", "Compare two releases and write the report"),
    "slices": ("prediction_diff.slice_finder", "Find groups named by metadata that got worse"),
    "discover": ("prediction_diff.discover", "Find groups of similar inputs that got worse"),
    "outcomes": (
        "prediction_diff.outcomes",
        "Turn one table, a row per case, into the inputs above",
    ),
    "demo": ("prediction_diff.demo", "Run the comparison on a bundled example, no files needed"),
}


def usage() -> str:
    lines = ["usage: prediction-diff COMMAND [ARGS...]", "", "commands:"]
    lines += [f"  {name:<9} {about}" for name, (_, about) in COMMANDS.items()]
    lines += [
        "",
        "options:",
        "  -h, --help     show this message",
        "  -V, --version  show the version",
        "",
        "Run prediction-diff COMMAND --help for each command's options.",
    ]
    return "\n".join(lines)


def run(command: str, args: list[str]) -> int:
    module = importlib.import_module(COMMANDS[command][0])
    sys.argv = [f"prediction-diff {command}", *args]
    result = module.main()
    return result if isinstance(result, int) else 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help"):
        print(usage())
        return 0 if args else 2
    if args[0] in ("-V", "--version"):
        from prediction_diff import __version__

        print(f"prediction-diff {__version__}")
        return 0
    if args[0] not in COMMANDS:
        print(f"prediction-diff: unknown command {args[0]!r}\n\n{usage()}", file=sys.stderr)
        return 2
    return run(args[0], args[1:])


def _legacy(command: str) -> int:
    print(
        f"note: mrf-{command} is now 'prediction-diff {command}'; the old name will be removed "
        "in a later release.",
        file=sys.stderr,
    )
    return run(command, sys.argv[1:])


def mrf_import() -> int:
    return _legacy("import")


def mrf_slices() -> int:
    return _legacy("slices")


def mrf_discover() -> int:
    return _legacy("discover")


def mrf_outcomes() -> int:
    return _legacy("outcomes")


if __name__ == "__main__":
    raise SystemExit(main())
