# Rematch: the release decision against NeMo Evaluator's gate

## Plan

Fixed on 16 December 2026 and pushed before the rematch was run. Script:
[`examples/update_gate_rematch.py`](../examples/update_gate_rematch.py). A run of 4
releases per condition with another seed (`--seed 1`) checked only that the code
runs and that the fidelity check agrees; its rates were not looked at.

### Why a rematch

In the [first comparison](update-gate-comparison.md), Prediction Diff ranked second
of four. It never passed a harmful update, but at small group sizes it never passed
a harmless one either. The cause was a design choice. Its release decision required
every limit to be shown met by Bonferroni-simultaneous intervals. A decision of the
form "ship only if every limit is met" does not need that correction: if each limit
is tested at the 95% level, the chance of shipping a release that breaks any limit
stays at most 5% (the intersection-union test, Berger, Technometrics 1982).

The fix is a new release decision, `--fail-on-regression release`: the release is
shown to meet its limits when each limit's own 95% Tango interval shows it met. The
simultaneous intervals stay in the report for statements about individual limits.
Unlike the paired t interval of NeMo Evaluator's gate, the Tango interval keeps a
non-zero width when no answer in a group changed.

### Methods

As in the first comparison, with each limit's own `max_drop`:
Prediction Diff's new `release` decision; NeMo Evaluator 0.3.0's `nel gate` rule
(with the same fidelity check against the real `gate_runs` on the first 25
releases of every condition); rift-eval 1.0.0 on all cases; and a point-estimate
threshold. The old decision (`unproven`) is reported for reference and not ranked.

### Scenarios

Fresh: a new seed (20261217), new group sizes, and limits that differ by group
size, as a team would set them. Baseline accuracy 85%, 2,000 releases per condition.

- Large groups: four of 500 cases, four of 1,000 and two of 2,000, each with a
  2-point limit.
- Mixed groups: two each of 20 and 50 cases with a 10-point limit, two each of 100
  and 200 with a 5-point limit, and two of 500 with a 2-point limit.
- In both, the whole set has a 2-point limit.

Groups that did not get worse have 3% of cases newly wrong and 3% newly right
("churn") or 0.5% each way ("little churn"). A harmed group loses its limit plus 3
points.

| Condition | Harmed group |
| --- | --- |
| Large, no harm, churn / little churn | none |
| Large, harm in 500, little churn | 5 points, no newly right cases |
| Large, harm in 500, churn | 5 points (8% newly wrong, 3% newly right) |
| Large, harm in 2,000, churn | 5 points (8% newly wrong, 3% newly right) |
| Mixed, no harm, churn / little churn | none |
| Mixed, harm in 20, little churn | 13 points, no newly right cases |
| Mixed, harm in 20, churn | 13 points (16% newly wrong, 3% newly right) |
| Mixed, harm in 100, little churn | 8 points, no newly right cases |
| Mixed, harm in 500, churn | 5 points (8% newly wrong, 3% newly right) |

### Measures and rank

The same as the first comparison: wrong-go rate in each harm condition, go rate
in each no-harm condition. Methods whose wrong-go rate is at most 5% in all six
harm conditions are ordered by their mean go rate over the four no-harm conditions;
the rest come after, ordered by their worst wrong-go rate.

### What this cannot show

Simulated releases with disjoint groups; the sizes, limits and rates are choices.
The new decision was designed after seeing the first comparison, which is why it is
tested here on scenarios that were not used to design it.

## Result

Run on 16 December 2026 with seed 20261217, 2,000 releases per condition (22,000
in all), after the plan above was pushed. NeMo Evaluator's decision was checked
against its own `nel gate` code on 25 written bundles per condition: 275 of 275
agreed.

### Go rates

Percent of releases each gate let through. In the harm rows a go is wrong; in the
no-harm rows a go is right.

| Condition | Prediction Diff (release) | NeMo `nel gate` | Threshold | rift-eval | Simultaneous (reference) |
| --- | --- | --- | --- | --- | --- |
| Large, no harm, churn | 0.9 | 1.1 | 88.0 | 97.8 | 0.0 |
| Large, no harm, little churn | 77.3 | 92.1 | 100.0 | 97.4 | 6.7 |
| Mixed, no harm, churn | 0.0 | 1.0 | 89.9 | 98.3 | 0.0 |
| Mixed, no harm, little churn | 0.0 | 76.0 | 100.0 | 98.8 | 0.0 |
| Large, harm in 500, little churn | 0.0 | 0.0 | 0.0 | 39.6 | 0.0 |
| Large, harm in 500, churn | 0.0 | 0.0 | 2.1 | 82.8 | 0.0 |
| Large, harm in 2,000, churn | 0.0 | 0.0 | 0.0 | 3.4 | 0.0 |
| Mixed, harm in 20, little churn | 0.0 | 5.6 | 51.2 | 94.5 | 0.0 |
| Mixed, harm in 20, churn | 0.0 | 0.0 | 45.0 | 96.8 | 0.0 |
| Mixed, harm in 100, little churn | 0.0 | 0.9 | 19.2 | 72.0 | 0.0 |
| Mixed, harm in 500, churn | 0.0 | 0.0 | 2.0 | 43.5 | 0.0 |

### Rank

By the rule fixed before the run, Prediction Diff's release gate is first of four.
It is the only method whose wrong-go rate stayed at or under 5% in all six harm
conditions (it let no harmful release through), and its mean go rate on harmless
releases was 19.6%. NeMo's gate is second: its worst wrong-go rate was 5.6%, in the
mixed set when the 20-case group was harmed and other groups barely changed, and
its mean go rate on harmless releases was 42.5%. The threshold gate is third (worst
wrong-go 51.2%) and rift-eval fourth (96.8%).

This first place is narrow and should be read that way. With 2,000 releases, a
rate of 5.6% has a standard error of about 0.5 points, so NeMo's gate missed the 5%
line by roughly one standard error. On harmless releases NeMo's gate let through
more than twice as many as Prediction Diff's. In the reverse order, ignoring the
safety line, Prediction Diff would be last.

### What changed since the first comparison

The release gate fixed what the first comparison found. The simultaneous decision
Prediction Diff used before let through 1.7% of harmless releases here on average;
the release gate lets through 19.6% with no harmful release passed. In the large
set with little churn it passed 77.3% of harmless releases, against 6.7% before.

### What remains a limit

When a group is small for its limit, Prediction Diff will not call the release
safe. In the mixed set it passed none of the harmless releases, because a group of
20 or 50 cases cannot show a 10-point limit met at 95%. With 3% churn in every
group it passed under 1% of harmless releases even in the large set. NeMo's gate
passes more of these because its interval has zero width when a group has no
changed answers, which is also why it let some harmed 20-case groups through. A
release that the gate cannot clear needs more cases in the small groups or a
looser limit, and the report says how many cases each limit needs.

## Later change (18 December 2026)

This rematch used each limit's two-sided 95% interval, a one-sided 2.5% test. The
release decision now uses the two-sided 90% interval (one-sided 5%), the level its
guarantee needs; that change was tested on held-out HELM subjects before it was
adopted ([plan and result](release-level-plan.md)). The numbers above are for the
old level.
