# Investigate your own classification release

Use saved predictions from a baseline, a changed candidate, and proposed repairs.
Prediction Diff checks whether each repair restores your declared behavior and produces a
portable report with case filtering and ID export. It does not load a model,
train anything, infer execution costs, or establish the historical cause.

If you have one table with the right label and both versions' answers, start with
[`prediction-diff outcomes`](pass-fail-outcomes.md#if-you-do-have-labels). It writes
the two files described here.

## Install and run

Python 3.12 to 3.14, from a checkout of this repository:

```bash
python -m pip install .
prediction-diff import policy.json predictions.csv investigation
```

`investigation` must not already exist. Open `investigation/index.html` in your
browser. No server or network connection is needed to inspect it. By default the
command returns zero when import succeeds, even if every repair fails your policy;
read the assessment in the report or `report.json`. Invalid input returns a nonzero
status before creating the output directory.

`trust-report.json` restates the main numbers in the format shared by all of
Kush Rishi's tools ([kushrishi.com/trust](https://kushrishi.com/trust)): one
entry per result with its value, interval, level and method, the data it rests
on, a status (`shown`, `not shown` or `unclear`) and its limits. For example,
each declared limit is `shown` when its simultaneous interval shows it met,
`not shown` when shown violated and `unclear` when the test set cannot tell.

To gate a CI job on the candidate, add `--fail-on-regression policy` (any limit
fails on observed accuracy), `--fail-on-regression violation` (any limit is shown
violated by its simultaneous confidence interval; a bare `--fail-on-regression`
means this), `--fail-on-regression unproven` (any limit is not shown met by its
simultaneous interval) or `--fail-on-regression release` (the release is not shown
to meet every limit, each judged by the lower end of its own 90% interval, a
one-sided 5% test; shipping only when every
limit is met keeps the chance of shipping a release that breaks one at 5%). The
older `--fail-on` spelling still works. The report is written first, and the
command then exits 1 if the gate fails. Repairs do not change the gate.

The command prints a short summary; `--json` prints the full result as JSON
instead. Input errors name the file and exit with status 2. An existing output
folder is replaced only with `--force`, and only if it holds an earlier report.

## Supply the evaluation policy

`policy.json` has these three required top-level fields and one optional field,
`reference_release` (see below):

```json
{
  "cases": [
    {"case_id": "message-1", "expected": "delivery"},
    {"case_id": "message-2", "expected": "payment"}
  ],
  "slices": [
    {"name": "all messages", "case_ids": ["message-1", "message-2"],
     "maximum_accuracy_drop": 0.0}
  ],
  "declared_changes": {
    "candidate": "Changed training labels and regularization",
    "restore_labels": "Restored original training labels"
  }
}
```

Choose slices and acceptable drops before inspecting repair outcomes. Add
protected slices to prevent an improvement in one group hiding a regression in
another. A drop of `0.01` means one percentage point of accuracy. Slices can
overlap; they are not independent statistical tests. Across all cases, each
counted once, the report gives the negative flip rate (correct in the baseline,
incorrect in the candidate), the positive flip rate, an exact (Clopper-Pearson)
95% interval for each rate, a two-sided exact McNemar p-value on those
discordant cases, the accuracy change with a Tango score interval, and backward
trust and error compatibility. Each declared limit is also checked against a
simultaneous confidence interval (Bonferroni over all declared limits, 95%
familywise) and reported as shown met, shown violated or inconclusive. Small
slices are usually inconclusive: with 20 cases and no changed prediction, even a
single 95% interval cannot rule out a 16-point drop. For each inconclusive
slice the report estimates how many cases would settle it (`cases_to_decide`):
the smallest slice size whose simultaneous intervals would no longer be
inconclusive if the slice's observed flip rates and accuracy held. In the
Banking77 example, an intent with no changed prediction and a 5-point limit
needs about 222 cases, against the 7 to 37 it has. It is a planning estimate,
not a promise, and it is left empty when the observed rate sits exactly at the
limit. Each maximum drop and each
minimum accuracy counts as one limit; declaring many limits widens every interval. The intervals
treat cases as independent; duplicated or correlated cases make them too narrow. This interface evaluates
exact classification labels, not probability calibration, free-text generation,
ranking, or regression metrics.

### Plan review

The report also reviews the policy itself. If no slice sets
`minimum_accuracy`, or a slice without one had baseline accuracy below 50%, it
says so in `candidate.plan_review`, the HTML report and the Markdown summary. A
drop limit alone lets a candidate pass in a group where the baseline was already
poor. The review changes no result. See
[Setting limits for a medical model update](medical-change-plans.md).

## Compare with a rerun of the baseline

To check whether the candidate's new errors exceed those that training randomness
alone produces, add the predictions of a run-to-run reference to the CSV under its
own release ID, for example the baseline retrained with another random seed, and
name it in the policy:

```json
{"cases": [...], "slices": [...], "declared_changes": {...},
 "reference_release": "baseline_seed_1"}
```

The reference is not a repair and does not affect the policy result or the gate.
The report gives its negative flips against the baseline, the candidate-minus-reference
negative flip rate with a Tango interval paired by case, and the share of predictions
each release changes. One reference run is one draw of that randomness; the interval
does not cover variation across runs. See [`examples/seed_reference`](../examples/seed_reference).

## Supply predictions

`predictions.csv` has exactly the following columns (order may vary):

```csv
release_id,case_id,observed
baseline,message-1,delivery
baseline,message-2,payment
candidate,message-1,payment
candidate,message-2,payment
restore_labels,message-1,delivery
restore_labels,message-2,payment
```

Start with just the baseline and candidate rows when no repair is available.
The report shows whether the candidate passes the declared policy, identifies
changed cases, and explicitly says that repairs have not been evaluated. Both
passing and failing candidates are accepted in this initial comparison.

To evaluate repairs, add their predictions to the CSV and import into a new
output directory. In this repair stage, the candidate must fail at least one
declared policy requirement. A passing repair does not establish the cause.

`baseline` and `candidate` are reserved roles. Every other release ID is a named
repair; repairs are optional. Every release must contain exactly
one prediction for every case in the policy. Row order does not matter. IDs and
labels are compared exactly, including whitespace and case; use normal CSV
quoting for commas or newlines. Duplicate cases, missing predictions, unknown
cases, extra columns and blank fields are rejected.

Supply actual class labels, not probability-column indices. Record the label
mapping and prediction method in `declared_changes`, especially if they differ
between releases. Changed predictions alone do not prove a training defect.

Include a complete rollback as an ordinary comparator when it is feasible. A
passing repair is evidence of restored measured behavior, not evidence that Prediction Diff
found a unique cause or outperformed rollback. Record how predictions were
produced in `declared_changes`; those declarations are not independently verified.

## Keep and share the result

The output retains byte-for-byte input files and their SHA-256 hashes, validated
release records, evaluation policy, assessment, and HTML. Imported execution
costs remain unknown. All data stays local unless you share the directory.
Review case IDs, labels and declarations for private information before sharing;
the report and source files contain them.

To regenerate the report from validated records:

```bash
python -m prediction_diff.investigation_report investigation reopened.html
```

The importer does not add input previews. The report still supports prediction
search, outcome filtering and exact case-ID export. Optional previews follow the
existing [investigation workflow](investigation-workflow.md); do not put confidential inputs in a public report.

Case IDs and labels appear as quoted JSON strings. For example, `"payment_card"`
and `"payment card"` remain visibly distinct; `"line\rbreak"` and `"line\nbreak"`
show different control characters. Leading, trailing and repeated spaces are
preserved. The export button decodes these strings, so downloaded IDs retain
their original characters rather than the visible quotes or escape sequences.
Search accepts either original text or its displayed escaped form. These display
rules do not change label comparisons or policy results.

## Verification on retained real-text records

On 2026-10-09 the importer was checked against the existing Banking77 development
investigation: 1,969 cases, six releases and 11,814 predictions. The complete
recomputed assessment and every release record matched the original investigation.
Only restoring both changed components passed its policy. The check used the saved outputs without fitting any models. It tested data interchange on that example. New-user setup and its effect on release decisions have not been studied.

For releases that must retain a new capability, slices can also declare
`minimum_accuracy`. See [release acceptance requirements](release-acceptance.md)
for the combined policy, a runnable file-only example and fair-comparison limits.

## Try the initial comparison

Reopening an imported investigation verifies both retained source files against
the SHA-256 hashes in its plan. It also checks that the plan matches the source
policy and that execution records match the source CSV predictions. Missing or
changed files fail visibly; a previously rendered HTML file is a snapshot, not a
live integrity check. Keep the entire investigation directory for verification.

These checks detect corruption and inconsistent edits. They do not authenticate
the producer, establish that a model was run, or prevent someone from rewriting
the whole package and its hashes. To compare a new policy or revised predictions,
import into a new directory rather than editing retained evidence.

This two-case synthetic example demonstrates the interface; it is not research
evidence. From a checkout with Prediction Diff installed:

```sh
prediction-diff import examples/initial_comparison/policy.json examples/initial_comparison/predictions.csv initial-review
```

Open `initial-review/index.html`. The candidate fails the declared policy, one
case changes from correct to incorrect, and repairs are explicitly unevaluated.
Use the outcome filter and export button to retain the affected case IDs.
