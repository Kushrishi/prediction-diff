"""Build an investigation from saved classification predictions without running models."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

from prediction_diff.input_errors import (
    InputError,
    check_case_ids,
    check_slice_ids,
    expected_labels,
    load_json,
    read_bytes,
    within,
)
from prediction_diff.input_errors import (
    report as report_error,
)
from prediction_diff.investigation_report import decide_text, render
from prediction_diff.prediction_assessment import (
    assess_predictions,
    assess_reference,
    check_policy_fields,
)
from prediction_diff.prediction_sources import parse_prediction_csv
from prediction_diff.release_compare import Comparison
from prediction_diff.trust_output import trust_report


def assess_prediction_sources(
    policy_bytes: bytes,
    prediction_bytes: bytes,
    policy_name: str = "policy",
    predictions_name: str = "predictions",
) -> tuple[dict, dict, dict]:
    """Validate and assess immutable source bytes without rendering or publishing.

    Errors name ``policy_name`` or ``predictions_name`` and say what was found.
    """
    policy = load_json(policy_bytes, policy_name)
    releases = within(predictions_name, parse_prediction_csv, prediction_bytes)
    reference = within(policy_name, check_policy_fields, policy, set(releases))
    expected = expected_labels(policy, policy_name)
    if all(isinstance(key, str) for key in expected):
        check_case_ids(
            expected,
            {name: [p.case_id for p in release.predictions] for name, release in releases.items()},
            predictions_name,
        )
    check_slice_ids(policy, policy_name)
    comparisons = {
        name: within(
            policy_name,
            Comparison.model_validate_json,
            json.dumps(
                {
                    "cases": policy["cases"],
                    "slices": policy["slices"],
                    "baseline": releases["baseline"].model_dump(mode="json"),
                    "candidate": release.model_dump(mode="json"),
                }
            ),
        )
        for name, release in releases.items()
        if name not in ("baseline", reference)
    }
    within(policy_name, json.dumps, policy, allow_nan=False)
    report = assess_predictions(comparisons.pop("candidate"), comparisons)
    if reference is not None:
        report["reference"] = assess_reference(
            policy["cases"], releases["baseline"], releases["candidate"], releases[reference]
        )
    return policy, releases, report


def clear_previous_report(output: Path) -> None:
    """Remove an earlier report folder, refusing anything that does not look like one."""
    if not output.exists():
        return
    if not output.is_dir():
        raise InputError(output, "exists and is not a folder; not replacing it")
    if any(output.iterdir()) and not (output / "plan.json").is_file():
        raise InputError(
            output,
            "exists and is not a Prediction Diff report (no plan.json); not replacing it",
        )
    shutil.rmtree(output)


def import_predictions(
    policy_path: Path, predictions_path: Path, output: Path, overwrite: bool = False
) -> dict:
    """Validate every record before creating a new, self-contained investigation.

    The policy contains cases, slices and declared_changes. The long-form CSV has
    release_id,case_id,observed columns; baseline and candidate are reserved roles.
    All other release IDs denote supplied repairs. No execution costs are inferred.
    With ``overwrite``, an earlier report in ``output`` is replaced once the inputs
    have been validated.
    """
    policy_bytes = read_bytes(policy_path)
    prediction_bytes = read_bytes(predictions_path)
    policy, releases, report = assess_prediction_sources(
        policy_bytes, prediction_bytes, str(policy_path), str(predictions_path)
    )
    reference = policy.get("reference_release")
    order = [
        "baseline",
        "candidate",
        *([reference] if reference is not None else []),
        *sorted(report["repairs"]),
    ]
    plan = {
        "schema_version": "investigation-plan/0.1",
        "cases": policy["cases"],
        "slices": policy["slices"],
        "execution_order": order,
        "declared_changes": policy["declared_changes"],
        "change_provenance": "caller_supplied",
        "automatic_retry": False,
        "record_origin": "imported_predictions",
        "models_executed": False,
        "source_sha256": {
            "source-policy.json": hashlib.sha256(policy_bytes).hexdigest(),
            "source-predictions.csv": hashlib.sha256(prediction_bytes).hexdigest(),
        },
    }
    if reference is not None:
        plan["reference_release"] = reference
    if not report["repairs"]:
        plan["investigation_stage"] = "initial_comparison"
    # Reject non-finite values in declarations before leaving any output.
    within(policy_path, json.dumps, plan, allow_nan=False)
    if overwrite:
        clear_previous_report(output)
    output.mkdir()
    (output / "source-policy.json").write_bytes(policy_bytes)
    (output / "source-predictions.csv").write_bytes(prediction_bytes)

    def write(name: str, value: dict) -> None:
        with (output / name).open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")

    write("plan.json", plan)
    for index, name in enumerate(order):
        write(
            f"execution-{index:03d}.json",
            {
                "release": releases[name].model_dump(mode="json"),
                "wall_seconds": None,
                "current_process_cpu_seconds": None,
                "cpu_scope": "not_measured",
                "record_origin": "imported_predictions",
            },
        )
    report["historical_cause"] = "not_identified"
    write("report.json", report)
    write("trust-report.json", trust_report(report))
    render(output, output / "index.html")
    return report


GATES = {
    "never": "always exit 0 after a successful import",
    "policy": "exit 1 if the candidate fails any declared limit on observed values",
    "violation": "exit 1 if any declared limit is shown violated by its simultaneous CI",
    "unproven": "exit 1 unless every declared limit is shown met by its simultaneous CI",
    "release": "exit 1 unless the release meets every limit (one-sided 95% bound per limit)",
}


def gate_failed(candidate: dict, gate: str) -> bool:
    """Whether a CI gate blocks the candidate; repairs never change the outcome."""
    if gate == "never":
        return False
    if gate == "policy":
        return not candidate["passed"]
    evidence = candidate["limit_evidence"]
    if gate == "violation":
        return bool(evidence["not_met"])
    if gate == "unproven":
        return bool(evidence["not_met"] or evidence["inconclusive"])
    if gate == "release":
        return not evidence["release_decision"]["shown_met"]
    raise ValueError(f"unknown gate: {gate}")


def verdict(candidate: dict, gate: str) -> str:
    """blocked, passed, limit violated or not blocked: the same words in terminal, CI and browser.

    With no gate set, a limit shown violated is named as such rather than "not blocked", so the
    words never read as reassurance; the exit status still stays 0 without a gate.
    """
    if gate_failed(candidate, gate):
        return "blocked"
    if candidate["passed"]:
        return "passed"
    if gate == "never" and candidate["limit_evidence"]["not_met"]:
        return "limit violated (no gate set, so exit status stays 0)"
    return "not blocked"


EVIDENCE_WORDS = {"met": "shown met", "not_met": "shown violated", "inconclusive": "inconclusive"}


def plan_lines(candidate: dict) -> list[str]:
    """Plan-review notes as Markdown list items; none for older reports."""
    review = candidate.get("plan_review") or {}
    notes = review.get("notes", [])
    if not notes:
        return []
    weak = [str(item["name"]) for item in review["groups_below_threshold_without_minimum"]]
    names = f" Groups: {', '.join(weak[:5])}{', ...' if len(weak) > 5 else ''}." if weak else ""
    return [f"- **Plan review:** {' '.join(notes)}{names}"]


def markdown_summary(report: dict, gate: str, limit: int = 20) -> str:
    """A short Markdown result for a pull request comment or CI job summary."""
    candidate = report.get("candidate", report.get("regressed"))
    outcomes = candidate["paired_outcomes"]
    evidence = candidate["limit_evidence"]
    failed = gate_failed(candidate, gate)
    low, high = outcomes["accuracy_change_interval"]
    status = verdict(candidate, gate)
    lines = [
        f"## Prediction Diff: {status}",
        "",
        f"- **Cases:** {outcomes['case_count']:,}",
        f"- **Accuracy change:** {outcomes['accuracy_change'] * 100:+.2f} points "
        f"(95% interval {low * 100:+.2f} to {high * 100:+.2f})",
        f"- **Changed answers:** {outcomes['negative_flips']} newly wrong, "
        f"{outcomes['positive_flips']} fixed",
        f"- **Limits:** {len(evidence['met'])} shown met, {len(evidence['not_met'])} shown "
        f"violated, {len(evidence['inconclusive'])} inconclusive "
        f"(of {evidence['declared_limits']})",
        f"- **Gate:** `--fail-on-regression {gate}` {'failed' if failed else 'passed'}",
        *plan_lines(candidate),
        "",
        "| Limit | Cases | Accuracy | Result |",
        "| --- | ---: | --- | --- |",
    ]
    order = {"not_met": 0, "inconclusive": 1, "met": 2}
    ranked = sorted(candidate["slices"], key=lambda s: (order.get(s["evidence"], 3), s["name"]))
    for item in ranked[:limit]:
        name = str(item["name"]).replace("|", "/")
        result = EVIDENCE_WORDS.get(item["evidence"], item["evidence"])
        extra = decide_text(item)
        if extra:
            result = f"{result}; {extra}"
        lines.append(
            f"| {name} | {item['count']:,} | {item['baseline_accuracy']:.1%} to "
            f"{item['candidate_accuracy']:.1%} | {result} |"
        )
    if len(ranked) > limit:
        lines += ["", f"{len(ranked) - limit} more limits are listed in the HTML report."]
    if "reference" in report:
        lines += ["", "A seed-rerun reference was supplied; see the full report."]
    return "\n".join(lines) + "\n"


def terminal_summary(report: dict, gate: str, output: Path) -> str:
    """A short plain-text result for a person at a terminal."""
    candidate = report.get("candidate", report.get("regressed"))
    outcomes = candidate["paired_outcomes"]
    evidence = candidate["limit_evidence"]
    low, high = outcomes["accuracy_change_interval"]
    status = verdict(candidate, gate)
    if gate == "never":
        gate_text = "not set (add --fail-on-regression to fail CI on a violated limit)"
    else:
        gate_text = f"{gate}, {'failed' if gate_failed(candidate, gate) else 'passed'}"
    rows = [
        ("Cases", f"{outcomes['case_count']:,}"),
        (
            "Accuracy change",
            f"{outcomes['accuracy_change'] * 100:+.2f} points "
            f"(95% interval {low * 100:+.2f} to {high * 100:+.2f})",
        ),
        (
            "Changed answers",
            f"{outcomes['negative_flips']} newly wrong, {outcomes['positive_flips']} fixed",
        ),
        (
            "Limits",
            f"{len(evidence['met'])} shown met, {len(evidence['not_met'])} shown violated, "
            f"{len(evidence['inconclusive'])} inconclusive (of {evidence['declared_limits']})",
        ),
        (
            "Policy",
            "all limits pass" if candidate["passed"] else "a limit fails on observed accuracy",
        ),
        ("Gate", gate_text),
    ]
    if report.get("repairs"):
        good = report["assessment"]["successful_repairs"]
        rows.append(
            ("Repairs", f"{len(good)} of {len(report['repairs'])} meet the policy"),
        )
    if "reference" in report:
        rows.append(("Reference", f"seed rerun {report['reference']['release_id']!r} supplied"))
    rows.append(("Report", str(output / "index.html")))
    lines = [f"Prediction Diff: {status}", ""]
    lines += [f"  {name:<16} {value}" for name, value in rows]
    if evidence["not_met"]:
        names = [str(name) for name in evidence["not_met"]]
        more = f", and {len(names) - 5} more" if len(names) > 5 else ""
        lines += ["", f"Shown violated: {', '.join(names[:5])}{more}"]
    lines += ["", "Open the report in a browser. Add --json for the full result."]
    return "\n".join(lines) + "\n"


def json_result(report: dict, gate: str, output: Path) -> dict:
    """The result that ``--json`` prints: counts, rates, limit results and the gate."""
    candidate = report.get("candidate", report.get("regressed"))
    return {
        "report": str(output / "index.html"),
        "paired_outcomes": candidate["paired_outcomes"],
        "limit_evidence": candidate["limit_evidence"],
        **({"reference": report["reference"]} if "reference" in report else {}),
        "assessment": report["assessment"],
        "gate": {"fail_on": gate, "failed": gate_failed(candidate, gate)},
    }


def _optional_gate(argv: Sequence[str]) -> list[str]:
    """Let a bare --fail-on-regression mean the violation gate without eating a path."""
    args = list(argv)
    for index, value in enumerate(args):
        if value == "--":
            break
        following = args[index + 1] if index + 1 < len(args) else None
        if value == "--fail-on-regression" and following not in GATES:
            args[index] = "--fail-on-regression=violation"
    return args


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="prediction-diff import",
        description="Compare a candidate release with the baseline on saved predictions "
        "and write a self-contained HTML report.",
        epilog="Exit status: 0 on success, 1 when the requested gate fails, 2 for input "
        "errors. Gates: " + "; ".join(f"{name}: {meaning}" for name, meaning in GATES.items()),
    )
    parser.add_argument(
        "policy", type=Path, help="Policy JSON: cases, slices (groups) and declared_changes"
    )
    parser.add_argument(
        "predictions", type=Path, help="Long-form CSV with release_id, case_id, observed"
    )
    parser.add_argument(
        "output", type=Path, help="Folder for the report (must not exist, unless --force)"
    )
    parser.add_argument(
        "--fail-on-regression",
        dest="fail_on",
        nargs="?",
        const="violation",
        choices=list(GATES),
        default="never",
        metavar="GATE",
        help="Exit 1 when the gate fails: violation (the default when no GATE is given), "
        "policy, unproven, release or never",
    )
    # The old name, kept so existing scripts and workflows keep working.
    parser.add_argument("--fail-on", dest="fail_on", choices=list(GATES), help=argparse.SUPPRESS)
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the full result as JSON instead of the short summary",
    )
    parser.add_argument(
        "--markdown",
        type=Path,
        metavar="FILE",
        help="Also write a short Markdown summary to this file",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace the output folder if it holds an earlier report",
    )
    args = parser.parse_args(_optional_gate(sys.argv[1:] if argv is None else argv))
    if args.output.exists() and not args.force:
        return report_error(
            "import", InputError(args.output, "already exists; add --force to replace it")
        )
    try:
        report = import_predictions(args.policy, args.predictions, args.output, args.force)
    except (OSError, ValueError) as error:
        return report_error("import", error)
    candidate = report.get("candidate", report.get("regressed"))
    if args.json:
        print(json.dumps(json_result(report, args.fail_on, args.output), indent=2))
    else:
        print(terminal_summary(report, args.fail_on, args.output), end="")
    if args.markdown:
        args.markdown.write_text(markdown_summary(report, args.fail_on), encoding="utf-8")
    # Successful import is distinct from whether any repair satisfies the policy; only
    # an explicitly requested gate turns the candidate's result into the exit status.
    return 1 if gate_failed(candidate, args.fail_on) else 0


if __name__ == "__main__":
    raise SystemExit(main())
