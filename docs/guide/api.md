# API reference

The supported interface is the [command line](cli.md) and the [GitHub Action](action.md). Their inputs, outputs, report files and exit statuses are what later versions keep working, or change with a notice in the [changelog](changelog.md).

The Python modules behind the commands, such as `prediction_diff.import_predictions`, are not a stable API yet. Their functions may change between versions without notice. If you need them from Python, pin an exact commit.

`import prediction_diff` exports three names besides `__version__`: the lineage models used by the earlier attribution study to describe what changed between two training runs. They are documented here because the package exports them; the comparison tool does not use them.

::: prediction_diff.lineage.ArtifactChange

::: prediction_diff.lineage.DiagnosticManifest

::: prediction_diff.lineage.LineageManifest
