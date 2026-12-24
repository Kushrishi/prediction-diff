# Release gates on real model updates: HELM medical questions

> Correction (24 December 2026): 78 of the 1,089 questions are repeats, listed under two
> subjects. With each counted once, every decision on real pairs and the order of the
> gates are the same, and Prediction Diff is still last of four. Corrected rates are in the
> [correction](mmlu-repeats-correction.md); the text below is kept as published.

## Plan

Fixed on 18 December 2026 and pushed before the comparison was run. Script:
[`examples/helm_gate_comparison.py`](../examples/helm_gate_comparison.py). Data:
the per-question answers that [`examples/helm_medical_updates.py`](../examples/helm_medical_updates.py)
fetches from HELM's public runs. Their accuracies are already published (see
[vendor-updates-medical.md](vendor-updates-medical.md)); no gate's decision on
them has been computed.

### Why

The [rematch](update-gate-rematch.md) ranked Prediction Diff's release decision
first of four, narrowly, on simulated releases. Simulated flips are independent and
evenly spread. Real vendor updates are not: changes cluster in subjects and in kinds
of question. This comparison puts the same four gates on real updates.

### Methods

The four ranked gates of the rematch, called through the same code
(`examples/update_gate_rematch.py`): Prediction Diff's `release` decision, NeMo
Evaluator 0.3.0's `nel gate` rule, rift-eval 1.0.0 `compare_runs` and a
point-estimate threshold. Each gets the same limits.

### Limits

The limits of the HELM study's plan: the whole question set may lose at most
1 point, and each of the six MMLU subjects at most 5 points, decided together.
MedQA pooled runs and reruns have the 1-point overall limit only.

### Part A: one decision per real pair

Each gate decides once on each of the 5 MMLU updates, the 3 updates pooled with
MedQA, and the 6 real no-update reruns (stored repeats that HELM copied are left
out, as in the HELM study). There is no known truth for a real update, so Part A
is descriptive. It shows whether a gate ships a rerun with no changed answer, and
where gates disagree.

### Part B: half-samples with a known answer (ranked)

For each of the 5 MMLU updates, the full 1,089 questions are the population, and
its own changes are the truth. An update is harmful if, on all 1,089 questions,
the overall drop exceeds 1 point or any subject's drop exceeds 5 points. Each of
1,000 draws (seed 20261218) keeps half of every subject's questions, without
replacement, and each gate decides on the draw.

The rank rule is the rematch's: gates whose go rate on any harmful update exceeds
5% are ranked after those that do not; among the rest, a higher mean go rate on
harmless updates ranks first.

### Limits known in advance

Five updates, of which the HELM study showed one clearly harmful (Gemini 1.5
Flash 001 to 002); the others may sit near a limit, so a half-sample rank rests on
very few populations. Half-samples of one question set are not new questions. The
answers come from vendors' models through HELM, at temperature 0; whether other
runs would match is shown only for the reruns in the control. Exam questions say
nothing about clinical use.

## Result

Run on 18 December 2026 (`docs/assets/helm-gate-comparison.json`). A 3-draw run
to check the code was looked at before the full run; nothing was changed after it.

### Part A: real pairs

All four gates shipped all 6 no-update reruns (no answer changed in any of them)
and blocked Gemini 1.5 Flash 001 to 002, alone and pooled with MedQA. All four
shipped GPT-4o 2024-05-13 to 2024-08-06 and Gemini 1.5 Pro 001 to 002, alone and
pooled. They split on the two preview-to-release updates: Prediction Diff and
NeMo's gate blocked both, because neither could show every limit met on 1,089
questions; rift-eval and the threshold shipped both. On the full question set
neither preview update breaks a limit (the largest drops are 0.6 points overall
and 3.5 points in one subject), so shipping them was right.

### Part B: half-samples (ranked)

One of the five updates is harmful on the full set (Gemini 1.5 Flash 001 to 002:
8.5 points overall, college biology 30.6 and professional medicine 16.5). Every
gate blocked it in all 1,000 draws.

| Gate | Go rate on the harmful update | Mean go rate on the 4 harmless updates | Rank |
| --- | --- | --- | --- |
| rift-eval 1.0.0 | 0% | 99.2% | 1 |
| Threshold | 0% | 87.6% | 2 |
| NeMo Evaluator 0.3.0 gate | 0% | 21.5% | 3 |
| Prediction Diff `release` | 0% | 0.5% | 4 |

Prediction Diff ranks **last of four** here. On half the questions (about 545),
a 1-point limit on the whole set can rarely be shown met, so it almost never
ships, even when nothing is wrong.

## What it shows

- On real updates the gates agree whenever the answer is clear: reruns ship, the
  Flash update is blocked.
- The only harmful update here is far past its limits, so this test rewards
  shipping and cannot reward caution. In the simulated [rematch](update-gate-rematch.md),
  which had harm just past a limit, rift-eval shipped up to 96.8% of harmful
  releases in one condition, the threshold up to 51.2% and NeMo's gate up to 5.6%;
  Prediction Diff shipped none and ranked first, narrowly. Neither test alone ranks the gates: one has the subtle harm, the other
  the real questions.
- With 1,089 questions and a 1-point limit, Prediction Diff's decision needs more
  questions than these benchmarks hold. The HELM study already said two of the
  five checks needed 2,038 and 3,376.

## What it cannot show

Five real updates, one harmful, so Part B rests on very few populations.
Half-samples of one question set are not new questions.
