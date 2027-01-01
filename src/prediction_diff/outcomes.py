"""Turn one table, a row per case, into Prediction Diff inputs.

Many systems are not classifiers but still have a yes-or-no outcome per case:
a search query whose right document is or is not in the top ten, a chatbot
answer a grader accepted or rejected, a unit test that passed or failed. The
comparison is the same as for labels: which cases went from pass to fail, which
went the other way, and whether a group lost more than chance explains.

``prediction-diff outcomes`` reads one CSV with a row per case and one column per release::

    case_id,baseline,candidate
    q-001,pass,pass
    q-002,pass,fail
    q-003,fail,pass

Accepted values (any case): pass/fail, 1/0, true/false, yes/no, correct/incorrect,
hit/miss. With ``--pass-at X`` the columns may instead hold numeric grades or
scores, and a case passes when its value is at least ``X`` (for example a 1 to 5
rubric grade with ``--pass-at 4``, or reciprocal rank with ``--pass-at 0.1``).
Extra release columns (a seed rerun, a repair) are kept as further releases.

A classifier's answers work too. Add an ``expected`` column holding the right label,
and the other columns are read as labels instead of pass or fail::

    id,expected,old,new
    m1,refund,refund,refund
    m2,refund,refund,card_lost

In either kind of table ``id`` may stand for ``case_id``, ``old`` for ``baseline`` and
``new`` for ``candidate``. Labels must match exactly, apart from spaces around them.

It writes ``policy.json`` and ``predictions.csv`` in a new folder, ready for
every other tool. Without an ``expected`` column every case expects ``pass``, so
"accuracy" in their reports reads as pass rate:
``prediction-diff import`` for the full report and CI gate,
``prediction-diff slices`` for groups named by metadata, and
``prediction-diff discover`` for groups of similar inputs.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
from collections.abc import Sequence
from pathlib import Path

from prediction_diff.input_errors import InputError, read_bytes, within
from prediction_diff.input_errors import report as report_error

PASS_WORDS = {"pass", "passed", "1", "true", "yes", "correct", "hit", "y", "t"}
FAIL_WORDS = {"fail", "failed", "0", "false", "no", "incorrect", "miss", "n", "f"}
RESERVED = ("baseline", "candidate")
SHORT_NAMES = {"id": "case_id", "old": "baseline", "new": "candidate"}


def outcome(value: str, pass_at: float | None) -> str:
    text = value.strip()
    if pass_at is not None:
        try:
            number = float(text)
        except ValueError:
            raise ValueError(
                f"{value!r} is not a number (--pass-at needs numeric values)"
            ) from None
        if not math.isfinite(number):
            raise ValueError(f"{value!r} is not a finite number")
        return "pass" if number >= pass_at else "fail"
    word = text.lower()
    if word in PASS_WORDS:
        return "pass"
    if word in FAIL_WORDS:
        return "fail"
    raise ValueError(
        f"{value!r} is not a pass or fail value (for labels, add an expected column)"
        "; use --pass-at for numeric grades"
    )


def parse_table(
    content: bytes, pass_at: float | None = None
) -> tuple[dict[str, dict[str, str]], dict[str, str] | None]:
    """Return ({release: {case_id: value}}, {case_id: expected label} or None).

    With an ``expected`` column the values are labels, kept as labels. Without one
    they are 'pass' or 'fail'.
    """
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    fields = [name.strip() for name in reader.fieldnames or []]
    # A short name counts only when the full one is absent; otherwise it is another release.
    fields = [
        SHORT_NAMES[name] if name in SHORT_NAMES and SHORT_NAMES[name] not in fields else name
        for name in fields
    ]
    reader.fieldnames = fields
    if "case_id" not in fields or not all(name in fields for name in RESERVED):
        raise ValueError(
            "outcomes CSV requires case_id, baseline and candidate columns (or id, old and new)"
        )
    if len(set(fields)) != len(fields) or any(not name.strip() for name in fields):
        raise ValueError("outcomes CSV has empty or repeated column names")
    labelled = "expected" in fields
    if labelled and pass_at is not None:
        raise ValueError("--pass-at is for grades; it cannot be used with an expected column")
    releases = [name for name in fields if name not in ("case_id", "expected")]
    expected: dict[str, str] = {}
    result: dict[str, dict[str, str]] = {name: {} for name in releases}
    for row in reader:
        if None in row or any(value is None or not value.strip() for value in row.values()):
            raise ValueError(f"incomplete or extra CSV fields at line {reader.line_num}")
        case = row["case_id"].strip()
        if case in result["baseline"]:
            raise ValueError(f"case {case!r} appears twice")
        if labelled:
            expected[case] = row["expected"].strip()
            for name in releases:
                result[name][case] = row[name].strip()
            continue
        for name in releases:
            try:
                result[name][case] = outcome(row[name], pass_at)
            except ValueError as error:
                raise ValueError(f"line {reader.line_num}, column {name}: {error}") from None
    if not result["baseline"]:
        raise ValueError("outcomes CSV has no cases")
    return result, expected if labelled else None


def to_inputs(
    outcomes: dict[str, dict[str, str]],
    *,
    max_drop: float = 0.0,
    description: str = (
        "Per-case results converted by prediction-diff outcomes; cause unspecified."
    ),
    reference: str | None = None,
    expected: dict[str, str] | None = None,
) -> tuple[dict, str]:
    """Policy and long-form prediction CSV text for the other tools."""
    if not 0.0 <= max_drop <= 1.0:
        raise ValueError("--max-drop must be between 0 and 1")
    if reference is not None and (reference in RESERVED or reference not in outcomes):
        raise ValueError("--reference must name an extra release column")
    cases = sorted(outcomes["baseline"])
    policy = {
        "cases": [
            {"case_id": case, "expected": expected[case] if expected else "pass"} for case in cases
        ],
        "slices": [{"name": "all", "case_ids": cases, "maximum_accuracy_drop": max_drop}],
        "declared_changes": {"candidate": description},
    }
    if reference is not None:
        policy["reference_release"] = reference
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["release_id", "case_id", "observed"])
    for release in outcomes:
        for case in cases:
            writer.writerow([release, case, outcomes[release][case]])
    return policy, stream.getvalue()


def summary(outcomes: dict[str, dict[str, str]], expected: dict[str, str] | None = None) -> str:
    n = len(outcomes["baseline"])
    right = {
        name: {c: v == (expected[c] if expected else "pass") for c, v in outcomes[name].items()}
        for name in RESERVED
    }
    base, cand = right["baseline"], right["candidate"]
    lost = sum(base[c] and not cand[c] for c in base)
    gained = sum(cand[c] and not base[c] for c in base)
    rate = lambda release: sum(release.values()) / n  # noqa: E731
    if expected:
        return (
            f"{n} cases. Accuracy {rate(base):.1%} -> {rate(cand):.1%}. "
            f"{lost} became wrong, {gained} fixed.\n"
        )
    return (
        f"{n} cases. Pass rate {rate(base):.1%} -> {rate(cand):.1%}. "
        f"{lost} went from pass to fail, {gained} from fail to pass.\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="prediction-diff outcomes",
        description="Convert one table, a row per case, into Prediction Diff inputs.",
    )
    parser.add_argument(
        "outcomes",
        type=Path,
        help="CSV: id,expected,old,new with labels; id,old,new with pass or fail",
    )
    parser.add_argument("output", type=Path, help="New folder for policy.json and predictions.csv")
    parser.add_argument("--pass-at", type=float, help="Numeric grades: pass when value >= this")
    parser.add_argument(
        "--max-drop",
        type=float,
        default=0.0,
        help="Largest acceptable drop in accuracy or pass rate, as a fraction (default 0)",
    )
    parser.add_argument("--reference", help="Extra column that is a rerun of the baseline")
    parser.add_argument("--describe", help="One line describing the change, kept in the policy")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Write into the output folder even if it exists, replacing the two files",
    )
    args = parser.parse_args(argv)
    try:
        content = read_bytes(args.outcomes)
        outcomes, expected = within(args.outcomes, parse_table, content, args.pass_at)
        kwargs = {
            "max_drop": args.max_drop,
            "reference": args.reference,
            "expected": expected,
        }
        if args.describe:
            kwargs["description"] = args.describe
        policy, predictions = to_inputs(outcomes, **kwargs)
        if args.output.exists() and not args.force:
            raise InputError(args.output, "already exists; add --force to write into it")
        args.output.mkdir(parents=True, exist_ok=args.force)
    except (OSError, ValueError) as error:
        return report_error("outcomes", error)
    (args.output / "policy.json").write_text(json.dumps(policy, indent=1) + "\n")
    (args.output / "predictions.csv").write_text(predictions)
    print(summary(outcomes, expected), end="")
    folder = args.output
    print(
        "Next:\n"
        f"  prediction-diff import {folder}/policy.json {folder}/predictions.csv REPORT_DIR\n"
        f"  prediction-diff slices {folder}/policy.json {folder}/predictions.csv metadata.csv\n"
        f"  prediction-diff discover {folder}/policy.json {folder}/predictions.csv"
        " --texts texts.csv"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
