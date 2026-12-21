# Install

Prediction Diff needs Python 3.12, 3.13 or 3.14 on Linux, macOS or Windows. It is not on PyPI yet, so install it from GitHub:

```bash
python -m pip install "prediction-diff @ git+https://github.com/Kushrishi/prediction-diff"
prediction-diff --version
```

That installs the `prediction-diff` command and its two dependencies, pydantic and PyYAML. Nothing else is needed for the demo, the comparison, the group search on metadata or the pass or fail converter. `python -m prediction_diff` is the same program, which helps when the scripts folder is not on your `PATH`.

## Optional extras

| Extra | Adds | Needed for |
|---|---|---|
| `discover` | NumPy | `prediction-diff discover`, the group search without metadata |
| `dev` | pytest, ruff, NumPy | Working on the code |
| `docs` | MkDocs Material, mkdocstrings | Building this guide |
| `research` | PyTorch, Transformers and related packages | The earlier attribution study in `research/` and `experiments/` |

Add extras in brackets, for example `"prediction-diff[discover] @ git+https://github.com/Kushrishi/prediction-diff"`.

## From a clone

The examples, the study scripts and the tests live in the repository:

```bash
git clone https://github.com/Kushrishi/prediction-diff
cd prediction-diff
python -m pip install -e ".[dev]"
pytest
```

With [uv](https://docs.astral.sh/uv/), `uv sync --extra dev` and `uv run pytest` do the same from the lock file.

## Build this guide

```bash
python -m pip install -e ".[docs]"
mkdocs serve
```

The guide is not published anywhere yet; `mkdocs serve` shows it at `http://127.0.0.1:8000`.
