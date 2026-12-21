"""The installed package must hold everything the command line needs and nothing it does not.

The study code (experiments, training, attribution) stays in the repository but is left out
of the wheel by an exclude list in pyproject.toml. These tests fail if a command starts to
import an excluded module, or if the list names a file that no longer exists.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _excluded_modules() -> set[str]:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    entries = config["tool"]["hatch"]["build"]["targets"]["wheel"]["exclude"]
    modules = set()
    for entry in entries:
        assert (ROOT / entry).exists(), f"pyproject.toml excludes a missing path: {entry}"
        path = Path(entry)
        if path.suffix == ".py":
            modules.add("prediction_diff." + path.stem)
    return modules


def test_commands_do_not_import_excluded_modules() -> None:
    script = (
        "import importlib, json, sys\n"
        "import prediction_diff.cli as cli\n"
        "for module, _ in cli.COMMANDS.values():\n"
        "    importlib.import_module(module)\n"
        "print(json.dumps(sorted(m for m in sys.modules if m.startswith('prediction_diff'))))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True, cwd=ROOT
    )
    loaded = set(json.loads(result.stdout))
    assert "prediction_diff.import_predictions" in loaded
    assert not loaded & _excluded_modules()


def test_every_source_module_is_either_shipped_or_excluded_on_purpose() -> None:
    excluded = _excluded_modules()
    shipped = {
        "prediction_diff." + path.stem
        for path in (ROOT / "src" / "prediction_diff").glob("*.py")
        if "prediction_diff." + path.stem not in excluded
    }
    # A new study module must be added to the exclude list; a new tool module to this set.
    assert shipped == {
        "prediction_diff.__init__",
        "prediction_diff.__main__",
        "prediction_diff.case_previews",
        "prediction_diff.cli",
        "prediction_diff.demo",
        "prediction_diff.discover",
        "prediction_diff.flip_metrics",
        "prediction_diff.import_predictions",
        "prediction_diff.input_errors",
        "prediction_diff.investigation_report",
        "prediction_diff.lineage",
        "prediction_diff.outcomes",
        "prediction_diff.prediction_assessment",
        "prediction_diff.prediction_sources",
        "prediction_diff.release_compare",
        "prediction_diff.repair_compare",
        "prediction_diff.slice_finder",
        "prediction_diff.specificity",
        "prediction_diff.trust_output",
    }


def test_demo_data_is_shipped() -> None:
    from prediction_diff import demo

    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    excluded = config["tool"]["hatch"]["build"]["targets"]["wheel"]["exclude"]
    assert not any(entry.startswith("src/prediction_diff/demo_data") for entry in excluded)
    for name in demo.DATA_FILES:
        assert (ROOT / "src" / "prediction_diff" / "demo_data" / name).is_file(), name
