# Research evidence guide

The [technical report](M4_TECHNICAL_REPORT.md) compares localization methods on two constructed Banking77 benchmarks. Start with the [reproduction guide](REPRODUCE_M4.md) to replay the saved results. For the comparison software, see [importing saved predictions](../docs/import-predictions.md) and the [architecture](../docs/architecture.md). The [current status](STATE.md) covers the remaining limits. The code is in [scripts/](../scripts/README.md) and the early experiments are in [experiments/](../experiments/README.md).

| Record group | What it establishes |
| --- | --- |
| [Experiment history](EXPERIMENT_HISTORY.md) | Sequence of constructions, failures, amendments and results |
| [Matched study and reproduction](REPRODUCE_M4.md) | Retained score aggregation; simple baselines outperform or match the tested attribution rankings |
| [Contribution review](M4_CONTRIBUTION_REVIEW.md) and [claims](CLAIMS.md) | Limits of the completed evidence |
| [Small-model closure](DEVELOPMENT_CLOSURE_2026_10_07.md) | A failed development feasibility attempt, not an active experiment |
| [Incident screen](VNEXT_PIPELINE_SCREEN_2026_10_09.md) and [fixed-tensor replay](LFQ_FIXED_TENSOR_REPLAY_2026_10_09.md) | Source leads and a reproduced software defect; no qualified training-release benchmark follows |
| [Banking77 application development](CLASSIFICATION_WORKFLOW_DEVELOPMENT_2026_10_09.md) | A prospectively specified integration example with actual fitted models |
| [Incremental-intent development](INCREMENTAL_INTENT_DEVELOPMENT_2026_10_09.md) | Constructed release requirements for which ordinary full retraining won |

## Historical workflow recipes

The seven completed Exp009 GitHub Actions recipes are preserved in [workflows/](workflows/). Their bytes are unchanged from `f29780a6813436c1c8bffb02acd2fbfb3018a5ce`; they do not run from this directory. The active Actions directory retains software CI, numerical regression checks and the investigation browser check. Reproduction of a dated experiment uses its recorded source revision and data permissions.

## Reading historical names

`Exp000`–`Exp008` name successive constructed shape-task experiments.
`Exp009` names the Banking77 development series. Within that series, `M4` is the
matched label-swap localization study. `v2` and `vNext` in dated filenames refer
to proposals or development stages, not published software versions.

The September research plan, thesis dossier, baseline plans and benchmark draft
record hypotheses made before later results. They are historical design material,
not parallel current roadmaps. Original protocols, result records and failed
attempts remain available because they explain the decisions and permit replay.
The [decision log](DECISION_LOG.md) preserves chronology; it is not the entry point
for using the software.
