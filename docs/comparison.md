# How Prediction Diff compares with related tools

This comparison uses each tool's public documentation as read on 13 December 2026.
A cell marked "not documented" means the page we read did not describe the feature,
not that the tool lacks it. Except where a head-to-head is linked, we have not run
these tools side by side.

| | Input | Per-case flips | Paired test | Per-slice limits | Uncertainty on each slice decision | CI exit status | Runs the models |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Prediction Diff | Saved class labels (CSV), a JSON policy, optional rerun of the baseline | Yes, with flip type | Exact McNemar, all cases | Max drop and min accuracy, declared per slice | Simultaneous Tango and Clopper-Pearson intervals; met, violated or inconclusive | `--fail-on` | No |
| [NeMo Evaluator compare](https://docs.nvidia.com/nemo/evaluator/latest/tutorials/compare) | Two evaluation runs | Yes (`--show-flips`) | Exact McNemar, with power and minimum detectable effect | `--max-drop`; category breakdowns | `nel gate`: a paired t interval per benchmark, PASS, BREACH or INSUFFICIENT_EVIDENCE, not simultaneous | PASS, WARN, BLOCK, INCONCLUSIVE with `--strict`; GO, NO-GO, INCONCLUSIVE from `nel gate` | Yes, through the evaluator |
| [rift-eval](https://pypi.org/project/rift-eval/0.1.1/) | LLM endpoints and YAML suites | Regressed and improved counts | Exact McNemar; paired t-test and bootstrap for scores; Benjamini-Hochberg across tests | `--subgroup` breakdowns | Not documented per subgroup | Exit 1 on significant drift | Yes |
| [FlipCheck](https://github.com/kinzamalik18/flipcheck) | LLM targets, JSONL suites, repeated sampling | Yes | One-sided Fisher test per item, Benjamini-Hochberg | `max_slice_drop` over tags | Not documented for slices | Exit 1 on BLOCK | Yes |
| [TensorFlow Model Analysis](https://www.tensorflow.org/tfx/model_analysis/model_validations) | TFX evaluation of baseline and candidate | Not documented | Not documented | Value and change thresholds per slice | Not documented for validation | `validation_ok` result | Yes |
| [BackwardCompatibilityML](https://github.com/microsoft/BackwardCompatibilityML) | Not stated in the overview | Error-intersection widgets | Not documented | Incompatibility by class | Not documented | Not documented | Training losses for compatible updates |

Monitoring and validation suites such as
[Evidently](https://docs.evidentlyai.com/metrics/preset_classification),
[Deepchecks](https://deepchecks.readthedocs.io/en/stable/examples/checks/performance/simple_model_comparison.html)
and MLflow's `MetricThreshold` report aggregate quality against reference data, a
simple baseline model or a baseline run. [Zeno](https://arxiv.org/abs/2302.04732) is
an interactive tool for slicing and comparing many models.

## Where Prediction Diff is stronger

- Slice decisions carry their uncertainty. A per-slice gate on point estimates
  passes a slice of 20 cases with no changed prediction as readily as a slice of
  2,000. Prediction Diff reports the first as inconclusive when its interval still
  includes drops larger than the limit. In the bundled Banking77 example, all 78
  declared limits pass on observed values, but only the all-case limit is shown met.
- Overlapping slices are handled. The Bonferroni split holds the familywise
  level without assuming that slices are disjoint or independent.
- No model access is needed. Anyone with the CSV and policy can reproduce the
  result, and the retained source hashes show whether those files changed.
- Flips are compared with a rerun of the baseline. With a `reference_release`,
  the candidate's negative flips are tested against those of the baseline retrained
  with another seed, paired by case. In the bundled digits example this flags a
  compressed model whose observed limits and McNemar test all pass.
- Backward compatibility scores (BTC and BEC, Srivastava et al., KDD 2020) and a
  table of where new errors went sit beside the flip rates.
- The group search can say "nothing got worse". In a head-to-head with Domino
  (Eyuboglu et al., ICLR 2022) and error-cluster k-means on the same planted-group
  benchmark, `discover` was first among methods that keep false reports within 5%
  when nothing changed, in all four planted conditions
  ([comparison](group-search-comparison.md)).
- Its release decision never let a harmful update through in a head-to-head on
  12,000 simulated releases. rift-eval, which tests the whole set, and a
  point-estimate threshold let 96.6% and 27.3% of harmful releases through in
  their worst condition
  ([comparison](update-gate-comparison.md)).

## Where other tools are stronger

- NeMo Evaluator's `nel gate` also puts an interval on each benchmark and can
  answer "insufficient evidence". In the same head-to-head it ranked first and
  Prediction Diff second: both kept harmful releases under 1%, and NeMo let 4.5%
  of harmless releases through where Prediction Diff let none through at those
  group sizes. NeMo's interval has zero width when no answer changed, which is
  why it can pass small groups
  ([comparison](update-gate-comparison.md)). A rematch on fresh scenarios, fixed
  before the run, tested the new `--fail-on-regression release` gate. It ranked
  first by a narrow margin: it let no harmful release through, while NeMo let 5.6%
  through in one condition, but NeMo passed 42.5% of harmless releases against
  19.6%, and Prediction Diff still never clears a group too small for its limit
  ([rematch](update-gate-rematch.md)).
- LLM tools sample each item several times. FlipCheck and the reliable change index
  of Cacioli (2026, [arXiv:2604.27405](https://arxiv.org/abs/2604.27405)) estimate
  each item's own run-to-run randomness. Prediction Diff sees one label per case per
  release. It can compare the candidate's negative flips with those of one supplied
  rerun of the baseline (`reference_release`), but one rerun does not measure how
  that randomness varies across runs.
- NeMo Evaluator and rift-eval report power and the minimum detectable effect.
  Prediction Diff instead reports the largest drop each slice cannot rule out and,
  for an inconclusive slice, how many cases would settle it at the observed rates.
- Free text, probabilities, calibration, drift and non-classification metrics are
  out of scope here and covered by the monitoring suites and LLM tools above.
- BackwardCompatibilityML trains models to reduce flips. Prediction Diff only
  measures them.
- Domino and plain k-means find a planted group more often when they are allowed
  to name a group in every run (73% to 94% against 46% to 85%), so for exploring
  a model already known to have a problem they are the better first look. They
  have no stopping rule: each named a group in every run where nothing changed.
