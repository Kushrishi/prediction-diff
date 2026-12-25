# Tutorial

This walkthrough uses only the command line and the files the demo writes. Run it in an empty folder after [installing](install.md). Every command and printed result on this page is run by the test suite (`tests/test_user_guide.py`), so the page shows what the current version prints.

## 1. Run the demo

```bash
prediction-diff demo
```

```text
Prediction Diff demo: a digits model retrained after faint images were dropped
Inputs written to prediction-diff-demo/inputs

Prediction Diff: blocked

  Cases            899
  Accuracy change  -4.23 points (95% interval -6.01 to -2.67)
  Changed answers  48 newly wrong, 10 fixed
  Limits           0 shown met, 1 shown violated, 0 inconclusive (of 1)
  Policy           a limit fails on observed accuracy
  Gate             violation, failed
  Report           prediction-diff-demo/report/index.html

Shown violated: all

Open the report in a browser. Add --json for the full result.

The demo applies the violation gate, as the browser demo and the GitHub Action do,
but always exits 0; prediction-diff import has no gate unless you set one.

Next, find which groups of digits got worse:
  prediction-diff slices prediction-diff-demo/inputs/policy.json prediction-diff-demo/inputs/predictions.csv prediction-diff-demo/inputs/metadata.csv
```

The demo writes a real example into `prediction-diff-demo/inputs` and compares it exactly as `prediction-diff import` would. A digits classifier was retrained after a data-cleaning step that drops "near-blank" training images. The threshold was set too high and two thirds of the training images went, mostly the faint ones.

How to read the summary:

- Accuracy fell 4.23 points on 899 test images. The 95% interval, -6.01 to -2.67, rules out no change at all.
- 48 right answers became wrong and 10 wrong ones were fixed; accuracy alone shows only the net. The report also lists 7 answers that moved from one wrong digit to another.
- The policy declared one limit, named `all`: overall accuracy may drop at most 2 points. The limit is shown violated, because the whole interval lies below -2 points.
- The demo applies the `violation` gate, the default of the browser demo and the GitHub Action, so it says "blocked". It still exits 0. `prediction-diff import` sets no gate unless you add one; without a gate it names the violated limit and exits 0. Step 3 turns this into a failing CI check.

## 2. Open the report

Open `prediction-diff-demo/report/index.html` in a browser. It is one self-contained file that works offline. It lists every changed prediction with its case ID, the old and new answer and the expected answer, and shows each declared limit with its observed change and interval. The same folder holds `report.json` with every number, `trust-report.json` with each result and its evidence level, and copies of the two input files with their SHA-256 hashes in `plan.json`, so the report can be traced back to its inputs.

## 3. Find which groups got worse

Accuracy fell, but where? `metadata.csv` holds three columns a team might log for each test image: the true digit, its total ink and its drawn width. `prediction-diff slices` searches every group these columns define:

```bash
prediction-diff slices prediction-diff-demo/inputs/policy.json \
  prediction-diff-demo/inputs/predictions.csv prediction-diff-demo/inputs/metadata.csv
```

```text
### Groups where the candidate got worse

Searched 67 groups of at least 20 cases; familywise error held at 0.05.

| Group | Cases | New errors | Fixed | Accuracy | Change (interval) |
| --- | ---: | ---: | ---: | --- | --- |
| width = "6" | 687 | 36 | 6 | 96.8% to 92.4% | -4.4 pts (-7.2 to -2.0) |
| digit = "1" | 91 | 17 | 1 | 96.7% to 79.1% | -17.6 pts (-30.9 to -6.6) |
| digit = "1" and width = "6" | 37 | 12 | 0 | 100.0% to 67.6% | -32.4 pts (-54.3 to -11.1) |
| ink < 285 and width = "6" | 154 | 14 | 2 | 93.5% to 85.7% | -7.8 pts (-16.1 to -1.1) |
| 285 <= ink < 312 | 224 | 14 | 2 | 97.8% to 92.4% | -5.4 pts (-11.3 to -0.8) |
| ink < 285 | 223 | 19 | 5 | 92.4% to 86.1% | -6.3 pts (-13.0 to -0.5) |
```

The digit 1, drawn with little ink, lost the most, and faint images lost more than average, which matches the cause. The search tested 67 groups and keeps the chance of any false report at 5% across all of them, so a small group needs a large drop to be named. [How the search works](https://github.com/Kushrishi/prediction-diff/blob/main/docs/find-regressed-groups.md).

## 4. Gate a CI job

Add `--fail-on-regression` to turn the result into the exit status. The report is still written first:

```bash
prediction-diff import prediction-diff-demo/inputs/policy.json \
  prediction-diff-demo/inputs/predictions.csv gate-report --fail-on-regression  # exit status 1
```

```text
Prediction Diff: blocked

  Cases            899
  Accuracy change  -4.23 points (95% interval -6.01 to -2.67)
  Changed answers  48 newly wrong, 10 fixed
  Limits           0 shown met, 1 shown violated, 0 inconclusive (of 1)
  Policy           a limit fails on observed accuracy
  Gate             violation, failed
  Report           gate-report/index.html

Shown violated: all

Open the report in a browser. Add --json for the full result.
```

A bare `--fail-on-regression` uses the `violation` gate: fail when a limit is shown violated. The [command line page](cli.md#gates) lists the stricter gates. In GitHub Actions, the [action](action.md) runs this step for you and writes the summary to the job page.

## 5. Use your own files

You need two files. The policy lists each case with its expected label, the groups with their accuracy limits, and a note on what changed:

```json title="policy.json"
{
  "cases": [
    {"case_id": "message-1", "expected": "delivery"},
    {"case_id": "message-2", "expected": "payment"}
  ],
  "slices": [
    {"name": "all", "case_ids": ["message-1", "message-2"], "maximum_accuracy_drop": 0.0}
  ],
  "declared_changes": {"candidate": "Synthetic example: one changed prediction; cause unspecified."}
}
```

The predictions file has one row per release and case. `baseline` and `candidate` are the two releases to compare:

```csv title="predictions.csv"
release_id,case_id,observed
baseline,message-1,delivery
baseline,message-2,payment
candidate,message-1,payment
candidate,message-2,payment
```

Save both and compare:

```bash
prediction-diff import policy.json predictions.csv my-report
```

```text
Prediction Diff: not blocked

  Cases            2
  Accuracy change  -50.00 points (95% interval -90.55 to +48.64)
  Changed answers  1 newly wrong, 0 fixed
  Limits           0 shown met, 0 shown violated, 1 inconclusive (of 1)
  Policy           a limit fails on observed accuracy
  Gate             not set (add --fail-on-regression to fail CI on a violated limit)
  Report           my-report/index.html

Open the report in a browser. Add --json for the full result.
```

With two cases the interval for the accuracy change runs from -90.55 to +48.64 points, so the limit is inconclusive: the observed drop fails it, but the data cannot show it. The `violation` gate would pass this candidate. The `unproven` gate fails any limit that is not shown met, so it blocks it:

```bash
prediction-diff import policy.json predictions.csv my-report --force --fail-on-regression unproven  # exit status 1
```

```text
Prediction Diff: blocked

  Cases            2
  Accuracy change  -50.00 points (95% interval -90.55 to +48.64)
  Changed answers  1 newly wrong, 0 fixed
  Limits           0 shown met, 0 shown violated, 1 inconclusive (of 1)
  Policy           a limit fails on observed accuracy
  Gate             unproven, failed
  Report           my-report/index.html

Open the report in a browser. Add --json for the full result.
```

`--force` replaced the earlier report. It only replaces a folder that holds a Prediction Diff report.

## Next

- [Import your own predictions](https://github.com/Kushrishi/prediction-diff/blob/main/docs/import-predictions.md): the full file format, repairs and a seed-rerun reference.
- [Pass or fail outcomes](https://github.com/Kushrishi/prediction-diff/blob/main/docs/pass-fail-outcomes.md): search hits, graded answers or test results instead of class labels.
- [Groups without metadata](https://github.com/Kushrishi/prediction-diff/blob/main/docs/find-groups-without-metadata.md): `prediction-diff discover` on texts or embeddings.
