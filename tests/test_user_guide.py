"""The user guide in docs/guide must match what the package really does.

* The tutorial runs: files shown with a title are written, every command block runs in
  order in an empty folder, and each prints exactly the text block that follows it.
* The demo output on the quick-start page matches ``prediction-diff demo``.
* The command line page names every command and every option each command accepts.
* The GitHub Action page lists every input and output of action.yml.
* The API page documents every name in ``prediction_diff.__all__``.
* Every guide page is in the mkdocs.yml navigation.
"""

from __future__ import annotations

import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import prediction_diff
from prediction_diff import cli

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "guide"
FENCE = re.compile(r'^```(\w+)(?: title="([^"]+)")?\n(.*?)^```$', re.DOTALL | re.MULTILINE)
EXIT_NOTE = re.compile(r"\s+# exit status (\d+)$")


def _blocks(page: str) -> list[tuple[str, str | None, str]]:
    return FENCE.findall((GUIDE / page).read_text(encoding="utf-8"))


def _commands(script: str) -> list[tuple[list[str], int]]:
    """Split a bash block into commands, with the exit status its comment declares."""
    commands = []
    for line in script.replace("\\\n", " ").splitlines():
        if not line.strip():
            continue
        note = EXIT_NOTE.search(line)
        status = int(note.group(1)) if note else 0
        words = shlex.split(EXIT_NOTE.sub("", line))
        assert words[0] == "prediction-diff", line
        commands.append((words[1:], status))
    return commands


def _run(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "prediction_diff", *args],
        capture_output=True,
        text=True,
        cwd=cwd,
    )


def test_tutorial_runs_and_prints_what_the_page_shows(tmp_path: Path) -> None:
    blocks = _blocks("tutorial.md")
    steps = 0
    for index, (lang, title, body) in enumerate(blocks):
        if title:
            (tmp_path / title).write_text(body, encoding="utf-8")
            continue
        if lang != "bash":
            continue
        following = blocks[index + 1] if index + 1 < len(blocks) else None
        assert following and following[0] == "text" and not following[1], (
            f"tutorial command block {index} has no output block after it"
        )
        printed = ""
        for args, status in _commands(body):
            result = _run(args, tmp_path)
            assert result.returncode == status, (args, result.stderr)
            printed += result.stdout.replace("\\", "/")
        assert printed == following[2], f"tutorial step {index} printed something else"
        steps += 1
    assert steps >= 4, "the tutorial should have at least four command steps"


def test_quick_start_demo_output_matches_the_command(tmp_path: Path) -> None:
    shown = next(body for lang, _, body in _blocks("quickstart.md") if lang == "text")
    result = _run(["demo"], tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.replace("\\", "/") == shown


def _options(command: str) -> set[str]:
    result = _run([command, "--help"], ROOT)
    assert result.returncode == 0, result.stderr
    return set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", result.stdout)) - {"--help"}


@pytest.mark.parametrize("command", sorted(cli.COMMANDS))
def test_command_line_page_lists_every_option(command: str) -> None:
    page = (GUIDE / "cli.md").read_text(encoding="utf-8")
    section = page.split(f"\n## {command}\n", 1)[1].split("\n## ", 1)[0]
    for option in _options(command):
        assert f"`{option}" in section, f"{option} of {command} is not on cli.md"


def test_command_line_page_lists_every_command() -> None:
    page = (GUIDE / "cli.md").read_text(encoding="utf-8")
    for command in cli.COMMANDS:
        assert f"| `{command}` |" in page and f"\n## {command}\n" in page, command


def test_action_page_lists_every_input_and_output() -> None:
    action = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
    page = (GUIDE / "action.md").read_text(encoding="utf-8")
    for name in [*action["inputs"], *action["outputs"]]:
        assert f"| `{name}` |" in page, f"{name} is not on action.md"
    for name, spec in action["inputs"].items():
        if spec.get("default"):
            row = next(line for line in page.splitlines() if line.startswith(f"| `{name}` |"))
            assert f"`{spec['default']}`" in row, f"default of {name} differs on action.md"


def test_api_page_documents_every_public_name() -> None:
    api = (GUIDE / "api.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"^::: prediction_diff\.[\w.]+\.(\w+)$", api, re.MULTILINE))
    assert documented == set(prediction_diff.__all__) - {"__version__"}
    for name in prediction_diff.__all__:
        assert getattr(prediction_diff, name) is not None, name


def test_guide_pages_are_all_in_the_navigation() -> None:
    nav = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    for page in GUIDE.glob("*.md"):
        assert f": {page.name}" in nav, f"{page.name} is not in mkdocs.yml nav"
