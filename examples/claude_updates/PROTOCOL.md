# Protocol: two changes of Claude model on medical exam questions, each version rerun as its own control

Fixed on 24 December 2026, before any model was called. `FROZEN.json`, beside this file,
holds the hashes of this protocol, the script and the question file. The script,
[`examples/claude_updates.py`](../claude_updates.py), refuses to run if any of them
changes. The draft was checked by a separate AI review session, which is an internal
check and not outside review; its six required changes are in this version.
Results go in `docs/claude-updates.md` and must report every measure below, whatever
it shows.

## Why

The [medical MMLU study](../../docs/vendor-updates-medical.md) compared answers that
HELM had stored. No Gemini model had been rerun there, so the study had only indirect
evidence that the update, and not chance, changed the answers. The
[open medical model audit](../../docs/open-medical-models.md) was left unsettled because its repeats
were not true repeats. Here every version is asked more than once, in the same
batches as the other version, with requests that differ only in the model name.

The current API no longer accepts a temperature setting, so a model may give different
answers to the same request. Some right answers become wrong with no update at all.
That share has to be measured before any change is put down to an update.

Close earlier work: Xu and Wu (arXiv 2608.17719) asked three GPT versions the same 900
questions 50 times each and found reliable gains and losses together. That study used
one reasoning setting and no medical focus. This one adds Claude models, medical
questions and a comparison against rerunning the old version. It is not the first
study of its kind.

## Questions

1. **Primary.** With the same request and thinking off for both, does replacing Claude
   Haiku 4.5 with Claude Haiku 5.5 turn more right answers wrong than asking Haiku 4.5
   again? This is a change of generation: a new tokenizer and a tenth of the price.
2. The same for Claude Sonnet 5.5 to Claude Sonnet 5.6, a point release, with thinking at
   medium effort for both. This is secondary.
3. Is a drop of more than 1 point in accuracy ruled out, shown, or left open?

## Models and requests

| | Part A | Part B |
| --- | --- | --- |
| Old and new | `claude-haiku-4-5`, `claude-haiku-5-5` | `claude-sonnet-5-5`, `claude-sonnet-5-6` |
| Runs of each version | 3 | 2 |
| Thinking | off | adaptive, effort `medium` set for both |
| Longest reply | 16 tokens | 4,096 tokens |
| Questions | all three sets, 4,458 | MedQA, 1,000 (or 500, see Budget) |

One user message holds a fixed instruction and the question. No system prompt, no
examples. The instruction is: "Answer this multiple-choice question. Reply with only
the letter of the single best option."

Both questions ask what the model change does when nothing else in the request changes,
so each part gives both versions the same settings.

- Part A turns thinking off for both. That is how Haiku 4.5 runs by default, but not
  Haiku 5.5, which thinks unless told not to. The result is about Haiku 5.5 with thinking
  off and replies of at most 16 tokens. It does not say what a user gets by changing only
  the model name, and must not be reported that way. A comparison of defaults would mix
  the new model with added thinking, and could not tell which one moved an answer.
- Sonnet 5.6 cannot run with thinking off, so Part B uses thinking for both. Their
  default effort levels differ, so `medium` is set for both. The levels were recalibrated
  for Sonnet 5.5, so `medium` may not mean the same depth in both versions. Mean output
  tokens are reported beside the result.

Requests go through the Message Batches API. One batch holds whole questions: both
versions and all runs of each. The questions are put in a fixed random order first, so
if the budget ends a part early, what remains is a random subset.

## Data

| Set | Questions | Licence | Source |
| --- | --- | --- | --- |
| MedQA | 1,000, 4 options | MIT | the questions HELM Lite uses |
| Medical MMLU | 1,011, 4 options | MIT | the six subjects of the earlier study |
| MedXpertQA, text | 2,447, 10 options | MIT | the test file at commit 7e7c465 |

MMLU lists 78 questions twice, in clinical knowledge and college medicine. The second
copy is dropped, so 1,089 becomes 1,011. Three MedXpertQA questions that repeat an
earlier question's opening are dropped too. The pilot uses 50 other MedQA questions that are in none
of these sets, and another 50 are set aside in case it has to be repeated.

These are published exam-style questions, not patient records. Question text is sent
to the API but is not published here. The record holds question ids, answer letters and
token counts.

## Scoring

The answer is the option letter that opens the reply, standing alone or followed by
punctuation or a new line. Anything else, including a refusal or a reply cut off by the token limit,
is "no answer" and counts as wrong. The reply must come from the model asked for, by name or by
that name with a snapshot date. No model grades another. A request that fails or
expires is sent again, up to three tries in all. A question still missing any answer is left out for both
versions.

## Measures

For each question, let *a* and *b* be the shares of old and new runs that are right.

1. **Primary, Part A, all questions.** Newly wrong after the update, less newly wrong
   on a rerun. The first is the chance that an old run is right and a new run is wrong,
   *a*(1 − *b*). The second is the chance that one old run is right and a different old run is
   wrong. Both are averaged over all pairs of runs, then over questions. The
   95% interval is the mean plus or minus 1.96 standard errors across questions. The update is
   **beyond rerun** if the lower end is above zero. It is always reported next to the plain
   newly wrong rate and its interval.
2. The same for Part B, reported as secondary with no correction for testing two updates.
3. **Accuracy limit of 1 point.** Mean change in accuracy over all runs, with the same
   kind of interval: met if the lower end is at or above −1 point, violated if the
   upper end is below −1 point, inconclusive otherwise.
4. **What one run each would have said.** The Tango interval that
   `prediction-diff import` uses, applied to every pairing of one old and one new run (9 in Part A, 4 in
   Part B), counting met, violated and inconclusive.
5. Newly right beyond rerun, and any change of letter beyond rerun. For the last, a
   permutation test exchanges run labels within each question (9,999 draws).
6. Reliable losses: questions right in every old run and wrong in every new run, against
   the number expected if run labels were exchanged within each question (an exact
   binomial test). The same for reliable gains. These are secondary.
7. Each question set on its own. This is descriptive.
8. Unreadable, refused and cut-off replies and mean output tokens, by model.

### Replies with no letter

Haiku 5.5 and both Sonnets can decline a question through a safety check that Haiku 4.5
does not have, and any model can reply with something other than a letter. To a user a
missing answer is a lost answer, so it counts as wrong in measure 1. The versions may
differ in this, so the headline always gives three things:

- measure 1 and the plain newly wrong rate, each split into wrong letter and no answer;
- the verdicts of measures 1 and 3 again on the questions where every reply was readable;
- if the two sets of verdicts differ, that fact first, before either verdict.

### What "not beyond rerun" does not mean

For one question, measure 1 estimates p(p − q), where p and q are the old and new chances of a
right answer. A gain on a question the old model got right only sometimes counts against a
loss on one it always got right. In a simulation where the new model broke 2% of questions
that had always been right and fixed the unstable ones, measure 1 was minus 4 points. So
"not beyond rerun" must not be written as "no right answers were lost". The plain newly
wrong rate and measure 6 are reported beside it for this reason.

Measure 1 includes any plain loss of accuracy. A model that is worse on average and a
model that trades old errors for new ones both raise it. Measures 3 and 5 are there to
tell the two apart.

## What the design can detect

Simulated with `python examples/claude_updates.py design --draws 1000`. Each question gets
its own chance of a right answer. The averages are assumptions, not data: 76%, or 93%
in the "easier" rows. Part A assumes 76% on MedQA and MMLU and 30% on MedXpertQA, which has ten
options and is much harder.

| Design | Half-width of measure 1 | Beyond rerun when nothing changed | When accuracy falls 1 point | 2 points | 1-point limit met when nothing changed |
| --- | --- | --- | --- | --- | --- |
| Part A, 4,458 questions, 3 runs | 0.6 points | 2.4% | 39% | 92% | 58% |
| Part B, 1,000 questions, 2 runs | 1.8 points | 1.9% | 13% | 33% | 17% |
| Part B, easier questions | 1.0 points | 2.6% | 38% | 89% | 40% |
| Part B, 500 questions | 2.5 points | 1.5% | 8% | 19% | 10% |
| Part B, 500 easier questions | 1.4 points | 1.8% | 21% | 59% | 21% |

Intervals covered the true value in 94% to 97% of simulations.

Part B cannot be relied on to rule out a loss of 1 point. Even if the two Sonnets were
equally good, it would show the limit met in only 17% to 40% of studies like this one.
"Inconclusive" is therefore the expected answer to question 3 for Part B. It can also miss
a small change, so "not shown" there must not be written as "no change". If Part B runs on
500 questions, all of its results are descriptive only.

## Budget

The cap is US$30 for everything, pilot included. The hard cap is the spend limit of $30
on the study's own Console workspace, with automatic reload off. The script's log is the
second line of defence. It is an estimate made with the prices below, not the bill. Before it
creates a batch it reserves the most that batch can cost, counting one token per byte of
input plus 1,000 and every reply at its longest. It does not send the batch if spent plus reserved money would
pass the cap. Every reservation and actual cost is written to a log first. After a lost
reply, creating a batch is never tried again automatically, because that could pay twice.

Only one run can go on at a time, and only in one folder, so there is one log and one cap.
Before Part A, before Part B and before the summary, the cost shown in the Console is
compared with the log. The study stops if they differ by more than 5% of the log or $0.25,
whichever is larger, until the reason is found.

Batch prices read on 24 December 2026, US dollars per million tokens, input and output:
Haiku 4.5 0.50 and 2.50; Haiku 5.5 0.05 and 0.25; both Sonnets 1.00 and 5.00. They and
the availability of all four models are checked again on the day of each stage. A
changed price or a missing model stops the study until the plan is amended.

## Order and stopping

1. **Pilot:** the 50 pilot questions, once per model, 200 requests. A part stops if
   either of its models gives fewer than 49 readable answers. Part B also stops if either model
   has more than one reply cut off. The pilot reports readability, length and cost. It
   does not report how many answers were right.
2. If the pilot stops a part, the instruction or token limit may be changed once, before any main
   question is asked. The change is recorded here as an amendment, the plan is frozen
   again, and the pilot is repeated on the 50 questions set aside. A second failure ends that part.
3. **Part A.**
4. **Part B size.** The upper end of the pilot's 95% interval for cost per question sets the
   projection. Part B runs on 1,000 questions if that projection, the money already
   spent and one full batch reservation fit in the cap; on 500, as a descriptive result only, if only that fits;
   otherwise it is dropped.
5. No part is extended, repeated or resized after its answers are scored. Accuracy is computed
   only by `summary`, after both parts end.

The study counts as usable if at least 99% of the questions asked have every answer and
at least 99% of replies are readable. If not, the result is still reported, with that
failure stated first. "Not beyond rerun", "inconclusive" and "dropped for cost" are
results.

## Expected

Haiku 5.5 is a new generation, so its answers should change well beyond rerun, and its
accuracy should rise. "Beyond rerun" is close to a foregone conclusion there. The open question is how many right answers are lost on the way.
For the Sonnets, a change beyond rerun is less sure, and the 1-point limit may stay
inconclusive.

## What this cannot show

- Exam scores say nothing about clinical use, and no result here is advice on which
  model to use in care.
- The questions are public and may be in the training data of any of these models, more
  so for the newer ones. MedXpertQA came out in early 2025, about when Haiku 4.5's training
  data ends, so probably only Haiku 5.5 could have seen it. The comparison between versions
  carries that bias.
- Questions are treated as independent. Some share a topic or a source.
- One instruction, one effort level and one week. Another prompt could give another
  answer.
- A model behind a fixed name could still be served differently from day to day. Asking
  both versions in the same batch limits this but does not rule it out.

## Record

The result is published with the answer letters, token counts, the model names and any
snapshot dates the API returned, the batch ids, the cost log and each comparison with the
Console.

## Disclosure

The models are Anthropic's. The API credit came with the author's paid Anthropic plan;
Anthropic had no part in the design or the reporting. AI tools were used to assist with
software development and technical implementation, including code generation, debugging
and refinement.
