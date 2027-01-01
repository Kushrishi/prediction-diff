# Pass or fail outcomes: search, graded answers, anything with a yes or no

Prediction Diff started with classifiers, where each case has an expected label.
Many systems have no label but still get a yes or no per case: did the right
document come back in the top ten, did the grader accept the chatbot's answer,
did the generated code pass its test. The question is the same. Which cases went
from pass to fail, which went the other way, and did some group lose more than
chance explains?

`prediction-diff outcomes` converts one table of outcomes into the inputs every other tool
reads. In their reports, "accuracy" then means pass rate.

## Run it

One row per case, one column per version:

```csv
case_id,baseline,candidate
q-001,pass,pass
q-002,pass,fail
q-003,fail,pass
```

Values can be pass/fail, 1/0, true/false, yes/no, correct/incorrect or hit/miss.
For numeric grades or scores, say where passing starts with `--pass-at`: a 1 to 5
rubric grade with `--pass-at 4`, or a reciprocal rank with `--pass-at 0.1` for
"in the top ten".

```bash
prediction-diff outcomes outcomes.csv inputs                 # writes inputs/policy.json and inputs/predictions.csv
prediction-diff import inputs/policy.json inputs/predictions.csv report --fail-on-regression violation
prediction-diff slices inputs/policy.json inputs/predictions.csv metadata.csv
prediction-diff discover inputs/policy.json inputs/predictions.csv --texts queries.csv
```

`--max-drop 0.01` sets the largest acceptable pass-rate drop over all cases (the
default is 0). An extra column that is a rerun of the baseline, for systems that
are not deterministic, is named with `--reference` and gives the run-to-run
flip rate to compare against.

## If you do have labels

Add an `expected` column with the right label, and the same command reads the other
columns as labels:

```csv
id,expected,old,new
m1,refund,refund,refund
m2,refund,refund,card_lost
```

`id`, `old` and `new` are short for `case_id`, `baseline` and `candidate`, in either kind
of table. Labels must match exactly, so `1` and `1.0` are different. "Accuracy" keeps its
usual meaning. Example: [`examples/label_table/`](../examples/label_table/table.csv).

## Worked example: two changes to a search engine

[`examples/search_outcomes.py`](../examples/search_outcomes.py) builds a small
search engine over SciFact (Wadden et al., EMNLP 2020; CC BY-NC 2.0): 5,183
paper abstracts and 1,109 scientific claims, each with the abstracts it cites. A
claim is a **hit** when a cited abstract is in the top 10. The baseline is BM25
over the title and abstract. Two candidate changes:

| | Stemming added | Index title and first 3 sentences only |
| --- | --- | --- |
| Hits | 80.7% to 83.0% | 80.7% to 70.1% |
| Change (95% interval) | +2.25 points (+0.83 to +3.78) | -10.64 points (-12.84 to -8.61) |
| Pass to fail | 21 | 136 |
| Fail to pass | 46 | 18 |
| Groups by metadata shown worse | none of 66 | 43 of 66 |
| Groups of similar claims shown worse | none of 3,283 | 20 of 3,283 |

**Stemming** is a clear gain, and the 21 claims it lost do not cluster: no
group by claim length, numbers, acronyms, number of cited abstracts or split,
and no group of similar claims, lost more than chance explains. That is the
answer a reviewer wants before shipping it: the losses look scattered rather
than concentrated in one kind of query. It does not prove there is no such
group; with 21 losses, only a fairly concentrated one would be found.

**The smaller index** loses hits almost everywhere, so most metadata groups are
shown worse; that only restates the overall drop. The useful part is where it
is worst. The similar-claims search finds groups that fell 30 to 35 points, for
example claims about DNA replication intermediates and about vitamin B12 and
homocysteine. Reading them shows why: SciFact has sets of near-identical claims
about the same paper ("B12 deficiency increases homocysteine", "... decreases
homocysteine"), and when that paper's key sentence comes after its third
sentence, every claim about it fails together. The 136 lost claims cite 95
distinct abstracts. Near-duplicates also mean these cases are not independent,
so those groups' intervals are too narrow; treat them as where to look, not as
precise sizes.

The metadata columns were fixed before either change was run. Results, with
claim texts left out (they are CC BY-NC), are in
[`docs/assets/search-example/`](assets/search-example/). To reproduce:

```bash
pip install numpy nltk
python examples/search_outcomes.py run --change stemming      # or --change short-index
prediction-diff outcomes run/outcomes.csv run/inputs
prediction-diff import run/inputs/policy.json run/inputs/predictions.csv run/report
prediction-diff slices run/inputs/policy.json run/inputs/predictions.csv run/metadata.csv
prediction-diff discover run/inputs/policy.json run/inputs/predictions.csv --texts run/texts.csv
```

## What it does not do

- It compares outcomes you supply. It does not run the search engine or the
  grader, and it cannot tell whether the grader itself is right.
- Pass or fail throws away degree: a document that moved from rank 1 to rank 9
  still counts as a hit. Use `--pass-at` on the score you care about, or compare
  two thresholds.
- Cases are treated as independent. Repeated or near-identical queries make
  intervals too narrow, as in the example above.
