"""``prediction-diff demo``: run the normal comparison on a bundled example, no files needed.

The example is a copy of ``examples/slice_finder`` (see ``demo_data/README.md``): a digits
classifier retrained after a cleaning step dropped the fainter training images. The demo
writes the inputs to ``FOLDER/inputs`` and runs ``prediction-diff import`` on them into
``FOLDER/report``, exactly as a user would. It adds nothing to the comparison itself.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections.abc import Sequence
from importlib.resources import files
from pathlib import Path

from prediction_diff.import_predictions import import_predictions, json_result, terminal_summary
from prediction_diff.input_errors import InputError
from prediction_diff.input_errors import report as report_error

DATA_FILES = ("policy.json", "predictions.csv", "metadata.csv", "provenance.json", "README.md")
DEFAULT_FOLDER = Path("prediction-diff-demo")
# The browser demo and the GitHub Action default both apply this gate, so the verdict matches.
DEMO_GATE = "violation"
ABOUT = "Prediction Diff demo: a digits model retrained after faint images were dropped"


def _is_demo_folder(folder: Path) -> bool:
    return (folder / "inputs" / "policy.json").is_file() and (
        folder / "report" / "plan.json"
    ).is_file()


def write_inputs(folder: Path) -> Path:
    """Copy the bundled example files into ``folder/inputs`` and return that path."""
    inputs = folder / "inputs"
    inputs.mkdir(parents=True)
    source = files("prediction_diff") / "demo_data"
    for name in DATA_FILES:
        (inputs / name).write_bytes((source / name).read_bytes())
    return inputs


def run_demo(folder: Path = DEFAULT_FOLDER, force: bool = False) -> dict:
    """Write the example inputs and the report into ``folder``; return the import report."""
    if folder.exists():
        if not force:
            raise InputError(folder, "already exists; add --force to replace it")
        if not folder.is_dir():
            raise InputError(folder, "exists and is not a folder; not replacing it")
        if any(folder.iterdir()) and not _is_demo_folder(folder):
            raise InputError(
                folder, "exists and is not a Prediction Diff demo folder; not replacing it"
            )
        shutil.rmtree(folder)
    inputs = write_inputs(folder)
    return import_predictions(inputs / "policy.json", inputs / "predictions.csv", folder / "report")


def summary(report: dict, folder: Path) -> str:
    """The demo's printed text: what the example is, the usual summary and a next step."""
    inputs = folder / "inputs"
    slices = " ".join(
        str(inputs / name) for name in ("policy.json", "predictions.csv", "metadata.csv")
    )
    return (
        f"{ABOUT}\n"
        f"Inputs written to {inputs}\n\n"
        f"{terminal_summary(report, DEMO_GATE, folder / 'report')}\n"
        f"The demo applies the {DEMO_GATE} gate, as the browser demo and the GitHub Action do,\n"
        "but always exits 0; prediction-diff import has no gate unless you set one.\n\n"
        "Next, find which groups of digits got worse:\n"
        f"  prediction-diff slices {slices}\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="prediction-diff demo",
        description="Run the comparison on a bundled example: a digits classifier retrained "
        "after a cleaning step dropped faint training images. Writes the inputs and the HTML "
        "report into FOLDER.",
        epilog="Exit status: 0 on success, 2 when FOLDER cannot be written.",
    )
    parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        default=DEFAULT_FOLDER,
        help=f"Folder for the inputs and the report (default: {DEFAULT_FOLDER})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the full result as JSON instead of the short summary",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace the folder if it holds an earlier demo",
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        report = run_demo(args.folder, args.force)
    except (OSError, ValueError) as error:
        return report_error("demo", error)
    if args.json:
        result = json_result(report, DEMO_GATE, args.folder / "report")
        result = {"inputs": str(args.folder / "inputs"), **result}
        print(json.dumps(result, indent=2))
    else:
        print(summary(report, args.folder), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
