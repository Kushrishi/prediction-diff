"""Prediction-only release comparison pilot; no causal attribution or training."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from prediction_diff.flip_metrics import (
    CONFIDENCE_LEVEL,
    clopper_pearson,
    flip_metrics,
    paired_difference_interval,
)

Identifier = Annotated[str, Field(min_length=1, pattern=r".*\S.*")]


class StrictRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Case(StrictRecord):
    case_id: Identifier
    expected: Identifier


class Prediction(StrictRecord):
    case_id: Identifier
    observed: Identifier


class Release(StrictRecord):
    release_id: Identifier
    predictions: Annotated[tuple[Prediction, ...], Field(min_length=1)]


class Slice(StrictRecord):
    name: Identifier
    case_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    maximum_accuracy_drop: float = Field(default=0.0, ge=0.0, le=1.0, allow_inf_nan=False)
    minimum_accuracy: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)


class Comparison(StrictRecord):
    cases: Annotated[tuple[Case, ...], Field(min_length=1)]
    baseline: Release
    candidate: Release
    slices: Annotated[tuple[Slice, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_identity(self) -> Comparison:
        ids = [case.case_id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("evaluation case IDs must be unique")
        if self.baseline.release_id == self.candidate.release_id:
            raise ValueError("release IDs must differ")
        for release in (self.baseline, self.candidate):
            predicted = [item.case_id for item in release.predictions]
            if len(predicted) != len(set(predicted)) or set(predicted) != set(ids):
                raise ValueError("each release must predict exactly the evaluation case IDs")
        names = [item.name for item in self.slices]
        if len(names) != len(set(names)):
            raise ValueError("slice names must be unique")
        for item in self.slices:
            if len(item.case_ids) != len(set(item.case_ids)):
                raise ValueError("slice case IDs must be unique")
            if not set(item.case_ids) <= set(ids):
                raise ValueError("slice contains unknown case IDs")
        return self


def _limit_evidence(lower: float, upper: float, threshold: float) -> str:
    """Classify a requirement `value >= threshold` against a confidence interval."""
    if lower > threshold:
        return "met"
    if upper < threshold:
        return "not_met"
    return "inconclusive"


def _overall(states: set[str]) -> str:
    return "not_met" if "not_met" in states else "met" if states == {"met"} else "inconclusive"


PLANNING_CAP = 200_000


def _projected_evidence(row: dict, size: int, level: float) -> str:
    """Evidence the same limits would get on `size` cases at the observed rates."""
    count = row["count"]
    negative = round(len(row["regressed_case_ids"]) * size / count)
    positive = round(len(row["improved_case_ids"]) * size / count)
    low, high = paired_difference_interval(negative, positive, size, level)
    states = {_limit_evidence(low, high, -row["maximum_accuracy_drop"])}
    if "minimum_accuracy" in row:
        correct = round(row["candidate_accuracy"] * size)
        floor_low, floor_high = clopper_pearson(correct, size, level)
        states.add(_limit_evidence(floor_low, floor_high, row["minimum_accuracy"]))
    return _overall(states)


def cases_to_decide(row: dict, level: float, cap: int = PLANNING_CAP) -> int | None:
    """Smallest slice size whose intervals would settle an inconclusive slice.

    A planning estimate: it assumes the slice's observed flip rates and accuracy
    stay the same as cases are added, and keeps the same per-limit confidence.
    Returns None when no size up to `cap` would settle it at those rates, for
    example a zero-tolerance drop limit with no observed improvement.
    """
    count = row["count"]
    if _projected_evidence(row, count, level) != "inconclusive":
        return count
    high = count
    while True:
        high = min(cap, high * 2)
        if _projected_evidence(row, high, level) != "inconclusive":
            break
        if high >= cap:
            return None
    low = high // 2
    while high - low > 1:
        middle = (low + high) // 2
        if _projected_evidence(row, middle, level) == "inconclusive":
            low = middle
        else:
            high = middle
    return high


# Two-sided level whose lower end tests each limit at 5%, one-sided: the level the
# intersection-union guarantee needs. Chosen in docs/release-level-plan.md, which
# tested it on held-out HELM subjects before adopting it.
RELEASE_CONFIDENCE = 0.90


def _release_decision(rows: list[dict], confidence: float = RELEASE_CONFIDENCE) -> dict:
    """Whether the release as a whole is shown to meet every declared limit.

    "Ship only if every limit is met" is an intersection-union test: the release is
    shown acceptable when each limit's own interval at ``confidence`` shows it met,
    and the chance of shipping a release that violates any limit stays at most
    1 - confidence without a correction for the number of limits (Berger,
    Technometrics 24:295-300, 1982). The simultaneous intervals are still the ones
    to use for statements about individual limits.
    """
    not_shown = []
    for row in rows:
        count = row["count"]
        negative, positive = len(row["regressed_case_ids"]), len(row["improved_case_ids"])
        low, high = paired_difference_interval(negative, positive, count, confidence)
        states = {_limit_evidence(low, high, -row["maximum_accuracy_drop"])}
        if "minimum_accuracy" in row:
            correct = round(row["candidate_accuracy"] * count)
            floor_low, floor_high = clopper_pearson(correct, count, confidence)
            states.add(_limit_evidence(floor_low, floor_high, row["minimum_accuracy"]))
        if _overall(states) != "met":
            not_shown.append(row["name"])
    return {
        "method": "intersection-union test: every limit shown met by its own interval",
        "confidence": confidence,
        "shown_met": not not_shown,
        "not_shown_met": not_shown,
    }


def add_limit_evidence(rows: list[dict], familywise: float = CONFIDENCE_LEVEL) -> dict:
    """Attach simultaneous interval evidence for every declared slice limit.

    Each maximum-drop limit is a paired non-inferiority question about the candidate
    minus baseline accuracy (Tango score interval); each accuracy floor is a question
    about candidate accuracy (Clopper-Pearson interval). A Bonferroni split of
    1 - familywise across all declared limits keeps the chance that any interval
    misses below that level, whether or not slices overlap. "met" means the interval
    excludes violating the limit, "not_met" that it excludes meeting it. For an
    inconclusive slice, `cases_to_decide` estimates how many cases would settle it
    if its observed rates held (see `cases_to_decide`).
    """
    limits = len(rows) + sum("minimum_accuracy" in row for row in rows)
    level = 1.0 - (1.0 - familywise) / limits
    for row in rows:
        count = row["count"]
        negative, positive = len(row["regressed_case_ids"]), len(row["improved_case_ids"])
        low, high = paired_difference_interval(negative, positive, count, level)
        evidence = {
            "accuracy_change_interval": [low, high],
            "largest_drop_not_excluded": max(0.0, -low),
            "maximum_accuracy_drop_evidence": _limit_evidence(
                low, high, -row["maximum_accuracy_drop"]
            ),
        }
        if "minimum_accuracy" in row:
            correct = round(row["candidate_accuracy"] * count)
            floor_low, floor_high = clopper_pearson(correct, count, level)
            evidence["candidate_accuracy_interval"] = [floor_low, floor_high]
            evidence["minimum_accuracy_evidence"] = _limit_evidence(
                floor_low, floor_high, row["minimum_accuracy"]
            )
        states = {value for key, value in evidence.items() if key.endswith("_evidence")}
        evidence["evidence"] = _overall(states)
        evidence["cases_to_decide"] = (
            cases_to_decide(row, level) if evidence["evidence"] == "inconclusive" else None
        )
        row.update(evidence)
    release = _release_decision(rows, RELEASE_CONFIDENCE)
    return {
        "release_decision": release,
        "method": "Tango score (drop) and Clopper-Pearson (floor), Bonferroni-simultaneous",
        "familywise_confidence": familywise,
        "per_limit_confidence": level,
        "declared_limits": limits,
        "met": [row["name"] for row in rows if row["evidence"] == "met"],
        "not_met": [row["name"] for row in rows if row["evidence"] == "not_met"],
        "inconclusive": [row["name"] for row in rows if row["evidence"] == "inconclusive"],
    }


LOW_ACCURACY = 0.5


def plan_review(rows: list[dict]) -> dict:
    """Say when the plan bounds only change, so a weak group can pass unchanged.

    A maximum-drop limit compares the candidate with the baseline. If the baseline
    already gets most of a group wrong, the candidate can do the same and still
    pass. Only a ``minimum_accuracy`` floor guards against that. This review
    changes no result; it lists groups without a floor whose baseline accuracy is
    below 50%.
    """
    floors = sum("minimum_accuracy" in row for row in rows)
    weak = [
        {"name": row["name"], "baseline_accuracy": row["baseline_accuracy"]}
        for row in rows
        if "minimum_accuracy" not in row and row["baseline_accuracy"] < LOW_ACCURACY
    ]
    notes = []
    if not floors:
        notes.append(
            "No limit sets a minimum accuracy, so the plan only bounds how much each "
            "group may change. The candidate can pass while still getting most of a "
            "group wrong, if the baseline did too."
        )
    if weak:
        notes.append(
            f"{len(weak)} group{'' if len(weak) == 1 else 's'} without a minimum "
            f"accuracy had baseline accuracy below {LOW_ACCURACY:.0%}."
        )
    return {
        "limits_with_minimum_accuracy": floors,
        "low_accuracy_threshold": LOW_ACCURACY,
        "groups_below_threshold_without_minimum": weak,
        "notes": notes,
    }


def compare_releases(spec: Comparison) -> dict:
    """Report exact-label changes on declared slices, with explicit tolerances.

    Slice overlap is allowed; counts must not be pooled as independent evidence.
    The digest identifies supplied prediction records, not a verified training run.
    Labels are compared exactly, without implicit whitespace normalization.
    """
    expected = {case.case_id: case.expected for case in spec.cases}
    baseline = {item.case_id: item.observed for item in spec.baseline.predictions}
    candidate = {item.case_id: item.observed for item in spec.candidate.predictions}
    canonical = spec.model_dump(mode="json", exclude_none=True)
    canonical["cases"].sort(key=lambda item: item["case_id"])
    for role in ("baseline", "candidate"):
        canonical[role]["predictions"].sort(key=lambda item: item["case_id"])
    canonical["slices"].sort(key=lambda item: item["name"])
    for item in canonical["slices"]:
        item["case_ids"].sort()
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"), allow_nan=False)
    # Repairs must share the actual cases, labels, baseline predictions and slice
    # membership. Equal counts and baseline accuracy cannot establish this.
    policy = {key: canonical[key] for key in ("cases", "baseline", "slices")}
    policy_encoded = json.dumps(policy, sort_keys=True, separators=(",", ":"), allow_nan=False)
    rows = []
    for item in sorted(spec.slices, key=lambda item: item.name):
        ids = sorted(item.case_ids)
        before = {key: baseline[key] == expected[key] for key in ids}
        after = {key: candidate[key] == expected[key] for key in ids}
        candidate_accuracy = sum(after.values()) / len(ids)
        drop = (sum(before.values()) - sum(after.values())) / len(ids)
        floor_passed = item.minimum_accuracy is None or candidate_accuracy >= item.minimum_accuracy
        rows.append(
            {
                "name": item.name,
                "count": len(ids),
                "baseline_accuracy": sum(before.values()) / len(ids),
                "candidate_accuracy": candidate_accuracy,
                "accuracy_drop": drop,
                "maximum_accuracy_drop": item.maximum_accuracy_drop,
                "passed": drop <= item.maximum_accuracy_drop and floor_passed,
                "regressed_case_ids": [key for key in ids if before[key] and not after[key]],
                "improved_case_ids": [key for key in ids if not before[key] and after[key]],
            }
        )
        if item.minimum_accuracy is not None:
            rows[-1].update(
                minimum_accuracy=item.minimum_accuracy,
                minimum_accuracy_passed=floor_passed,
                maximum_accuracy_drop_passed=drop <= item.maximum_accuracy_drop,
            )
    limit_evidence = add_limit_evidence(rows)
    return {
        "schema_version": (
            "release-comparison-pilot/0.3"
            if any(item.minimum_accuracy is not None for item in spec.slices)
            else "release-comparison-pilot/0.2"
        ),
        "input_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
        "evaluation_policy_sha256": hashlib.sha256(policy_encoded.encode()).hexdigest(),
        "baseline_release_id": spec.baseline.release_id,
        "candidate_release_id": spec.candidate.release_id,
        "passed": all(item["passed"] for item in rows),
        "slices": rows,
        "paired_outcomes": flip_metrics(expected, baseline, candidate),
        "causal_attribution": "not_assessed",
        "limit_evidence": limit_evidence,
        "plan_review": plan_review(rows),
        "statistical_significance": (
            "all-case exact McNemar; declared slice limits checked with simultaneous "
            "confidence intervals"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON comparison record")
    args = parser.parse_args()
    try:
        spec = Comparison.model_validate_json(args.input.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    report = compare_releases(spec)
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
