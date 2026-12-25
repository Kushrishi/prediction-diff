"""What a person sees at the terminal: summaries, versions and input errors."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import prediction_diff
from prediction_diff import cli
from prediction_diff.import_predictions import main as import_main
from prediction_diff.outcomes import main as outcomes_main
from prediction_diff.slice_finder import main as slices_main

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "examples" / "deployment_comparison"
SLICES = ROOT / "examples" / "slice_finder"


def run_import(*args):
    return import_main([str(arg) for arg in args])


def test_version(capsys):
    assert cli.main(["--version"]) == 0
    assert capsys.readouterr().out == f"prediction-diff {prediction_diff.__version__}\n"
    assert prediction_diff.__version__ != "0+unknown"


def test_import_prints_short_summary_by_default(tmp_path, capsys):
    output = tmp_path / "report"
    assert run_import(SLICES / "policy.json", SLICES / "predictions.csv", output) == 0
    out = capsys.readouterr().out
    assert out.startswith("Prediction Diff: limit violated (no gate set, so exit status stays 0)\n")
    assert "899" in out and "48 newly wrong, 10 fixed" in out
    assert str(output / "index.html") in out
    assert len(out.splitlines()) < 20


def test_bare_fail_on_regression_means_violation(tmp_path, capsys):
    output = tmp_path / "report"
    status = run_import(
        "--fail-on-regression", SLICES / "policy.json", SLICES / "predictions.csv", output
    )
    assert status == 1
    assert capsys.readouterr().out.startswith("Prediction Diff: blocked\n")


@pytest.mark.parametrize("flag", ["--fail-on", "--fail-on-regression"])
def test_named_gate_and_old_flag(tmp_path, capsys, flag):
    output = tmp_path / "report"
    args = [SLICES / "policy.json", SLICES / "predictions.csv", output, flag, "never", "--json"]
    assert run_import(*args) == 0
    assert json.loads(capsys.readouterr().out)["gate"] == {"fail_on": "never", "failed": False}


def test_old_flag_is_hidden_from_help(capsys):
    with pytest.raises(SystemExit):
        import_main(["--help"])
    out = capsys.readouterr().out
    assert "--fail-on-regression" in out and "--fail-on " not in out


def test_existing_output_needs_force(tmp_path, capsys):
    output = tmp_path / "report"
    assert run_import(DEPLOY / "policy.json", DEPLOY / "predictions.csv", output) == 0
    capsys.readouterr()
    assert run_import(DEPLOY / "policy.json", DEPLOY / "predictions.csv", output) == 2
    err = capsys.readouterr().err
    assert "already exists" in err and "--force" in err and "usage:" not in err
    (output / "index.html").write_text("old")
    assert run_import(DEPLOY / "policy.json", DEPLOY / "predictions.csv", output, "--force") == 0
    assert (output / "index.html").read_text() != "old"


def test_force_refuses_a_folder_that_is_not_a_report(tmp_path, capsys):
    output = tmp_path / "mine"
    output.mkdir()
    (output / "notes.txt").write_text("keep")
    assert run_import(DEPLOY / "policy.json", DEPLOY / "predictions.csv", output, "--force") == 2
    assert "not a Prediction Diff report" in capsys.readouterr().err
    assert (output / "notes.txt").read_text() == "keep"


def bad_inputs(tmp_path):
    policy = tmp_path / "policy.json"
    policy.write_text(
        json.dumps(
            {
                "cases": [{"case_id": "a", "expected": "x"}, {"case_id": "b", "expected": "y"}],
                "slices": [{"name": "all", "case_ids": ["a", "b"]}],
                "declared_changes": {},
            }
        )
    )
    return policy


@pytest.mark.parametrize(
    ("csv_text", "expected"),
    [
        ("a,b\n1,2\n", "found a,b"),
        ("release_id,case_id,observed\nbaseline,a,x\nbaseline,b,y\n", "found releases: baseline"),
        (
            "release_id,case_id,observed\nbaseline,a,x\nbaseline,b,y\ncandidate,a,x\n"
            "candidate,c,y\n",
            "no prediction for 1 policy case(s): 'b'; 1 case ID(s) not in the policy: 'c'",
        ),
    ],
)
def test_csv_errors_name_the_file_and_what_was_found(tmp_path, capsys, csv_text, expected):
    predictions = tmp_path / "predictions.csv"
    predictions.write_text(csv_text)
    assert run_import(bad_inputs(tmp_path), predictions, tmp_path / "out") == 2
    err = capsys.readouterr().err
    assert err.startswith(f"prediction-diff import: error: {predictions}: ")
    assert expected in err
    assert "usage:" not in err and "pydantic" not in err and "Errno" not in err
    assert not (tmp_path / "out").exists()


def test_missing_file_and_swapped_arguments(tmp_path, capsys):
    assert run_import(tmp_path / "nope.json", DEPLOY / "predictions.csv", tmp_path / "o") == 2
    assert f"{tmp_path / 'nope.json'}: file not found" in capsys.readouterr().err
    assert run_import(DEPLOY / "predictions.csv", DEPLOY / "policy.json", tmp_path / "o") == 2
    err = capsys.readouterr().err
    assert "not valid JSON" in err and "looks like a CSV file" in err


def test_unknown_slice_case_is_named(tmp_path, capsys):
    policy = bad_inputs(tmp_path)
    value = json.loads(policy.read_text())
    value["slices"][0]["case_ids"].append("zz")
    policy.write_text(json.dumps(value))
    predictions = tmp_path / "p.csv"
    predictions.write_text(
        "release_id,case_id,observed\nbaseline,a,x\nbaseline,b,y\ncandidate,a,x\ncandidate,b,x\n"
    )
    assert run_import(policy, predictions, tmp_path / "out") == 2
    assert "slice 'all' lists 1 case ID(s) that are not in cases: 'zz'" in (capsys.readouterr().err)


def test_slices_errors_name_the_metadata_file(tmp_path, capsys):
    metadata = tmp_path / "meta.csv"
    metadata.write_text("case_id,source\ndigits-1,a\n")
    status = slices_main(
        [str(SLICES / "policy.json"), str(SLICES / "predictions.csv"), str(metadata)]
    )
    assert status == 2
    err = capsys.readouterr().err
    assert err.startswith(f"prediction-diff slices: error: {metadata}: no row for 898")


def test_outcomes_force(tmp_path, capsys):
    outcomes = tmp_path / "o.csv"
    outcomes.write_text("case_id,baseline,candidate\nq1,pass,fail\nq2,pass,pass\n")
    folder = tmp_path / "inputs"
    assert outcomes_main([str(outcomes), str(folder)]) == 0
    assert outcomes_main([str(outcomes), str(folder)]) == 2
    assert "--force" in capsys.readouterr().err
    assert outcomes_main([str(outcomes), str(folder), "--force"]) == 0


def test_every_flag_has_help():
    for name in cli.COMMANDS:
        result = subprocess.run(
            [sys.executable, "-m", "prediction_diff.cli", name, "--help"],
            capture_output=True,
            text=True,
            check=True,
        )
        lines = result.stdout.splitlines()
        options = lines[next(i for i, line in enumerate(lines) if line == "options:") :]
        for index, line in enumerate(options[1:], start=1):
            stripped = line.strip()
            # A flag on its own line must be followed by its help text.
            if line.startswith("  -") and "  " not in stripped:
                follow = options[index + 1] if index + 1 < len(options) else ""
                assert follow.startswith(" " * 10), f"{name}: no help for {stripped}"
