import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from prediction_diff.import_predictions import import_predictions
from prediction_diff.outcomes import main, outcome, parse_table, to_inputs
from prediction_diff.prediction_sources import parse_prediction_csv

ROOT = Path(__file__).resolve().parents[1]


def test_words_and_numbers_map_to_pass_or_fail():
    assert [outcome(v, None) for v in ("PASS", "1", "true", "Hit", "correct")] == ["pass"] * 5
    assert [outcome(v, None) for v in ("fail", "0", "False", "miss", "incorrect")] == ["fail"] * 5
    assert outcome("4", 4) == "pass" and outcome("3.99", 4) == "fail"
    with pytest.raises(ValueError, match="pass-at"):
        outcome("maybe", None)
    with pytest.raises(ValueError, match="not a number"):
        outcome("pass", 0.5)
    with pytest.raises(ValueError, match="finite"):
        outcome("nan", 0.5)


def test_parse_rejects_bad_tables():
    with pytest.raises(ValueError, match="requires case_id"):
        parse_table(b"case_id,baseline\nq1,pass\n")
    with pytest.raises(ValueError, match="twice"):
        parse_table(b"case_id,baseline,candidate\nq1,pass,pass\nq1,pass,fail\n")
    with pytest.raises(ValueError, match="line 2, column candidate"):
        parse_table(b"case_id,baseline,candidate\nq1,pass,unsure\n")
    with pytest.raises(ValueError, match="incomplete"):
        parse_table(b"case_id,baseline,candidate\nq1,pass\n")


def test_inputs_round_trip_through_the_prediction_parser():
    outcomes, expected = parse_table(
        b"case_id,baseline,candidate,rerun\nq2,1,0,1\nq1,0,1,0\nq3,1,1,1\n"
    )
    assert expected is None
    policy, predictions = to_inputs(outcomes, max_drop=0.05, reference="rerun")
    assert [c["case_id"] for c in policy["cases"]] == ["q1", "q2", "q3"]
    assert {c["expected"] for c in policy["cases"]} == {"pass"}
    assert policy["slices"][0]["maximum_accuracy_drop"] == 0.05
    assert policy["reference_release"] == "rerun"
    releases = parse_prediction_csv(predictions.encode())
    observed = {p.case_id: p.observed for p in releases["candidate"].predictions}
    assert observed == {"q1": "pass", "q2": "fail", "q3": "pass"}
    with pytest.raises(ValueError, match="reference"):
        to_inputs(outcomes, reference="baseline")
    with pytest.raises(ValueError, match="max-drop"):
        to_inputs(outcomes, max_drop=1.5)


def test_numeric_grades_with_pass_at(tmp_path):
    source = tmp_path / "grades.csv"
    source.write_text("case_id,baseline,candidate\na,5,3\nb,4,4\nc,2,5\n")
    assert main([str(source), str(tmp_path / "out"), "--pass-at", "4"]) == 0
    rows = list(csv.DictReader(io.StringIO((tmp_path / "out" / "predictions.csv").read_text())))
    observed = {(r["release_id"], r["case_id"]): r["observed"] for r in rows}
    assert observed[("candidate", "a")] == "fail" and observed[("candidate", "c")] == "pass"
    assert main([str(source), str(tmp_path / "out")]) == 2  # folder exists, grades need --pass-at


def test_converted_outcomes_run_through_the_group_search(tmp_path):
    """A group that only ever loses passes is found; the rest is not."""
    lines = ["case_id,baseline,candidate"]
    meta = ["case_id,kind"]
    for i in range(200):
        kind = "long" if i < 40 else "short"
        lost = kind == "long" and i % 2 == 0
        swapped = kind == "short" and i % 20 == 0
        lines.append(f"q{i},{'pass' if not swapped else 'fail'},{'fail' if lost else 'pass'}")
        meta.append(f"q{i},{kind}")
    (tmp_path / "outcomes.csv").write_text("\n".join(lines) + "\n")
    (tmp_path / "metadata.csv").write_text("\n".join(meta) + "\n")
    assert main([str(tmp_path / "outcomes.csv"), str(tmp_path / "in")]) == 0
    result = tmp_path / "slices.json"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "prediction_diff.slice_finder",
            str(tmp_path / "in" / "policy.json"),
            str(tmp_path / "in" / "predictions.csv"),
            str(tmp_path / "metadata.csv"),
            "--json",
            str(result),
        ],
        check=True,
        capture_output=True,
    )
    found = json.loads(result.read_text())["regressed_slices"]
    assert [g["slice"] for g in found] == ['kind = "long"']
    assert found[0]["negative_flips"] == 20


def test_label_table_gives_the_same_report_as_policy_and_predictions(tmp_path):
    """The bundled policy and predictions, rewritten as one plain table, compare identically."""
    source = ROOT / "examples" / "slice_finder"
    policy = json.loads((source / "policy.json").read_text())
    releases = parse_prediction_csv((source / "predictions.csv").read_bytes())
    old, new = (
        {p.case_id: p.observed for p in releases[name].predictions}
        for name in ("baseline", "candidate")
    )
    table = io.StringIO()
    writer = csv.writer(table)
    writer.writerow(["id", "expected", "old", "new"])
    for case in policy["cases"]:
        key = case["case_id"]
        writer.writerow([key, case["expected"], old[key], new[key]])
    (tmp_path / "table.csv").write_text(table.getvalue())
    assert main([str(tmp_path / "table.csv"), str(tmp_path / "in")]) == 0
    direct = import_predictions(
        source / "policy.json", source / "predictions.csv", tmp_path / "direct"
    )
    plain = import_predictions(
        tmp_path / "in" / "policy.json", tmp_path / "in" / "predictions.csv", tmp_path / "plain"
    )
    name = "candidate" if "candidate" in direct else "regressed"
    assert plain[name]["paired_outcomes"] == direct[name]["paired_outcomes"]


def test_label_table_example_and_summary(tmp_path, capsys):
    example = ROOT / "examples" / "label_table" / "table.csv"
    assert main([str(example), str(tmp_path / "in")]) == 0
    assert "8 cases. Accuracy 75.0% -> 62.5%. 2 became wrong, 1 fixed." in (capsys.readouterr().out)
    policy = json.loads((tmp_path / "in" / "policy.json").read_text())
    assert policy["cases"][0] == {"case_id": "m1", "expected": "refund"}


def test_label_table_keeps_labels_that_look_like_pass_or_fail():
    outcomes, expected = parse_table(b"id,expected,old,new\na,yes,yes,no\nb,0, 0 ,1\n")
    assert expected == {"a": "yes", "b": "0"}
    assert outcomes == {"baseline": {"a": "yes", "b": "0"}, "candidate": {"a": "no", "b": "1"}}


def test_short_names_work_for_pass_or_fail_and_give_way_to_full_names():
    outcomes, expected = parse_table(b"id,old,new\na,pass,fail\n")
    assert expected is None and outcomes["candidate"] == {"a": "fail"}
    outcomes, _ = parse_table(b"case_id,baseline,candidate,new\na,pass,fail,pass\n")
    assert outcomes["candidate"] == {"a": "fail"} and outcomes["new"] == {"a": "pass"}


def test_label_table_errors_say_what_to_do():
    with pytest.raises(ValueError, match="add an expected column"):
        parse_table(b"id,old,new\na,refund,card_lost\n")
    with pytest.raises(ValueError, match="cannot be used with an expected column"):
        parse_table(b"id,expected,old,new\na,5,4,3\n", 4)
    with pytest.raises(ValueError, match="twice"):
        parse_table(b"id,expected,old,new\na,x,x,x\na,x,x,y\n")
    with pytest.raises(ValueError, match="incomplete"):
        parse_table(b"id,expected,old,new\na,,x,x\n")
