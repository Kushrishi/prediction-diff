"""Find groups of cases where a candidate release got worse, with familywise error control.

Given per-case metadata (any columns: text length, data source, region, true label),
the finder enumerates every group defined by one column value, or by two values from
different columns, that holds at least ``min_support`` cases. Numeric columns with
more than 12 distinct values are split at their quantiles; others are categories.
In each group it counts negative flips (baseline right, candidate wrong) and
positive flips (the reverse) and tests, one-sided, whether negative flips outnumber
positive ones: an exact McNemar test, conditional on the number of changed cases.

Searching many groups finds some that look worse by chance. The finder controls the
probability of reporting any group whose accuracy did not truly fall (the familywise
error rate) at ``alpha`` using Tarone's correction (Biometrics 46:515-522, 1990):
a group with ``d`` changed cases can never reach a p-value below ``0.5 ** d``, so
groups that could not be significant at the final threshold are not counted in
the correction. This is the device used in significant pattern mining (Terada et
al., PNAS 110:12996-13001, 2013). It is valid because the test is conditional on
``d``, and it is never less powerful than Bonferroni over every enumerated group.

Groups are enumerated from the metadata alone, before any flip is looked at, so the
search space does not depend on the outcome. The intervals reported for each group
are Tango score intervals whose bounds are one-sided at the same familywise level.
Cases are treated as independent; duplicated or correlated cases make every result
too optimistic.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from prediction_diff.flip_metrics import paired_difference_interval

DEFAULT_ALPHA = 0.05
DEFAULT_MIN_SUPPORT = 20
DEFAULT_NUMERIC_BINS = 4
# Numeric columns with at most this many distinct values are treated as categories.
MAX_CATEGORIES = 12


@dataclass(frozen=True)
class Predicate:
    column: str
    label: str
    cases: frozenset[str]


def _as_float(value: str) -> float | None:
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _format_number(value: float) -> str:
    return f"{value:g}"


def column_predicates(
    column: str,
    values: Mapping[str, str],
    *,
    min_support: int,
    numeric_bins: int,
) -> list[Predicate]:
    """One predicate per category, or per quantile bin for a many-valued numeric column."""
    present = {key: value.strip() for key, value in values.items() if value.strip()}
    blank = frozenset(key for key, value in values.items() if not value.strip())
    numbers = {key: _as_float(value) for key, value in present.items()}
    predicates: list[Predicate] = []
    numeric = bool(present) and all(number is not None for number in numbers.values())
    if numeric and len(set(numbers.values())) > max(numeric_bins, MAX_CATEGORIES):
        ordered = sorted(numbers.values())
        edges = sorted(
            {
                ordered[min(len(ordered) - 1, (len(ordered) * step) // numeric_bins)]
                for step in range(1, numeric_bins)
            }
        )
        bounds = [-math.inf, *edges, math.inf]
        for low, high in zip(bounds, bounds[1:], strict=False):
            members = frozenset(key for key, number in numbers.items() if low <= number < high)
            if low == -math.inf:
                label = f"{column} < {_format_number(high)}"
            elif high == math.inf:
                label = f"{column} >= {_format_number(low)}"
            else:
                label = f"{_format_number(low)} <= {column} < {_format_number(high)}"
            predicates.append(Predicate(column, label, members))
    else:
        groups: dict[str, set[str]] = {}
        for key, value in present.items():
            groups.setdefault(value, set()).add(key)
        predicates.extend(
            Predicate(column, f"{column} = {json.dumps(value)}", frozenset(members))
            for value, members in sorted(groups.items())
        )
    if blank:
        predicates.append(Predicate(column, f"{column} is blank", blank))
    return [predicate for predicate in predicates if len(predicate.cases) >= min_support]


def enumerate_slices(
    metadata: Mapping[str, Mapping[str, str]],
    *,
    min_support: int = DEFAULT_MIN_SUPPORT,
    max_depth: int = 2,
    numeric_bins: int = DEFAULT_NUMERIC_BINS,
) -> list[tuple[str, frozenset[str]]]:
    """All distinct case groups of one or two predicates, simplest description first."""
    if max_depth not in (1, 2):
        raise ValueError("max_depth must be 1 or 2")
    columns = sorted({column for row in metadata.values() for column in row})
    predicates = [
        predicate
        for column in columns
        for predicate in column_predicates(
            column,
            {key: row.get(column, "") for key, row in metadata.items()},
            min_support=min_support,
            numeric_bins=numeric_bins,
        )
    ]
    seen: dict[frozenset[str], str] = {}
    for predicate in predicates:
        seen.setdefault(predicate.cases, predicate.label)
    if max_depth == 2:
        for first, second in combinations(predicates, 2):
            if first.column == second.column:
                continue
            members = first.cases & second.cases
            if len(members) >= min_support:
                seen.setdefault(members, f"{first.label} and {second.label}")
    return [(label, members) for members, label in seen.items()]


def _upper_tail(successes: int, trials: int) -> float:
    """P(X >= successes) for X ~ Binomial(trials, 1/2), exactly."""
    if successes <= 0:
        return 1.0
    return sum(math.comb(trials, k) for k in range(successes, trials + 1)) / 2**trials


def tarone_threshold(changed_counts: list[int], alpha: float) -> tuple[float, int]:
    """Smallest k with at most k testable groups at alpha / k, and alpha / k.

    A group with d changed cases has minimum attainable one-sided p-value 0.5 ** d.
    """
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must lie strictly between 0 and 1")
    floors = sorted(0.5**d for d in changed_counts if d > 0)
    k = 1
    while True:
        threshold = alpha / k
        if bisect_right(floors, threshold) <= k:
            return threshold, k
        k += 1


def find_regressed_slices(
    expected: Mapping[str, str],
    baseline: Mapping[str, str],
    candidate: Mapping[str, str],
    metadata: Mapping[str, Mapping[str, str]],
    *,
    alpha: float = DEFAULT_ALPHA,
    min_support: int = DEFAULT_MIN_SUPPORT,
    max_depth: int = 2,
    numeric_bins: int = DEFAULT_NUMERIC_BINS,
) -> dict:
    """Groups where the candidate is shown less accurate than the baseline."""
    if set(baseline) != set(expected) or set(candidate) != set(expected):
        raise ValueError("both releases must predict exactly the evaluation cases")
    missing = set(expected) - set(metadata)
    if missing:
        raise ValueError(f"metadata lacks {len(missing)} evaluation cases")
    rows = {key: metadata[key] for key in expected}
    negative = {k for k, y in expected.items() if baseline[k] == y and candidate[k] != y}
    positive = {k for k, y in expected.items() if baseline[k] != y and candidate[k] == y}
    slices = enumerate_slices(
        rows, min_support=min_support, max_depth=max_depth, numeric_bins=numeric_bins
    )
    counted = [
        (label, members, len(members & negative), len(members & positive))
        for label, members in slices
    ]
    threshold, correction = tarone_threshold([n + p for _, _, n, p in counted], alpha)
    # Two-sided at 1 - 2 alpha / k, so each bound matches the one-sided test level.
    confidence = 1.0 - 2.0 * alpha / correction
    found = []
    for label, members, n_neg, n_pos in counted:
        changed = n_neg + n_pos
        if changed == 0 or 0.5**changed > threshold:
            continue
        p_value = _upper_tail(n_neg, changed)
        if p_value > threshold:
            continue
        size = len(members)
        correct_before = sum(baseline[k] == expected[k] for k in members)
        low, high = paired_difference_interval(n_neg, n_pos, size, confidence)
        found.append(
            {
                "slice": label,
                "cases": size,
                "negative_flips": n_neg,
                "positive_flips": n_pos,
                "baseline_accuracy": correct_before / size,
                "candidate_accuracy": (correct_before - n_neg + n_pos) / size,
                "accuracy_change": (n_pos - n_neg) / size,
                "accuracy_change_interval": [low, high],
                "p_value": p_value,
                "case_ids": sorted(members & negative),
            }
        )
    found.sort(key=lambda item: (item["p_value"], item["accuracy_change"], item["slice"]))
    return {
        "method": "exact one-sided McNemar per group, Tarone familywise correction",
        "alpha": alpha,
        "min_support": min_support,
        "max_depth": max_depth,
        "numeric_bins": numeric_bins,
        "groups_enumerated": len(slices),
        "groups_testable": correction,
        "p_value_threshold": threshold,
        "interval_confidence": confidence,
        "case_count": len(expected),
        "negative_flips": len(negative),
        "positive_flips": len(positive),
        "regressed_slices": found,
    }


def parse_metadata_csv(content: bytes) -> dict[str, dict[str, str]]:
    """A case_id column plus any number of metadata columns; one row per case."""
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    if reader.fieldnames is None or "case_id" not in reader.fieldnames:
        raise ValueError("metadata CSV requires a case_id column")
    if len(reader.fieldnames) < 2:
        raise ValueError("metadata CSV requires at least one column besides case_id")
    rows: dict[str, dict[str, str]] = {}
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"malformed metadata row at line {reader.line_num}")
        key = row.pop("case_id")
        if key in rows:
            raise ValueError(f"duplicate metadata case_id: {key!r}")
        rows[key] = row
    return rows


def markdown_summary(result: dict, limit: int = 15) -> str:
    """A short Markdown table, suitable for a pull request or CI job summary."""
    found = result["regressed_slices"]
    lines = [
        "### Groups where the candidate got worse",
        "",
        f"Searched {result['groups_enumerated']} groups of at least {result['min_support']} "
        f"cases; familywise error held at {result['alpha']:g}.",
        "",
    ]
    if not found:
        lines.append("No group is shown to have lost accuracy.")
        return "\n".join(lines) + "\n"
    lines += [
        "| Group | Cases | New errors | Fixed | Accuracy | Change (interval) |",
        "| --- | ---: | ---: | ---: | --- | --- |",
    ]
    for item in found[:limit]:
        low, high = item["accuracy_change_interval"]
        lines.append(
            f"| {item['slice'].replace('|', '/')} | {item['cases']} | {item['negative_flips']} "
            f"| {item['positive_flips']} | {item['baseline_accuracy']:.1%} to "
            f"{item['candidate_accuracy']:.1%} | {item['accuracy_change'] * 100:+.1f} pts "
            f"({low * 100:+.1f} to {high * 100:+.1f}) |"
        )
    if len(found) > limit:
        lines.append(f"\n{len(found) - limit} more in the JSON output.")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    from prediction_diff.input_errors import (
        InputError,
        load_labels,
        read_bytes,
        sample,
        within,
    )
    from prediction_diff.input_errors import report as report_error

    parser = argparse.ArgumentParser(
        prog="prediction-diff slices",
        description="Find groups of cases, named by metadata, where the candidate release "
        "lost accuracy.",
        epilog="Exit status: 0 on success, 1 with --fail-on-regression when a group is "
        "found, 2 for input errors.",
    )
    parser.add_argument("policy", type=Path, help="Policy JSON with the expected labels")
    parser.add_argument("predictions", type=Path, help="Long-form prediction CSV")
    parser.add_argument("metadata", type=Path, help="CSV with case_id and metadata columns")
    parser.add_argument(
        "--candidate", default="candidate", help="Release to compare (default: candidate)"
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=DEFAULT_ALPHA,
        help=f"Familywise error rate for the whole search (default: {DEFAULT_ALPHA})",
    )
    parser.add_argument(
        "--min-support",
        type=int,
        default=DEFAULT_MIN_SUPPORT,
        help=f"Smallest group size to test, in cases (default: {DEFAULT_MIN_SUPPORT})",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        choices=(1, 2),
        default=2,
        help="Combine up to this many metadata conditions per group (default: 2)",
    )
    parser.add_argument(
        "--numeric-bins",
        type=int,
        default=DEFAULT_NUMERIC_BINS,
        help=f"Bins for each numeric column (default: {DEFAULT_NUMERIC_BINS})",
    )
    parser.add_argument(
        "--json", type=Path, metavar="FILE", help="Write the full result as JSON to this file"
    )
    parser.add_argument(
        "--markdown", type=Path, metavar="FILE", help="Write the Markdown summary to this file"
    )
    parser.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="Exit 1 when any group is shown to have lost accuracy",
    )
    args = parser.parse_args(argv)
    try:
        expected, base, cand = load_labels(args.policy, args.predictions, args.candidate)
        metadata = within(args.metadata, parse_metadata_csv, read_bytes(args.metadata))
        if missing := set(expected) - set(metadata):
            raise InputError(
                args.metadata, f"no row for {len(missing)} policy case(s): {sample(missing)}"
            )
        result = find_regressed_slices(
            expected,
            base,
            cand,
            metadata,
            alpha=args.alpha,
            min_support=args.min_support,
            max_depth=args.max_depth,
            numeric_bins=args.numeric_bins,
        )
    except (OSError, KeyError, ValueError) as error:
        return report_error("slices", error)
    summary = markdown_summary(result)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(summary, encoding="utf-8")
    print(summary, end="")
    return 1 if args.fail_on_regression and result["regressed_slices"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
