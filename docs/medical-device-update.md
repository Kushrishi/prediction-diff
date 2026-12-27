# A skin-lesion classifier update, checked group by group

A medical AI product is cleared, then retrained on more data. Before the new
version ships, can its maker show that no patient group got worse? This study
runs that check on a public dermatology dataset, with every rule fixed before
any test result was seen ([protocol](../examples/skin_lesion_update/PROTOCOL.md),
merged in #128).

Version 2 was more accurate overall and no group was shown to
be worse. But under the plan fixed in advance it would not ship, because for 9 of
the 21 groups the test set was too small to show it was not worse. Melanoma is
the clearest case: accuracy was the same in both versions, yet 27 of 123 answers
changed, and ruling out a 5-point drop would take about 693 test melanomas. The
whole dataset has 614.

A follow-up test on 15 December 2026, planned in advance, used 966
melanomas from two other hospitals and ruled out a 5-point melanoma drop. It
also showed that both versions find only about 1 in 8 of those melanomas. See
[Follow-up: melanomas from other hospitals](#follow-up-melanomas-from-other-hospitals).

## Why this matters

The US FDA's guidance on predetermined change control plans (PCCPs) for
AI-enabled device software, issued 4 December 2024, lets a maker agree a planned
change in advance, such as retraining on new data. The plan has to fix the test
data, acceptance criteria and statistical tests before the change, and the
guidance asks whether identifiable subgroups are adequately represented. A
typical acceptance check compares observed accuracy against a limit. That passes
a small group whenever its observed accuracy looks fine, even when the group is
far too small to tell. Prediction Diff passes a limit only when its interval
shows the limit is met, and says how many more cases would settle the rest.

This is a demonstration of the method on public data. No product, maker or
regulator is involved.

## Setup

- Data: HAM10000 (Tschandl, Rosendahl and Kittler, *Scientific Data* 5,
  180161, 2018; CC BY-NC 4.0), 10,015 dermoscopic images of 7,470 lesions in 7
  diagnoses. Split by lesion: 4,482 for training, 1,495 for tuning, 1,493 for
  testing, one image per test lesion.
- Model: frozen MobileNetV2 features (ONNX Model Zoo, pinned by hash) with a
  logistic regression output layer, saved as one ONNX file per version.
- Version 1 (the cleared product): trained on half of the training lesions.
  Version 2 (the planned update): trained on all of them. Rerun: version
  1's recipe on the other half, to show how many answers change from the training
  sample alone.
- Acceptance: 21 limits on the largest acceptable accuracy drop: 1 point
  overall, 5 points in each group by sex, age band, body site, how the diagnosis
  was confirmed and true diagnosis. Simultaneous 95% intervals across all 21.

Tuning picked C = 0.01 for all three versions, the smallest value in the fixed
grid. The grid was not widened after the fact.

## Results

| Measure | Version 1 | Version 2 |
| --- | --- | --- |
| Accuracy, 1,493 test lesions | 80.8% | 82.3% |
| Change (95% interval) | | +1.5 points (+0.1 to +2.9) |
| Answers that became right | | 67 |
| Answers that became wrong | | 45 |

The rerun, which only swapped the training sample, made 94 answers wrong that
version 1 had right and changed 15.5% of all answers. The update changed 9.1%. So
the update churned less than a retrain on different data of the same size.

Acceptance limits: 12 shown met, 0 shown violated, 9 inconclusive. The plan
needs all 21 shown met, so version 2 does not pass.

| Group | Test lesions | Version 1 | Version 2 | Largest drop not ruled out | Result | Lesions needed |
| --- | --- | --- | --- | --- | --- | --- |
| All test lesions | 1,493 | 80.8% | 82.3% | 0.7 | met | |
| Melanoma | 123 | 48.8% | 48.8% | 12.8 | inconclusive | about 693 |
| Basal cell carcinoma | 66 | 60.6% | 62.1% | 14.6 | inconclusive | about 283 |
| Actinic keratosis or intraepithelial carcinoma | 45 | 31.1% | 40.0% | 9.6 | inconclusive | about 62 |
| Benign keratosis | 146 | 48.6% | 52.7% | 8.0 | inconclusive | about 236 |
| Dermatofibroma | 14 | 14.3% | 35.7% | 26.8 | inconclusive | about 35 |
| Vascular lesion | 19 | 47.4% | 57.9% | 25.6 | inconclusive | about 56 |
| Age under 30 | 78 | 80.8% | 82.1% | 13.5 | inconclusive | about 312 |
| Arms and hands | 168 | 78.0% | 79.2% | 6.9 | inconclusive | about 256 |
| Other or unknown body site | 46 | 89.1% | 87.0% | 20.1 | inconclusive | about 551 |

The other 11 groups (both sexes, ages 30 and over, head and neck, trunk, legs and
feet, both confirmation types, melanocytic nevus) were shown met. Every row is in
[result.json](../examples/skin_lesion_update/result.json). "Lesions needed" is a
planning estimate: the group size at which the interval would settle if the
observed rates held.

### Melanoma

Both versions got 60 of 123 melanomas right, but not the same 60:
11 became wrong (9 of them now called a mole), 11 became right, and 5 moved from
one wrong answer to another. The unchanged score hides that 27 of 123 melanoma
answers (22%) changed, and 123 lesions cannot rule out a drop of almost 13 points.

### Cancer referral (secondary)

Among the 234 test lesions that were cancers or
precancers (melanoma, basal cell carcinoma, actinic keratosis or intraepithelial
carcinoma), version 2 flagged 61.5% as one of those three, against 59.0%: 20 newly
caught, 14 newly missed. A drop of up to 2.4 points is not ruled out, so the
2-point limit is inconclusive; about 287 such lesions would settle it.

### Group searches (secondary)

Searching 106 groups and pairs of groups from the
metadata, and 4,616 groups of similar-looking lesions built from the image
features, found none that lost accuracy beyond chance (5% chance of any false
report). Most groups were too small to test: 52 and 38 were testable.

## Follow-up: melanomas from other hospitals

HAM10000 has too few melanomas to settle the melanoma limit, so a second test
asked the same question on images that neither version had seen. The plan was
merged before any prediction was made on them
([protocol](../examples/skin_lesion_external/PROTOCOL.md), #133). Same three ONNX
files, nothing retrained.

- Data: BCN20000 (Hospital Clínic de Barcelona, from the ISIC 2019 training
  set) and ISIC 2020, one image per lesion. Selected: 1,105 melanoma lesions and
  2,711 benign ones (every BCN20000 nevus, benign keratosis, dermatofibroma and
  vascular lesion, and 1,000 random benign ISIC 2020 lesions). Both are CC BY-NC.
  No image or lesion ID is committed.
- Duplicate screen: 598 selected images were within 4 bits of a HAM10000
  image (592) or a kept BCN20000 image (6) on a 64-bit difference hash, and were
  dropped. That left 966 melanomas (443 BCN20000, 523 ISIC 2020) and 2,252 benign
  lesions. The hash is coarse (a 9 by 8 thumbnail), so many of the dropped images
  probably only look alike, for example because of the dark round edge that many
  dermoscopes leave. The screen cost cases. An extra run without it, which the
  plan did not include, is reported below.
- Acceptance: two limits, each a drop of at most 5 points, with simultaneous
  95% intervals (97.5% each). On melanomas, a pass is predicting melanoma. On
  benign lesions, a pass is not predicting melanoma, so version 2 could not pass
  by calling more lesions melanoma.

Both limits were shown met, so version 2 passes this plan.

| Limit | Lesions | Version 1 | Version 2 | Change (simultaneous interval) | Result |
| --- | --- | --- | --- | --- | --- |
| Melanoma called melanoma | 966 | 13.3% | 12.5% | −0.7 points (−3.1 to +1.7) | met |
| Benign not called melanoma | 2,252 | 96.0% | 96.4% | +0.5 points (−0.4 to +1.4) | met |

The bigger finding is how few melanomas either version finds here. On
HAM10000 test lesions, both versions called 48.8% of melanomas melanoma. On these
966 from other hospitals, version 1 found 128 (13.3%, 95% interval 11.2% to
15.6%) and version 2 found 121 (12.5%). Version 1 called 646 of them (67%) a
mole (melanocytic nevus). Both versions lose most of their melanoma accuracy on
images from other cameras and hospitals. The plan only limited the change between
versions, so it passed an update to a model that misses most melanomas from other
hospitals. A plan that also set a minimum accuracy on outside data would have
failed both versions. Prediction Diff supports that kind of limit
(`minimum_accuracy`), but this plan did not set one.

Other measures fixed in the plan:

| Measure | Result |
| --- | --- |
| Melanoma answers that changed | 199 of 966 (20.6%; 22% on HAM10000) |
| Melanoma, BCN20000 only | 17.2% to 16.0%, −1.1 points (95% interval −4.6 to +2.3) |
| Melanoma, ISIC 2020 only | 9.9% to 9.6%, −0.4 points (−3.0 to +2.2) |
| Melanoma change, resampling patients instead of lesions | 95% interval −2.8 to +1.3 (−2.8 to +1.4 treating lesions as independent) |
| Rerun against version 1, melanoma | −2.1 points (95% interval −4.6 to +0.4) |
| Rerun against version 1, benign not called melanoma | +1.6 points (95% interval +0.6 to +2.5) |

The rerun, which only swapped the training sample, moved melanoma accuracy more
than the update did. Not in the plan: without the HAM10000 screen (1,077
melanomas and 2,658 benign lesions), both limits are still shown met, with
melanoma at −0.7 points (−3.0 to +1.5).

### Limits of this follow-up

The screen only catches near-identical images; the
same lesion photographed twice, or one patient in both HAM10000 and ISIC 2020,
would get through. BCN20000 has no patient IDs. Both sets are mostly light skin,
without skin-tone labels. The two versions are small demonstration models, not
clinical tools. Aggregates are in
[result.json](../examples/skin_lesion_external/result.json).

## Follow-up 2: a version 3 trained on three hospitals

The outside test left one obvious next step: train on more than one hospital.
Version 3 kept the same frozen backbone and changed three things: it was trained
on HAM10000, BCN20000 and the ISIC 2020 images (16,596 images, all already used,
so development data now), with shades-of-grey colour correction and colour
jitter. Its plan was fixed before it was trained and before any version saw the
test images ([protocol](../examples/skin_lesion_v3/PROTOCOL.md), merged in #146).
The test source is new to every version: ISIC 2019 lesions from neither
HAM10000 nor BCN20000 (Memorial Sloan Kettering and the older ISIC Archive).
After a duplicate screen that dropped 332 images, it held 476 melanomas and 2,077
benign lesions.

Version 3 did not pass its plan. Of the three conditions, it met two:

| Condition | Version 1 | Version 3 | Result |
| --- | --- | --- | --- |
| Finds more melanomas | 18.5% (88 of 476) | 58.0% (276 of 476) | Shown: +39.5 points, 95% interval +34.4 to +44.5 |
| At least 40% of melanomas found | | 58.0% (53.4 to 62.5) | Met |
| Benign lesions not called melanoma, no more than 5 points lower | 95.2% | 67.3% (65.2 to 69.3) | Shown violated: 27.9 points lower |

Version 3 found three times as many melanomas, but it also called one in three
benign lesions melanoma, against one in twenty for version 1. Version 2 behaved
like version 1 (18.9% and 95.6%). The gain held in every group by sex, age band
and body site, and in both sources (`MSK` 12.5% to 79.3%; untagged 22.3% to
44.5%).

**Post hoc check** (not part of the plan;
[script](../examples/skin_lesion_v3_posthoc.py),
[numbers](../examples/skin_lesion_v3/posthoc.json)): does version 3 separate
melanoma from benign lesions better, or does it only say melanoma more often?
Ranked by melanoma probability, version 1's area under the ROC curve was 0.712
(lesion bootstrap 0.687 to 0.738) and version 3's 0.680 (0.655 to 0.705); the
difference, −0.062 to −0.002, favours version 1. With a cut-off set on the tuning
set so that 95% of benign tuning lesions were not called melanoma, version 3
still called 30.2% of the test's benign lesions melanoma and found 54.8% of its
melanomas. Version 3 learned to say melanoma more often, likely because its
training data held twice the share of melanomas; it did not learn to tell them
apart better on this source.

This is the outcome the plan exists for. Judged on melanomas found, the measure
the outside test made look worst, version 3 is a large improvement. The plan's
benign limit, set in advance, shows that the improvement is a moved threshold
and that the update should not ship. Fixing that needs a model that separates
the classes better, not more melanoma calls; the frozen 2018-era backbone is a
likely limit.

### Limits of this follow-up

The test images are older and less well documented than BCN20000; untagged
images may include repeat photos of one lesion that the hash missed. Version 3
changed three things at once, so the study cannot say which caused what. The
post hoc check was chosen after the result was seen.

## Follow-up 3: a version 4 with a stronger image model

Version 3 showed that the plan needed a model that separates melanoma from benign
lesions better, not one that calls melanoma more often. Version 4 swapped the
2018 MobileNetV2 for a frozen ConvNeXt-Small (2022, ImageNet weights from the
ONNX Model Zoo) with a new linear head, trained on version 3's images. Its
melanoma cut-off was set on the tuning set before the test so that it clears as
many benign lesions as version 1 (96.3% there). The plan was fixed before any
test image was scored ([protocol](../examples/skin_lesion_v4/PROTOCOL.md),
merged in #152; [numbers](../examples/skin_lesion_v4/result.json)), with the ROC
area against version 1 as the primary measure. The test source is MILK10k, an
ISIC set released in 2025 that no version had seen, with mostly
biopsy-confirmed diagnoses. The duplicate screen dropped 427 of its 1,839
dermoscopic images as matches to images used before, leaving 356 melanomas and
1,055 benign lesions.

Version 4 did not pass its plan, and it did not separate the classes better.

| Measure | Version 1 | Version 4 | Result |
| --- | --- | --- | --- |
| ROC area, melanoma against benign (primary) | 0.758 (0.728 to 0.787) | 0.727 (0.695 to 0.757) | Not shown: difference −0.031, 95% interval −0.068 to +0.005 |
| Finds more melanomas | 32.9% (117 of 356) | 37.9% (135 of 356) | Not shown: +5.1 points, −1.5 to +11.6 |
| At least 40% of melanomas found | | 37.9% (32.9 to 43.2) | Inconclusive, below 40% as observed |
| Benign lesions not called melanoma, no more than 5 points lower | 93.6% | 89.5% (87.5 to 91.3) | Inconclusive: 1.3 to 7.0 points lower |

Version 3 separated no better either (0.758), and its interval against version 4
favours version 3 (−0.062 to −0.002). Version 2 had the highest area (0.776).
The pre-set cut-off did its job: version 4 cleared 89.5% of benign lesions,
against 81.0% for version 3, whose threshold was not fixed this way. Of the
melanomas version 4 missed, it called 50 basal cell carcinoma, against 7 for
version 1.

**Secondary test**, which the plan reports but which does not decide it: the
ISIC 2019 challenge test set. There the screen dropped 1,308 of 4,677 images,
1,248 of them as matches to images used before, which shows how much that set
shares with the training sources. On the 998 melanomas and 2,371 benign lesions
left, version 4 did separate better (0.815 against 0.741, difference +0.052 to
+0.096) and found 48.6% of melanomas against 28.4%, while clearing 92.0% of
benign lesions against 93.1%; every limit there was met. Version 3 was as good
(0.825).

Read together: training on more hospitals, with either backbone, helps on images
like the training sources and does not carry over to a new 2025 source. A
stronger frozen ImageNet model did not change that. The likely next lever is a
model that learns dermoscopy features (fine-tuning, or a model pretrained on
skin images), which this cloud setup cannot train.

### Limits of this follow-up

MILK10k's benign lesions were biopsied, so they are harder than a clinic's, and
its screen dropped a quarter of the images as matches, so what is left may differ
from the full set. The study changed the image model and dropped colour jitter at
once. The test had 356 melanomas, fewer than the about 450 the size estimate
assumed, so it had less power than planned.

## What this shows and does not show

- It shows that a plan with per-group limits needs per-group sample sizes to
  match. Rare diagnoses decide the test set size, not the overall count.
- It does not show that version 2 is worse for any group. Nothing was shown worse.
- One public dataset from two centres, mostly light skin, with no skin-tone
  labels: it says nothing about groups the data does not record.
- Version 1 and 2 were built here, not taken from a real product. Some patients
  have several lesions, which the dataset does not identify, so test cases are not
  fully independent.
- None of these models finds melanomas well on a hospital source it has not seen.
  Two pre-set attempts to fix that failed in a row: version 3 (more hospitals) and
  version 4 (a stronger frozen image model). This is now a stated limit, and no
  third attempt is planned. It will be reopened only if both turn up: a model
  pretrained on dermoscopy with clear licensing, and a labelled source that no
  version has seen. The demonstration of how an update would be checked does not
  depend on it.

## Reproduce

Needs the HAM10000 images (Zenodo record 7895907), Python 3.12+, and NumPy,
scikit-learn, onnx, onnxruntime and Pillow 12.3.0. Run here with scikit-learn
1.10.0, onnxruntime 1.30.0 and NumPy 2.5.5 on a 4-core x86-64 Linux container.

```bash
python examples/skin_lesion_update.py IMAGES HAM10000_metadata.csv mobilenetv2-12.onnx OUT --stage develop
python examples/skin_lesion_update.py IMAGES HAM10000_metadata.csv mobilenetv2-12.onnx OUT --stage test
prediction-diff import OUT/policy.json OUT/predictions.csv OUT/report
prediction-diff slices OUT/policy.json OUT/predictions.csv OUT/metadata.csv --json OUT/slices.json
prediction-diff outcomes OUT/referral.csv OUT/referral --max-drop 0.02 --reference reference
prediction-diff import OUT/referral/policy.json OUT/referral/predictions.csv OUT/referral/report
prediction-diff discover OUT/policy.json OUT/predictions.csv --embeddings OUT/embeddings.csv --json OUT/discover.json
python examples/skin_lesion_summary.py OUT examples/skin_lesion_update/result.json
```

The version 2 file (`OUT/candidate.onnx`, SHA-256 `5a90d5aa...05a1`) is also
the model in FrameParity's dermoscopy check.
