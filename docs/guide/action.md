# GitHub Action

The repository is also a GitHub Action. It installs Prediction Diff, runs `prediction-diff import` on your files, writes the summary to the job page, uploads the HTML report as a workflow artifact and fails the job when the gate fails. With a metadata file it also runs `prediction-diff slices` and adds the groups that got worse to the summary.

```yaml
name: Model update check
on: pull_request

jobs:
  compare:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7.0.1
      - uses: Kushrishi/prediction-diff@32b969a79d2f23f728c12627cbe20d9849ad6300  # a fixed commit, not a branch
        id: diff
        with:
          policy: eval/policy.json
          predictions: eval/predictions.csv
          metadata: eval/metadata.csv   # optional
          fail-on: unproven   # fails unless every limit is shown met
      - if: always()
        run: echo "Gate ${{ steps.diff.outputs.gate }}, ${{ steps.diff.outputs.regressed-groups }} groups got worse"
```

The example pins a commit, so a later change to this repository cannot change your gate; move to a newer commit on purpose. `unproven` fails closed: a limit that the test set cannot settle fails the job, as does one shown violated. `violation` fails only on limits shown violated.

## Inputs

| Input | Required | Default | Meaning |
|---|---|---|---|
| `policy` | Yes | | Policy JSON with cases, expected labels, limits and declared changes |
| `predictions` | Yes | | Long-form CSV with `release_id`, `case_id` and `observed` columns |
| `metadata` | No | empty | CSV with `case_id` plus metadata columns; turns on the group search |
| `fail-on` | No | `violation` | Gate passed to `--fail-on-regression`: `never`, `policy`, `violation`, `unproven` or `release` ([gates](cli.md#gates)) |
| `fail-on-regressed-group` | No | `false` | Also fail when the metadata search finds a group that got worse |
| `output` | No | `prediction-diff-report` | Folder for the HTML report; it must not exist yet |
| `python-version` | No | `3.12` | Python used to run the tool (3.12 or newer) |
| `upload-report` | No | `true` | Upload the report folder as a workflow artifact |
| `artifact-name` | No | `prediction-diff-report` | Name of the uploaded artifact |

## Outputs

| Output | Meaning |
|---|---|
| `gate` | `passed` or `failed` |
| `regressed-groups` | Number of metadata groups shown to have lost accuracy (0 without metadata) |
| `report` | Path to the HTML report |
| `artifact-url` | URL of the uploaded report artifact (empty when `upload-report` is `false`) |

## What fails the job

The job fails when the gate fails, when `fail-on-regressed-group` is `true` and the search found a group, or when an input is invalid (the error names the file). The report is uploaded in the first two cases too, so you can see why.

This repository's own CI runs the action on a passing and a failing example on every pull request (`.github/workflows/ci.yml`, job `action`).
