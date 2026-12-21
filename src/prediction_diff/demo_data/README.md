# Demo inputs: a digits classifier retrained after a cleaning step

These files are a copy of `examples/slice_finder/` in the Prediction Diff repository,
made by `examples/slice_finder.py`. `prediction-diff demo` writes them out and compares
the two releases. A test checks that the copy matches the example.

The story: a data-cleaning step added before retraining drops "near-blank" training
images whose total ink is below a threshold. The threshold was set too high, so two
thirds of the training images, the fainter ones, were dropped. Both releases are a
logistic regression on scikit-learn's bundled digits data; `provenance.json` records the
split, the threshold and the library versions.

- `policy.json`: the 899 test images with their true digit, one limit (overall accuracy
  may drop at most 2 points) and the declared change.
- `predictions.csv`: each release's predicted digit for each test image.
- `metadata.csv`: true digit, total ink and drawn width per test image, for
  `prediction-diff slices`.

Digit images: E. Alpaydin and C. Kaynak (1998), Optical Recognition of Handwritten
Digits, UCI Machine Learning Repository, https://doi.org/10.24432/C50P49, licensed
under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The files here hold only
case identifiers, labels, predictions and three numbers derived from each image, not the
images themselves.
