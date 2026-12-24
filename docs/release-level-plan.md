# Plan: a release decision at its stated level, tested on held-out HELM questions

> Correction (24 December 2026): five of the held-out subjects hold 26 questions listed
> twice. With each counted once, the change still passes all three rules and the order is
> the same: 10.5% of harmless checks ship against 13.9% for NeMo Evaluator's gate. See the
> [correction](mmlu-repeats-correction.md); the text below is kept as published.

## Plan

Fixed on 18 December 2026, before any held-out answer was downloaded, after the
[real-data gate comparison](helm-gate-comparison.md) ranked Prediction Diff's
release decision last of four: it shipped 0.5% of harmless updates.

### The change, and why it is not a tuning

The release decision ships when every limit's interval shows it met. It uses
the two-sided 95% Tango interval and reads only its lower end, so each limit is
tested at 2.5%, one-sided. Its stated guarantee is a 5% chance of shipping a
release that breaks any limit (intersection-union test, Berger 1982), which needs
each limit tested at 5%, one-sided. The change is to use the two-sided 90%
interval (5% one-sided) in the release decision only. Statements about single
limits keep their simultaneous intervals. No other value was tried, and none will be.

Expected effect, stated now: modest. With about 545 questions a 1-point overall
limit is still hard to show met, so the decision may still ship few harmless
updates. A pass means "less over-blocking at the stated level", not "solved".

### Held-out data

The same five HELM MMLU updates (identical prompts, `examples/helm_medical_updates.py`)
on MMLU's 51 other subjects, which no analysis here has used. Each release check
draws 6 of the 51 subjects (seed 20261219, 200 subject draws per update); the
check's population is all questions of those 6 subjects, and the gates decide on
half of each subject's questions (5 half-samples per subject draw). Limits as
before: 1 point overall, 5 points per subject. A population is harmful if, on
all its questions, a limit is broken.

### Methods compared

`release` at 95% (current), `release` at 90% (the change), and the other three
gates of the comparison (NeMo Evaluator 0.3.0 gate, rift-eval 1.0.0, threshold).

### Pass rules

The 90% decision replaces the 95% one only if all three hold:

1. **More harmless updates ship:** on harmless populations, its go rate minus the
   current one, with a 95% bootstrap interval over subject draws, is above zero.
2. **Safe on held-out data:** its go rate on harmful populations, pooled, is at
   most 5%.
3. **Safe in simulation:** rerun on the 11 conditions of the
   [rematch](update-gate-rematch.md) (seed 20261217), its worst go rate on a
   harmful condition is at most 5%.

All five gates are also ranked on the held-out data with the rematch's rule, and
the rank is reported whether or not the change passes.

### Limits known in advance

Five updates from two vendors. Non-medical MMLU subjects are a different domain
from the one the gate was compared on; that is what makes them held out. Subject
draws share questions, so the bootstrap is over draws within each update and the
five updates are reported one by one as well. If no held-out population is
harmful, rule 2 cannot be checked on real data and rests on rule 3 alone, which
is reported as such.

### Implementation (fixed with the plan)

Script: [`examples/release_level_test.py`](../examples/release_level_test.py).
A held-out subject whose prompts or answer keys differ between the two runs of an
update, or that HELM's loader cannot read (for example a question with two keyed
answers), is left out for that update and listed. Rule 1's interval pools the
harmless checks of all five updates (10,000 bootstrap resamples, seed 20261219).

## Result

Run on 18 December 2026 (`docs/assets/release-level-test.json`). The same four
subjects were unreadable for every update (a question with two keyed answers):
elementary mathematics, high school macroeconomics, international law and
sociology, so 47 held-out subjects were used. Of 1,000 release checks, 269 were
harmful on their full population and 731 harmless.

**The change passes all three rules.**

| Gate | Go rate, harmless checks | Go rate, harmful checks | Rank |
| --- | --- | --- | --- |
| NeMo Evaluator 0.3.0 gate | 13.7% | 0% | 1 |
| Prediction Diff `release`, 90% (the change) | 10.6% | 0% | 2 |
| Prediction Diff `release`, 95% (current) | 3.0% | 0% | 3 |
| Threshold | 89.0% | 11.5% | 4 |
| rift-eval 1.0.0 | 99.7% | 58.4% | 5 |

1. More harmless updates ship: +7.6 points (95% interval 6.5 to 8.7).
2. Safe on held-out data: 0 of 269 harmful checks shipped, in any half-sample.
3. Safe in simulation: on the rematch's 7 harmful conditions, the 90% decision
   shipped none of 2,000 releases in each.

Among the four gates, the changed decision ranks **second**, behind NeMo
Evaluator's gate. Unlike the medical half-samples, these held-out checks include
harm near the limits, and the threshold and rift-eval shipped 11.5% and 58.4% of
it. Over-blocking remains: about nine in ten harmless checks still do not ship,
because half of six subjects (a few hundred questions) rarely shows a 1-point
limit met.
