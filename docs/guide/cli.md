# Command line

```text
prediction-diff [-h] [-V] COMMAND [ARGS...]
```

`python -m prediction_diff` is the same program. `prediction-diff COMMAND --help` shows each command's options.

| Command | What it does |
|---|---|
| `import` | Compare a candidate release with the baseline on saved predictions and write the HTML report |
| `slices` | Find groups of cases, named by metadata, where the candidate lost accuracy |
| `discover` | Find groups of similar inputs where the candidate lost accuracy, without metadata |
| `outcomes` | Turn one table, a row per case, into the policy and predictions files |
| `demo` | Run `import` on a bundled example; needs no files |

| Option | Effect |
|---|---|
| `-h`, `--help` | Show the commands |
| `-V`, `--version` | Show the version |

## import

```text
prediction-diff import POLICY PREDICTIONS OUTPUT [--fail-on-regression [GATE]] [--json] [--markdown FILE] [--force]
```

`POLICY` is a JSON file with `cases` (each `case_id` with its `expected` label), `slices` (named groups of case IDs with their limits) and `declared_changes`. `PREDICTIONS` is a CSV with `release_id`, `case_id` and `observed` columns; `baseline` and `candidate` are the two releases compared, and any other release ID is treated as a proposed repair. `OUTPUT` is a new folder for the report. The full format is in [Import your own predictions](https://github.com/Kushrishi/prediction-diff/blob/main/docs/import-predictions.md).

| Option | Effect |
|---|---|
| `--fail-on-regression [GATE]` | Exit 1 when the gate fails; a bare `--fail-on-regression` means `violation` |
| `--json` | Print the full result as JSON instead of the short summary |
| `--markdown FILE` | Also write a short Markdown summary, for example for a pull request comment |
| `--force` | Replace `OUTPUT` if it holds an earlier report; any other folder is left alone |

`--fail-on GATE` is the older spelling of `--fail-on-regression GATE` and still works.

### Gates

| Gate | Exit 1 when |
|---|---|
| `never` (no `--fail-on-regression`) | Never |
| `policy` | Any limit fails on observed accuracy |
| `violation` | Any limit is shown violated by its simultaneous confidence interval |
| `unproven` | Any limit is not shown met (violated or inconclusive) |
| `release` | The release is not shown to meet every limit, each judged by its own 95% interval |

The report is written before the gate is applied, and repairs never change it.

## slices

```text
prediction-diff slices POLICY PREDICTIONS METADATA [options]
```

`METADATA` is a CSV with a `case_id` column and any other columns you log per case. Every value of every column, numeric columns cut into bins, and pairs of conditions define the groups searched. The Markdown table of groups that got worse is printed on standard output. [Method and benchmark](https://github.com/Kushrishi/prediction-diff/blob/main/docs/find-regressed-groups.md).

| Option | Effect |
|---|---|
| `--candidate RELEASE` | Release to compare with the baseline (default `candidate`) |
| `--alpha A` | Chance of any false report across the whole search (default 0.05) |
| `--min-support N` | Smallest group to test, in cases (default 20) |
| `--max-depth {1,2}` | Combine up to this many conditions per group (default 2) |
| `--numeric-bins N` | Bins for each numeric column (default 4) |
| `--json FILE` | Write the full result as JSON to this file |
| `--markdown FILE` | Write the Markdown summary to this file |
| `--fail-on-regression` | Exit 1 when any group is shown to have lost accuracy |

## discover

```text
prediction-diff discover POLICY PREDICTIONS (--texts FILE | --embeddings FILE) [options]
```

Groups the test inputs by similarity and runs the same test on every group. Needs the `discover` extra (NumPy). [Method and benchmark](https://github.com/Kushrishi/prediction-diff/blob/main/docs/find-groups-without-metadata.md).

| Option | Effect |
|---|---|
| `--texts FILE` | CSV (`case_id,text`) or JSON of input texts |
| `--embeddings FILE` | CSV of `case_id` plus embedding columns, for images, audio or anything else |
| `--describe-texts FILE` | Texts used to describe groups found from embeddings |
| `--candidate RELEASE` | Release to compare with the baseline (default `candidate`) |
| `--alpha A` | Chance of any false report across the whole search (default 0.05) |
| `--min-size N` | Smallest group to test, in cases (default 15) |
| `--seed N` | Random seed for the clustering (default 0) |
| `--json FILE` | Write the full result as JSON to this file |
| `--markdown FILE` | Write the Markdown summary to this file |
| `--fail-on-regression` | Exit 1 when any group is shown to have lost accuracy |

## outcomes

```text
prediction-diff outcomes OUTCOMES OUTPUT [options]
```

`OUTCOMES` is a CSV with one row per case. With labels, its columns are `id`, `expected`, `old` and `new`. Without labels, it has `case_id`, `baseline`, `candidate` and optionally more release columns, each holding pass or fail (or a numeric grade with `--pass-at`). Writes `policy.json` and `predictions.csv` into the new folder `OUTPUT`, ready for the commands above, with accuracy read as pass rate when there is no `expected` column. `id`, `old` and `new` are short for `case_id`, `baseline` and `candidate`. [Guide and example](https://github.com/Kushrishi/prediction-diff/blob/main/docs/pass-fail-outcomes.md).

| Option | Effect |
|---|---|
| `--pass-at X` | Numeric grades: a case passes when its value is at least `X` |
| `--max-drop X` | Largest acceptable drop in accuracy or pass rate over all cases, as a fraction (default 0) |
| `--reference COLUMN` | A column that is a rerun of the baseline, used as the noise reference |
| `--describe TEXT` | One line describing the change, kept in the policy |
| `--force` | Write into `OUTPUT` even if it exists, replacing the two files |

## demo

```text
prediction-diff demo [FOLDER] [--json] [--force]
```

Writes the bundled example (a copy of [`examples/slice_finder`](https://github.com/Kushrishi/prediction-diff/tree/main/examples/slice_finder) with its provenance and licence notes) to `FOLDER/inputs`, runs `import` on it into `FOLDER/report` and prints the usual summary. It adds nothing to the comparison. See the [tutorial](tutorial.md).

| Option | Effect |
|---|---|
| `FOLDER` | Where to write (default `prediction-diff-demo`) |
| `--json` | Print the full result as JSON, with the inputs folder, instead of the summary |
| `--force` | Replace `FOLDER` if it holds an earlier demo; any other folder is left alone |

## Exit status

| Status | Meaning |
|---|---|
| 0 | Success. Without a gate, a failed limit still exits 0; read the summary or the report |
| 1 | The requested gate failed (`--fail-on-regression`), or `discover` could not find NumPy |
| 2 | Usage error, unknown command or an input problem; nothing is written |

Input errors are one line on standard error that names the file, for example:

```text
prediction-diff import: error: report: already exists; add --force to replace it
```

The older `mrf-import`, `mrf-slices`, `mrf-discover` and `mrf-outcomes` commands still run the same code, with a notice, and will be removed in a later release.
