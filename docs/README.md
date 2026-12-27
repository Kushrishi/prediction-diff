# Method and result pages

New here? Start with the [user guide](guide/index.md). This folder holds the detail behind it.

## Use the tool

| Page | What it covers |
| --- | --- |
| [Import predictions](import-predictions.md) | Compare two versions from saved predictions, with or without repairs |
| [Pass or fail outcomes](pass-fail-outcomes.md) | Search, graded answers and anything scored yes or no |
| [Find groups that got worse](find-regressed-groups.md) | Search the metadata columns |
| [Find groups without metadata](find-groups-without-metadata.md) | Search embeddings instead |
| [Set limits for a medical update](medical-change-plans.md) | Choose limits a test set can settle |
| [Keep useful behaviour in a repair](release-acceptance.md) | Add a minimum accuracy to a policy |
| [Metrics](metrics.md) | Definitions and references |

## Results

[Results](results.md) gives them together. The pages below hold the full detail.

| Page | What was compared |
| --- | --- |
| [MedQA updates](vendor-updates-medqa.md) and [medical MMLU updates](vendor-updates-medical.md) | Vendor updates on medical exam questions |
| [Correction, 24 December 2026](mmlu-repeats-correction.md) | 78 medical MMLU questions had been counted twice |
| [Open medical models](open-medical-models.md) | Updates of open models on medical MMLU questions |
| [Skin-lesion classifier](medical-device-update.md) | Four versions, checked group by group |
| [Quantized intent classifier](deployment-comparison.md) | 32-bit against 8-bit on Banking77 |

## Comparisons with other tools

| Page | Compared with |
| --- | --- |
| [Related tools](comparison.md) | What each tool does and leaves out |
| [Update gates](update-gate-comparison.md) and [the rematch](update-gate-rematch.md) | Three other gates on simulated releases |
| [HELM medical questions](helm-gate-comparison.md) | The same gates on real model updates |
| [47 held-out MMLU subjects](release-level-plan.md) | The decision at its stated 5% level |
| [HELM Lite](helm-lite-gate-plan.md) | The same gates outside medicine |
| [Group search](group-search-comparison.md) | Domino and k-means |

## Worked examples and earlier notes

[Repair investigation](investigation-workflow.md) · [Changed training data](banking-investigation.md) · [Adding intents](incremental-intent-release.md) · [Two repairs that both work](ambiguous-repairs.md) · [Reversed inputs](external-release-task.md) · [First comparison utility](release-comparison-pilot.md) · [Incident records](incident-records.md)

For contributors: [software architecture](architecture.md). Saved result files and images are in `assets/`. The finished attribution study is in [research/](../research/README.md).
