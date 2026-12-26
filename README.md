# Prediction Diff

[![CI](https://github.com/Kushrishi/prediction-diff/actions/workflows/ci.yml/badge.svg)](https://github.com/Kushrishi/prediction-diff/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/LICENSE)
[![PyPI](https://img.shields.io/pypi/v/prediction-diff.svg)](https://pypi.org/project/prediction-diff/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25621899.svg)](https://doi.org/10.5281/zenodo.25621899)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/pyproject.toml)

**When a model update leaves accuracy unchanged, which answers changed anyway?**

A new model version can keep the same accuracy while individual answers change. Prediction Diff lists every changed answer, says whether it fixed or caused an error, and finds groups that got worse, from saved predictions, offline.

[Try it in the browser](https://kushrishi.com/examples/prediction-diff/) · [Example report](https://kushrishi.com/examples/mrf/report.html) · [Walkthrough](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/deployment-comparison.md) · [How far to trust this](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/trust/README.md)

![A grid of 1,000 small squares, one per medical exam question, grouped by what the update did: 568 right in both versions, 76 became right, 88 became wrong, 62 moved between wrong answers and 206 wrong in both with the same answer.](https://raw.githubusercontent.com/Kushrishi/prediction-diff/v0.1.0/docs/assets/overview.png)

*Gemini 1.5 Flash update on 1,000 MedQA questions: accuracy moved 1.2 points; 226 answers changed.*

## Try it

One command to install, on Python 3.12 to 3.14, and a demo that needs no files:

```bash
python -m pip install prediction-diff
prediction-diff demo
```

The demo compares two releases of a digits classifier: a cleaning step before retraining dropped the faint training images. It prints the accuracy change with its interval, how many answers became wrong or were fixed and the declared limit that was violated, and writes the report to `prediction-diff-demo/report/index.html`. Running `prediction-diff slices` on the files it wrote, as it suggests, points at the digit 1 and the faint images.

The [user guide](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/guide/index.md) has a tutorial whose commands and output are tested, every command and option, and the GitHub Action's inputs and outputs. `mkdocs serve` shows it as a site.

### In the browser, nothing to install

[Open Prediction Diff](https://kushrishi.com/examples/prediction-diff/), choose your policy and predictions files (and optionally per-case metadata), or press **Try an example**. Python runs inside the page; files are not uploaded. Source: [web/](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/web/).

### From the command line

Python 3.12 or later. The examples below use files from the repository:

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
| `release` | the release is not shown to meet every limit, with each limit judged by the lower end of its own 90% interval, a one-sided 5% test (the chance of shipping a release that breaks a limit stays at 5%; [why 90%](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/release-level-plan.md)) |

### Find which groups got worse

Give a CSV of per-case metadata (source, length, region, anything you log). `prediction-diff slices` searches every group it defines for ones where the new model lost accuracy, and keeps the chance of any false report at 5%. In a 1,000-run benchmark on real Banking77 messages, a point-estimate rule flagged about 10 unaffected groups per run. This search flagged one in 1.4% of runs, and found small planted regressions 1.3 to 5.7 times as often as a Bonferroni search ([method and benchmark](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/find-regressed-groups.md)).

```bash
prediction-diff slices examples/slice_finder/policy.json examples/slice_finder/predictions.csv examples/slice_finder/metadata.csv
```

### No metadata? Search groups of similar inputs

`prediction-diff discover` groups the test inputs by similarity and runs the same test on every group. It works from the text, or from embeddings you supply for images, audio or anything else. In a test where one Banking77 intent got worse and the intent was not logged, it found that intent in 74% of runs. A search over the logged columns found it in 4%. When nothing had changed, it made a false report in 2% of runs. Each group comes with its distinctive words and example errors so you can name it ([method and benchmark](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/find-groups-without-metadata.md)). Against Domino (ICLR 2022) and k-means on the same benchmark, it ranked first among methods that stay quiet when nothing got worse. Domino found more groups when allowed to name one in every run, including every run where nothing had changed ([head-to-head](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/group-search-comparison.md)).

```bash
pip install '.[discover]'
prediction-diff discover examples/deployment_comparison/policy.json examples/deployment_comparison/predictions.csv --texts examples/deployment_comparison/case_inputs.json
```

### Not a classifier? Use pass or fail outcomes

Search hits, graded chatbot answers and test results work too: give one row per case with a pass or fail for each version, or a numeric grade with `--pass-at`. `prediction-diff outcomes` turns it into the inputs above, so the report, the gate and both group searches all apply, with accuracy read as pass rate. In a worked search example on SciFact, adding stemming raised top-10 hits from 80.7% to 83.0% and the 21 lost queries did not cluster in any group; indexing only the first three sentences of each abstract cut hits to 70.1%, worst for groups of claims whose key evidence sits later in the paper ([guide and example](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/pass-fail-outcomes.md)).

```bash
prediction-diff outcomes outcomes.csv inputs && prediction-diff import inputs/policy.json inputs/predictions.csv report
```

### Run it in GitHub Actions

The repository is also an action. It writes the result to the job summary, uploads the HTML report as a workflow artifact (`upload-report: false` turns this off), and fails the job when the gate fails:

```yaml
- uses: Kushrishi/prediction-diff@32b969a79d2f23f728c12627cbe20d9849ad6300  # a fixed commit, not a branch
  with:
    policy: eval/policy.json
    predictions: eval/predictions.csv
    metadata: eval/metadata.csv   # optional
    fail-on: unproven   # fails unless every limit is shown met
```

### Compare against retraining noise

Retraining the same model with a different random seed already changes some predictions. Add such a rerun as `"reference_release"` and the report tests whether the new model's errors exceed the rerun's. In the [example](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/examples/seed_reference.py), a compressed network made 1.11 points more new errors than a seed rerun (95% interval 0.27 to 2.16).

![Banking77 report with the policy decision, unchanged overall accuracy and eight changed predictions](https://raw.githubusercontent.com/Kushrishi/prediction-diff/v0.1.0/docs/assets/report-banking77.png)

## Main result

Model vendors replace dated snapshots of their language models. Under plans fixed before any answer was downloaded, Prediction Diff compared five such updates on HELM's public answers to medical exam questions ([MedQA result](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/vendor-updates-medqa.md), [medical MMLU result](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/vendor-updates-medical.md)).

- Gemini 1.5 Flash 001 to 002 moved MedQA accuracy from 65.6% to 64.4%, yet 226 of 1,000 answers changed and 88 right answers became wrong. A drop of up to 3.7 points could not be ruled out.
- On 1,011 medical MMLU questions the same update lost 9.7 points (95% interval 7.1 to 12.4), against a 1-point limit. This was published as 8.5 points on 1,089 questions, before 78 repeated questions were found ([correction, 24 December 2026](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/mmlu-repeats-correction.md)).
- Six stored reruns with no update (GPT-4o, GPT-4o mini and Llama 3.3, on other medical questions) changed none of 6,000 answers. No Gemini model was rerun, so for the Gemini updates this is indirect evidence that the changes came from the update.
- HELM's overall scores were public before the plans; the answer-by-answer comparison was not.

## A smaller example

A Banking77 intent classifier (77 customer-support intents) was quantized from 32-bit floats to 8-bit integers. On 1,969 test cases:

- Accuracy was unchanged: 1,734 correct for both versions (88.07%).
- 8 predictions changed: 3 fixed an error, 3 introduced an error, 2 moved between two wrong labels. The report lists all eight.
- Negative flip rate 0.15% (3 of 1,969; exact 95% interval 0.03% to 0.44%): the share of cases the old version got right and the new one gets wrong, as defined by Yan et al. ([CVPR 2021](https://doi.org/10.1109/CVPR46437.2021.01407)). The report also gives backward trust and error compatibility (Srivastava et al., [KDD 2020](https://doi.org/10.1145/3394486.3403379)); see [metrics](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/metrics.md).
- The overall limit is shown met: a drop of more than 1 point is ruled out (simultaneous interval −0.72 to +0.72 points).
- None of the 77 per-intent limits can be confirmed. With 7 to 37 cases per intent, every per-intent interval still allows a drop of 23 points or more. A point-estimate check would have passed all of them.

That last point is why the tool exists. Common validation tools pass a slice when its observed accuracy meets the limit, even when the slice is too small to tell ([comparison](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/comparison.md)). In a head-to-head on 12,000 simulated releases, its decision never let an update that broke a group through, while rift-eval and a point-estimate threshold let up to 97% and 27% through. NeMo Evaluator's gate, which also uses intervals, ranked first, because it let slightly more harmless updates through ([head-to-head](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/update-gate-comparison.md)). Against the same three gates, the `release` decision then ranked first of four, narrowly, on fresh simulated scenarios ([rematch](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/update-gate-rematch.md)); last of four on HELM medical half-samples, shipping 0.5% of harmless updates against NeMo's 21.1% ([real data](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/helm-gate-comparison.md)); second of four on 47 held-out MMLU subjects after moving to its stated 5% level, 10.5% against 13.9% ([plan](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/release-level-plan.md)); and first of four, narrowly, on HELM Lite, 22.1% against 18.8% with overlapping intervals and NeMo ahead on GPT-4o ([result](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/helm-lite-gate-plan.md)). Only 2 of HELM Lite's 600 checks were harmful, so the real-data tests mostly measure harmless updates.

Banking77 text: PolyAI, Casanueva et al. (2020), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Screenshot provenance](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/deployment-comparison.md#published-report-capture).

## Medical example: a skin-lesion classifier update

A skin-lesion classifier (HAM10000 dermoscopy images) was retrained on twice the data. Every rule was fixed before testing ([protocol](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/examples/skin_lesion_update/PROTOCOL.md)). On 1,493 test lesions:

- Version 2 was more accurate: 80.8% to 82.3% (+1.5 points, 95% interval +0.1 to +2.9), and no group was shown to be worse.
- It would still fail the plan. Of 21 group limits, 12 were shown met and 9 could not be settled with this test set.
- Melanoma accuracy did not move (48.8%), yet 27 of 123 melanoma answers changed. Ruling out a 5-point drop would take about 693 test melanomas; the whole dataset has 614.

- A second test on 966 melanomas from two other hospitals ([protocol](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/examples/skin_lesion_external/PROTOCOL.md)) ruled out a 5-point drop, so version 2 passes that plan. It also showed that both versions find only about 1 in 8 of those melanomas (13.3% and 12.5%), against 48.8% on HAM10000. The plan limited only the change between versions, so it passed an update to a model that misses most melanomas from other hospitals.

- Two retrained versions then failed their plans, each fixed in advance and tested on a source no version had seen. Version 3, trained on three hospitals ([protocol](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/examples/skin_lesion_v3/PROTOCOL.md)), found 58.0% of 476 melanomas against version 1's 18.5%, but called 32.7% of benign lesions melanoma against 4.8%, and it did not separate the two better (ROC area 0.680 against 0.712, post hoc). Version 4, with a stronger image model, ConvNeXt-Small ([protocol](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/examples/skin_lesion_v4/PROTOCOL.md)), separated them no better on MILK10k, a 2025 source with 356 melanomas (0.727 against 0.758), though it did better on the ISIC 2019 test set, which shares sources with the training data (0.815 against 0.741). Poor melanoma detection on new sources is now a stated limit, to be revisited only if a dermoscopy-pretrained model with clear licensing and an unseen labelled source both become available.

Since then, the report also reviews the plan: it notes when no limit sets a minimum accuracy and names weak groups without one ([how to set limits](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/medical-change-plans.md)).

Details: [docs/medical-device-update.md](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/medical-device-update.md).

## Outside example: five vendor model updates on medical exam questions

Model vendors replace dated snapshots of their models. Using Stanford CRFM's public HELM Lite answers to 1,000 MedQA questions, five such updates were compared under a plan fixed before any answer was downloaded ([protocol](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/examples/helm_medqa_updates/PROTOCOL.md)). Nothing was run here except the comparison.

- Gemini 1.5 Flash (001 to 002) could not be checked against a 1-point limit. Accuracy went from 65.6% to 64.4%, and a drop of up to 3.7 points is left open. Settling it would take about 157,813 questions; MedQA has about 12,700.
- Answers moved far more than accuracy. The same update changed 226 answers and turned 88 right answers wrong. GPT-4o (2024-05-13 to 2024-08-06) gained 0.8 points but got 17 questions wrong that it had answered correctly.
- The other four 1-point limits were met, though claude-instant-v1 and claude-instant-1.2 gave the same letter on all 1,000 questions, so that pair likely compares one model with itself. Details: [docs/vendor-updates-medqa.md](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/vendor-updates-medqa.md).
- A second plan checked the same Flash update on 1,011 different medical questions from MMLU, fixed in advance ([protocol](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/examples/helm_medical_updates/PROTOCOL.md)). There it lost 9.7 points (95% interval −12.4 to −7.1; [corrected](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/mmlu-repeats-correction.md) from 8.5), mostly in college biology and professional medicine; on MedQA the 1-point limit stays open. As a control, six MedHELM reruns of GPT-4o, GPT-4o mini and Llama 3.3 with no update changed none of 6,000 answers. No Gemini model was rerun, so for the Gemini updates this is indirect evidence that the changed answers came from the update. HELM's leaderboard already showed these headline accuracies; what is new here is the per-question comparison under a fixed limit. Details: [docs/vendor-updates-medical.md](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/vendor-updates-medical.md).

## How it works

1. Align the two prediction sets case by case and reject evaluation records that do not line up.
2. Classify every change as a fix, a new error or a wrong-to-wrong switch, and compute the negative flip rate, an exact McNemar test and backward-compatibility scores.
3. Check each declared limit twice: against observed accuracy, and against a confidence interval that holds jointly across all limits. Each limit is reported as shown met, shown violated or inconclusive.
4. Write the report, keeping the source files' hashes so the result can be traced.

Definitions and references for every metric: [docs/metrics.md](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/docs/metrics.md). Intervals assume independent cases; duplicated or correlated cases make them too narrow. The tool does not measure drift, calibration or non-classification metrics.

## Research study

A separate study asked whether model-based attribution (Grad-Dot, TracIn) finds the cause of a planted label-swap regression better than simple baselines on two constructed Banking77 benchmarks. It did not: label overlap and lexical similarity ranked the true cause first in both, while the model-based methods did so in only one. [Technical report](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/research/M4_TECHNICAL_REPORT.md) · [Reproduce](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/research/REPRODUCE_M4.md) · [Research guide](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/research/README.md)

## Repository layout

| Folder | Contents |
| --- | --- |
| `src/prediction_diff/` | Import, comparison, statistics and report code |
| `examples/` | Runnable examples (deployment comparison, seed reference, repairs) |
| `docs/` | Method guides, metric definitions and the tool comparison; the user guide is in `docs/guide/` |
| `tests/` | Unit and report tests |
| `research/`, `experiments/`, `configs/`, `scripts/` | The completed attribution study and its earlier experiments |

## How I work

I set the question for each project, fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. AI tools were used to assist with software development and technical implementation, including code generation, debugging and refinement. I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Development, cite and license

```bash
uv sync --extra dev
uv run ruff check .
uv run pytest
```

Changes are listed in [CHANGELOG.md](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/CHANGELOG.md). Cite the archived release, DOI [10.5281/zenodo.25621899](https://doi.org/10.5281/zenodo.25621899) (all versions; 0.1.0 is [10.5281/zenodo.25621900](https://doi.org/10.5281/zenodo.25621900)), or use [CITATION.cff](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/CITATION.cff). The Python package is named `prediction-diff`; its import name is `prediction_diff`. Code and documentation are under the [MIT License](https://github.com/Kushrishi/prediction-diff/blob/v0.1.0/LICENSE); datasets, model weights and other third-party materials keep their own licences.

Questions, a bug, or used it in your own work? [Open an issue](https://github.com/Kushrishi/prediction-diff/issues/new/choose).
