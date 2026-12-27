# Research scripts

These scripts ran [experiments 000 to 009](../experiments/README.md). They aren't part of the tool, which is the `prediction-diff` command. File names start with the step and carry the experiment number; `configs/` holds the matching settings for 000 to 008.

| Name starts with | Step |
| --- | --- |
| `prepare_`, `generate_`, `materialize_`, `build_`, `freeze_` | Make the data and fix the choices |
| `train_`, `run_` | Train the models |
| `check_`, `verify_`, `audit_` | Check data and conditions before the next step |
| `eval_`, `score_`, `analyze_` | Measure the result |
| `diagnose_`, `autopsy_` | Look into a failure |

Three files have no such number: `analyze_retained_rank_stability.py` rechecks the saved rankings, `development_instruction_feasibility.py` is a closed feasibility attempt, and `replay_lfq_defect.py` reproduces a software defect found in another project. To replay the final study, follow [Reproduce](../research/REPRODUCE_M4.md).
