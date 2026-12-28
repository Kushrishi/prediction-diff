import json
from html.parser import HTMLParser

import pytest

from prediction_diff.import_predictions import import_predictions
from prediction_diff.investigation import run_investigation
from prediction_diff.investigation_report import render, reopen
from prediction_diff.release_compare import Case, Prediction, Slice


def attempt(path):
    cases = (Case(case_id="<script>alert(1)</script>", expected="yes"),)
    good = (Prediction(case_id=cases[0].case_id, observed="yes"),)
    bad = (Prediction(case_id=cases[0].case_id, observed="no"),)
    run_investigation(
        path,
        cases=cases,
        slices=(Slice(name="all", case_ids=(cases[0].case_id,)),),
        baseline=lambda: good,
        candidate=lambda: bad,
        repairs={"restore": lambda: good},
        changes={"text": "<script>bad</script>"},
    )


def test_recomputes_instead_of_trusting_saved_report(tmp_path):
    attempt(tmp_path / "run")
    (tmp_path / "run/report.json").write_text("{}")
    _, report, _ = reopen(tmp_path / "run")
    assert not report["regressed"]["passed"]
    assert report["repairs"]["restore"]["passed"]
    render(tmp_path / "run", tmp_path / "report.html")
    page = (tmp_path / "report.html").read_text()
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page
    assert "<th>Maximum drop</th>" in page
    assert "<td>0.00%</td>" in page
    assert "<th>Minimum accuracy</th>" not in page
    with pytest.raises(FileExistsError):
        render(tmp_path / "run", tmp_path / "report.html")


def test_rejects_identity_swap(tmp_path):
    attempt(tmp_path / "run")
    path = tmp_path / "run/execution-001.json"
    record = json.loads(path.read_text())
    record["release"]["release_id"] = "restore"
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="identity"):
        reopen(tmp_path / "run")


def test_previews_are_escaped_and_case_outcomes_are_explicit(tmp_path):
    attempt(tmp_path / "run")
    key = "<script>alert(1)</script>"
    (tmp_path / "run/case_inputs.json").write_text(json.dumps({key: {"text": "<img onerror=bad>"}}))
    render(tmp_path / "run", tmp_path / "report.html")
    page = (tmp_path / "report.html").read_text()
    assert "&lt;img onerror=bad&gt;" in page
    assert "<img onerror=bad>" not in page
    assert 'data-state="regressed"' in page
    assert 'id="case-search"' in page


def test_unknown_preview_case_and_invalid_pixels_rejected(tmp_path):
    from prediction_diff.case_previews import previews

    path = tmp_path / "case_inputs.json"
    path.write_text(json.dumps({"unknown": {"text": "x"}}))
    with pytest.raises(ValueError, match="unknown"):
        previews(tmp_path, {"a"})
    for pixels in ([256], [float("nan")], [], [True]):
        path.write_text(json.dumps({"a": {"width": 1, "height": 1, "pixels": pixels}}))
        with pytest.raises(ValueError, match="grayscale"):
            previews(tmp_path, {"a"})


def test_overview_counts_all_cases_once_even_with_overlapping_partial_policy(tmp_path):
    cases = tuple(Case(case_id=str(i), expected="yes") for i in range(3))
    good = tuple(Prediction(case_id=str(i), observed="yes") for i in range(3))
    bad = tuple(Prediction(case_id=str(i), observed="no") for i in range(3))
    run_investigation(
        tmp_path / "run",
        cases=cases,
        slices=(
            Slice(name="slice-a", case_ids=("0",)),
            Slice(name="slice-b", case_ids=("0",)),
        ),
        baseline=lambda: good,
        candidate=lambda: bad,
        repairs={"restore": lambda: good, "ineffective": lambda: bad},
        changes={},
    )
    render(tmp_path / "run", tmp_path / "report.html")
    page = (tmp_path / "report.html").read_text()
    assert "3 changed predictions" in page
    assert "3 new errors" in page
    assert "Policy covers 1 of 3 cases" in page
    assert "0 of 2 declared groups passed" in page
    assert "Failed groups: slice-a, slice-b" in page
    assert "ineffective: Fail; restore: Pass" in page
    assert "Historical cause: not identified" in page


def test_case_inspection_precedes_expandable_interpretation(tmp_path):
    attempt(tmp_path / "run")
    render(tmp_path / "run", tmp_path / "report.html")
    page = (tmp_path / "report.html").read_text()
    details = "<details><summary>Interpretation and evidence</summary>"
    assert page.index('id="decision-overview"') < page.index('id="case-inspection"')
    assert page.index('id="case-inspection"') < page.index(details)
    assert page.index(details) < page.index("Repair success does not identify a unique")
    assert page.index(details) < page.index("Repair assessment")
    assert page.index(details) < page.index("group results")
    assert "simultaneous confidence intervals" in page


def test_case_values_preserve_exact_strings_without_literal_html_controls(tmp_path):
    class Values(HTMLParser):
        def __init__(self):
            super().__init__()
            self.items = []
            self.current = None

        def handle_starttag(self, tag, attrs):
            if tag == "span" and "exact-value" in dict(attrs).get("class", "").split():
                self.current = []

        def handle_data(self, data):
            if self.current is not None:
                self.current.append(data)

        def handle_endtag(self, tag):
            if tag == "span" and self.current is not None:
                self.items.append(json.loads("".join(self.current)))
                self.current = None

    ids = ("carriage\rreturn", "carriage\nreturn", "nul\0id", 'quote"\\测量-é-🛰')
    expected = ("payment_card", " two  spaces ", "line\rbreak", "<script>alert(1)</script>")
    observed = ("payment card", "two spaces", "line\nbreak", "safe")
    cases = tuple(
        Case(case_id=key, expected=value) for key, value in zip(ids, expected, strict=True)
    )
    good = tuple(
        Prediction(case_id=key, observed=value) for key, value in zip(ids, expected, strict=True)
    )
    bad = tuple(
        Prediction(case_id=key, observed=value) for key, value in zip(ids, observed, strict=True)
    )
    run_investigation(
        tmp_path / "run",
        cases=cases,
        slices=(Slice(name="all", case_ids=ids),),
        baseline=lambda: good,
        candidate=lambda: bad,
        repairs={"restore_exact": lambda: good},
        changes={},
    )
    render(tmp_path / "run", tmp_path / "report.html")
    page = (tmp_path / "report.html").read_text()
    parser = Values()
    parser.feed(page)
    assert parser.items == [
        value
        for key, before, after in zip(ids, expected, observed, strict=True)
        for value in (key, before, before, after, before)
    ]
    assert "\r" not in page and "\0" not in page
    assert "<script>alert(1)</script>" not in page
    assert "<th>restore_exact</th>" in page
    assert "restore_exact: group results" in page


def summary_of(tmp_path, before, after, limits=None):
    """The plain summary for expected answer "yes" and the given pairs of answers."""
    ids = tuple(str(i) for i in range(len(before)))
    run_investigation(
        tmp_path / "run",
        cases=tuple(Case(case_id=key, expected="yes") for key in ids),
        slices=limits or (Slice(name="all", case_ids=ids),),
        baseline=lambda: tuple(
            Prediction(case_id=key, observed=value) for key, value in zip(ids, before, strict=True)
        ),
        candidate=lambda: tuple(
            Prediction(case_id=key, observed=value) for key, value in zip(ids, after, strict=True)
        ),
        repairs={"restore": lambda: tuple(Prediction(case_id=key, observed="yes") for key in ids)},
        changes={},
    )
    render(tmp_path / "run", tmp_path / "report.html")
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert page.index('class="short"') < page.index('id="decision-overview"')
    return page.split('<section class="short">')[1].split("</section>")[0]


def test_summary_names_a_broken_limit(tmp_path):
    text = summary_of(tmp_path, ["yes"] * 100, ["yes"] * 60 + ["no"] * 40)
    assert "Accuracy fell by 40.00 points overall. The limit set for this comparison is" in text
    assert "broken, by more than chance is likely to explain." in text
    assert "40 answers that were right are now wrong, and 0 answers that were wrong" in text
    assert "out of 100 cases." in text
    assert "too few cases" not in text


def test_summary_says_when_a_miss_rests_on_too_few_cases(tmp_path):
    text = summary_of(tmp_path, ["yes"] * 3, ["yes", "yes", "no"])
    assert "was missed on these cases. There are too few cases to be sure." in text
    assert "1 answer that was right is now wrong" in text


def test_summary_of_a_pass_counts_groups_not_limits(tmp_path):
    # The second group has a floor as well: three limits, but two groups.
    policy = {
        "cases": [{"case_id": key, "expected": "yes"} for key in "abc"],
        "slices": [
            {"name": "all", "case_ids": ["a", "b", "c"], "maximum_accuracy_drop": 0.1},
            {
                "name": "pair",
                "case_ids": ["a", "b"],
                "maximum_accuracy_drop": 0.1,
                "minimum_accuracy": 0.5,
            },
        ],
        "declared_changes": {},
    }
    (tmp_path / "policy.json").write_text(json.dumps(policy), encoding="utf-8")
    rows = zip("abc", ("yes", "no", "no"), ("no", "yes", "maybe"), strict=True)
    lines = ["release_id,case_id,observed"]
    for key, before, after in rows:
        lines += [f"baseline,{key},{before}", f"candidate,{key},{after}"]
    (tmp_path / "predictions.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    import_predictions(tmp_path / "policy.json", tmp_path / "predictions.csv", tmp_path / "out")
    page = (tmp_path / "out/index.html").read_text(encoding="utf-8")
    assert "Accuracy did not change overall. Every limit was met on these cases." in page
    assert "For 2 of 2 groups there are too few cases to be sure." in page
    assert "1 more changed from one wrong answer to another." in page


def test_summary_counts_limits(tmp_path):
    ids = tuple(str(i) for i in range(100))
    limits = (
        Slice(name="first", case_ids=ids[:98]),
        Slice(name="last", case_ids=ids[98:]),
    )
    text = summary_of(tmp_path, ["yes"] * 100, ["no"] * 50 + ["yes"] * 50, limits)
    assert "1 of 2 groups broke a limit" in text
    assert "For 1 of 2 groups there are too few cases to be sure." in text


def test_report_is_self_contained_and_folds_the_statistics(tmp_path):
    attempt(tmp_path / "run")
    render(tmp_path / "run", tmp_path / "report.html")
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    style = page.split("<style>")[1].split("</style>")[0]
    assert "url(" not in style and "@import" not in style and "http" not in style
    assert "prefers-color-scheme:dark" in style
    assert ' src="http' not in page and "<link" not in page
    folded = page.split("<details><summary>Statistics</summary>")[1].split("</details>")[0]
    assert "Negative flip rate" in folded and 'id="limit-evidence"' in folded
    assert "Historical cause" not in folded
