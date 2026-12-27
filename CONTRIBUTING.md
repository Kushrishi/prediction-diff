# Contributing

## Report a problem or ask a question

Open an [issue](https://github.com/Kushrishi/prediction-diff/issues/new/choose). Use
"Something broke" for an error or a result that looks wrong, and "I tried it on my own
data" to say how it went on data the project has not seen. Questions are welcome as a
blank issue. Report a security problem privately, as described in [SECURITY.md](SECURITY.md).
Never attach predictions or data you are not allowed to share.

## Support and who decides

Kush Rishi maintains the project and decides which changes are merged.
Issues normally get a first answer within a week. Only the latest release is supported. Changes are recorded in
[CHANGELOG.md](CHANGELOG.md).

## Software changes

Use Python 3.12 and run `uv sync --extra dev`, `uv run ruff check .`,
`uv run ruff format --check .` and `uv run pytest`. Optional numerical modules
are also checked by research CI. Explain the user-visible problem and include
a regression test for changed behavior. Keep the saved-prediction path free of
model-training dependencies.

See the [architecture](docs/architecture.md) before changing shared modules.
Preserve frozen protocols and result records; present a new experiment as a new
design rather than rewriting old evidence. Original software contributions are
covered by the [MIT License](LICENSE); preserve third-party notices and terms.

## Send a real case

An update that broke something is the most useful thing you can send. Open an
[issue](https://github.com/Kushrishi/prediction-diff/issues/new/choose) with:

- the two versions compared, and what got worse;
- how it is measured, and the predictions or the command that makes them;
- how much the answers change on a rerun with no update, if you know;
- the licence of the data and permission to publish the example.

Do not send private, patient or unlicensed data.
