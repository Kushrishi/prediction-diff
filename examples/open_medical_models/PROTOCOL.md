# Protocol: updates of open medical language models on medical MMLU questions, against a no-update control

Fixed on 18 December 2026, before any answer of the models below was downloaded
or looked at. The script that carries it out,
[`examples/open_medical_models.py`](../open_medical_models.py), is committed with
this file. Results go in
[`docs/open-medical-models.md`](../../docs/open-medical-models.md) and must report
every measure below, whatever it shows.

## Why

The earlier studies checked updates of hosted models from Google and OpenAI
([MedQA](../helm_medqa_updates/PROTOCOL.md), [medical MMLU](../helm_medical_updates/PROTOCOL.md)).
Hospitals and researchers also take open medical models, whose weights are
public, and switch from a general model to a medical one, or from one release of
a medical model to the next. Their model cards report average benchmark scores.
This study asks what those averages hide: how many answers changed, how many
right answers became wrong, and whether a drop past a set limit can be ruled out.

## Questions

1. When a general model is replaced by a medical model trained from it, or a
   medical model by a later release from the same team, what share of the
   medical questions it answered correctly does it now get wrong (the negative
   flip rate), and is that share larger than with no update?
2. Can 1,089 questions rule out a drop of more than 1 point overall, or of more
   than 5 points in any subject?

## Data

- **Questions:** the six medical MMLU subjects (Hendrycks et al., ICLR 2021; MIT
  licence): anatomy (135), clinical knowledge (265), college biology (144),
  college medicine (173), medical genetics (100) and professional medicine (272),
  1,089 questions, the same subjects as the second HELM study.
- **Answers:** the per-question records that the Open LLM Leaderboard (v1,
  Hugging Face) published for each model it evaluated, in the datasets
  `open-llm-leaderboard-old/details_<organisation>__<model>`. Every model was run
  by the same harness (EleutherAI's lm-evaluation-harness at the leaderboard's
  pinned version), with 5 in-context examples. The predicted answer is the option
  letter with the highest log-likelihood.
- To learn the file layout, one subject file of a model not used here
  (medalpaca-7b, anatomy) was read before this plan was fixed. No other answer
  was opened.

## Updates compared

Chosen from model names, model cards and the list of run folders only, before
any answer was read.

| Old model (run) | New model (run) | Kind |
| --- | --- | --- |
| Mistral-7B-Instruct-v0.1 (2023-10-10) | BioMistral-7B (2024-02-18) | medical training of a general model |
| BioMistral-7B | BioMistral-7B-DARE (2024-02-18) | release by the same team |
| BioMistral-7B | BioMistral-7B-TIES (2024-02-18) | release by the same team |
| Meta-Llama-3-8B (2024-04-19, first run) | Llama3-OpenBioLLM-8B (2024-04-29) | medical training of a general model |
| Meta-Llama-3-8B (2024-04-19, first run) | JSL-MedLlama-3-8B-v2.0 (2024-05-25, first run) | medical training of a general model |

BioMistral's model cards name Mistral-7B-Instruct-v0.1 as its starting point;
the DARE and TIES releases merge BioMistral-7B with it. OpenBioLLM and
JSL-MedLlama name Meta-Llama-3-8B.

Left out: MedGemma and other gated models (their terms must be accepted by a
person, and the leaderboard never ran them); JSL-MedLlama-3-8B-v1.0 (no
leaderboard run, so v1.0 to v2.0 cannot be compared); the second Open LLM
Leaderboard (it replaced MMLU with MMLU-Pro, which has no medical subjects of
its own); merges by third parties.

## Control

The leaderboard ran some models more than once: Meta-Llama-3-8B three times and
JSL-MedLlama-3-8B-v2.0 twice. The control is 3 repeats: Meta-Llama-3-8B's first
run against its second and against its third, and JSL-MedLlama's first run
against its second.

A repeat counts as **copied**, not rerun, if all six subject files of both runs
have the same SHA-256. Copied repeats are reported but left out of the control.
If every repeat is copied, the control is reported as unavailable.

## Eligibility and stopping rules

- Each pair must have the same prompt (SHA-256 of the full 5-shot prompt) and
  the same correct answer for every question. If any question differs, the pair
  is dropped and reported as not eligible. No other model is put in its place.
- The leaderboard's own `acc` field is compared with this script's scoring on
  every question. If they disagree on more than 1% of questions in a run, that
  pair is dropped.
- If the control changes more than 1% of answers, it is labelled too noisy and
  question 1 is answered as "not settled".
- This is a single pass. No update, limit, subject or setting is added or
  changed after the answers are read.

## Measures

1. **Primary.** For each update: the negative flip rate (questions the old model
   got right and the new one got wrong, divided by 1,089) with its exact
   (Clopper-Pearson) 95% interval. For the control: the same rate, pooled over
   the repeats that are not copied. An update's rate is **beyond the control** if
   the lower end of its interval is above the upper end of the control's.
2. **Accuracy limit.** No drop of more than 1 point over all 1,089 questions,
   decided by `prediction-diff import`: shown met, shown violated or
   inconclusive, with the number of questions that would settle an inconclusive
   limit.
3. **Subjects.** A 5-point limit for each subject, decided together as
   `prediction-diff import` does for several limits, and the release decision
   (ship only if every limit is shown met) that the tool's version on `main`
   makes at the time of the run.
4. **Group search.** `prediction-diff discover` on the question text (built-in
   TF-IDF embedding, seed 0, defaults, `OMP_NUM_THREADS=1`): groups searched,
   groups testable and groups shown worse.
5. For every update and repeat: answers changed (any letter change), newly wrong,
   newly right, and the scoring disagreements above.

No update is ranked against another.

**Expected.** Medical training changes a model a lot, so most updates should
change far more answers than the control, and the general-to-medical updates
should raise accuracy on average while still turning some right answers wrong.
The two BioMistral releases are merges with the general model, so they may
change fewer answers. If the control's reruns are exact, it will change no
answers.

## What this cannot show

These are exam-style questions answered by picking the most likely letter, not
patient data or free-text answers, and an exam score says nothing about clinical
use. The leaderboard ran each model once (or a few times) on its own hardware,
so the control measures how much its reruns moved, not how much a hospital's own
setup would move. A leaderboard model may also have been updated behind the
same name between runs.
