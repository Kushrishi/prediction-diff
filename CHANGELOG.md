# Changelog

Changes to the `prediction-diff` package and command line. Study records, protocols and
results are kept in `experiments/`, `research/` and `docs/` and are not listed here.

## Unreleased

### Added

- `prediction-diff outcomes` reads a plain table of labels with the columns `id`, `expected`,
  `old` and `new`, so a first comparison no longer needs a hand-written policy file. `id`, `old`
  and `new` also work as short names in a pass or fail table.

### Changed

- A column named `expected` now always holds the right label. Before, `outcomes` read it as one
  more release.

## 0.1.2 (28 December 2026)

The HTML report has a new look. The comparison is the same as in 0.1.1: every number, limit
result, JSON field and exit code stays the same.

### Changed

- The report opens with a short summary in plain words: how accuracy moved, whether the limits
  were met, how many answers became wrong or were fixed, and when there are too few cases to
  be sure.
- The detailed statistics are folded under a "Statistics" heading. None is removed.
- The report uses the same type and colours as the sample on the website, follows the reader's
  light or dark setting and fits a phone. It still needs no network and loads no outside files.
- New errors are coloured in the candidate column of the case table.
- The package description and the README opening are in plainer words.

## 0.1.1 (27 December 2026)

A documentation release. The installed code is the same as in 0.1.0, so every command,
number and exit code stays the same.

### Changed

- The package page has the current README: a shorter introduction, a new first picture and
  the results as one table. The full results are in `docs/results.md`.
- README links and pictures point at the main branch instead of a release tag.
- The browser version clears an old result when a new file is chosen, locks the files while a
  comparison runs, and says so when a pass still has limits with too few cases to decide.

## 0.1.0 (25 December 2026)

The first published release.

### Added

- `prediction-diff demo` runs the normal comparison on a bundled example (a copy of
  `examples/slice_finder` with its provenance and licence notes), so a plain install can be
  tried without any files. It writes the inputs and the report into `prediction-diff-demo/`
  and takes `--json` and `--force`. It changes nothing in the comparison.
- A user guide in `docs/guide/` (install, quick start, tutorial, command line, GitHub
  Action, API reference, research records), built with MkDocs. The tests run the
  tutorial's commands and check that the page shows what they print, and that the command
  line and action pages list every option, input and output.
- A release check on every pull request: build the wheel and source archive, check their
  metadata, install the wheel in a clean environment on Linux and Windows with Python 3.12
  and 3.14, and run the demo from outside the source tree. The guide is built there too.
- `python -m prediction_diff` runs the command.
- Support for Python 3.14.

### Fixed

- Each command's `--help` and usage errors name it `prediction-diff COMMAND` also when it
  is started with `python -m` on Python 3.14, which otherwise names the module.

### Changed

- `prediction-diff demo` now shows its verdict under the `violation` gate, as the browser demo
  and the GitHub Action do, so all three say "blocked" for the bundled example. The demo still
  exits 0.
- With no gate set, a limit shown violated now reads "limit violated (no gate set, so exit status
  stays 0)" instead of "not blocked". Exit codes are unchanged.
- The installed package now holds only the comparison tool. The study code from the
  earlier attribution experiments (`exp007` to `exp009`, training, inference and their
  data files) stays in the repository but is left out of the wheel; a test checks that no
  command imports it.
- The source archive holds only the package source, licence, README, changelog and
  citation file.

## 0.0.1 (not published)

The version recorded in the repository before any release. Main changes by month:

### December 2026

- `--fail-on-regression release`: pass a release only when each limit's own 95% interval
  shows it met, with its rematch against NeMo Evaluator, rift-eval and a threshold gate.
- Plan review: the report says when no limit sets a minimum accuracy.
- `prediction-diff` package and command names; the old `model_forensics` import and
  `mrf-*` commands still work with a notice.
- `discover`: search for groups of similar inputs that got worse, without metadata,
  with Tarone's correction for the search.
- `outcomes`: turn pass or fail results into the comparison inputs.
- `slices`: search logged metadata for groups that got worse; Markdown summary and a
  GitHub Action.
- Browser version that runs the same comparison without installing anything.
- Every run writes `trust-report.json`.
- Comparison with a rerun of the baseline under another random seed.
- Simultaneous confidence intervals for every declared limit, with each limit reported as
  met, violated or inconclusive.
- Exact Clopper-Pearson intervals for flip rates, exact McNemar test, backward trust and
  error compatibility.

### October and November 2026

- Import saved predictions and a policy file into a self-contained HTML report that lists
  every changed prediction.
- Keep the source files with their SHA-256 hashes and rebuild every result from them when
  a report is reopened.
- Report every candidate repair that restores the declared behaviour.
- Reject inputs where the two releases do not cover the same cases, and non-finite values.
- MIT licence for original code.

### August and September 2026

- Research code for the attribution experiments that led to the tool.
