import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("numpy")
SPEC = importlib.util.spec_from_file_location(
    "mmlu_repeats_correction", ROOT / "examples" / "mmlu_repeats_correction.py"
)
fix = importlib.util.module_from_spec(SPEC)
sys.modules["mmlu_repeats_correction"] = fix
SPEC.loader.exec_module(fix)
RESULT = json.loads((ROOT / "docs/assets/mmlu-repeats-correction.json").read_text())


def test_a_repeated_question_is_kept_once_whatever_its_spacing_or_case():
    text = {"a/1": "What is it?  A. x", "b/9": "what is it? A. X", "b/2": "Other? A. x"}
    ids = sorted(text)
    assert fix.first_copies(ids, text) == ["a/1", "b/2"]
    assert fix.first_copies(ids, text, last=True) == ["b/2", "b/9"]


@pytest.mark.parametrize(("df", "value"), [(40, 2.021075), (60, 2.000298), (120, 1.979930)])
def test_t_quantile_matches_published_tables(df, value):
    assert fix.t_quantile(df) == pytest.approx(value, abs=2e-6)


def test_gates_on_clear_cases():
    assert fix.nemo_pass(0, 0, 50, 0.01)  # no change: zero-width interval, as in the package
    assert not fix.nemo_pass(10, 0, 50, 0.01)
    assert fix.rift_pass(5, 0) and not fix.rift_pass(6, 0)
    assert not fix.shown_met(0, 0, 50, 0.01, 0.95)


def test_published_results_were_reproduced_and_every_overall_verdict_holds():
    assert RESULT["published_results_reproduced"] is True
    for study in ("vendor_updates", "vendor_updates_with_medqa", "open_models"):
        for name, row in RESULT[study].items():
            before, after = row["with_repeats"], row["corrected"]
            assert before["questions"] - after["questions"] == 78, name
            assert before["limit"]["evidence"] == after["limit"]["evidence"], name
            assert before.get("release_95") == after.get("release_95"), name
    for study, key in (("gate_comparison", "primary_order"), ("release_level_test", None)):
        ranks = [RESULT[study][k]["rank"] for k in ("with_repeats", "corrected")]
        ranks = [r[key] if key else r for r in ranks]
        assert ranks[0] == ranks[1], study
