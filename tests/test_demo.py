"""``prediction-diff demo`` runs the normal comparison on a bundled copy of an example."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from prediction_diff import demo
from prediction_diff.import_predictions import import_predictions

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "slice_finder"
BUNDLED = ROOT / "src" / "prediction_diff" / "demo_data"


@pytest.mark.parametrize("name", ["policy.json", "predictions.csv", "metadata.csv"])
def test_bundled_inputs_are_the_slice_finder_example(name: str) -> None:
    assert (BUNDLED / name).read_bytes() == (EXAMPLE / name).read_bytes()


def test_bundled_provenance_is_the_example_provenance() -> None:
    assert (BUNDLED / "provenance.json").read_bytes() == (EXAMPLE / "provenance.json").read_bytes()
    notes = (BUNDLED / "README.md").read_text(encoding="utf-8")
    assert "CC BY 4.0" in notes and "10.24432/C50P49" in notes


def test_demo_result_equals_a_plain_import_of_the_example(tmp_path: Path) -> None:
    from_demo = demo.run_demo(tmp_path / "demo")
    direct = import_predictions(
        EXAMPLE / "policy.json", EXAMPLE / "predictions.csv", tmp_path / "direct"
    )
    assert json.dumps(from_demo, sort_keys=True) == json.dumps(direct, sort_keys=True)
    for name in demo.DATA_FILES:
        assert (tmp_path / "demo" / "inputs" / name).is_file()
    assert (tmp_path / "demo" / "report" / "index.html").is_file()


def test_demo_prints_the_summary_and_the_next_step(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    assert demo.main([]) == 0
    out = capsys.readouterr().out
    assert out.startswith(demo.ABOUT + "\n")
    assert "Prediction Diff: blocked" in out
    assert str(Path("prediction-diff-demo") / "report" / "index.html") in out
    assert "prediction-diff slices " in out


def test_demo_json(tmp_path: Path, capsys) -> None:
    assert demo.main([str(tmp_path / "out"), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["inputs"] == str(tmp_path / "out" / "inputs")
    assert result["paired_outcomes"]["case_count"] == 899
    assert result["gate"] == {"fail_on": "violation", "failed": True}


def test_demo_refuses_an_existing_folder_without_force(tmp_path: Path, capsys) -> None:
    assert demo.main([str(tmp_path / "out")]) == 0
    assert demo.main([str(tmp_path / "out")]) == 2
    assert "add --force" in capsys.readouterr().err
    assert demo.main([str(tmp_path / "out"), "--force"]) == 0


def test_force_does_not_replace_a_folder_that_is_not_a_demo(tmp_path: Path, capsys) -> None:
    other = tmp_path / "other"
    other.mkdir()
    (other / "keep.txt").write_text("mine")
    assert demo.main([str(other), "--force"]) == 2
    assert "not a Prediction Diff demo folder" in capsys.readouterr().err
    assert (other / "keep.txt").read_text() == "mine"


def test_demo_runs_from_the_command_line(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "prediction_diff", "demo", "--json"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["limit_evidence"]["declared_limits"] == 1


def test_demo_verdict_matches_the_browser_demo(tmp_path: Path) -> None:
    """The terminal and browser demos apply the same gate, so they print the same verdict."""
    import re

    from prediction_diff.import_predictions import verdict

    worker = (Path(__file__).resolve().parents[1] / "web" / "worker.js").read_text(encoding="utf-8")
    browser_gate = re.search(r'^GATE = "([a-z]+)"$', worker, re.M).group(1)
    assert browser_gate == demo.DEMO_GATE
    report = demo.run_demo(tmp_path / "demo")
    assert verdict(report["candidate"], browser_gate) == "blocked"
