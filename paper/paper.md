---
title: 'Prediction Diff: case-level comparison of two classifier releases from saved predictions'
tags:
  - Python
  - machine learning
  - model evaluation
  - regression testing
  - classification
authors:
  - name: Kush Rishi
    orcid: 0009-0005-5799-1268
    affiliation: 1
affiliations:
  - name: Independent researcher
    index: 1
date: 18 December 2026
bibliography: paper.bib
---

# Summary

When a machine-learning classifier is replaced by a new version, for example after
retraining, fine-tuning or quantization, its overall accuracy can stay the same while
individual answers change. Some cases the old model got wrong are now right, and some
cases it got right are now wrong. Prediction Diff is a small Python tool that takes the
saved predictions of both versions on the same test cases, together with accuracy limits
the team declared in advance for named groups of cases, and produces a self-contained HTML
report. The report lists every changed prediction and labels it as a correction, a new
error or a change between two wrong labels. It checks each declared limit on the observed
accuracy and again with a simultaneous confidence interval, which says whether the test
cases suffice to show the limit was met, show it was violated, or cannot decide. It
reports the negative flip rate with an exact confidence interval, an exact McNemar test
and backward compatibility scores, and it can serve as a continuous-integration gate. It
can also search for groups that got worse that nobody declared, among logged metadata
columns or among groups of similar inputs, with the chance of any false report held at 5%.

# Statement of need

Release decisions for classifiers are usually made from aggregate metrics. Aggregate
accuracy hides regressions: a model update can fix and break equal numbers of cases and
report no change [@Bansal2019; @Srivastava2020]. The negative flip rate (NFR), the share
of cases the old model classified correctly and the new model does not, was proposed to
measure this [@Yan2021; @Xie2021], but practitioners still need a way to see which cases
flipped, whether a protected group of cases lost accuracy, and whether the overall change
is distinguishable from noise.

Prediction Diff targets engineers and researchers who already have predictions from two
model versions and must decide whether the candidate is acceptable. Because the tool reads
only a CSV of predictions and a JSON policy, the comparison can be reproduced and audited
by someone without access to the models, the training code or the hardware. The bundled
example compares a float32 and an INT8 Banking77 intent classifier [@Casanueva2020]: on
1,969 cases, accuracy is unchanged at 88.07%, but 8 predictions change, including 3 new
errors (NFR 0.15%, exact 95% interval 0.03% to 0.44%; exact McNemar p = 1.0). All 78
declared limits pass on observed accuracy, but only the all-case limit is shown met; with
7 to 37 cases per intent, none of the 77 per-intent limits can be confirmed. The same
comparison applies to medical classifiers, where a planned update must be checked against
limits fixed in advance [@FDA2024]: on a public skin-lesion dataset [@Tschandl2018], a
retrained version gained 1.5 points of accuracy, but 27 of 123 melanoma answers changed,
and ruling out a 5-point melanoma drop would take more test melanomas than the dataset
holds.

# State of the field

General monitoring and validation libraries such as Evidently and Deepchecks [@Chorev2022]
report aggregate classification quality against reference data or a simple baseline model.
MLflow [@Zaharia2018] and TensorFlow Model Analysis gate a candidate on metric thresholds
against a baseline, the latter per slice, using point estimates. Zeno [@Cabrera2023] is an
interactive framework for slicing and comparing the behaviour of many models. Research on
regression-free updates [@Yan2021; @Xie2021; @Srivastava2020] defines flip and
compatibility metrics and training methods to reduce them; Microsoft's
BackwardCompatibilityML library implements the compatibility scores and training losses of
@Srivastava2020. Recent tools for large language models, including NVIDIA NeMo Evaluator's
run comparison and the rift-eval and FlipCheck packages, list per-sample flips and apply
McNemar or per-item tests. They run the models themselves. Slice discovery methods such as
Domino [@Eyuboglu2022] cluster an embedding to find where one model fails, but have no
stopping rule. On a planted-group benchmark, Prediction Diff's search ranked first among
methods that stay quiet when nothing got worse; Domino found the planted group more often
but named a group in every run, including those with no change. A first simulated
comparison of release decisions was won by NeMo Evaluator's gate and led to a new release
gate. In a rematch fixed in advance (22,000 simulated releases), that gate let no harmful
release through, against up to 5.6% for NeMo's gate, 51.2% for a point-estimate threshold
and 96.8% for rift-eval, but NeMo's gate passed more than twice as many harmless releases
(42.5% against 19.6% on average).

Prediction Diff deliberately does less than these systems in scope and more in one
place. It compares exactly two saved prediction sets case by case and writes a portable
report with no server, database or tracking backend. Unlike the tools above, as far as
their documentation describes, it attaches a simultaneous confidence interval to every
declared slice limit and reports a limit the data cannot decide as inconclusive. NeMo
Evaluator's gate does the latter too, but per benchmark and without a correction across
limits. Contributing this to an existing platform was considered, but each platform
above assumes a running service, a model object or a reference-data workflow, whereas the
intended use here is an offline, dependency-light audit record that can be attached to a
release ticket or a paper. The tool does not measure drift, calibration, probabilistic
metrics or non-classification tasks, and it never samples a model itself.

# Software design

The package separates three concerns. An importer validates the policy and the
predictions, retains the source bytes with their SHA-256 hashes, and rejects inputs where
the two releases do not cover exactly the same cases. A comparison layer computes per-
slice accuracy, accuracy drops against declared limits, and paired outcomes across all
cases, each case counted once even when slices overlap. A renderer recomputes every
assessment from the retained records when a report is reopened, so the HTML is never the
only copy of a result.

The policy result compares observed values with the declared limits, as a release
checklist would. Beside it, each maximum-drop limit is treated as a paired non-inferiority
question about the candidate-minus-baseline accuracy, answered with the Tango asymptotic
score interval [@Tango1998], one of the intervals recommended for paired proportions by
@Fagerland2014; each minimum-accuracy limit uses a Clopper-Pearson interval. Slices may
overlap, so the intervals are made simultaneous with a Bonferroni split across all
declared limits, which needs no independence between slices. A limit is shown met when its
interval excludes a violation, shown violated when it excludes compliance, and
inconclusive otherwise. The release decision passes a candidate only when each limit's
one-sided 95% bound shows it met; because every limit must pass, the chance of passing a release
that breaks any limit stays at 5% without a correction [@Berger1982]. The Tango
implementation is checked against Tango's published examples, against a brute-force
maximization of the restricted likelihood, and by a seeded coverage simulation. The all-
case McNemar test [@McNemar1947] uses the exact conditional binomial form, computed in
integer arithmetic so it remains exact for large counts. That form is known to be
conservative compared with the mid-p variant [@Fagerland2013]; we chose it because its
error rate never exceeds the nominal level. Flip-rate intervals use the exact Clopper-
Pearson construction [@Clopper1934], implemented by bisection on the binomial distribution
to avoid a SciPy dependency, and checked against SciPy beta quantiles in the test suite.
Retraining with another random seed already changes predictions [@Bhojanapalli2021], so a
caller may name one release as a run-to-run reference, typically the baseline retrained
with a different seed. The candidate's negative flip rate is then compared with the
reference's on the same cases, again with a Tango interval, because both flip indicators
are paired by case. One rerun is a single draw of training randomness, so this interval
reflects case sampling, not variation across seeds, and the report says so. All intervals
and tests treat cases as independent, which duplicated or correlated test cases would
violate. Backward trust and error compatibility follow the definitions of @Srivastava2020.
When candidate repairs are supplied, the tool reports every repair that restores the
declared behaviour rather than choosing one, because two different repairs can restore
identical predictions without identifying a unique historical cause.

The group search tests each candidate group with an exact one-sided McNemar test and
corrects for the search with Tarone's method for discrete tests [@Tarone1990], which
discounts groups too small ever to reach significance. Without metadata, the candidate
groups are k-means cells and nearest-neighbour sets in an embedding (TF-IDF by default, or
one the user supplies), listed before any prediction is read so the correction still
holds.

The repository also keeps the code and records of the earlier attribution study that
led to the tool; the installed package leaves that code out, and a test checks that no
command imports it. The runtime depends only on pydantic and PyYAML; the similarity
search adds NumPy. The test
suite covers the importer, metrics, report rendering, browser interaction and the full
bundled example, and runs in continuous integration on Linux, and weekly on macOS.

# Research impact statement

The tool has been applied, under plans fixed before each test, to public data it was not
built on. On Stanford CRFM's released HELM answers [@Liang2023], it compared five vendor
updates of large language models on medical exam questions: one update (Gemini 1.5 Flash,
001 to 002) changed 226 of 1,000 MedQA answers while its accuracy moved by 1.2 points, and
lost 8.5 points (95% interval 6.1 to 11.1) on 1,089 medical MMLU questions, while six
reruns of models that were not updated changed none of 6,000 answers. On skin-lesion
images from hospitals other than the training one, it passed an update whose plan limited
only the change between versions although both versions found about 1 in 8 melanomas,
which led to the report's check for plans without a minimum accuracy. The repository keeps
every protocol, result and failed plan, with a machine-checked report of how far each
result can be trusted.

# AI usage disclosure

<!-- TODO(Kush), before submission: name every tool and model version used since
August 2026 and the months each was used, and keep the last sentence only if it is true.
The history shows Claude Code (Anthropic, Claude Opus models) from at least December 2026. -->
Generative AI was used throughout this project: [tools, model versions and months].
It wrote most of the source code and tests from the author's instructions, refactored
code, fixed failing checks, drafted and edited the documentation and this paper, and
checked references. Correctness was checked with the test suite, comparisons against
published examples and SciPy, seeded simulations and plans fixed before each result.
The author set the research questions, made the core design decisions, and reviewed,
edited and validated all AI-assisted output, and is responsible for it.

# Acknowledgements

<!-- TODO(Kush): confirm there are no competing interests. -->
This work received no funding. The author declares no competing interests.

# References
