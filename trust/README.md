# How far to trust Prediction Diff

**When a model update leaves accuracy unchanged, which answers changed anyway?**

Each result below says what was measured, the number, how uncertain it is, what data it was checked on and what it does not show. Every number is read from the result file that produced it by [`check.py`](check.py), which runs with the tests, so this page cannot drift from the results. Machine-readable version: [`report.json`](report.json). The same format is used in all of Kush Rishi's projects: [kushrishi.com/trust](https://kushrishi.com/trust).

| Question | Answer | Checked on |
| --- | --- | --- |
| [In the Banking77 example, is a drop of more than 1 point in overall accuracy ruled out?](#overall-limit) | Criterion met (criterion set afterwards) | Level 2, development data |
| [In the same example, can any of the 77 per-intent limits be confirmed?](#per-intent-limits) | Criterion not met (criterion set afterwards) | Level 2, development data |
| [When a skin-lesion classifier was retrained on twice the data, could the test set show that no patient group got worse?](#skin-lesion-plan) | Criterion not met | Level 3, held-out or reused data |
| [In the same update, is a melanoma accuracy drop of more than 5 points ruled out?](#skin-lesion-melanoma) | Inconclusive | Level 3, held-out or reused data |
| [On melanomas from two other hospitals, is a melanoma accuracy drop of more than 5 points ruled out?](#skin-lesion-melanoma-outside) | Criterion met | Level 4, independent data |
| [Does the skin-lesion classifier find melanomas from other hospitals as often as from its own?](#skin-lesion-other-hospitals) | Criterion not met | Level 4, independent data |
| [Did a version 3 trained on three hospitals pass its change plan on a fourth source?](#skin-lesion-v3) | Criterion not met | Level 4, independent data |
| [Does version 3 tell melanoma from benign lesions apart better than version 1?](#skin-lesion-v3-separation) | Criterion not met (criterion set afterwards) | Level 3, held-out or reused data |
| [Does a stronger image model separate melanoma from benign lesions better on a source no version has seen?](#skin-lesion-v4-separation) | Criterion not met | Level 4, independent data |
| [When Google updated Gemini 1.5 Flash, could 1,000 medical exam questions rule out an accuracy drop of more than 1 point?](#vendor-update-flash) | Criterion not met | Level 4, independent data |
| [In the same update, did answers change much more than accuracy did?](#vendor-update-flips) | Criterion met | Level 4, independent data |
| [On 1,011 other medical questions, did the Gemini 1.5 Flash update lower accuracy by more than 1 point?](#vendor-update-flash-mmlu) | Criterion met | Level 4, independent data |
| [When a model was sent the same medical questions again with no update, did any answers change?](#no-update-control) | Criterion met | Level 4, independent data |
| [When nothing got worse, how often does the group search raise a false alarm?](#false-alarms) | Criterion met (criterion set afterwards) | Level 1, simulated |
| [When one intent really got worse, how often does the search find it?](#detection) | Criterion met (criterion set afterwards) | Level 1, simulated |
| [When the group that got worse is not a column anyone logged, does the similarity search find it?](#discover-hidden-group) | Criterion met (criterion set afterwards) | Level 1, simulated |
| [How does the similarity search rank against Domino, the best-known published slice finder, on the same data?](#group-search-vs-domino) | Reported, no pass mark | Level 1, simulated |
| [How does the release decision rank against NeMo Evaluator's gate, rift-eval and a point-estimate threshold on the same simulated releases?](#update-gate-comparison) | Reported, no pass mark | Level 1, simulated |
| [On fresh scenarios fixed before the run, does the release gate (every limit met at 95%, no correction) rank first against NeMo Evaluator's gate, rift-eval and a threshold gate?](#update-gate-rematch) | Criterion met | Level 1, simulated |
| [On real model updates in tasks outside medicine (HELM Lite), fixed before the run, how does the release decision at its shipped level rank against NeMo Evaluator's gate, rift-eval and a threshold gate?](#helm-lite-gate) | Reported, no pass mark | Level 4, independent data |
| [When an open medical model replaces a general one, or a later release replaces it, how many right answers on 1,011 medical MMLU questions become wrong?](#open-medical-model-updates) | Inconclusive | Level 4, independent data |

**Next check:** Have a team outside this project run it on one of their own model updates and report whether it caught something their usual checks missed.

<a id="overall-limit"></a>

## In the Banking77 example, is a drop of more than 1 point in overall accuracy ruled out?

**Criterion met (criterion set afterwards).** Yes. With 1,969 test cases the largest drop still possible is well under the 1-point limit.

| | |
| --- | --- |
| Number | 0.72 points: largest accuracy drop not ruled out, all cases |
| Uncertainty | 95% interval: −0.72 to 0.72 points (Tango score interval for paired accuracy change, simultaneous over all 78 declared limits) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): Banking77 intent classifier before and after 8-bit quantization, 1,969 test messages; used while building the tool. Plan not fixed in advance. |
| Does not show | One model and one kind of update. Treats test cases as independent. |
| Details | [docs/deployment-comparison.md](../docs/deployment-comparison.md) |

<a id="per-intent-limits"></a>

## In the same example, can any of the 77 per-intent limits be confirmed?

**Criterion not met (criterion set afterwards).** No. With 7 to 37 cases per intent, every per-intent interval still allows a large drop. A point-estimate check would have passed all of them.

| | |
| --- | --- |
| Number | 77: per-intent limits left inconclusive, out of 77 |
| Uncertainty | None given: this is a count of limits, not an estimate |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): the same Banking77 comparison. Plan not fixed in advance. |
| Does not show | Says the test set is too small to tell, not that any intent got worse. |
| Details | [docs/deployment-comparison.md](../docs/deployment-comparison.md) |

<a id="skin-lesion-plan"></a>

## When a skin-lesion classifier was retrained on twice the data, could the test set show that no patient group got worse?

**Criterion not met.** Not for every group. Version 2 was more accurate overall and no group was shown worse, but 9 of 21 group limits could not be settled with 1,493 test lesions, so the update fails a plan that needs all of them shown met.

| | |
| --- | --- |
| Number | 9: group limits left inconclusive, out of 21 |
| Uncertainty | None given: this is a count of limits, not an estimate |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): HAM10000 dermoscopy, 1,493 test lesions kept aside by lesion; versions built here, not a real product. Plan fixed before the result was seen. |
| Does not show | One public dataset from two centres, mostly light skin, no skin-tone labels. Some patients have several lesions, so test cases are not fully independent. |
| Details | [docs/medical-device-update.md](../docs/medical-device-update.md) |

<a id="skin-lesion-melanoma"></a>

## In the same update, is a melanoma accuracy drop of more than 5 points ruled out?

**Inconclusive.** No. Melanoma accuracy stayed at 48.8%, but 27 of 123 answers changed and a drop of up to 12.8 points is still possible. Settling it would take about 693 test melanomas; the whole dataset has 614.

| | |
| --- | --- |
| Number | 12.8 points: largest melanoma accuracy drop not ruled out |
| Uncertainty | 95% interval: −12.8 to 12.8 points (Tango score interval for paired accuracy change, simultaneous over all 21 declared limits) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): the same HAM10000 comparison, 123 test melanomas. Plan fixed before the result was seen. |
| Does not show | Says the test set is too small to tell, not that melanoma got worse. |
| Details | [docs/medical-device-update.md](../docs/medical-device-update.md) |

<a id="skin-lesion-melanoma-outside"></a>

## On melanomas from two other hospitals, is a melanoma accuracy drop of more than 5 points ruled out?

**Criterion met.** Yes. On 966 melanomas from BCN20000 and ISIC 2020, version 2 found 12.5% against version 1's 13.3%, and no drop larger than 3.1 points is left open. Version 2 also did not call more benign lesions melanoma.

| | |
| --- | --- |
| Number | 3.1 points: largest melanoma accuracy drop not ruled out |
| Uncertainty | 95% interval: −3.1 to 1.7 points (Tango score interval for paired accuracy change, simultaneous over the 2 declared limits) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): 966 melanomas and 2,252 benign lesions from BCN20000 and ISIC 2020, after a duplicate screen against HAM10000; versions trained only on HAM10000. Plan fixed before the result was seen. |
| Does not show | The duplicate screen catches near-identical images, not the same lesion photographed twice. Both versions find few of these melanomas, so the limit sits on a low base. |
| Details | [docs/medical-device-update.md#follow-up-melanomas-from-other-hospitals](../docs/medical-device-update.md#follow-up-melanomas-from-other-hospitals) |

<a id="skin-lesion-other-hospitals"></a>

## Does the skin-lesion classifier find melanomas from other hospitals as often as from its own?

**Criterion not met.** No. Version 1 called 13.3% of 966 outside melanomas melanoma, against 48.8% on HAM10000 test lesions, and called most of the rest a mole. The update's change plan set no minimum, so it passed anyway.

| | |
| --- | --- |
| Number | 13.3 %: share of outside melanomas that version 1 called melanoma |
| Uncertainty | 95% interval: 11.2 to 15.6 % (Clopper-Pearson interval, lesions treated as independent) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): the same 966 melanomas from BCN20000 and ISIC 2020. Plan fixed before the result was seen. |
| Does not show | A small demonstration model on frozen MobileNetV2 features, not a clinical tool. |
| Details | [docs/medical-device-update.md#follow-up-melanomas-from-other-hospitals](../docs/medical-device-update.md#follow-up-melanomas-from-other-hospitals) |

<a id="skin-lesion-v3"></a>

## Did a version 3 trained on three hospitals pass its change plan on a fourth source?

**Criterion not met.** No. On 476 melanomas no version had seen, it found 58.0% against version 1's 18.5%, but it called 32.7% of 2,077 benign lesions melanoma against 4.8%, breaking the plan's 5-point limit.

| | |
| --- | --- |
| Number | 67.3 %: benign lesions not called melanoma by version 3 |
| Uncertainty | 95% interval: 65.2 to 69.3 % (Clopper-Pearson interval, lesions treated as independent) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): ISIC 2019 lesions from neither HAM10000 nor BCN20000 (476 melanomas, 2,077 benign) after a duplicate screen. Plan fixed before the result was seen. |
| Does not show | A small demonstration model on frozen MobileNetV2 features, not a clinical tool. Version 3 changed three things at once. |
| Details | [docs/medical-device-update.md#follow-up-2-a-version-3-trained-on-three-hospitals](../docs/medical-device-update.md#follow-up-2-a-version-3-trained-on-three-hospitals) |

<a id="skin-lesion-v3-separation"></a>

## Does version 3 tell melanoma from benign lesions apart better than version 1?

**Criterion not met (criterion set afterwards).** No. Its area under the ROC curve on the new source was 0.680 against version 1's 0.712; it finds more melanomas because it calls melanoma more often.

| | |
| --- | --- |
| Number | 0.680: area under the ROC curve of version 3's melanoma probability, melanoma against benign test lesions |
| Uncertainty | 95% interval: 0.655 to 0.705 (lesion bootstrap, 2,000 draws) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): the same 476 melanomas and 2,077 benign lesions. Plan not fixed in advance. |
| Does not show | Chosen after the plan's result was seen. |
| Details | [docs/medical-device-update.md#follow-up-2-a-version-3-trained-on-three-hospitals](../docs/medical-device-update.md#follow-up-2-a-version-3-trained-on-three-hospitals) |

<a id="skin-lesion-v4-separation"></a>

## Does a stronger image model separate melanoma from benign lesions better on a source no version has seen?

**Criterion not met.** No. On MILK10k (2025), version 4 (ConvNeXt-Small) had a lower ROC area than version 1, 0.727 against 0.758, so its plan did not pass. On the ISIC 2019 test set, which shares sources with the training data, it was higher, 0.815 against 0.741.

| | |
| --- | --- |
| Number | −0.031: ROC area of the melanoma probability, version 4 minus version 1, on 356 melanomas and 1,055 benign lesions |
| Uncertainty | 95% interval: −0.068 to 0.005 (percentile interval from 2,000 paired bootstrap draws, melanoma and benign lesions resampled separately) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): MILK10k dermoscopic images (ISIC Archive, 2025), after a duplicate screen that dropped 427 of 1,839. Plan fixed before the result was seen. |
| Does not show | Frozen ImageNet model with a linear head, not a fine-tuned one. 356 melanomas, fewer than the size estimate assumed. MILK10k's benign lesions were all biopsied. |
| Details | [docs/medical-device-update.md#follow-up-3-a-version-4-with-a-stronger-image-model](../docs/medical-device-update.md#follow-up-3-a-version-4-with-a-stronger-image-model) |

<a id="vendor-update-flash"></a>

## When Google updated Gemini 1.5 Flash, could 1,000 medical exam questions rule out an accuracy drop of more than 1 point?

**Criterion not met.** No. Accuracy on HELM's 1,000 MedQA questions went from 65.6% to 64.4%, and a drop of up to 3.7 points is left open. Settling the 1-point limit at these rates would take about 157,813 questions; MedQA has about 12,700.

| | |
| --- | --- |
| Number | 3.7 points: largest accuracy drop not ruled out, gemini-1.5-flash-001 to -002 |
| Uncertainty | 95% interval: −3.7 to 1.3 points (Tango score interval for paired accuracy change) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): Stanford CRFM's public HELM Lite answers to 1,000 MedQA questions from two vendor snapshots; nothing run or chosen here except the comparison. Plan fixed before the result was seen. |
| Does not show | Exam-style questions, not patient data. Still open on MedQA. On 1,011 other medical questions a second plan found a drop: see vendor-update-flash-mmlu. No tool comparison on this data: the comparable tools found (NeMo Evaluator run comparison, rift-eval, FlipCheck) rerun the models themselves, so they cannot read these saved answers. |
| Details | [docs/vendor-updates-medqa.md](../docs/vendor-updates-medqa.md) |

<a id="vendor-update-flips"></a>

## In the same update, did answers change much more than accuracy did?

**Criterion met.** Yes. Accuracy moved 1.2 points, but 226 of 1,000 answers changed and 88 questions the old snapshot got right were now wrong. In the four other vendor updates checked, 0 to 228 answers changed.

| | |
| --- | --- |
| Number | 8.8 %: share of the 1,000 questions that gemini-1.5-flash-001 got right and -002 got wrong (negative flip rate) |
| Uncertainty | 95% interval: 7.1 to 10.7 % (Clopper-Pearson exact interval, questions treated as independent) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): the same HELM Lite MedQA answers. Plan fixed before the result was seen. |
| Does not show | Reruns with no update changed none of 6,000 answers (no-update-control), but none of those reruns was a Gemini model. No tool comparison on this data: the comparable tools found (NeMo Evaluator run comparison, rift-eval, FlipCheck) rerun the models themselves, so they cannot read these saved answers. |
| Details | [docs/vendor-updates-medqa.md](../docs/vendor-updates-medqa.md) |

<a id="vendor-update-flash-mmlu"></a>

## On 1,011 other medical questions, did the Gemini 1.5 Flash update lower accuracy by more than 1 point?

**Criterion met.** Yes. Under a second plan fixed before download, accuracy on six medical MMLU subjects fell from 82.9% to 73.2%, and 145 right answers became wrong. College biology and professional medicine were shown to break their 5-point limits. Corrected on 24 December 2026: 78 of the 1,089 questions first reported were repeats, and the drop was first given as 8.5 points.

| | |
| --- | --- |
| Number | −9.7 points: accuracy change, gemini-1.5-flash-001 to -002, on medical MMLU questions |
| Uncertainty | 95% interval: −12.4 to −7.1 points (Tango score interval for paired accuracy change) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): HELM's public answers of two Gemini 1.5 Flash snapshots to 1,011 different MMLU questions in six medical subjects. Plan fixed before the result was seen. |
| Does not show | Exam-style questions, not patient data. Why college biology dropped so much is not known. Repeated questions were removed after the result was known, keeping the first copy; with the other copy the drop is 8.9 points. HELM's leaderboard already showed these models' MMLU scores; the plan was fixed before the per-question answers were downloaded, not before the headline scores were public. No tool comparison on this data: the comparable tools found (NeMo Evaluator run comparison, rift-eval, FlipCheck) rerun the models themselves, so they cannot read these saved answers. |
| Details | [docs/vendor-updates-medical.md](../docs/vendor-updates-medical.md) |

<a id="no-update-control"></a>

## When a model was sent the same medical questions again with no update, did any answers change?

**Criterion met.** No. Six reruns stored by MedHELM (three models, MedQA and MedMCQA) changed none of 6,000 answers, while each of five vendor updates turned right answers wrong on 0.8% to 14.3% of the questions. None of the three was a Gemini model, so for the Gemini updates this is indirect evidence that the changed answers came from the update, not from run-to-run noise.

| | |
| --- | --- |
| Number | 0.00 %: share of 6,000 rerun questions answered right the first time and wrong the second (negative flip rate) |
| Uncertainty | 95% interval: 0.00 to 0.06 % (Clopper-Pearson exact interval, answers treated as independent) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): 6 MedHELM reruns of 1,000 questions each; 15 more stored repeats were copies and are excluded. Plan fixed before the result was seen. |
| Does not show | The reruns used other questions and a different deployment from the updates. Three models (GPT-4o, GPT-4o mini, Llama 3.3 70B), two question sets; every stored Gemini repeat was a copy, so no Gemini model was rerun. No tool comparison on this data: the comparable tools found (NeMo Evaluator run comparison, rift-eval, FlipCheck) rerun the models themselves, so they cannot read these saved answers. |
| Details | [docs/vendor-updates-medical.md#the-control-no-answers-changed-without-an-update](../docs/vendor-updates-medical.md#the-control-no-answers-changed-without-an-update) |

<a id="false-alarms"></a>

## When nothing got worse, how often does the group search raise a false alarm?

**Criterion met (criterion set afterwards).** In 1.4% of runs, inside its 5% budget. A rule that flags any group whose accuracy fell by 5 points raised one in every run.

| | |
| --- | --- |
| Number | 1.4 %: share of 1,000 simulated runs with at least one falsely reported group |
| Uncertainty | None given: the simulation error of 1,000 runs is not reported |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): 1,969 real Banking77 messages and baseline predictions, with a simulated candidate model; 197 groups. Plan not fixed in advance. |
| Does not show | The candidate model is simulated. Groups come from five metadata columns derived from the text. |
| Details | [docs/find-regressed-groups.md](../docs/find-regressed-groups.md) |

<a id="detection"></a>

## When one intent really got worse, how often does the search find it?

**Criterion met (criterion set afterwards).** In 80.8% of runs when 40% of its correct answers were broken, against 51.3% for a Bonferroni search at the same error budget.

| | |
| --- | --- |
| Number | 80.8 %: share of 1,000 simulated runs in which the planted 37-case group was found |
| Uncertainty | None given: the simulation error of 1,000 runs is not reported |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): the same simulation with one regression planted in one intent. Plan not fixed in advance. |
| Does not show | Small regressions are often missed: 10.8% found when 20% of correct answers were broken. |
| Details | [docs/find-regressed-groups.md](../docs/find-regressed-groups.md) |

<a id="discover-hidden-group"></a>

## When the group that got worse is not a column anyone logged, does the similarity search find it?

**Criterion met (criterion set afterwards).** Often. When one intent lost 60% of its correct answers and the intent was not logged, the similarity search found it in 74.2% of runs; a search over the columns that were logged found it in 3.6%.

| | |
| --- | --- |
| Number | 74.2 %: share of 500 simulated runs in which the planted intent was found by prediction-diff discover |
| Uncertainty | None given: the simulation error of 500 runs is not reported |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): 1,969 real Banking77 messages and baseline predictions, simulated candidate; false reports in 2.0% of no-change runs. Plan not fixed in advance. |
| Does not show | The candidate model is simulated. The built-in text embedding groups by shared words, not meaning. Found in 45.0% of runs at 40%. Run with the default number of linear algebra threads; with one thread the same runs give slightly different rates. |
| Details | [docs/find-groups-without-metadata.md](../docs/find-groups-without-metadata.md) |

<a id="group-search-vs-domino"></a>

## How does the similarity search rank against Domino, the best-known published slice finder, on the same data?

**Reported, no pass mark.** First among methods that stay quiet when nothing got worse. With one intent at 60% broken, it found the group in 73.2% of runs, against 30.0% for k-means and 4.8% for Domino when each had to pass a held-out check. Without that check, Domino found it in 89.0% but named a group in every run where nothing changed.

| | |
| --- | --- |
| Number | 73.2 %: share of 500 simulated runs in which the planted intent was found, one intent with 60% of correct answers broken |
| Uncertainty | None given: the simulation error of 500 runs (up to about 2 points) is not computed per rate |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): the planted-group benchmark on 1,969 real Banking77 messages, simulated candidate; Domino's own mixture model on the same embedding. Plan fixed before the result was seen. |
| Does not show | One text dataset and the tool's own TF-IDF embedding; Domino was built for images with cross-modal embeddings. Ranked without a stopping rule, it is last of three in three of four conditions. Results shift slightly with the number of linear algebra threads. |
| Details | [docs/group-search-comparison.md](../docs/group-search-comparison.md) |

<a id="update-gate-comparison"></a>

## How does the release decision rank against NeMo Evaluator's gate, rift-eval and a point-estimate threshold on the same simulated releases?

**Reported, no pass mark.** Second of four. It let none of 8,000 harmful releases through, but at these group sizes it also let no harmless release through. NeMo Evaluator's gate let at most 0.75% of harmful releases through and 4.5% of harmless ones, so it ranks first. The threshold gate and rift-eval let 27.3% and 96.6% of harmful releases through in their worst condition.

| | |
| --- | --- |
| Number | 0.0 %: share of harmful simulated releases let through, worst of four harm conditions (2,000 releases each) |
| Uncertainty | None given: the simulation error of 2,000 releases (at most about 1.1 points) is not computed per rate |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): simulated releases of 3,700 cases in ten groups of 50 to 1,000 with a 2-point limit; NeMo Evaluator 0.3.0 and rift-eval 1.0.0 run through their own code. Plan fixed before the result was seen. |
| Does not show | Simulated, disjoint groups; the 2-point limit was too strict for any interval-based gate to pass groups of 50 to 200 cases. Each tool used as documented for this task; other settings are possible. The threshold gate was re-implemented from MLflow and TensorFlow Model Analysis documentation. |
| Details | [docs/update-gate-comparison.md](../docs/update-gate-comparison.md) |

<a id="update-gate-rematch"></a>

## On fresh scenarios fixed before the run, does the release gate (every limit met at 95%, no correction) rank first against NeMo Evaluator's gate, rift-eval and a threshold gate?

**Criterion met.** First of four, narrowly. It let no harmful release through in six harm conditions and passed 19.6% of harmless releases on average. NeMo Evaluator's gate passed 42.5% of harmless releases but let 5.6% of harmful ones through in one condition, just over the 5% line. With groups too small for their limit, the release gate passed no harmless release.

| | |
| --- | --- |
| Number | 19.6 %: share of harmless simulated releases let through, mean of four no-harm conditions (2,000 releases each); no harmful release let through in six harm conditions |
| Uncertainty | None given: the simulation error of 2,000 releases (at most about 1.1 points) is not computed per rate |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): simulated releases in eleven conditions (groups of 20 to 2,000, limits of 2 to 10 points); NeMo Evaluator 0.3.0 and rift-eval 1.0.0 run through their own code. Plan fixed before the result was seen. |
| Does not show | Simulated, disjoint groups; sizes, limits and rates are choices. First by a narrow margin: NeMo's worst wrong-go rate (5.6%) is about one simulation standard error over the 5% line, and it passed more harmless releases. Groups too small for their limit (20 or 50 cases at 10 points) are never cleared. Each tool used as documented for this task; the threshold gate was re-implemented from MLflow and TensorFlow Model Analysis documentation. |
| Details | [docs/update-gate-rematch.md](../docs/update-gate-rematch.md) |

<a id="helm-lite-gate"></a>

## On real model updates in tasks outside medicine (HELM Lite), fixed before the run, how does the release decision at its shipped level rank against NeMo Evaluator's gate, rift-eval and a threshold gate?

**Reported, no pass mark.** First of four, narrowly. It let 22.1% of harmless release checks through against NeMo's 18.8%, with overlapping intervals; neither passed the two harmful populations. NeMo let more through on GPT-4o; Prediction Diff let more through on both Gemini updates.

| | |
| --- | --- |
| Number | 22.1 %: share of harmless release checks let through, pooled over three updates (598 checks) |
| Uncertainty | 95% interval: 19.8 to 24.5 % (bootstrap over release checks within each update, pooled) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): HELM Lite stored answers for three vendor updates (GPT-4o, Gemini 1.5 Pro, Gemini 1.5 Flash): OpenBookQA, GSM8K and seven MATH subjects; LegalBench dropped because its prompts changed. Plan fixed before the result was seen. |
| Does not show | Only 2 of 600 populations were harmful, so harmful releases were barely tested. Narrow: the harmless intervals of the two best gates overlap. Three updates from two vendors; MATH subjects have 30 to 135 questions. |
| Details | [docs/helm-lite-gate-plan.md](../docs/helm-lite-gate-plan.md) |

<a id="open-medical-model-updates"></a>

## When an open medical model replaces a general one, or a later release replaces it, how many right answers on 1,011 medical MMLU questions become wrong?

**Inconclusive.** Between 24 and 119 in five updates (negative flip rate 2.4% to 11.8%), while average accuracy rose by 1.5 to 4.8 points. The planned no-update control changed 1.7% of answers, over the plan's 1% ceiling, because each repeat switched number format, so whether these rates exceed rerun noise is not settled by the plan. Corrected on 24 December 2026, when 78 of the 1,089 questions first reported were found to be repeats.

| | |
| --- | --- |
| Number | 11.8 %: negative flip rate of BioMistral-7B against Mistral-7B-Instruct-v0.1, the largest of five updates |
| Uncertainty | 95% interval: 9.8 to 13.9 % (exact (Clopper-Pearson) interval) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): Open LLM Leaderboard (v1) per-question records for 8 models on 6 medical MMLU subjects; 5 updates and 3 repeats. Plan fixed before the result was seen. |
| Does not show | Exam questions answered by the most likely letter, not patient data. The control repeats changed number format, so plain rerun noise is not measured. Old and new runs of some pairs differ in number format too. |
| Details | [docs/open-medical-models.md](../docs/open-medical-models.md) |

## Evidence levels

Every project uses these five levels. Higher levels are harder to reach.

1. **Simulated:** the right answer was made by a program.
2. **Development data:** real data used while building or tuning the method.
3. **Held-out or reused data:** real data kept aside until the method was fixed, or data an earlier test had already examined.
4. **Independent data:** real data from a different source that no earlier test had examined, kept aside until the method was fixed.
5. **Outside use:** someone else ran it on their own data.
