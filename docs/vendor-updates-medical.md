# Vendor model updates on medical MMLU questions, against a no-update control

> Correction (24 December 2026): 78 of the 1,089 questions are repeats, listed under two
> subjects, so there are 1,011 different ones. Every verdict below holds. The Gemini 1.5
> Flash drop is 9.7 points (95% interval 7.1 to 12.4), not 8.5. Use the figures in the
> [correction](mmlu-repeats-correction.md); the text below is kept as published.

Result of [examples/helm_medical_updates/PROTOCOL.md](../examples/helm_medical_updates/PROTOCOL.md),
which was fixed on 15 December 2026 before any of these answers were downloaded.
Script: [`examples/helm_medical_updates.py`](../examples/helm_medical_updates.py).
Numbers: [`examples/helm_medical_updates/result.json`](../examples/helm_medical_updates/result.json).
It follows the [MedQA study](vendor-updates-medqa.md), which left two gaps: one
update could not be checked, and there was no rerun to show how many answers
change with no update at all.

## The control: no answers changed without an update

Of 21 stored repeats (7 models sent the same MedQA, MedMCQA and HEAD-QA prompts
in two MedHELM releases), 15 were copies: HELM recorded the same inference time
for every question. The 6 real reruns (GPT-4o 2024-05-13, GPT-4o mini and
Llama 3.3 70B, on MedQA and MedMCQA) changed 0 of 6,000 answers (exact 95%
interval 0% to 0.06%). At temperature 0 with one output token, these models gave
the same letter every time, so in these runs an answer that changes is the
update's doing, not noise.

## The updates

On 1,089 questions from six medical MMLU subjects (anatomy, clinical knowledge,
college biology, college medicine, medical genetics, professional medicine),
each update checked on its own:

| Update | Old | New | Change, points (95% interval) | 1-point limit | Answers changed | Newly wrong / newly right | Negative flip rate (exact 95% interval) | Subject limits met / violated / inconclusive | Groups shown worse / testable |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-4o-2024-05-13 to gpt-4o-2024-08-06 | 91.3% | 91.9% | +0.6 (−0.3 to +1.7) | met | 31 | 10 / 17 | 0.9% (0.4 to 1.7) | 4 / 0 / 2 | 0 of 2 |
| gemini-1.5-pro-001 to gemini-1.5-pro-002 | 86.0% | 90.4% | +4.3 (+2.8 to +6.0) | met | 84 | 15 / 62 | 1.4% (0.8 to 2.3) | 4 / 0 / 2 | 0 of 13 |
| gemini-1.5-flash-001 to gemini-1.5-flash-002 | 82.6% | 74.0% | −8.5 (−11.1 to −6.1) | shown violated | 243 | 148 / 55 | 13.6% (11.6 to 15.8) | 1 / 2 / 3 | 5 of 125 |
| gemini-1.5-pro-preview-0409 to gemini-1.5-pro-001 | 85.6% | 86.0% | +0.5 (−1.6 to +2.5) | inconclusive (2,038 needed) | 138 | 61 / 66 | 5.6% (4.3 to 7.1) | 2 / 0 / 4 | 0 of 34 |
| gemini-1.5-flash-preview-0514 to gemini-1.5-flash-001 | 83.1% | 82.6% | −0.6 (−1.4 to +0.2) | inconclusive (3,376 needed) | 24 | 11 / 5 | 1.0% (0.5 to 1.8) | 2 / 0 / 4 | 1 of 1 |

The 1-point limit is over all 1,089 questions. Subject limits are 5 points each,
decided together. "Testable" groups are groups of similar questions with enough
changed answers to be tested; 3,133 groups were searched per update.
"No answer" (output that is not an option letter) occurred at most once per run.
This script's scoring agreed with HELM's own `exact_match` on every question of
every run, so HELM's published scores show the same accuracies.

### Against the control (primary measure)

Every update's negative flip rate is
above the control's. The lower end of each update's interval (0.4% to 11.6%) is
above the upper end of the control's: 0.18% for GPT-4o (its own 2,000 rerun
answers) and 0.06% for the Gemini updates (all 6,000, since the Gemini 1.5 Pro
repeats were copies).

### Gemini 1.5 Flash 001 to 002

On MedQA this update could not be checked. On
these questions it is shown to break the limit: accuracy fell 8.5 points, and
148 questions the old snapshot answered correctly were now wrong. The drop sits
in two subjects, both shown violated: college biology fell from 92.4% to 61.8%
(interval −41.4 to −21.5 points) and professional medicine from 81.2% to 64.7%
(−25.0 to −8.3). Clinical knowledge fell 4.2 points (inconclusive); anatomy moved less than a point, and college medicine and medical genetics rose. The group search also
found 5 groups of similar questions that got worse.

### Pooled with MedQA (2,089 questions)

| Update | Change, points (95% interval) | 1-point limit | Newly wrong | Negative flip rate |
| --- | --- | --- | --- | --- |
| gpt-4o-2024-05-13 to gpt-4o-2024-08-06 | +0.7 (−0.1 to +1.5) | met | 27 | 1.3% (0.9 to 1.9) |
| gemini-1.5-pro-001 to gemini-1.5-pro-002 | +6.0 (+4.6 to +7.6) | met | 69 | 3.3% (2.6 to 4.2) |
| gemini-1.5-flash-001 to gemini-1.5-flash-002 | −5.0 (−6.8 to −3.2) | shown violated | 236 | 11.3% (10.0 to 12.7) |

## What it shows

- A changed answer is the update's doing. Reruns with no update changed
  none of 6,000 answers, so the 24 to 243 changed answers per update are not
  run-to-run noise.
- An inconclusive check was hiding a real drop. The Flash update could not
  be judged on 1,000 MedQA questions. Checked on 1,089 different medical
  questions under a fixed plan, it lost 8.5 points, concentrated in two
  subjects. A single overall benchmark score would not show where.
- Gains can still break answers. Gemini 1.5 Pro 002 gained 4.3 points but
  got 15 questions wrong that 001 had right.
- Two of five limits stay open. The preview-to-release changes would need
  2,038 and 3,376 questions; these six subjects hold 1,089.

## What it cannot show

These are exam-style questions, not patient data, and an exam score says nothing
about clinical use. The control reruns are other question sets, other models in
part, and a different deployment (Stanford Health Care's), so they show that
these models answered deterministically there, not that the MMLU runs were. Why
Flash 002 lost so much on college biology is not known; the answers are what
HELM recorded, and every answer was a valid letter. The update runs were months
apart, so a vendor may have changed a model behind the same name in between.

## Review note (15 December 2026)

Added after an independent review; the result above is unchanged.

- The six reruns in the control are GPT-4o 2024-05-13, GPT-4o mini and
  Llama 3.3 70B. Every stored Gemini repeat was a copy, so no Gemini model was
  rerun. The control includes the old GPT-4o snapshot itself (on other
  questions, through another deployment); for the four Gemini updates it is
  indirect evidence only, so "a changed answer is the update's doing" is a
  reasonable reading, not a shown result, for those updates.
- "An inconclusive check was hiding a real drop" should read: the same update,
  checked on 1,089 different medical questions, lost 8.5 points. The MedQA
  limit itself is still open (−3.7 to +1.3 points); MMLU does not settle it.
- HELM's public leaderboard already listed these models' MMLU and MedQA scores
  before either plan was fixed. The plans were fixed before the per-question
  answers were downloaded, so they guard the per-question analysis, not
  knowledge of the headline accuracies.
