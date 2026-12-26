# Results

The example results in full, as listed in the README until 26 December 2026. The README keeps the short version. Every result with its limits is also in the [trust report](../trust/README.md).

## Main result

Model vendors replace dated snapshots of their language models. Under plans fixed before any answer was downloaded, Prediction Diff compared five such updates on HELM's public answers to medical exam questions ([MedQA result](vendor-updates-medqa.md), [medical MMLU result](vendor-updates-medical.md)).

- Gemini 1.5 Flash 001 to 002 moved MedQA accuracy from 65.6% to 64.4%, yet 226 of 1,000 answers changed and 88 right answers became wrong. A drop of up to 3.7 points could not be ruled out.
- On 1,011 medical MMLU questions the same update lost 9.7 points (95% interval 7.1 to 12.4), against a 1-point limit. This was published as 8.5 points on 1,089 questions, before 78 repeated questions were found ([correction, 24 December 2026](mmlu-repeats-correction.md)).
- Six stored reruns with no update (GPT-4o, GPT-4o mini and Llama 3.3, on other medical questions) changed none of 6,000 answers. No Gemini model was rerun, so for the Gemini updates this is indirect evidence that the changes came from the update.
- HELM's overall scores were public before the plans; the answer-by-answer comparison was not.

## A smaller example

A Banking77 intent classifier (77 customer-support intents) was quantized from 32-bit floats to 8-bit integers. On 1,969 test cases:

- Accuracy was unchanged: 1,734 correct for both versions (88.07%).
- 8 predictions changed: 3 fixed an error, 3 introduced an error, 2 moved between two wrong labels. The report lists all eight.
- Negative flip rate 0.15% (3 of 1,969; exact 95% interval 0.03% to 0.44%): the share of cases the old version got right and the new one gets wrong, as defined by Yan et al. ([CVPR 2021](https://doi.org/10.1109/CVPR46437.2021.01407)). The report also gives backward trust and error compatibility (Srivastava et al., [KDD 2020](https://doi.org/10.1145/3394486.3403379)); see [metrics](metrics.md).
- The overall limit is shown met: a drop of more than 1 point is ruled out (simultaneous interval −0.72 to +0.72 points).
- None of the 77 per-intent limits can be confirmed. With 7 to 37 cases per intent, every per-intent interval still allows a drop of 23 points or more. A point-estimate check would have passed all of them.

That last point is why the tool exists. Common validation tools pass a slice when its observed accuracy meets the limit, even when the slice is too small to tell ([comparison](comparison.md)). In a head-to-head on 12,000 simulated releases, its decision never let an update that broke a group through, while rift-eval and a point-estimate threshold let up to 97% and 27% through. NeMo Evaluator's gate, which also uses intervals, ranked first, because it let slightly more harmless updates through ([head-to-head](update-gate-comparison.md)). Against the same three gates, the `release` decision then ranked first of four, narrowly, on fresh simulated scenarios ([rematch](update-gate-rematch.md)); last of four on HELM medical half-samples, shipping 0.5% of harmless updates against NeMo's 21.1% ([real data](helm-gate-comparison.md)); second of four on 47 held-out MMLU subjects after moving to its stated 5% level, 10.5% against 13.9% ([plan](release-level-plan.md)); and first of four, narrowly, on HELM Lite, 22.1% against 18.8% with overlapping intervals and NeMo ahead on GPT-4o ([result](helm-lite-gate-plan.md)). Only 2 of HELM Lite's 600 checks were harmful, so the real-data tests mostly measure harmless updates.

Banking77 text: PolyAI, Casanueva et al. (2020), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Screenshot provenance](deployment-comparison.md#published-report-capture).

## Medical example: a skin-lesion classifier update

A skin-lesion classifier (HAM10000 dermoscopy images) was retrained on twice the data. Every rule was fixed before testing ([protocol](../examples/skin_lesion_update/PROTOCOL.md)). On 1,493 test lesions:

- Version 2 was more accurate: 80.8% to 82.3% (+1.5 points, 95% interval +0.1 to +2.9), and no group was shown to be worse.
- It would still fail the plan. Of 21 group limits, 12 were shown met and 9 could not be settled with this test set.
- Melanoma accuracy did not move (48.8%), yet 27 of 123 melanoma answers changed. Ruling out a 5-point drop would take about 693 test melanomas; the whole dataset has 614.

- A second test on 966 melanomas from two other hospitals ([protocol](../examples/skin_lesion_external/PROTOCOL.md)) ruled out a 5-point drop, so version 2 passes that plan. It also showed that both versions find only about 1 in 8 of those melanomas (13.3% and 12.5%), against 48.8% on HAM10000. The plan limited only the change between versions, so it passed an update to a model that misses most melanomas from other hospitals.

- Two retrained versions then failed their plans, each fixed in advance and tested on a source no version had seen. Version 3, trained on three hospitals ([protocol](../examples/skin_lesion_v3/PROTOCOL.md)), found 58.0% of 476 melanomas against version 1's 18.5%, but called 32.7% of benign lesions melanoma against 4.8%, and it did not separate the two better (ROC area 0.680 against 0.712, post hoc). Version 4, with a stronger image model, ConvNeXt-Small ([protocol](../examples/skin_lesion_v4/PROTOCOL.md)), separated them no better on MILK10k, a 2025 source with 356 melanomas (0.727 against 0.758), though it did better on the ISIC 2019 test set, which shares sources with the training data (0.815 against 0.741). Poor melanoma detection on new sources is now a stated limit, to be revisited only if a dermoscopy-pretrained model with clear licensing and an unseen labelled source both become available.

Since then, the report also reviews the plan: it notes when no limit sets a minimum accuracy and names weak groups without one ([how to set limits](medical-change-plans.md)).

Details: [docs/medical-device-update.md](medical-device-update.md).

## Outside example: five vendor model updates on medical exam questions

Model vendors replace dated snapshots of their models. Using Stanford CRFM's public HELM Lite answers to 1,000 MedQA questions, five such updates were compared under a plan fixed before any answer was downloaded ([protocol](../examples/helm_medqa_updates/PROTOCOL.md)). Nothing was run here except the comparison.

- Gemini 1.5 Flash (001 to 002) could not be checked against a 1-point limit. Accuracy went from 65.6% to 64.4%, and a drop of up to 3.7 points is left open. Settling it would take about 157,813 questions; MedQA has about 12,700.
- Answers moved far more than accuracy. The same update changed 226 answers and turned 88 right answers wrong. GPT-4o (2024-05-13 to 2024-08-06) gained 0.8 points but got 17 questions wrong that it had answered correctly.
- The other four 1-point limits were met, though claude-instant-v1 and claude-instant-1.2 gave the same letter on all 1,000 questions, so that pair likely compares one model with itself. Details: [docs/vendor-updates-medqa.md](vendor-updates-medqa.md).
- A second plan checked the same Flash update on 1,011 different medical questions from MMLU, fixed in advance ([protocol](../examples/helm_medical_updates/PROTOCOL.md)). There it lost 9.7 points (95% interval −12.4 to −7.1; [corrected](mmlu-repeats-correction.md) from 8.5), mostly in college biology and professional medicine; on MedQA the 1-point limit stays open. As a control, six MedHELM reruns of GPT-4o, GPT-4o mini and Llama 3.3 with no update changed none of 6,000 answers. No Gemini model was rerun, so for the Gemini updates this is indirect evidence that the changed answers came from the update. HELM's leaderboard already showed these headline accuracies; what is new here is the per-question comparison under a fixed limit. Details: [docs/vendor-updates-medical.md](vendor-updates-medical.md).

## Research study

A separate study asked whether model-based attribution (Grad-Dot, TracIn) finds the cause of a planted label-swap regression better than simple baselines on two constructed Banking77 benchmarks. It did not: label overlap and lexical similarity ranked the true cause first in both, while the model-based methods did so in only one. [Technical report](../research/M4_TECHNICAL_REPORT.md) · [Reproduce](../research/REPRODUCE_M4.md) · [Research guide](../research/README.md)
