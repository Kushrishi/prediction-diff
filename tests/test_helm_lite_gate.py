"""Loader of the HELM Lite gate test (docs/helm-lite-gate-plan.md), on made-up runs."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
lite = pytest.importorskip("helm_lite_gate_test")


def _run(prompts, correct, metric="exact_match"):
    requests = [
        {"instance_id": k, "train_trial_index": 0, "request": {"prompt": p, "messages": None}}
        for k, p in prompts.items()
    ]
    predictions = [
        {"instance_id": k, "train_trial_index": 0, "stats": {metric: v}} for k, v in correct.items()
    ]
    return requests, predictions


def test_parse_run_reads_the_main_metric_and_refuses_bad_values():
    req, pred = _run({"a": "q1", "b": "q2"}, {"a": 1.0, "b": 0})
    out = lite.parse_run(req, pred, "exact_match")
    assert [v[1] for v in out.values()] == [1, 0]
    req, pred = _run({"a": "q1"}, {"a": 0.5})
    with pytest.raises(ValueError, match="not 0 or 1"):
        lite.parse_run(req, pred, "exact_match")
    req, pred = _run({"a": "q1", "b": "q2"}, {"a": 1})
    with pytest.raises(ValueError, match="different questions"):
        lite.parse_run(req, pred, "exact_match")
    req, pred = _run({"a": "q1"}, {"a": 1}, metric="other")
    with pytest.raises(ValueError, match="no exact_match"):
        lite.parse_run(req, pred, "exact_match")


def test_pair_group_needs_identical_prompts_and_questions():
    old = lite.parse_run(*_run({"a": "q1", "b": "q2"}, {"a": 1, "b": 1}), "exact_match")
    same = lite.parse_run(*_run({"a": "q1", "b": "q2"}, {"a": 0, "b": 1}), "exact_match")
    other = lite.parse_run(*_run({"a": "q1", "b": "changed"}, {"a": 0, "b": 1}), "exact_match")
    fewer = lite.parse_run(*_run({"a": "q1"}, {"a": 0}), "exact_match")
    good = lite.pair_group(old, same)
    assert good["same_prompts"] and good["base"] == [1, 1] and good["cand"] == [0, 1]
    assert lite.pair_group(old, other)["error"] == "prompts differ"
    assert lite.pair_group(old, fewer)["error"] == "different questions"


def test_groups_and_updates_are_the_plan():
    assert len(lite.GROUPS) == 14 and lite.SEED == 20261220 and lite.PER_CHECK == 4
    assert {u[1] for u in lite.UPDATES} == {
        "openai_gpt-4o-2024-05-13",
        "google_gemini-1.5-pro-001",
        "google_gemini-1.5-flash-001",
    }
    assert not {u[1] for u in lite.DRY_RUN} & {u[1] for u in lite.UPDATES}
    assert lite.run_name("gsm8k", "m", ",stop=none") == "gsm:model=m,stop=none"


def test_run_ranks_on_a_made_up_cache(tmp_path, monkeypatch):
    pytest.importorskip("nemo_evaluator")
    pytest.importorskip("rift")
    import numpy as np

    rng = np.random.default_rng(0)
    update = ("v1", "x_old-model", "v2", "x_new-model")
    folder = tmp_path / "old-model__new-model"
    folder.mkdir()
    for g in lite.GROUPS:
        base = rng.integers(0, 2, 80)
        cand = base.copy()
        record = {"same_prompts": True, "ids": [str(k) for k in range(80)],
                  "base": base.tolist(), "cand": cand.tolist()}  # fmt: skip
        (folder / f"{g}.json").write_text(json.dumps(record))
    monkeypatch.setattr(lite.rlt, "SUBJECT_DRAWS", 3)
    out = lite.run(tmp_path, tmp_path / "out.json", (update,))
    assert out["updates"]["old-model__new-model"]["harmful_checks"] == 0
    assert "prediction_diff_95" not in out["rank"] and len(out["rank"]) == 4
