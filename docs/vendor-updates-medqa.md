# Five vendor model updates on medical exam questions

Result of [examples/helm_medqa_updates/PROTOCOL.md](../examples/helm_medqa_updates/PROTOCOL.md),
which was fixed on 15 December 2026 before any answer was downloaded. Script:
[`examples/helm_medqa_updates.py`](../examples/helm_medqa_updates.py). Numbers:
[`examples/helm_medqa_updates/result.json`](../examples/helm_medqa_updates/result.json).

Every earlier result in this repository compares versions built here. These five
updates were made by model vendors, and the answers were produced by Stanford
CRFM's HELM Lite runs. Nothing was run or chosen here except the comparison.

## Result

On the 1,000 MedQA questions in HELM Lite (US medical licensing exam style,
4 options), each pair checked on its own:

| Update | Old | New | Change, points (95% interval) | 1-point limit | Answers changed | Newly wrong / newly right | Negative flip rate (exact 95% interval) | Groups shown worse |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-4o-2024-05-13 to gpt-4o-2024-08-06 | 86.1% | 86.9% | +0.8 (−0.5 to +2.1) | met | 50 | 17 / 25 | 1.7% (1.0 to 2.7) | 0 of 3,101 |
| gemini-1.5-pro-001 to gemini-1.5-pro-002 | 69.1% | 77.0% | +7.9 (+5.3 to +10.6) | met | 228 | 54 / 133 | 5.4% (4.1 to 7.0) | 0 of 3,101 |
| gemini-1.5-flash-001 to gemini-1.5-flash-002 | 65.6% | 64.4% | −1.2 (−3.7 to +1.3) | inconclusive | 226 | 88 / 76 | 8.8% (7.1 to 10.7) | 0 of 3,101 |
| claude-2.0 to claude-2.1 | 62.8% | 63.6% | +0.8 (−0.6 to +2.3) | met | 75 | 22 / 30 | 2.2% (1.4 to 3.3) | 0 of 3,101 |
| claude-instant-v1 to claude-instant-1.2 | 54.7% | 54.7% | 0.0 (−0.4 to +0.4) | met | 0 | 0 / 0 | 0.0% (0.0 to 0.4) | 0 of 3,101 |

"Answers changed" counts any change of letter, including a move between two
wrong options. The negative flip rate is the share of all 1,000 questions that
the old snapshot got right and the new one got wrong. "No answer" (output that
is not an option letter) occurred 3 times for gemini-1.5-pro-001, 3 times for
gemini-1.5-flash-001 and once for each Claude Instant name; the newer Gemini
snapshots had none. This script's scoring agreed with HELM's own `exact_match`
on every question of every run.

## What it shows

- Answers move far more than accuracy does. The Gemini 1.5 Flash update
  changed 226 answers and turned 88 right answers wrong (8.8%), while accuracy
  moved by 1.2 points. Even GPT-4o, whose accuracy rose, got 17 questions wrong
  that it had answered correctly before.
- **One update could not be checked against a 1-point limit.** For Gemini 1.5
  Flash the interval leaves open a drop of up to 3.7 points. At the observed
  rates, about 157,813 questions would be needed to show the limit violated;
  MedQA has about 12,700 questions in all. A leaderboard row cannot settle it.
- **The other limits were met, against the plan's expectation.** The protocol
  expected most pairs to be inconclusive. Three updates changed few enough
  answers, or gained enough, that 1,000 questions ruled out a 1-point drop.
- **No group of similar questions was shown worse** in any update (3,101 groups
  searched per update, 5% chance of any false report). With 1,000 questions and
  text-only groups, this is weak evidence that no group got worse.
- **claude-instant-v1 and claude-instant-1.2 gave the same letter on all 1,000
  questions.** HELM called them under different names. The simplest reading is
  that the name claude-instant-v1 pointed to version 1.2 when HELM ran it; this
  is not confirmed. The pair is reported as the plan requires, but it compares
  one model with itself.

## What it cannot show

MedQA questions are exam-style text, not patient data, and an exam score says
nothing about clinical use. HELM ran each model once, so there is no rerun to
show how many answers change with no update at all; some API models are not
fully deterministic at temperature 0, and the changed answers include any such
noise. The runs of the GPT-4o and Gemini pairs were months apart, so a vendor
may also have changed a model behind the same name in between. No pair is
combined with or ranked against another.

## Follow-up

A second study, fixed before its answers were downloaded, checked the same Flash
update on 1,011 medical MMLU questions and found a 9.7-point drop (95% interval
−12.4 to −7.1; published as 8.5 points on 1,089 questions before
[78 repeats were removed](mmlu-repeats-correction.md)). It also found that reruns with no update changed none of 6,000
answers. See [vendor-updates-medical.md](vendor-updates-medical.md).

