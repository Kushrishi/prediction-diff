import csv
import json
import sys

import pytest

from prediction_diff.flip_metrics import clopper_pearson, paired_difference_interval
from prediction_diff.import_predictions import import_predictions, main
from prediction_diff.investigation_report import reopen


def inputs(tmp_path):
    policy = tmp_path / "policy.json"
    policy.write_text(
        json.dumps(
            {
                "cases": [{"case_id": "a", "expected": "yes"}, {"case_id": "b", "expected": "no"}],
                "slices": [{"name": "all", "case_ids": ["a", "b"], "maximum_accuracy_drop": 0.0}],
                "declared_changes": {"candidate": "<script>unsafe</script>"},
            }
        )
    )
    predictions = tmp_path / "predictions.csv"
    with predictions.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["release_id", "case_id", "observed"])
        writer.writerows(
            [
                (r, c, label)
                for r, labels in [
                    ("baseline", ["yes", "no"]),
                    ("candidate", ["no", "no"]),
                    ("../repair", ["yes", "no"]),
                ]
                for c, label in zip(["a", "b"], labels, strict=True)
            ]
        )
    return policy, predictions


def test_import_roundtrip_and_unknown_cost(tmp_path):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    report = import_predictions(policy, predictions, output)
    plan, reopened, records = reopen(output)
    assert report["assessment"] == reopened["assessment"]
    assert report["assessment"]["successful_repairs"] == ["../repair"]
    assert plan["models_executed"] is False
    assert all(r["wall_seconds"] is None for r in records)
    assert (output / "source-predictions.csv").read_bytes() == predictions.read_bytes()
    page = (output / "index.html").read_text()
    assert "Unknown: these predictions were imported" in page
    assert "Imported source integrity checked" in page
    assert "<script>unsafe</script>" not in page
    assert not (tmp_path / "repair").exists()
    with pytest.raises(FileExistsError):
        import_predictions(policy, predictions, output)


def test_cli_prints_paired_outcomes_for_repair_investigation(tmp_path, monkeypatch, capsys):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    monkeypatch.setattr(
        sys,
        "argv",
        ["prediction-diff import", str(policy), str(predictions), str(output), "--json"],
    )
    assert main() == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["paired_outcomes"] == {
        "case_count": 2,
        "negative_flips": 1,
        "positive_flips": 0,
        "negative_flip_rate": 0.5,
        "positive_flip_rate": 0.0,
        "mcnemar_exact_p": 1.0,
        "confidence_level": 0.95,
        "negative_flip_rate_interval": list(clopper_pearson(1, 2)),
        "positive_flip_rate_interval": list(clopper_pearson(0, 2)),
        "accuracy_change": -0.5,
        "accuracy_change_interval": list(paired_difference_interval(1, 0, 2)),
        "backward_trust_compatibility": 0.5,
        "backward_error_compatibility": 0.0,
        "negative_flips_by_expected_label": {"yes": 1},
        "negative_flip_transitions": [{"expected": "yes", "candidate": "no", "count": 1}],
    }
    assert printed["gate"] == {"fail_on": "never", "failed": False}
    page = (output / "index.html").read_text()
    assert "Negative flip rate: 1/2 (50.00%; exact 95% CI 1.26% to 98.74%)" in page
    assert "Exact McNemar test on the 1 discordant case: two-sided p = 1.000" in page


@pytest.mark.parametrize(
    ("gate", "status"),
    [("never", 0), ("policy", 1), ("violation", 0), ("unproven", 1), ("release", 1)],
)
def test_fail_on_gate_sets_exit_status_after_writing_report(
    tmp_path, monkeypatch, capsys, gate, status
):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    argv = [
        "prediction-diff import",
        *(str(policy), str(predictions), str(output), "--fail-on", gate, "--json"),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    # The candidate fails its observed limit, but two cases cannot show a violation.
    assert main() == status
    printed = json.loads(capsys.readouterr().out)
    assert printed["gate"] == {"fail_on": gate, "failed": bool(status)}
    assert printed["limit_evidence"]["inconclusive"] == ["all"]
    assert (output / "index.html").exists()


@pytest.mark.parametrize(
    "bad",
    [
        "baseline,a,yes\nbaseline,a,no\n",
        "baseline,a,yes,extra\n",
        "baseline,a,\n",
        "newrepair,unknown,yes\n",
    ],
)
def test_invalid_csv_leaves_no_output(tmp_path, bad):
    policy, predictions = inputs(tmp_path)
    with predictions.open("a") as stream:
        stream.write(bad)
    with pytest.raises(ValueError):
        import_predictions(policy, predictions, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_nonfinite_declaration_leaves_no_output(tmp_path):
    policy, predictions = inputs(tmp_path)
    value = json.loads(policy.read_text())
    value["declared_changes"] = {"bad": float("nan")}
    policy.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        import_predictions(policy, predictions, tmp_path / "output")
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize("passing", [False, True])
def test_initial_comparison_reopens_without_claiming_repairs(tmp_path, passing):
    policy, predictions = inputs(tmp_path)
    rows = list(csv.DictReader(predictions.open()))
    with predictions.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["release_id", "case_id", "observed"])
        writer.writeheader()
        for row in rows:
            if row["release_id"] not in {"baseline", "candidate"}:
                continue
            if passing and row["release_id"] == "candidate" and row["case_id"] == "a":
                row["observed"] = "yes"
            writer.writerow(row)
    output = tmp_path / "output"
    report = import_predictions(policy, predictions, output)
    assert report["candidate"]["passed"] is passing
    assert report["assessment"]["status"] == "not_evaluated"
    assert report["assessment"]["evaluated_repairs"] == []
    assert "regressed" not in report
    (output / "report.json").write_text('{"assessment": "forged"}')
    plan, reopened, records = reopen(output)
    assert reopened["candidate"] == report["candidate"]
    assert reopened["assessment"] == report["assessment"]
    assert len(records) == 2
    page = (output / "index.html").read_text()
    assert "Repairs have not been evaluated" in page
    assert "Successful repairs: None" not in page
    assert f"Candidate policy result: {'Pass' if passing else 'Fail'}" in page
    del plan["investigation_stage"]
    (output / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="invalid execution order"):
        reopen(output)


def test_initial_stage_cannot_hide_supplied_repairs(tmp_path):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    import_predictions(policy, predictions, output)
    plan = json.loads((output / "plan.json").read_text())
    plan["investigation_stage"] = "initial_comparison"
    (output / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="exactly baseline and candidate"):
        reopen(output)


@pytest.mark.parametrize("filename", ["source-policy.json", "source-predictions.csv"])
def test_reopen_rejects_changed_source_bytes(tmp_path, filename):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    import_predictions(policy, predictions, output)
    source = output / filename
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        reopen(output)


@pytest.mark.parametrize("field", ["cases", "slices", "declared_changes"])
def test_reopen_rejects_policy_drift(tmp_path, field):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    import_predictions(policy, predictions, output)
    plan_path = output / "plan.json"
    plan = json.loads(plan_path.read_text())
    plan[field] = [] if field != "declared_changes" else {}
    plan_path.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="differs from retained source policy"):
        reopen(output)


def test_reopen_rejects_changed_execution_predictions(tmp_path):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    import_predictions(policy, predictions, output)
    path = output / "execution-001.json"
    record = json.loads(path.read_text())
    record["release"]["predictions"][0]["observed"] = "yes"
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="execution predictions differ"):
        reopen(output)


def test_reopen_allows_reordered_execution_rows(tmp_path):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    original = import_predictions(policy, predictions, output)
    path = output / "execution-001.json"
    record = json.loads(path.read_text())
    record["release"]["predictions"].reverse()
    path.write_text(json.dumps(record))
    assert reopen(output)[1]["assessment"] == original["assessment"]


@pytest.mark.parametrize("missing", ["source-policy.json", "source-predictions.csv"])
def test_reopen_requires_source_files(tmp_path, missing):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    import_predictions(policy, predictions, output)
    (output / missing).unlink()
    with pytest.raises(FileNotFoundError):
        reopen(output)


def test_reopen_rejects_missing_hashes_even_if_plan_origin_removed(tmp_path):
    policy, predictions = inputs(tmp_path)
    output = tmp_path / "output"
    import_predictions(policy, predictions, output)
    path = output / "plan.json"
    plan = json.loads(path.read_text())
    del plan["source_sha256"]
    del plan["record_origin"]
    path.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="both source SHA-256"):
        reopen(output)
