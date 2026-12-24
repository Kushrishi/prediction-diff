# Updates of open medical models on medical MMLU questions

> Correction (24 December 2026): 78 of the 1,089 questions are repeats, listed under two
> subjects, so there are 1,011 different ones. Every verdict and release decision below
> holds, and the counts change slightly. The sentence giving 3.3% to 11.7% "of the questions
> the general model answered correctly" is wrong: those are shares of all questions. Use
> the figures in the [correction](mmlu-repeats-correction.md); the text below is kept as published.

Plan: [examples/open_medical_models/PROTOCOL.md](../examples/open_medical_models/PROTOCOL.md),
pushed on 18 December 2026 (commit ebea89b) before any answer was read. Script:
[examples/open_medical_models.py](../examples/open_medical_models.py). Numbers:
[result.json](../examples/open_medical_models/result.json).

Five changes that a team might make to an open medical model were checked on the
1,089 medical MMLU questions, using the answers the Open LLM Leaderboard (v1)
published for each model. Three replace a general model with a medical model
trained from it, and two replace BioMistral-7B with a later release from the
same team. All five pairs were eligible: identical prompts and correct answers on
every question, and this script's scoring agreed with the leaderboard's own on
every question of every run.

## The control moved more than the plan allowed

The three repeats changed 29, 17 and 9 of 1,089 answers: 55 of 3,267 in all,
1.7% (95% interval 1.3% to 2.2%). The plan set a 1% ceiling, so by its rule the
control is too noisy and the primary question (are updates' flip rates beyond
the control?) is not settled.

A check made after the run explains why. None of the repeats was a plain rerun.
Each switched the number format between 16-bit float and bfloat16, and the
second Meta-Llama-3-8B repeat also ran a later commit of the model. The control
therefore measures what a change of number format does, which is itself a kind
of update: it turned 4 to 9 right answers wrong per repeat (negative flip rate
0.46% pooled, 95% interval 0.26% to 0.76%).

## The updates

| Update | Accuracy | Change, points (95% interval) | 1-point limit | Changed | Newly wrong / right | Negative flip rate (95% interval) |
| --- | --- | --- | --- | --- | --- | --- |
| Mistral-7B-Instruct-v0.1 to BioMistral-7B | 56.2% to 57.9% | +1.7 (−1.2, +4.7) | inconclusive | 381 | 127 / 146 | 11.7% (9.8, 13.7) |
| BioMistral-7B to BioMistral-7B-DARE | 57.9% to 60.3% | +2.4 (−0.2, +5.0) | met | 293 | 92 / 118 | 8.4% (6.9, 10.3) |
| BioMistral-7B to BioMistral-7B-TIES | 57.9% to 59.4% | +1.5 (0.0, +3.0) | met | 98 | 27 / 43 | 2.5% (1.6, 3.6) |
| Meta-Llama-3-8B to Llama3-OpenBioLLM-8B | 72.2% to 76.3% | +4.1 (+1.8, +6.5) | met | 220 | 65 / 110 | 6.0% (4.6, 7.5) |
| Meta-Llama-3-8B to JSL-MedLlama-3-8B-v2.0 | 72.2% to 77.2% | +5.0 (+3.1, +7.1) | met | 163 | 36 / 91 | 3.3% (2.3, 4.5) |

Every update raised average accuracy, and every one also turned right answers
wrong: from 27 (BioMistral-7B-TIES) to 127 (BioMistral-7B). BioMistral-7B, the
medical model trained from Mistral-7B-Instruct, changed 381 of 1,089 answers (35%)
for a gain of 1.7 points, and a drop of more than 1 point could not be ruled out
(about 1,302 questions would settle it at these rates).

Each update's negative flip rate interval lies above the control's. Because the
control failed its own ceiling, this is reported as an observation, not as the
answer to the primary question.

## Subjects and the release decision

Each subject had a 5-point limit. The release decision ships only if every limit
(overall and six subjects) is shown met.

- BioMistral-7B: blocked. Anatomy, college biology, medical genetics and
  professional medicine could not be shown within 5 points; college biology
  (−2.1 points) and professional medicine (−2.6) fell on average.
- BioMistral-7B-DARE: blocked by college medicine and medical genetics.
- BioMistral-7B-TIES: ships.
- Llama3-OpenBioLLM-8B: blocked by anatomy (135 questions; about 389 needed).
- JSL-MedLlama-3-8B-v2.0: ships.

No subject limit was shown violated. The group search tested 11 to 238 groups of
similar questions per update and found none that got worse.

## What it shows

Average scores on a model card hide most of what changes. The three medical
models built from general ones all scored higher, yet between 3.3% and 11.7% of
the questions the general model answered correctly were now answered wrongly.
The two BioMistral releases from the same team differed by a factor of three in
how many right answers they broke (92 against 27), with similar average gains.
Even a change of number format with the same weights moved up to 2.7% of
answers.

## What it cannot show

These are exam questions answered by picking the most likely letter, not
patient data or free-text answers, and an exam score says nothing about clinical
use. The control was not the plain rerun the plan expected, so how much answers
move on an identical rerun is not measured here. The old and new runs of some
pairs also differ in number format (Mistral-7B-Instruct and Meta-Llama-3-8B in
16-bit float, the medical models in bfloat16) and, for the first pair, in the
leaderboard's software version, so part of each update's changes may come from
the format, as the control suggests.

## Changes to the script after the plan

Only the file reader changed. Later leaderboard runs store results in a newer
layout (the correct answer left empty, scores under other names), and the first
run of the script stopped on it. The reader now takes the correct answer from
the older-layout run with the same prompt (Mistral-7B-Instruct-v0.1) and checks
it against each run's own recorded accuracy for every question; all agreed. No
pair, limit or measure changed.
