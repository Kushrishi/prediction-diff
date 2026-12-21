import copy
import json

import pytest
from pydantic import ValidationError

from prediction_diff.flip_metrics import clopper_pearson, paired_difference_interval
from prediction_diff.release_compare import Comparison, compare_releases


@pytest.fixture
def record():
    return {
        "cases": [{"case_id": "a", "expected": "yes"}, {"case_id": "b", "expected": "no"}],
        "baseline": {
            "release_id": "v1",
            "predictions": [
                {"case_id": "a", "observed": "yes"},
                {"case_id": "b", "observed": "yes"},
            ],
        },
        "candidate": {
            "release_id": "v2",
            "predictions": [
                {"case_id": "b", "observed": "no"},
                {"case_id": "a", "observed": "no"},
            ],
        },
        "slices": [
            {"name": "target", "case_ids": ["a"], "maximum_accuracy_drop": 0.0},
            {"name": "protected", "case_ids": ["b"], "maximum_accuracy_drop": 0.0},
        ],
    }


def report(record):
    return compare_releases(Comparison.model_validate_json(json.dumps(record)))


def test_slice_regression_is_not_hidden_by_unchanged_overall_accuracy(record):
    result = report(record)
    assert result["passed"] is False
    protected, target = result["slices"]
    assert protected["accuracy_drop"] == -1.0
    assert protected["improved_case_ids"] == ["b"]
    assert target["regressed_case_ids"] == ["a"]
    assert result["causal_attribution"] == "not_assessed"
    assert result["statistical_significance"].startswith("all-case exact McNemar;")
    assert result["paired_outcomes"] == {
        "case_count": 2,
        "negative_flips": 1,
        "positive_flips": 1,
        "negative_flip_rate": 0.5,
        "positive_flip_rate": 0.5,
        "mcnemar_exact_p": 1.0,
        "confidence_level": 0.95,
        "negative_flip_rate_interval": list(clopper_pearson(1, 2)),
        "positive_flip_rate_interval": list(clopper_pearson(1, 2)),
        "accuracy_change": 0.0,
        "accuracy_change_interval": list(paired_difference_interval(1, 1, 2)),
        "backward_trust_compatibility": 0.0,
        "backward_error_compatibility": 0.0,
        "negative_flips_by_expected_label": {"yes": 1},
        "negative_flip_transitions": [{"expected": "yes", "candidate": "no", "count": 1}],
    }
    # One case per slice cannot separate either observed change from its limit.
    assert result["limit_evidence"]["inconclusive"] == ["protected", "target"]


def test_order_does_not_change_report_or_identity(record):
    reordered = copy.deepcopy(record)
    reordered["cases"].reverse()
    reordered["baseline"]["predictions"].reverse()
    reordered["candidate"]["predictions"].reverse()
    reordered["slices"].reverse()
    assert report(record) == report(reordered)


def test_policy_and_predictions_are_part_of_identity(record):
    first = report(record)
    record["slices"][0]["maximum_accuracy_drop"] = 1.0
    assert report(record)["passed"] is True
    assert first["input_sha256"] != report(record)["input_sha256"]
    record["candidate"]["predictions"][0]["observed"] = "yes"
    assert first["input_sha256"] != report(record)["input_sha256"]


@pytest.mark.parametrize(
    "mutation",
    [
        lambda r: r["cases"].append(r["cases"][0]),
        lambda r: r["candidate"]["predictions"].pop(),
        lambda r: r["candidate"]["predictions"].append(r["candidate"]["predictions"][0]),
        lambda r: r["candidate"].update(release_id="v1"),
        lambda r: r["slices"][0].update(case_ids=["unknown"]),
        lambda r: r["slices"][0].update(case_ids=["a", "a"]),
        lambda r: r["slices"][0].update(case_ids=[]),
        lambda r: r["slices"][0].update(maximum_accuracy_drop=-0.1),
        lambda r: r["slices"].append(r["slices"][0]),
        lambda r: r.update(hidden_truth="root"),
        lambda r: r["cases"][0].update(expected=1),
        lambda r: r["cases"][0].update(case_id=" "),
    ],
)
def test_rejects_ambiguous_or_invalid_inputs(record, mutation):
    mutation(record)
    with pytest.raises(ValidationError):
        report(record)


def test_exact_labels_are_not_silently_normalized(record):
    record["baseline"]["predictions"][0]["observed"] = "yes "
    assert report(record)["slices"][1]["baseline_accuracy"] == 0.0


def test_overlapping_slices_are_reported_separately(record):
    record["slices"].append({"name": "all", "case_ids": ["b", "a"]})
    result = report(record)
    assert result["slices"][0]["accuracy_drop"] == 0.0
    assert result["slices"][0]["regressed_case_ids"] == ["a"]
    assert result["slices"][0]["improved_case_ids"] == ["b"]


def _many(count, baseline_wrong=(), candidate_wrong=()):
    ids = [f"c{index:04d}" for index in range(count)]
    return ids, {
        "cases": [{"case_id": key, "expected": "y"} for key in ids],
        "baseline": {
            "release_id": "v1",
            "predictions": [
                {"case_id": key, "observed": "n" if key in baseline_wrong else "y"} for key in ids
            ],
        },
        "candidate": {
            "release_id": "v2",
            "predictions": [
                {"case_id": key, "observed": "n" if key in candidate_wrong else "y"} for key in ids
            ],
        },
    }


def test_limit_evidence_separates_met_violated_and_inconclusive():
    ids, value = _many(1000, candidate_wrong={f"c{index:04d}" for index in range(100)})
    value["slices"] = [
        # 100 new errors in the first 200 cases: a 50-point drop against a 5-point limit.
        {"name": "violated", "case_ids": ids[:200], "maximum_accuracy_drop": 0.05},
        # 800 unchanged cases against a 5-point limit: the interval excludes the limit.
        {"name": "met", "case_ids": ids[200:], "maximum_accuracy_drop": 0.05},
        # Five unchanged cases cannot exclude a 1-point drop.
        {"name": "small", "case_ids": ids[995:], "maximum_accuracy_drop": 0.01},
    ]
    result = report(value)
    evidence = result["limit_evidence"]
    assert evidence["declared_limits"] == 3
    assert evidence["per_limit_confidence"] == pytest.approx(1 - 0.05 / 3)
    assert (evidence["met"], evidence["not_met"], evidence["inconclusive"]) == (
        ["met"],
        ["violated"],
        ["small"],
    )
    rows = {row["name"]: row for row in result["slices"]}
    low, high = rows["violated"]["accuracy_change_interval"]
    assert (low, high) == pytest.approx(
        paired_difference_interval(100, 0, 200, 1 - 0.05 / 3), abs=1e-12
    )
    assert high < -0.05
    assert rows["met"]["largest_drop_not_excluded"] < 0.05
    assert rows["small"]["largest_drop_not_excluded"] > 0.01


def test_accuracy_floor_evidence_uses_clopper_pearson_and_counts_as_a_limit():
    ids, value = _many(400, baseline_wrong=set(), candidate_wrong={"c0000"})
    value["slices"] = [
        {
            "name": "floor",
            "case_ids": ids,
            "maximum_accuracy_drop": 0.05,
            "minimum_accuracy": 0.9,
        }
    ]
    result = report(value)
    evidence = result["limit_evidence"]
    assert evidence["declared_limits"] == 2
    row = result["slices"][0]
    assert row["candidate_accuracy_interval"] == pytest.approx(
        clopper_pearson(399, 400, 1 - 0.05 / 2)
    )
    assert row["minimum_accuracy_evidence"] == "met"
    assert row["maximum_accuracy_drop_evidence"] == "met"
    assert row["evidence"] == "met"
    value["slices"][0]["minimum_accuracy"] = 0.999
    assert report(value)["slices"][0]["minimum_accuracy_evidence"] == "inconclusive"


def test_cases_to_decide_estimates_the_size_that_settles_a_slice():
    from prediction_diff.release_compare import _projected_evidence, cases_to_decide

    level = 1 - 0.05 / 3
    quiet = {
        "count": 20,
        "regressed_case_ids": [],
        "improved_case_ids": [],
        "maximum_accuracy_drop": 0.05,
    }
    needed = cases_to_decide(quiet, level)
    assert needed is not None and needed > 20
    # The estimate is the boundary: settled at that size, not one case earlier.
    assert _projected_evidence(quiet, needed, level) == "met"
    assert _projected_evidence(quiet, needed - 1, level) == "inconclusive"
    # A stricter limit needs more cases.
    assert cases_to_decide({**quiet, "maximum_accuracy_drop": 0.02}, level) > needed
    # A zero-tolerance limit with no improvement can never be shown met.
    assert cases_to_decide({**quiet, "maximum_accuracy_drop": 0.0}, level) is None
    # An observed drop exactly at the limit cannot be settled by size alone.
    at_limit = {**quiet, "regressed_case_ids": ["a"], "maximum_accuracy_drop": 0.05}
    assert cases_to_decide(at_limit, level) is None


def test_report_fills_cases_to_decide_only_for_inconclusive_slices():
    ids, value = _many(1000, baseline_wrong=set(), candidate_wrong=set())
    value["slices"] = [
        {"name": "all", "case_ids": ids, "maximum_accuracy_drop": 0.01},
        {"name": "small", "case_ids": ids[995:], "maximum_accuracy_drop": 0.01},
    ]
    rows = {row["name"]: row for row in report(value)["slices"]}
    assert rows["all"]["evidence"] == "met" and rows["all"]["cases_to_decide"] is None
    assert rows["small"]["evidence"] == "inconclusive"
    assert rows["small"]["cases_to_decide"] > 5


def test_release_decision_needs_no_correction_for_the_number_of_limits():
    from prediction_diff.release_compare import add_limit_evidence

    # Eleven groups of 300 cases with no changed answer and a 2-point limit each.
    # Each group's own one-sided bound rules out a 2-point drop, so the release is shown
    # to meet every limit (intersection-union test), although the Bonferroni-
    # simultaneous intervals are too wide to show any single limit met.
    rows = [
        {
            "name": f"group_{i}",
            "count": 300,
            "regressed_case_ids": [],
            "improved_case_ids": [],
            "maximum_accuracy_drop": 0.02,
        }
        for i in range(11)
    ]
    summary = add_limit_evidence(rows)
    assert summary["inconclusive"] == [row["name"] for row in rows]
    assert summary["release_decision"]["shown_met"] is True
    assert summary["release_decision"]["not_shown_met"] == []
    low, _ = paired_difference_interval(0, 0, 300, 0.95)
    assert low > -0.02


def test_release_decision_names_limits_not_shown_met():
    from prediction_diff.release_compare import add_limit_evidence

    rows = [
        {"name": "small", "count": 50, "regressed_case_ids": [], "improved_case_ids": [],
         "maximum_accuracy_drop": 0.02},
        {"name": "large", "count": 2000, "regressed_case_ids": [], "improved_case_ids": [],
         "maximum_accuracy_drop": 0.02},
    ]  # fmt: skip
    decision = add_limit_evidence(rows)["release_decision"]
    assert decision["shown_met"] is False
    assert decision["not_shown_met"] == ["small"]
