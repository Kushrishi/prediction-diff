"""Runner and statistics of the Claude update study, on made-up replies only."""

import argparse
import itertools
import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
study = pytest.importorskip("claude_updates")


@pytest.fixture
def small(tmp_path, monkeypatch):
    rows = [
        {
            "id": f"{s}/{k}",
            "set": s,
            "text": f"{s} {k}?\nA. a",
            "options": 4,
            "expected": "ABCD"[k % 4],
        }
        for s, n in (
            ("MedQA", 40),
            ("medical MMLU", 12),
            ("MedXpertQA", 12),
            ("pilot", 50),
            ("pilot2", 50),
        )
        for k in range(n)
    ]
    (tmp_path / "questions.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    monkeypatch.setitem(study.PARTS["a"], "chunk", 20)
    monkeypatch.setattr(study, "B_SIZES", (40, 20))
    return tmp_path


def _client(server):
    return study.Client(f"http://127.0.0.1:{server.server_port}", "not-a-key", wait=0.0)


@pytest.mark.parametrize(
    ("text", "letter"),
    [
        ("C", "C"),
        (" (B)", "B"),
        ("**D**\n", "D"),
        ("A.", "A"),
        ("B\n\nBecause", "B"),
        ("A 45-year-old", study.NO_ANSWER),
        ("The answer is C", study.NO_ANSWER),
        ("E", study.NO_ANSWER),
        ("", study.NO_ANSWER),
    ],
)
def test_read_letter(text, letter):
    assert study.read_letter(text, 4) == letter


def test_whole_pipeline_on_the_fake_server(small):
    server = study.fake_server(fail_rate=0.03)
    ledger = study.Ledger(small / "ledger.jsonl")
    for stage in ("pilot", "a", "b"):
        study.run_stage(small, _client(server), ledger, stage)
    server.shutdown()
    assert ledger.committed() == ledger.spent() < study.CAP_USD
    result = study.summarize(small, 19)
    assert result["a"]["questions_asked"] == 64 and result["b"]["questions_asked"] == 40
    assert (
        result["a"]["enough_answers"]
        and sum(result["a"]["all"]["single_run_verdicts"].values()) == 9
    )
    study.export(small, small)
    table = (small / "answers.csv").read_text()
    assert len(table.splitlines()) >= 64 * 6 and "?" not in table


def test_cap_stops_before_sending_and_keeps_whole_questions(small):
    server = study.fake_server(output_tokens=8000, fail_rate=0.0)
    ledger = study.Ledger(small / "ledger.jsonl")
    questions = study.load_questions(small)
    chunks = study.jobs_for("b", questions, 40)
    first = [study.request_for(p, m, questions[k], "x") for p, m, _r, k in chunks[0][1]]
    ledger.cap = study.upper_bound(first) * 1.01
    assert study.run_chunks(small, _client(server), ledger, chunks, questions) is False
    server.shutdown()
    assert ledger.spent() <= ledger.cap and list(ledger.state()) == ["b-000"]
    asked = {(a["model"], a["run"], a["id"]) for a in study.answers_of(small, "b-")}
    assert len(asked) == 4 * len({a[2] for a in asked})


def test_upper_bound_covers_the_longest_reply(small):
    questions = study.load_questions(small)
    model = "claude-sonnet-5-6"
    request = study.request_for("b", model, questions["MedQA/0"], "x")
    size = len(request["params"]["messages"][0]["content"].encode())
    usage = {"input_tokens": size, "output_tokens": request["params"]["max_tokens"]}
    assert study.actual_cost(model, usage) < study.upper_bound([request])


def test_lost_reply_blocks_the_run_until_reconciled(small):
    server = study.fake_server(fail_rate=0.0)
    questions, chunks = study.load_questions(small), None
    chunks = study.jobs_for("a", questions)
    client = _client(server)

    def lost(_requests):
        raise TimeoutError("no reply")

    client.create = lost
    ledger = study.Ledger(small / "ledger.jsonl")
    with pytest.raises(study.Stop, match="no reply"):
        study.run_chunks(small, client, ledger, chunks, questions)
    ledger = study.Ledger(small / "ledger.jsonl")
    assert ledger.spent() == 0 < ledger.committed()
    with pytest.raises(study.Stop, match="reconcile"):
        study.run_chunks(small, _client(server), ledger, chunks, questions)
    study.reconcile(argparse.Namespace(out=small, chunk="a-000", batch="none"))
    ledger = study.Ledger(small / "ledger.jsonl")
    assert study.run_chunks(small, _client(server), ledger, chunks, questions)
    server.shutdown()
    assert len(study.answers_of(small, "a-")) == 64 * 6


def test_pilot_stops_on_unreadable_answers(small, monkeypatch):
    server = study.fake_server(fail_rate=0.0)
    monkeypatch.setattr(study, "read_letter", lambda *_: study.NO_ANSWER)
    ledger = study.Ledger(small / "ledger.jsonl")
    study.run_stage(small, _client(server), ledger, "pilot")
    with pytest.raises(study.Stop, match="pilot stopped part a"):
        study.run_stage(small, _client(server), ledger, "a")
    server.shutdown()


def test_part_b_shrinks_then_drops_to_fit_the_cap(small, monkeypatch):
    questions = study.load_questions(small)
    ledger = study.Ledger(small / "ledger.jsonl")
    for cost, size in ((0.01, 40), (0.9, 20), (5.0, 0)):
        (small / "size_b.json").unlink(missing_ok=True)
        (small / "pilot.json").write_text(json.dumps({"b_cost_per_question_upper": cost}))
        assert study.size_of_b(small, ledger, questions) == size


def test_run_needs_the_frozen_plan_and_consent(small, monkeypatch):
    monkeypatch.setattr(study, "HERE", small)
    (small / "PROTOCOL.md").write_text("plan")
    args = argparse.Namespace(out=small, stage="pilot", confirm_spend=False, prices_checked="")
    with pytest.raises(study.Stop, match="not the frozen ones"):
        study.run(args)
    study.freeze(args)
    with pytest.raises(study.Stop, match="spends money"):
        study.run(args)
    args.confirm_spend = True
    with pytest.raises(study.Stop, match="pricing page"):
        study.run(args)


def test_the_key_goes_only_to_the_api():
    with pytest.raises(study.Stop):
        study.Client("https://example.com", "k")
    with pytest.raises(study.Stop, match="refusing"):
        study.Client(study.API, "k").call("GET", "https://api.anthropic.com.example.com/x")


def test_per_question_terms_match_direct_counting():
    rng = np.random.default_rng(0)
    old, new = rng.integers(0, 3, (30, 3)), rng.integers(0, 3, (30, 3))
    right = rng.integers(0, 3, 30)
    terms = study.per_question(old, new, right)
    for q in range(30):
        cross = [old[q, i] == right[q] != new[q, j] for i in range(3) for j in range(3)]
        rerun = [old[q, i] == right[q] != old[q, j] for i, j in itertools.permutations(range(3), 2)]
        assert terms["newly_wrong_beyond_rerun"][q] == pytest.approx(
            np.mean(cross) - np.mean(rerun)
        )
        moved = [old[q, i] != new[q, j] for i in range(3) for j in range(3)]
        own = [
            np.mean([x[q, i] != x[q, j] for i, j in itertools.permutations(range(3), 2)])
            for x in (old, new)
        ]
        assert terms["changed_beyond_rerun"][q] == pytest.approx(np.mean(moved) - np.mean(own))


def test_no_update_is_not_called_a_change_and_a_real_one_is():
    rng = np.random.default_rng(1)
    old, new, right, *_ = study.simulate(rng, {"middle": 3000}, 3, 0.0, 0.0)
    calm = study.analyse(old, new, right, 99)
    assert not calm["update_beyond_rerun"] and calm["any_change_p"] > 0.05
    assert calm["estimates"]["newly_wrong_rerun"][0] > 0.02  # reruns alone turn answers wrong
    old, new, right, *_ = study.simulate(rng, {"middle": 3000}, 3, 0.05, 0.0)
    worse = study.analyse(old, new, right, 99)
    assert worse["update_beyond_rerun"] and worse["one_point_limit"] == "violated"


def test_limit_verdicts():
    assert study.limit_verdict([0, -0.01, 0.01]) == "met"
    assert study.limit_verdict([0, -0.03, -0.011]) == "violated"
    assert study.limit_verdict([0, -0.03, 0.01]) == "inconclusive"


def test_unreadable_replies_are_split_out_and_can_flip_the_verdict():
    right = np.zeros(400, dtype=int)
    old = np.zeros((400, 3), dtype=int)
    new = old.copy()
    new[:20] = -1  # the new model refuses questions the old one always got right
    whole = study.analyse(old, new, right, 0)
    parts = study.per_question(old, new, right)
    assert parts["newly_wrong_beyond_rerun_no_answer"].mean() == pytest.approx(0.05)
    assert parts["newly_wrong_beyond_rerun_wrong_letter"].mean() == pytest.approx(0)
    first = study.headline(whole, study.analyse(old[20:], new[20:], right[20:], 0))
    assert first["verdict_depends_on_unreadable_replies"]


def test_reliably_lost_answers_show_when_gains_hide_them():
    rng = np.random.default_rng(3)
    right = np.zeros(4000, dtype=int)
    old = np.concatenate([np.zeros((2000, 3), int), rng.integers(0, 2, (2000, 3))])
    new = old.copy()
    new[:80], new[2000:] = 1, 0  # 80 reliable losses; every unstable question is fixed
    result = study.analyse(old, new, right, 0)
    assert not result["update_beyond_rerun"]
    assert result["reliably_lost"]["questions"] == 80 and result["reliably_lost"]["p"] < 1e-6


def test_reliable_flips_match_shuffled_labels():
    rng = np.random.default_rng(4)
    both = rng.random((500, 4)) < 0.5
    expected = study.reliable_flips(both[:, :2], both[:, 2:])["expected_by_chance"]
    draws = [rng.permuted(both, axis=1) for _ in range(400)]
    seen = np.mean([study.reliable_flips(d[:, :2], d[:, 2:])["questions"] for d in draws])
    assert seen == pytest.approx(expected, rel=0.03)


def test_only_one_folder_and_one_process_can_spend(tmp_path, monkeypatch):
    pytest.importorskip("fcntl")
    monkeypatch.setattr(study, "STATE", tmp_path / "state")
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir(), two.mkdir()
    with study.only_run(one):
        with pytest.raises(study.Stop, match="another run"), study.only_run(one):
            pass
    with pytest.raises(study.Stop, match="already runs in"), study.only_run(two):
        pass
    (one / "ledger.jsonl").unlink()
    with pytest.raises(study.Stop, match="is gone"), study.only_run(one):
        pass


def test_a_bill_that_differs_from_the_log_stops_the_study(tmp_path):
    ledger = study.Ledger(tmp_path / "ledger.jsonl")
    ledger.reserve("a-000", 12.0, 1)
    ledger.add(event="settled", chunk="a-000", cost=10.0)
    study.check_console(ledger, 10.4, "b")
    for wrong in (9.4, 10.6, None):
        with pytest.raises(study.Stop):
            study.check_console(ledger, wrong, "b")
    assert ledger.spent() == 10.0


def test_a_snapshot_date_is_the_same_model():
    assert study.same_model("claude-haiku-5-5", "claude-haiku-5-5-20261201")
    assert not study.same_model("claude-haiku-5-5", "claude-haiku-5-5-fast")
    assert not study.same_model("claude-sonnet-5-5", "claude-sonnet-5-6")


def test_a_later_stage_does_not_resend_failed_pilot_requests(small):
    server = study.fake_server(fail_rate=1.0)
    ledger, questions = study.Ledger(small / "ledger.jsonl"), study.load_questions(small)
    study.run_chunks(small, _client(server), ledger, study.jobs_for("pilot", questions), questions)
    server.shutdown()
    for name in [n for n in ledger.state() if "-try" in n]:
        ledger.rows = [r for r in ledger.rows if r.get("chunk") != name]
    server = study.fake_server(fail_rate=0.0)
    study.run_chunks(small, _client(server), ledger, study.jobs_for("a", questions), questions)
    server.shutdown()
    assert not any(n.startswith("pilot") and "-try" in n for n in ledger.state())
