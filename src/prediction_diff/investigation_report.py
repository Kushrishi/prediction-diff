"""Recompute saved investigations and render a portable HTML inspection report."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from prediction_diff.case_previews import previews
from prediction_diff.prediction_assessment import assess_predictions, assess_reference
from prediction_diff.prediction_sources import verify_imported_sources
from prediction_diff.release_compare import Comparison, Release


def reopen(directory: Path) -> tuple[dict, dict, list[dict]]:
    """Read indexed execution files; never trust saved assessment conclusions."""
    plan = json.loads((directory / "plan.json").read_text())
    if plan.get("schema_version") != "investigation-plan/0.1":
        raise ValueError("unsupported investigation plan")
    names = plan["execution_order"]
    reference = plan.get("reference_release")
    if reference is not None and (not isinstance(reference, str) or reference not in names[2:]):
        raise ValueError("reference release missing from execution order")
    compared = [name for name in names if name != reference]
    initial = plan.get("investigation_stage") == "initial_comparison"
    if initial and len(compared) != 2:
        raise ValueError("initial comparison requires exactly baseline and candidate")
    if (
        len(compared) < (2 if initial else 3)
        or names[:2] != ["baseline", "candidate"]
        or len(names) != len(set(names))
    ):
        raise ValueError("invalid execution order")
    records = []
    for index, name in enumerate(names):
        record = json.loads((directory / f"execution-{index:03d}.json").read_text())
        release = Release.model_validate_json(json.dumps(record["release"]))
        if release.release_id != name:
            raise ValueError("execution identity differs from plan")
        records.append(record)
    if plan.get("record_origin") == "imported_predictions" or any(
        record.get("record_origin") == "imported_predictions" for record in records
    ):
        verify_imported_sources(directory, plan, records)
    comparisons = {
        name: Comparison.model_validate_json(
            json.dumps(
                {
                    "cases": plan["cases"],
                    "slices": plan["slices"],
                    "baseline": records[0]["release"],
                    "candidate": record["release"],
                }
            )
        )
        for name, record in zip(names[1:], records[1:], strict=True)
        if name != reference
    }
    report = assess_predictions(comparisons.pop("candidate"), comparisons)
    if reference is not None:
        releases = {
            record["release"]["release_id"]: Release.model_validate_json(
                json.dumps(record["release"])
            )
            for record in records
        }
        report["reference"] = assess_reference(
            plan["cases"], releases["baseline"], releases["candidate"], releases[reference]
        )
    return plan, report, records


def _interval(flips: dict, kind: str) -> str:
    """Exact interval text for a flip rate; older records without one show nothing."""
    bounds = flips.get(f"{kind}_flip_rate_interval")
    if not bounds:
        return ""
    level = flips.get("confidence_level", 0.95)
    return f"; exact {level:.0%} CI {bounds[0]:.2%} to {bounds[1]:.2%}"


_EVIDENCE = {"met": "Limit met", "not_met": "Limit violated", "inconclusive": "Inconclusive"}


def decide_text(row: dict) -> str:
    """How many cases would settle an inconclusive slice, in words."""
    if row.get("evidence") != "inconclusive" or "cases_to_decide" not in row:
        return ""
    needed = row["cases_to_decide"]
    if needed is None:
        return "observed rate sits at the limit, more cases alone may not settle it"
    return f"about {needed:,} cases at the observed rates would settle it"


def _evidence_text(row: dict) -> str:
    text = _EVIDENCE.get(row.get("evidence"), "Not computed")
    extra = decide_text(row)
    return f"{text}: {extra}" if extra else text


def _points(value: float) -> str:
    """Percentage-point text with an explicit sign, e.g. +0.31 pp."""
    return f"{value * 100:+.2f} pp"


def _change_interval(row: dict) -> str:
    bounds = row.get("accuracy_change_interval")
    return f"{_points(bounds[0])} to {_points(bounds[1])}" if bounds else "Not computed"


def _release_names(candidate: dict, esc) -> str:
    """Name the two releases, unless they carry the default names."""
    names = (candidate["baseline_release_id"], candidate["candidate_release_id"])
    if names == ("baseline", "candidate"):
        return ""
    return f"Comparing {esc(names[0])} (baseline) with {esc(names[1])} (candidate). "


def _limits_checked(evidence: dict) -> str:
    """How the declared limits were checked, in words that fit one limit or many."""
    count = evidence["declared_limits"]
    level = f"{evidence['familywise_confidence']:.0%}"
    if count == 1:
        return f"The declared limit, checked against a {level} interval"
    each = f"{evidence['per_limit_confidence'] * 100:.4g}%"
    return (
        f"The {count} declared limits, checked against {level} intervals that hold "
        f"together (Bonferroni, {each} each)"
    )


def _evidence_overview(candidate: dict, esc) -> str:
    """Interval evidence and compatibility scores; older records without them show nothing."""
    flips = candidate["paired_outcomes"]
    evidence = candidate.get("limit_evidence")
    text = ""
    if "accuracy_change_interval" in flips:
        low, high = flips["accuracy_change_interval"]
        text += (
            "<p>All-case accuracy change (candidate minus baseline): "
            f"{_points(flips['accuracy_change'])}, 95% CI {_points(low)} to {_points(high)} "
            "(Tango score interval for paired proportions).</p>"
        )
    if "backward_trust_compatibility" in flips:
        trust = flips["backward_trust_compatibility"]
        error = flips["backward_error_compatibility"]
        text += (
            "<p>"
            + (
                f"Of the cases the baseline got right, {trust:.2%} are still right "
                "(backward trust compatibility). "
                if trust is not None
                else "The baseline got no case right. "
            )
            + (
                f"Of the candidate's errors, {error:.2%} were errors the baseline also made "
                "(backward error compatibility).</p>"
                if error is not None
                else "The candidate made no errors.</p>"
            )
        )
    if evidence:
        text += (
            '<p id="limit-evidence">' + _limits_checked(evidence) + ": "
            f"{len(evidence['met'])} shown met, {len(evidence['not_met'])} shown violated, "
            f"{len(evidence['inconclusive'])} inconclusive. "
            f"Shown violated: {esc(', '.join(evidence['not_met']) or 'None')}. "
            "Inconclusive means the interval for that limit includes both compliance and "
            "violation, so the cases cannot decide it; the policy result above uses the "
            "observed values. For each inconclusive limit the group table estimates how "
            "many cases would settle it if the observed rates held.</p>"
        )
    review = candidate.get("plan_review")
    if review and review["notes"]:
        weak = review["groups_below_threshold_without_minimum"]
        listed = "; ".join(
            f"{esc(str(item['name']))} ({item['baseline_accuracy']:.1%})" for item in weak[:10]
        )
        more = f"; and {len(weak) - 10} more" if len(weak) > 10 else ""
        text += (
            '<p id="plan-review"><strong>Plan review:</strong> '
            + " ".join(esc(note) for note in review["notes"])
            + (f" Groups: {listed}{more}." if weak else "")
            + " This changes no result above.</p>"
        )
    transitions = flips.get("negative_flip_transitions") or []
    if transitions:
        rows = "".join(
            f"<tr><td>{esc(json.dumps(item['expected'], ensure_ascii=False))}</td>"
            f"<td>{esc(json.dumps(item['candidate'], ensure_ascii=False))}</td>"
            f"<td>{item['count']}</td></tr>"
            for item in transitions[:20]
        )
        more = len(transitions) - 20
        text += (
            "<details><summary>Where new errors went</summary><table><thead><tr>"
            "<th>Expected label</th><th>Candidate label</th><th>New errors</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
            + (f"<p>{more} further label pairs in report.json.</p>" if more > 0 else "")
            + "</details>"
        )
    return text


def _reference_overview(reference: dict | None, esc) -> str:
    """Run-to-run reference paragraph; absent when no reference release was supplied."""
    if not reference:
        return ""
    low, high = reference["negative_flip_excess_interval"]
    flips_low, flips_high = reference["reference_negative_flip_rate_interval"]
    verdict = {
        "above_reference": "The candidate has more negative flips than this reference "
        "run, beyond what sampling of the cases explains.",
        "below_reference": "The candidate has fewer negative flips than this reference "
        "run, beyond what sampling of the cases explains.",
        "not_distinguishable": "The candidate's negative flips cannot be distinguished "
        "from those of the reference.",
    }[reference["assessment"]]
    return (
        '<p id="reference-overview">Run-to-run reference '
        f"{esc(json.dumps(reference['release_id'], ensure_ascii=False))}: "
        f"{reference['reference_negative_flips']}/{reference['case_count']} negative flips "
        f"against the baseline ({reference['reference_negative_flip_rate']:.2%}; exact 95% CI "
        f"{flips_low:.2%} to {flips_high:.2%}). Candidate minus reference negative flip "
        f"rate: {_points(reference['negative_flip_excess'])}, 95% CI {_points(low)} to "
        f"{_points(high)} (Tango score interval, paired by case). {verdict} "
        "Predictions that differ from the baseline: candidate "
        f"{reference['candidate_disagreement_rate']:.2%}, reference "
        f"{reference['reference_disagreement_rate']:.2%}. One reference run is one draw of "
        "that randomness; the interval reflects the cases, not variation across runs.</p>"
    )


def render(directory: Path, output: Path) -> None:
    """Render escaped inputs and local filtering without network requests."""
    plan, report, records = reopen(directory)
    esc = lambda value: html.escape(str(value), quote=True)  # noqa: E731
    sections = []
    candidate = report.get("candidate", report.get("regressed"))
    comparisons = {"candidate": candidate, **report["repairs"]}
    has_floors = any("minimum_accuracy" in row for row in candidate["slices"])
    for name, comparison in comparisons.items():
        rows = "".join(
            "<tr>"
            + "".join(
                f"<td>{esc(value)}</td>"
                for value in (
                    row["name"],
                    row["count"],
                    f"{row['baseline_accuracy']:.2%}",
                    f"{row['candidate_accuracy']:.2%}",
                    f"{row['accuracy_drop']:.2%}",
                    f"{row['maximum_accuracy_drop']:.2%}",
                    *(
                        (
                            f"{row['minimum_accuracy']:.2%}"
                            if "minimum_accuracy" in row
                            else "Not set",
                            "Pass"
                            if row.get("minimum_accuracy_passed")
                            else "Fail"
                            if "minimum_accuracy" in row
                            else "Not set",
                        )
                        if has_floors
                        else ()
                    ),
                    "Pass" if row["passed"] else "Fail",
                    _change_interval(row),
                    _evidence_text(row),
                    len(row["regressed_case_ids"]),
                )
            )
            + "</tr>"
            for row in comparison["slices"]
        )
        sections.append(
            f"<details><summary>{esc(name)}: group results</summary>"
            "<table><thead><tr>"
            "<th>Group</th><th>Cases</th><th>Baseline accuracy</th>"
            "<th>Release accuracy</th><th>Observed drop</th><th>Maximum drop</th>"
            + ("<th>Minimum accuracy</th><th>Minimum met</th>" if has_floors else "")
            + "<th>Policy result</th><th>Accuracy change, simultaneous CI</th>"
            "<th>Statistical evidence</th>"
            f"<th>Regressed cases</th></tr></thead><tbody>{rows}</tbody></table></details>"
        )
    expected = {case["case_id"]: case["expected"] for case in plan["cases"]}
    predictions = [
        {p["case_id"]: p["observed"] for p in record["release"]["predictions"]}
        for record in records
    ]
    inputs = previews(directory, set(expected))
    rows = []
    outcomes = {name: 0 for name in ("regressed", "improved", "changed", "unchanged")}
    for key in expected:
        before, after = predictions[0][key], predictions[1][key]
        state = (
            "regressed"
            if before == expected[key] and after != expected[key]
            else "improved"
            if before != expected[key] and after == expected[key]
            else "changed"
            if before != after
            else "unchanged"
        )
        outcomes[state] += 1
        values = (key, expected[key], *(p[key] for p in predictions))
        rows.append(
            f'<tr data-state="{state}"><td>{inputs.get(key, "Not supplied")}</td>'
            + "".join(
                '<td><span class="exact-value'
                + (" case-id" if index == 0 else "")
                + f'" title="{esc(json.dumps(v, ensure_ascii=False))}">'
                + f"{esc(json.dumps(v, ensure_ascii=False))}</span></td>"
                for index, v in enumerate(values)
            )
            + "</tr>"
        )
    case_rows = "".join(rows)
    headers = "".join(
        f"<th>{esc(v)}</th>" for v in ("Input", "Case", "Expected", *plan["execution_order"])
    )
    costs = [
        {
            "release": r["release"]["release_id"],
            "wall_seconds": r["wall_seconds"],
            "current_process_cpu_seconds": r["current_process_cpu_seconds"],
        }
        for r in records
    ]
    page = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prediction Diff report</title>
<meta name="description"
 content="Case-by-case comparison of two model releases, recomputed from saved predictions.">
<style>body{font:16px system-ui;max-width:1400px;margin:40px auto;padding:0 24px;
color:#17212b}
table{border-collapse:collapse;width:100%;margin:20px 0;display:block;
overflow:auto}
th,td{padding:10px;border:1px solid #ccd3da;text-align:left;
vertical-align:top}
th{background:#edf2f6}
pre{white-space:pre-wrap;overflow-wrap:anywhere}

input,select,button{font:inherit;padding:8px;margin:4px}
tr[hidden]{display:none}

details{margin:12px 0}
label{display:inline-flex;flex-direction:column;margin-right:12px}

.case-scroll{overflow:auto}
.case-scroll:focus-visible{outline:2px solid #2457a7;outline-offset:2px}
.scroll-hint{font-size:14px}
@media(min-width:1400px){.scroll-hint{display:none}}
#cases{display:table;table-layout:fixed;width:100%;min-width:1280px;font-size:14px}
#cases th:first-child{width:24%}
#cases th:nth-child(2){width:9%}
#cases td,#cases th{overflow-wrap:anywhere}
.exact-value{white-space:pre-wrap;font-family:ui-monospace,monospace}
.case-id{display:block;white-space:pre;overflow:hidden;text-overflow:ellipsis;font-size:12px}
summary{cursor:pointer;font-weight:600}
h1,h2{line-height:1.2}
</style>
<main>
<h1>Prediction Diff report</h1>
<p>Recomputed from saved predictions. Repair success does not identify a unique
historical cause. Groups may overlap. Policy results compare observed values with the
declared limits; the statistical evidence column uses simultaneous confidence intervals
that treat cases as independent, so duplicated or correlated cases make them too narrow.</p>
"""
    interpretation = page[page.index("<p>Recomputed from saved predictions.") :]
    page = page[: page.index("<p>Recomputed from saved predictions.")]
    assessment = report["assessment"]
    if plan.get("record_origin") == "imported_predictions" or any(
        record.get("record_origin") == "imported_predictions" for record in records
    ):
        interpretation += (
            "<p>Imported source integrity checked: retained input hashes, policy and "
            "prediction records agree. This does not authenticate the producer "
            "or prove model execution.</p>"
        )
    if report["schema_version"] == "initial-release-comparison/0.1":
        interpretation += f"<h2>Initial release comparison</h2><p>{esc(assessment['reason'])}</p>"
    else:
        interpretation += (
            "<h2>Repair assessment</h2>"
            f"<p>{esc(assessment['reason'])}</p>"
            "<p>Successful repairs: "
            f"{esc(', '.join(assessment['successful_repairs']) or 'None')}.</p>"
        )
    changed = len(expected) - outcomes["unchanged"]
    covered = {key for item in plan["slices"] for key in item["case_ids"]}
    failed = [item["name"] for item in candidate["slices"] if not item["passed"]]
    correct = [sum(p[key] == expected[key] for key in expected) for p in predictions[:2]]
    flips = candidate["paired_outcomes"]
    discordant = flips["negative_flips"] + flips["positive_flips"]
    mcnemar = flips["mcnemar_exact_p"]
    p_value = f"{mcnemar:.3f}" if mcnemar >= 0.001 else f"{mcnemar:.1e}"
    # Count each case once across the entire input, never pool overlapping slices.
    overview = (
        '<section id="decision-overview"><h2>Release decision</h2>'
        f"<p>{_release_names(candidate, esc)}"
        f"Candidate policy result: {'Pass' if candidate['passed'] else 'Fail'}.</p>"
        f"<p>{len(candidate['slices']) - len(failed)} of {len(candidate['slices'])} "
        "declared groups passed their accuracy-drop limits and any accuracy floors. "
        f"Failed groups: {esc(', '.join(failed) or 'None')}. "
        f"Policy covers {len(covered)} of {len(expected)} cases; "
        "uncovered cases do not affect the policy decision.</p>"
        f"<p><strong>{changed} changed predictions</strong>: "
        f"{outcomes['regressed']} new errors (correct → incorrect), "
        f"{outcomes['improved']} corrections (incorrect → correct), "
        f"{outcomes['changed']} changes between incorrect labels. "
        f"{outcomes['unchanged']} predictions unchanged.</p>"
        f"<p>Negative flip rate: {flips['negative_flips']}/{flips['case_count']} "
        f"({flips['negative_flip_rate']:.2%}{_interval(flips, 'negative')}); "
        f"positive flip rate: {flips['positive_flips']}/{flips['case_count']} "
        f"({flips['positive_flip_rate']:.2%}{_interval(flips, 'positive')}). "
        "Exact McNemar test on the "
        f"{discordant} discordant case{'' if discordant == 1 else 's'}: "
        f"two-sided p = {p_value}. Changes between incorrect labels are not "
        "discordant cases. The test covers all cases together, not each group.</p>"
        f"<p>All-input exact-label accuracy: baseline {correct[0]}/{len(expected)} "
        f"({correct[0] / len(expected):.2%}); candidate {correct[1]}/{len(expected)} "
        f"({correct[1] / len(expected):.2%}). These counts include every case once. "
        "A policy pass does not mean identical predictions.</p>"
        + _evidence_overview(candidate, esc)
        + _reference_overview(report.get("reference"), esc)
        + "<p>Historical cause: not identified. Supplied predictions and declared "
        "changes do not establish why behavior changed.</p>"
    )
    if report["repairs"]:
        overview += (
            "<p>Supplied repair policy results: "
            + "; ".join(
                f"{esc(name)}: {'Pass' if result['passed'] else 'Fail'}"
                for name, result in report["repairs"].items()
            )
            + ". Repair success is evidence about the supplied policy, not exact "
            "prediction restoration or proof of historical cause.</p>"
        )
    descriptions = {role: plan["declared_changes"].get(role) for role in ("baseline", "candidate")}
    if all(isinstance(value, str) for value in descriptions.values()):
        overview += (
            "<p>Caller-supplied release descriptions: "
            f"baseline {esc(descriptions['baseline'])}; "
            f"candidate {esc(descriptions['candidate'])}.</p>"
        )
    if plan.get("record_origin") == "imported_predictions":
        overview += (
            "<p>Model execution costs: unknown for imported predictions. "
            "No model was executed by this investigation.</p>"
        )
    overview += "</section>"
    # Put conclusions before the full table and optional evidence details.
    page = page.replace(
        "<h1>Prediction Diff report</h1>", "<h1>Prediction Diff report</h1>" + overview
    )
    page += (
        '<section id="case-inspection"><h2>Inspect cases</h2>'
        "<p>Outcome filters compare the candidate with the baseline. "
        "Supplied repair predictions appear alongside them. "
        "Previews are caller-supplied inputs.</p>"
        '<p id="exact-value-hint">Case IDs and labels are shown as quoted JSON strings: '
        "underscores and spaces remain distinct, and control characters are escaped. "
        "Exported IDs retain their original values.</p>"
        '<label>Search cases or labels <input id="case-search" type="search"></label> '
        '<label>Candidate outcome <select id="case-state"><option value="all">All cases</option>'
        '<option value="different" selected>Changed prediction</option>'
        '<option value="regressed">Correct → incorrect</option>'
        '<option value="improved">Incorrect → correct</option>'
        '<option value="unchanged">Unchanged prediction</option></select></label> '
        '<button id="export-cases" type="button">Export visible case IDs</button>'
        f'<p id="case-count" role="status">{len(expected)} cases</p>'
        '<p id="scroll-hint" class="scroll-hint">Scroll horizontally to compare all releases.</p>'
        '<div class="case-scroll" role="region" aria-label="Case comparison" '
        'aria-describedby="scroll-hint" tabindex="0">'
        f'<table id="cases"><thead><tr>{headers}</tr></thead>'
        f"<tbody>{case_rows}</tbody></table></div>"
        "<noscript>Filtering requires JavaScript; all case records are shown.</noscript></section>"
    )
    page += (
        "<details><summary>Interpretation and evidence</summary>"
        + interpretation
        + "".join(sections)
        + "</details>"
    )
    page += (
        (
            "<h2>Execution cost</h2><p>Unknown: these predictions were imported. "
            "No models were executed, and no training or inference time was measured.</p>"
            if plan.get("record_origin") == "imported_predictions"
            else "<h2>Measured execution cost</h2><p>Supplied function calls only; "
            "loading or training inside a call is included. "
            "Preparation outside those calls is excluded. CPU covers the current process, "
            "not external workers.</p>"
            f"<pre>{esc(json.dumps(costs, indent=2))}</pre>"
        )
        + "<details><summary>Declared changes (caller supplied)</summary>"
        f"<pre>{esc(json.dumps(plan['declared_changes'], indent=2))}</pre></details></html>"
    )
    attribution = directory / "input_attribution.txt"
    if attribution.exists():
        with attribution.open(encoding="utf-8") as stream:
            notice = stream.read(10001)
        if len(notice) > 10000:
            raise ValueError("input attribution exceeds 10000 characters")
        page = page.replace("</html>", "") + f"<h2>Input attribution</h2><p>{esc(notice)}</p>"
    page = (
        page.replace("</html>", "")
        + """</main>
<script>
const rows = [...document.querySelectorAll('#cases tbody tr')];
// Decode the escaped display once; HTML parsing must never rewrite original IDs.
const values = new Map(rows.map(row => [row,
  [...row.cells].slice(1).map(cell => JSON.parse(cell.textContent))]));
const search = document.getElementById('case-search');
const state = document.getElementById('case-state');
function filterCases() {
  const query = search.value.toLowerCase().replaceAll('_', ' ');
  for (const row of rows) {
    const match = state.value === 'all' || row.dataset.state === state.value ||
      (state.value === 'different' && row.dataset.state !== 'unchanged');
    const text = [row.textContent, ...values.get(row)].join(' ');
    row.hidden = !match || !text.toLowerCase().replaceAll('_', ' ').includes(query);
  }
  document.getElementById('case-count').textContent =
    `${rows.filter(row => !row.hidden).length} of ${rows.length} cases`;
}
search.addEventListener('input', filterCases);
state.addEventListener('change', filterCases);
filterCases();
document.getElementById('export-cases').addEventListener('click', () => {
  const ids = rows.filter(row => !row.hidden).map(row => values.get(row)[0]);
  const url = URL.createObjectURL(new Blob([JSON.stringify(ids, null, 2)],
    {type: 'application/json'}));
  const link = document.createElement('a');
  link.href = url; link.download = 'case-ids.json'; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
</script></html>"""
    )
    with output.open("x", encoding="utf-8") as stream:
        stream.write(page)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        render(args.directory, args.output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
