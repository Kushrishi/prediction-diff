# Prediction Diff

Prediction Diff compares two releases of a classifier case by case, from saved predictions. It lists every answer that changed, says whether each change fixed or caused an error, checks the accuracy limits you declare with confidence intervals, and finds groups of cases that got worse. It runs offline and needs no model, GPU or server.

This guide covers the software. The studies behind it, their protocols and dated results are in the [research records](research.md).

| Page | What it covers |
|---|---|
| [Install](install.md) | One command, Python 3.12 to 3.14 |
| [Quick start](quickstart.md) | The demo and a CI gate in three commands |
| [Tutorial](tutorial.md) | The demo, its report, the group search, the gate and your own files, step by step |
| [Command line](cli.md) | Every command, option and exit status |
| [GitHub Action](action.md) | Inputs, outputs and an example workflow |
| [API reference](api.md) | The supported interface, and the few Python names the package exports |
| [Research records](research.md) | Results, method write-ups and the trust report |
| [Changelog](changelog.md) | What changed in each version |

You can also [try it in the browser](https://kushrishi.com/examples/prediction-diff/) with nothing to install; the same Python code runs inside the page and your files are not uploaded.
