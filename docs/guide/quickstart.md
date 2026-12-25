# Quick start

## Install and run the demo

```bash
python -m pip install "prediction-diff @ git+https://github.com/Kushrishi/prediction-diff"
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

The demo needs no files of your own. It writes a bundled example, a digits classifier retrained after a cleaning step dropped its faint training images, into `prediction-diff-demo/`, and runs the same comparison as `prediction-diff import`. Open `prediction-diff-demo/report/index.html` to see every changed answer. `--json` prints the full result for scripts, `--force` replaces an earlier demo folder, and a folder name as the argument writes somewhere else. The [tutorial](tutorial.md) reads the output line by line.

## Gate a CI job

Point `prediction-diff import` at your policy and predictions and add `--fail-on-regression`. The report is written, then the command exits 1 when a declared limit is shown violated:

```bash
prediction-diff import policy.json predictions.csv report --fail-on-regression
```

In GitHub Actions the repository is also an action, which adds the summary to the job page and uploads the report:

```yaml
- uses: Kushrishi/prediction-diff@32b969a79d2f23f728c12627cbe20d9849ad6300  # a fixed commit, not a branch
  with:
    policy: eval/policy.json
    predictions: eval/predictions.csv
    metadata: eval/metadata.csv   # optional: also search for groups that got worse
    fail-on: unproven   # fails unless every limit is shown met
```

[GitHub Action](action.md) lists every input and output; [Command line](cli.md) lists the gates.
