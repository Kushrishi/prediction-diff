# Examples

To try the tool, start with `slice_finder/`. The [tutorial](../docs/guide/tutorial.md) explains the report it makes.

```bash
prediction-diff import examples/slice_finder/policy.json examples/slice_finder/predictions.csv my-report
```

## Small examples to run

| File | What it shows | Page |
| --- | --- | --- |
| `slice_finder/`, `slice_finder.py` | A group that got worse behind steady accuracy | [Find groups](../docs/find-regressed-groups.md) |
| `label_table/` | One plain table: id, expected, old, new | [With labels](../docs/pass-fail-outcomes.md#if-you-do-have-labels) |
| `initial_comparison/` | A first comparison, before any repair | [Import predictions](../docs/import-predictions.md) |
| `deployment_comparison/` | A classifier before and after 8-bit conversion | [Deployment comparison](../docs/deployment-comparison.md) |
| `release_acceptance/` | A minimum accuracy inside a policy | [Release acceptance](../docs/release-acceptance.md) |
| `seed_reference/`, `seed_reference.py` | How much changes when only the training seed does | [README](../README.md) |
| `search_outcomes.py` | Two versions of a search engine | [Pass or fail outcomes](../docs/pass-fail-outcomes.md) |
| `discover_digits.py` | Embeddings for the search without metadata | [Without metadata](../docs/find-groups-without-metadata.md) |
| `ambiguous_repairs.py`, `incident_ledger.py` | Two different repairs that both work | [Ambiguous repairs](../docs/ambiguous-repairs.md) |
| `digits_investigation.py`, `investigations/` | A repair investigation from start to finish | [Investigation](../docs/investigation-workflow.md) |
| `digits_release_task.py`, `digits_release_task/` | An input bug, checked independently | [External task](../docs/external-release-task.md) |
| `release_comparison.json` | Input for the first comparison utility | [Pilot](../docs/release-comparison-pilot.md) |

## Studies

Each script carries out the plan its page or folder names. The folders hold that plan (`PROTOCOL.md`) and the saved result (`result.json`).

| Files | Page |
| --- | --- |
| `helm_medqa_updates` | [MedQA updates](../docs/vendor-updates-medqa.md) |
| `helm_medical_updates` | [Medical MMLU updates](../docs/vendor-updates-medical.md) |
| `mmlu_repeats_correction.py` | [Correction](../docs/mmlu-repeats-correction.md) |
| `open_medical_models` | [Open medical models](../docs/open-medical-models.md) |
| `skin_lesion_*` | [Skin-lesion classifier](../docs/medical-device-update.md) |
| `update_gate_comparison.py`, `update_gate_rematch.py` | [Gates](../docs/update-gate-comparison.md), [rematch](../docs/update-gate-rematch.md) |
| `helm_gate_comparison.py`, `release_level_test.py`, `helm_lite_gate_test.py` | [HELM medical](../docs/helm-gate-comparison.md), [held-out subjects](../docs/release-level-plan.md), [HELM Lite](../docs/helm-lite-gate-plan.md) |
| `slice_benchmark.py`, `discover_benchmark.py`, `group_search_comparison.py` | [Group search](../docs/group-search-comparison.md) |
| `banking_investigation.py`, `incremental_intent_investigation.py` | [Changed training data](../docs/banking-investigation.md), [adding intents](../docs/incremental-intent-release.md) |
| `claude_updates` | [Plan only](claude_updates/PROTOCOL.md), no result yet |

`verify_deployment_fixture.py` checks the deployment example against its private source archive. `third_party/` holds one adapted Domino file under its own licence.
