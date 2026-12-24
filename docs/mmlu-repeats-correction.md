# Correction: 78 medical MMLU questions were counted twice

Dated 24 December 2026. This is a post hoc correction. The original plans, results
and result files stay as they were published, and this page gives the figures to use.

## What was wrong

MMLU lists 78 questions twice, once under clinical knowledge and once under college
medicine, with the same options and the same correct answer. Our studies of six
medical MMLU subjects treated them as separate questions. The "1,089 questions" are
1,011 different ones. A paired interval assumes that each question adds new
information, so repeats also make an interval slightly too narrow.

The repeats were found on 24 December while preparing a later study. A search of the
53 readable MMLU subjects then found 26 more, each inside one subject, in five of the 47 subjects
used for the held-out test of the release decision (college physics 11, high school
psychology 11, public relations 2, professional psychology 1, US foreign policy 1).

## How it was corrected

- Every limit, confidence level, seed and ranking rule is unchanged. The only change
  is that a question counts once in any figure over the whole set.
- The copy under clinical knowledge is kept, because it comes first. The two copies
  were asked with different example questions, so a model can answer them differently.
  The result file also gives every overall figure with the other copy kept.
- A subject keeps all the questions MMLU lists under it, so a question listed under
  two subjects counts in both subject limits. The published subject results therefore
  do not change.
- In the held-out test, a repeat inside a subject is removed.

Script: [`examples/mmlu_repeats_correction.py`](../examples/mmlu_repeats_correction.py).
It first recomputes each study with the repeats kept and stops unless that matches the
published result. All of them matched. In this run the leaderboard's Parquet files were
read by a small stand-in for `pyarrow`, and the two outside gates' rules were written out
in the script instead of installing the packages. Numbers:
[`mmlu-repeats-correction.json`](assets/mmlu-repeats-correction.json).

## What changed

No overall verdict, release decision or ranking changes. The size of the main result
does: the Gemini 1.5 Flash update lost 9.7 points, not 8.5.

### Vendor updates

Corrects [vendor-updates-medical.md](vendor-updates-medical.md).

| Update | Change on 1,089, points (95% interval) | Change on 1,011, points (95% interval) | 1-point limit, both | Newly wrong, before and after | Negative flip rate on 1,011 (95% interval) |
| --- | --- | --- | --- | --- | --- |
| GPT-4o 2024-05-13 to 2024-08-06 | +0.6 (−0.3 to +1.7) | +0.7 (−0.3 to +1.8) | met | 10, 10 | 1.0% (0.5 to 1.8) |
| Gemini 1.5 Pro 001 to 002 | +4.3 (+2.8 to +6.0) | +4.3 (+2.7 to +6.0) | met | 15, 15 | 1.5% (0.8 to 2.4) |
| Gemini 1.5 Flash 001 to 002 | −8.5 (−11.1 to −6.1) | −9.7 (−12.4 to −7.1) | shown violated | 148, 145 | 14.3% (12.2 to 16.7) |
| Gemini 1.5 Pro preview-0409 to 001 | +0.5 (−1.6 to +2.5) | +0.7 (−1.4 to +2.8) | inconclusive | 61, 56 | 5.5% (4.2 to 7.1) |
| Gemini 1.5 Flash preview-0514 to 001 | −0.6 (−1.4 to +0.2) | −0.4 (−1.2 to +0.3) | inconclusive | 11, 8 | 0.8% (0.3 to 1.6) |

- Flash accuracy is now 82.9% to 73.2% (it was 82.6% to 74.0%). With the other copies
  kept the drop is 8.9 points (6.3 to 11.6), so part of the change from 8.5 to 9.7
  depends on which copy is kept.
- The two inconclusive checks would need about 1,594 and 1,643 questions, not 2,038
  and 3,376. These estimates move a lot with small changes in the counts.
- Pooled with MedQA (2,011 questions, not 2,089): GPT-4o +0.7 (−0.1 to +1.6), met;
  Gemini 1.5 Pro +6.1 (+4.5 to +7.7), met; Gemini 1.5 Flash −5.5 (−7.3 to −3.7), shown
  violated (it was −5.0).
- The group search again found 5 worse groups for the Flash update and 1 for the Flash
  preview update.
- The MedQA study and the 6,000 rerun answers contain no repeated question.

### Open medical models

Corrects [open-medical-models.md](open-medical-models.md).

| Update | Change on 1,011, points (95% interval) | 1-point limit, both | Newly wrong, before and after | Negative flip rate on 1,011 (95% interval) |
| --- | --- | --- | --- | --- |
| Mistral-7B-Instruct-v0.1 to BioMistral-7B | +1.6 (−1.5 to +4.7) | inconclusive | 127, 119 | 11.8% (9.8 to 13.9) |
| BioMistral-7B to BioMistral-7B-DARE | +2.3 (−0.4 to +5.0) | met | 92, 86 | 8.5% (6.9 to 10.4) |
| BioMistral-7B to BioMistral-7B-TIES | +1.5 (−0.1 to +3.1) | met | 27, 24 | 2.4% (1.5 to 3.5) |
| Meta-Llama-3-8B to Llama3-OpenBioLLM-8B | +3.9 (+1.4 to +6.4) | met | 65, 62 | 6.1% (4.7 to 7.8) |
| Meta-Llama-3-8B to JSL-MedLlama-3-8B-v2.0 | +4.8 (+2.8 to +7.0) | met | 36, 36 | 3.6% (2.5 to 4.9) |

The control changed 53 of 3,033 answers, 1.7% (1.3 to 2.3). It is still over the plan's
1% ceiling, so the primary question is still not settled. The release decision still
ships TIES and JSL-MedLlama only, and the group search still finds no worse group.

### Release gates on half-samples

Corrects [helm-gate-comparison.md](helm-gate-comparison.md). Every gate makes the same
decision on every real pair. The order on half-samples is the same and Prediction Diff
is still last of four.

| Gate | Harmless updates shipped, before | Harmless updates shipped, corrected | Harmful update shipped, both |
| --- | --- | --- | --- |
| rift-eval 1.0.0 | 99.2% | 99.4% | 0% |
| Threshold | 87.6% | 88.7% | 0% |
| NeMo Evaluator 0.3.0 gate | 21.5% | 21.1% | 0% |
| Prediction Diff `release` | 0.5% | 0.5% | 0% |

### Release level on held-out subjects

Corrects [release-level-plan.md](release-level-plan.md). The change to 90% still passes
all three rules and the order is the same. There are now 267 harmful and 733 harmless
checks (269 and 731 before).

| Gate | Harmless checks shipped, before | Corrected | Harmful checks shipped, before | Corrected |
| --- | --- | --- | --- | --- |
| NeMo Evaluator 0.3.0 gate | 13.7% | 13.9% | 0% | 0% |
| Prediction Diff `release`, 90% | 10.6% | 10.5% | 0% | 0% |
| Prediction Diff `release`, 95% | 3.0% | 3.1% | 0% | 0% |
| Threshold | 89.0% | 89.2% | 11.5% | 8.8% |
| rift-eval 1.0.0 | 99.7% | 99.8% | 58.4% | 61.1% |

The gain from 95% to 90% is 7.4 points (95% interval 6.3 to 8.6); it was 7.6 (6.5 to
8.7). Removing repeats changes the group sizes and so the random draws, which accounts
for part of these differences. The comparison on
[HELM Lite](helm-lite-gate-plan.md) has no repeated question and stands as published.

## What would change under another choice

If the 78 questions were taken out of college medicine altogether, that subject would
shrink from 173 to 95 questions. Two release decisions would then turn from ship to
blocked, GPT-4o 2024-08-06 and BioMistral-7B-TIES, because 95 questions cannot show a
5-point limit met. Its own limit would go from met to inconclusive for the Gemini 1.5
Flash, OpenBioLLM and JSL-MedLlama updates. No subject would go from met to violated,
and the two violated subjects, college biology and professional medicine, hold no
repeats.

## A wording error found at the same time

The negative flip rate divides newly wrong answers by all questions, not by the
questions the old model got right. Two sentences said otherwise. Between 3.3% and 11.7%
of all questions, not of "the questions the general model answered correctly", became
wrong in the three medical models built from general ones. As a share of the old model's
right answers, on the 1,011 questions, that is 4.9% to 21.3%. The trust report made the
same mistake about the vendor updates and is fixed.
