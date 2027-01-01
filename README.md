# Prediction Diff

[![CI](https://github.com/Kushrishi/prediction-diff/actions/workflows/ci.yml/badge.svg)](https://github.com/Kushrishi/prediction-diff/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/Kushrishi/prediction-diff/blob/main/LICENSE)
[![PyPI](https://img.shields.io/pypi/v/prediction-diff.svg)](https://pypi.org/project/prediction-diff/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25621899.svg)](https://doi.org/10.5281/zenodo.25621899)
[![Python 3.12 to 3.14](https://img.shields.io/badge/python-3.12_to_3.14-blue.svg)](https://github.com/Kushrishi/prediction-diff/blob/main/pyproject.toml)

**When an AI model is updated, which answers change?**

An updated AI model can get the same test score with different answers. Prediction Diff shows which answers changed. It compares two versions from their saved predictions and finds groups that got worse.

[Try it](https://kushrishi.com/examples/prediction-diff/) · [Write-up](https://kushrishi.com/research/prediction-diff) · [How far to trust this](https://github.com/Kushrishi/prediction-diff/blob/main/trust/README.md) · [Example report](https://kushrishi.com/examples/mrf/report.html) · [Walkthrough](https://github.com/Kushrishi/prediction-diff/blob/main/docs/deployment-comparison.md)

![An answer sheet seen at an angle. Most marks are black; eight are orange, where the newer model gave a different answer.](https://raw.githubusercontent.com/Kushrishi/prediction-diff/main/docs/assets/overview.png)

*The first 27 MedQA questions in HELM's set. Orange: Gemini 1.5 Flash 002 answered differently from 001.*

## Try it

One command to install, on Python 3.12 to 3.14, and a demo that needs no files:

```bash
python -m pip install prediction-diff
prediction-diff demo
```

The demo compares two releases of a digits classifier: a cleaning step before retraining dropped the faint training images. It prints the accuracy change with its interval, how many answers became wrong or were fixed and the declared limit that was violated, and writes the report to `prediction-diff-demo/report/index.html`. Running `prediction-diff slices` on the files it wrote, as it suggests, points at the digit 1 and the faint images.

The [user guide](https://github.com/Kushrishi/prediction-diff/blob/main/docs/guide/index.md) has a tutorial whose commands and output are tested, every command and option, and the GitHub Action's inputs and outputs. `mkdocs serve` shows it as a site.

### In your browser, nothing to install

[Open Prediction Diff](https://kushrishi.com/examples/prediction-diff/), choose your policy and predictions files (and optionally per-case metadata), or press **Try an example**. Python runs inside the page; files are not uploaded. Source: [web/](https://github.com/Kushrishi/prediction-diff/blob/main/web/).

### From the command line

The examples below use files from the repository:

```bash
git clone https://github.com/Kushrishi/prediction-diff
cd prediction-diff
python -m pip install .
prediction-diff import examples/deployment_comparison/policy.json examples/deployment_comparison/predictions.csv deployment-investigation
```

Open `deployment-investigation/index.html`. Every tool is a `prediction-diff` subcommand: `import`, `slices`, `discover` and `outcomes`; `prediction-diff --version` prints the version. The older `mrf-*` command names and the `model_forensics` import name still work for now. No training, model download or server is needed. The command prints a short summary; add `--json` for the counts, rates and limit results as JSON. It will not overwrite an existing folder unless you add `--force`. Input errors name the file and exit with status 2.

**Use it as a CI gate** by adding `--fail-on-regression` (the older `--fail-on` still works). The report is still written; the exit status is 1 when the gate fails:

| `--fail-on-regression` | Exit 1 when |
| --- | --- |
| not given, or `never` | never |
| `policy` | any limit fails on observed accuracy |
| `violation` (the default for a bare `--fail-on-regression`) | any limit is shown violated by its confidence interval |
| `unproven` | any limit is not shown met (violated or inconclusive) |
| `release` | the release is not shown to meet every limit, with each limit judged by the lower end of its own 90% interval, a one-sided 5% test (the chance of shipping a release that breaks a limit stays at 5%; [why 90%](https://github.com/Kushrishi/prediction-diff/blob/main/docs/release-level-plan.md)) |

### Start from one table

If you have the right answer and both versions' answers for each case, that is enough. Put them in one CSV:

```csv
id,expected,old,new
m1,refund,refund,refund
m2,refund,refund,card_lost
```

```bash
prediction-diff outcomes examples/label_table/table.csv inputs
prediction-diff import inputs/policy.json inputs/predictions.csv table-report
```

The first command writes the two files the other tools read. This is newer than release 0.1.2, so install from the repository as above. By default any drop in accuracy breaks the limit; `--max-drop 0.01` allows one point. Labels must match exactly.

### Find which groups got worse

Give a CSV of per-case metadata (source, length, region, anything you log). `prediction-diff slices` searches every group it defines for ones where the new model lost accuracy, and keeps the chance of any false report at 5%. In a 1,000-run benchmark on real Banking77 messages, a point-estimate rule flagged about 10 unaffected groups per run. This search flagged one in 1.4% of runs, and found small planted regressions 1.3 to 5.7 times as often as a Bonferroni search ([method and benchmark](https://github.com/Kushrishi/prediction-diff/blob/main/docs/find-regressed-groups.md)).

```bash
prediction-diff slices examples/slice_finder/policy.json examples/slice_finder/predictions.csv examples/slice_finder/metadata.csv
```

### No metadata? Search groups of similar inputs

`prediction-diff discover` groups the test inputs by similarity and runs the same test on every group. It works from the text, or from embeddings you supply for images, audio or anything else. In a test where one Banking77 intent got worse and the intent was not logged, it found that intent in 74% of runs. A search over the logged columns found it in 4%. When nothing had changed, it made a false report in 2% of runs. Each group comes with its distinctive words and example errors so you can name it ([method and benchmark](https://github.com/Kushrishi/prediction-diff/blob/main/docs/find-groups-without-metadata.md)). Against Domino (ICLR 2022) and k-means on the same benchmark, it ranked first among methods that stay quiet when nothing got worse. Domino found more groups when allowed to name one in every run, including every run where nothing had changed ([head-to-head](https://github.com/Kushrishi/prediction-diff/blob/main/docs/group-search-comparison.md)).

```bash
pip install '.[discover]'
prediction-diff discover examples/deployment_comparison/policy.json examples/deployment_comparison/predictions.csv --texts examples/deployment_comparison/case_inputs.json
```

### Not a classifier? Use pass or fail outcomes

Search hits, graded chatbot answers and test results work too: give one row per case with a pass or fail for each version, or a numeric grade with `--pass-at`. `prediction-diff outcomes` turns it into the inputs above, so the report, the gate and both group searches all apply, with accuracy read as pass rate. In a worked search example on SciFact, adding stemming raised top-10 hits from 80.7% to 83.0% and the 21 lost queries did not cluster in any group; indexing only the first three sentences of each abstract cut hits to 70.1%, worst for groups of claims whose key evidence sits later in the paper ([guide and example](https://github.com/Kushrishi/prediction-diff/blob/main/docs/pass-fail-outcomes.md)).

```bash
prediction-diff outcomes outcomes.csv inputs && prediction-diff import inputs/policy.json inputs/predictions.csv report
```

### Run it in GitHub Actions

The repository is also an action. It writes the result to the job summary, uploads the HTML report as a workflow artifact (`upload-report: false` turns this off), and fails the job when the gate fails:

```yaml
- uses: Kushrishi/prediction-diff@8bc3dc8ef3a96a43a8780ffee43dd0edbceec170  # v0.1.2, as a fixed commit
  with:
    policy: eval/policy.json
    predictions: eval/predictions.csv
    metadata: eval/metadata.csv   # optional
    fail-on: unproven   # fails unless every limit is shown met
```

### Compare against retraining noise

Retraining the same model with a different random seed already changes some predictions. Add such a rerun as `"reference_release"` and the report tests whether the new model's errors exceed the rerun's. In the [example](https://github.com/Kushrishi/prediction-diff/blob/main/examples/seed_reference.py), a compressed network made 1.11 points more new errors than a seed rerun (95% interval 0.27 to 2.16).

![Banking77 report: a plain summary, then the policy decision and the count of changed predictions](https://raw.githubusercontent.com/Kushrishi/prediction-diff/main/docs/assets/report-banking77.png)

## Results

| Question | Data | Result |
| --- | --- | --- |
| Can many answers change while accuracy barely moves? | Gemini 1.5 Flash 001 to 002, 1,000 MedQA questions | Accuracy 65.6% to 64.4%; 226 answers changed and 88 right answers became wrong. A drop of up to 3.7 points could not be ruled out |
| Same update, other questions? | 1,011 medical MMLU questions | Lost 9.7 points (95% interval 7.1 to 12.4), against a 1-point limit ([corrected](https://github.com/Kushrishi/prediction-diff/blob/main/docs/mmlu-repeats-correction.md) from 8.5) |
| Does the release gate beat others? | Four tests of the `release` decision against NeMo Evaluator, rift-eval and a point-estimate threshold | Mixed: first, last, second, then first of four. An earlier gate ranked behind NeMo Evaluator. The real-data tests mostly measure harmless updates |
| Does it work on a medical image model? | A skin-lesion classifier update, 1,493 test lesions | More accurate (+1.5 points), but 9 of 21 group limits could not be settled. Both versions miss most melanomas from other hospitals |

The HELM comparisons were planned before any answer was downloaded; HELM's overall scores were already public. No Gemini model was rerun, so the evidence that the update caused the changes is indirect.

Every result, with the tests that failed: [docs/results.md](https://github.com/Kushrishi/prediction-diff/blob/main/docs/results.md). Limits of each claim: [trust report](https://github.com/Kushrishi/prediction-diff/blob/main/trust/README.md).

## How it works

1. Align the two prediction sets case by case and reject evaluation records that do not line up.
2. Classify every change as a fix, a new error or a wrong-to-wrong switch, and compute the negative flip rate, an exact McNemar test and backward-compatibility scores.
3. Check each declared limit twice: against observed accuracy, and against a confidence interval that holds jointly across all limits. Each limit is reported as shown met, shown violated or inconclusive.
4. Write the report, keeping the source files' hashes so the result can be traced.

Definitions and references for every metric: [docs/metrics.md](https://github.com/Kushrishi/prediction-diff/blob/main/docs/metrics.md). Intervals assume independent cases; duplicated or correlated cases make them too narrow. The tool does not measure drift, calibration or non-classification metrics.

## Repository layout

| Folder | Contents |
| --- | --- |
| `src/prediction_diff/` | Import, comparison, statistics and report code |
| `examples/` | Runnable examples and study scripts ([list](https://github.com/Kushrishi/prediction-diff/blob/main/examples/README.md)) |
| `docs/` | Methods, results and tool comparisons ([list](https://github.com/Kushrishi/prediction-diff/blob/main/docs/README.md)); the user guide is in `docs/guide/` |
| `tests/` | Unit and report tests |
| `research/`, `experiments/`, `configs/`, `scripts/` | The finished attribution study and its earlier experiments ([guide](https://github.com/Kushrishi/prediction-diff/blob/main/experiments/README.md)) |

## How I work

I set the question for each project, for most results fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. AI tools were used to assist with software development and technical implementation, including code generation, debugging and refinement. I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Cite and license

To set up a development copy and run the checks:

```bash
uv sync --extra dev
uv run ruff check .
uv run pytest
```

Changes are listed in [CHANGELOG.md](https://github.com/Kushrishi/prediction-diff/blob/main/CHANGELOG.md). Cite the archived release, DOI [10.5281/zenodo.25621899](https://doi.org/10.5281/zenodo.25621899) (all versions; the page lists the DOI of each), or use [CITATION.cff](https://github.com/Kushrishi/prediction-diff/blob/main/CITATION.cff). The Python package is named `prediction-diff`; its import name is `prediction_diff`. Code and documentation are under the [MIT License](https://github.com/Kushrishi/prediction-diff/blob/main/LICENSE); datasets, model weights and other third-party materials keep their own licences.

Questions, a bug, or used it in your own work? [Open an issue](https://github.com/Kushrishi/prediction-diff/issues/new/choose).
