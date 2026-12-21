"""Rematch: Prediction Diff's release decision against NeMo Evaluator's gate.

Carries out docs/update-gate-rematch.md. The first comparison
(docs/update-gate-comparison.md) ranked Prediction Diff second because its release
decision used Bonferroni-simultaneous intervals, which "ship only if every limit is
met" does not need. This rematch tests the new ``release`` decision (each limit's
own 95% Tango interval, an intersection-union test) on fresh scenarios: a new seed,
new group sizes, and limits that differ by group size.

* ``prediction_diff``: ``release_decision`` from ``add_limit_evidence`` (the
  ``--fail-on-regression release`` gate). Ranked.
* ``nemo_gate``: NeMo Evaluator 0.3.0 ``nel gate``: one benchmark per limit, all
  ``critical``, each with its own ``max_drop``, metric ``pass@1``. Ranked. Its
  functions are called directly; the real ``gate_runs`` on written result files
  must agree for the first 25 releases of every condition.
* ``rift``: rift-eval 1.0.0 ``compare_runs`` on all cases. Ranked.
* ``threshold``: point-estimate change thresholds (MLflow ``MetricThreshold`` and
  TensorFlow Model Analysis style), re-implemented. Ranked.
* ``prediction_diff_simultaneous``: the old ``unproven`` decision, for reference only.

Needs prediction-diff, nemo-evaluator==0.3.0 and rift-eval==1.0.0 (Python 3.12):

    python examples/update_gate_rematch.py --runs 2000 --jobs 4 \
        --out docs/assets/update-gate-rematch.json
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from prediction_diff.release_compare import add_limit_evidence

BASELINE_ACCURACY = 0.85
SEED = 20261217
OVERALL_DROP = 0.02

# Two plans. Each group: (size, largest allowed drop).
SETTINGS = {
    "large": [(500, 0.02)] * 4 + [(1000, 0.02)] * 4 + [(2000, 0.02)] * 2,
    "mixed": [(20, 0.10)] * 2
    + [(50, 0.10)] * 2
    + [(100, 0.05)] * 2
    + [(200, 0.05)] * 2
    + [(500, 0.02)] * 2,
}
CHURN = (0.03, 0.03)
LOW = (0.005, 0.005)

# Each condition: setting, flip probabilities (right->wrong, wrong->right) for the
# groups that did not get worse, and optionally one harmed group (index) with its own.
# A harmed group loses its limit plus 3 points.
CONDITIONS = {
    "large_null_churn": ("large", CHURN, None),
    "large_null_low_churn": ("large", LOW, None),
    "large_harm_500_low_churn": ("large", LOW, (0, (0.05, 0.0))),
    "large_harm_500_churn": ("large", CHURN, (0, (0.08, 0.03))),
    "large_harm_2000_churn": ("large", CHURN, (8, (0.08, 0.03))),
    "mixed_null_churn": ("mixed", CHURN, None),
    "mixed_null_low_churn": ("mixed", LOW, None),
    "mixed_harm_20_low_churn": ("mixed", LOW, (0, (0.13, 0.0))),
    "mixed_harm_20_churn": ("mixed", CHURN, (0, (0.16, 0.03))),
    "mixed_harm_100_low_churn": ("mixed", LOW, (4, (0.08, 0.0))),
    "mixed_harm_500_churn": ("mixed", CHURN, (8, (0.08, 0.03))),
}
NULL = [c for c in CONDITIONS if "_null_" in c]
HARM = [c for c in CONDITIONS if c not in NULL]
RANKED = ["prediction_diff", "nemo_gate", "rift", "threshold"]
REFERENCE = ["prediction_diff_simultaneous"]


def simulate(rng, groups, rest, harmed):
    base, cand, index_lists, start = [], [], [], 0
    for index, (size, _) in enumerate(groups):
        right_to_wrong, wrong_to_right = harmed[1] if harmed and harmed[0] == index else rest
        cells = [
            BASELINE_ACCURACY - right_to_wrong,
            right_to_wrong,
            wrong_to_right,
            1 - BASELINE_ACCURACY - wrong_to_right,
        ]
        draw = rng.choice(4, size=size, p=cells)
        base.append(np.isin(draw, (0, 1)).astype(int))
        cand.append(np.isin(draw, (0, 2)).astype(int))
        index_lists.append(list(range(start, start + size)))
        start += size
    return np.concatenate(base), np.concatenate(cand), index_lists


def limits(groups, index_lists, total):
    named = [
        (f"group_{i}", idx, drop)
        for i, ((_, drop), idx) in enumerate(zip(groups, index_lists, strict=True))
    ]
    return named + [("all", list(range(total)), OVERALL_DROP)]


def evidence(base, cand, named) -> dict:
    rows = []
    for name, idx, drop in named:
        b, c = base[idx], cand[idx]
        rows.append(
            {
                "name": name,
                "count": len(idx),
                "regressed_case_ids": [str(i) for i in np.flatnonzero((b == 1) & (c == 0))],
                "improved_case_ids": [str(i) for i in np.flatnonzero((b == 0) & (c == 1))],
                "maximum_accuracy_drop": drop,
                "baseline_accuracy": float(b.mean()),
                "candidate_accuracy": float(c.mean()),
            }
        )
    summary = add_limit_evidence(rows)
    return {
        "prediction_diff": summary["release_decision"]["shown_met"],
        "prediction_diff_simultaneous": len(summary["met"]) == len(rows),
    }


def nemo_status(base, cand, idx, drop) -> str:
    from nemo_evaluator.config.gate_policy import Direction, ResolvedBenchmarkPolicy, Tier
    from nemo_evaluator.engine.gate import (
        BenchmarkGateResult,
        _apply_thresholds,
        _paired_delta_ci,
    )

    policy = ResolvedBenchmarkPolicy(
        tier=Tier.critical, max_drop=drop, max_relative_drop=None, relative_guard_below=None,
        metric="pass@1", direction=Direction.higher_is_better,
    )  # fmt: skip
    b, c = base[idx].astype(float), cand[idx].astype(float)
    result = BenchmarkGateResult(tier="critical", max_drop_threshold=drop)
    result.baseline_score = round(float(b.mean()), 6)
    result.candidate_score = round(float(c.mean()), 6)
    deltas = list(c - b)
    result.delta = round(float(np.mean(deltas)), 6)
    result.delta_ci_lower, result.delta_ci_upper = _paired_delta_ci(deltas)
    _apply_thresholds(result, policy, allow_point_estimate=False)
    return result.status


def nemo_go(base, cand, named) -> bool:
    return all(nemo_status(base, cand, idx, drop) == "PASS" for _, idx, drop in named)


def nemo_gate_runs_go(base, cand, named) -> bool:
    from nemo_evaluator.config.gate_policy import GatePolicy
    from nemo_evaluator.engine.gate import gate_runs

    policy = GatePolicy.model_validate(
        {
            "defaults": {"tier": "critical", "metric": "pass@1"},
            "benchmarks": {name: {"max_drop": drop} for name, _, drop in named},
        }
    )
    with tempfile.TemporaryDirectory() as tmp:
        for side, values in (("baseline", base), ("candidate", cand)):
            for name, idx, _ in named:
                folder = Path(tmp, side, name)
                folder.mkdir(parents=True)
                Path(folder, "eval-0.json").write_text(
                    json.dumps({"run_id": side, "benchmark": {"name": name, "scores": {}}})
                )
                Path(folder, "results.jsonl").write_text(
                    "".join(
                        json.dumps({"problem_idx": k, "repeat": 0, "reward": int(values[i])}) + "\n"
                        for k, i in enumerate(idx)
                    )
                )
        report = gate_runs(Path(tmp, "baseline"), Path(tmp, "candidate"), policy)
    return report.verdict == "GO"


def rift_go(base, cand) -> bool:
    from rift.comparator import compare_runs

    drift = compare_runs(list(base), list(cand), "baseline", "candidate", "release")
    return not (drift.significant and drift.delta < 0)


def threshold_go(base, cand, named) -> bool:
    return all(base[idx].mean() - cand[idx].mean() <= drop + 1e-12 for _, idx, drop in named)


def run_condition(c_index: int, cname: str, runs: int, fidelity: int, seed: int) -> tuple:
    setting, rest, harmed = CONDITIONS[cname]
    groups = SETTINGS[setting]
    total = sum(size for size, _ in groups)
    rng = np.random.default_rng([seed, c_index])
    counts = {m: 0 for m in RANKED + REFERENCE}
    agree = 0
    started = time.time()
    for r in range(runs):
        base, cand, index_lists = simulate(rng, groups, rest, harmed)
        named = limits(groups, index_lists, total)
        decisions = evidence(base, cand, named)
        decisions["nemo_gate"] = nemo_go(base, cand, named)
        decisions["rift"] = rift_go(base, cand)
        decisions["threshold"] = threshold_go(base, cand, named)
        for m, go in decisions.items():
            counts[m] += go
        if r < fidelity:
            agree += nemo_gate_runs_go(base, cand, named) == decisions["nemo_gate"]
    print(cname, f"{time.time() - started:.0f}s", file=sys.stderr, flush=True)
    return cname, counts, agree


def rank(result: dict) -> dict:
    cond = result["conditions"]
    worst = {m: max(cond[c]["go_rate"][m] for c in HARM) for m in RANKED}
    null_go = {m: sum(cond[c]["go_rate"][m] for c in NULL) / len(NULL) for m in RANKED}
    eligible = sorted((m for m in RANKED if worst[m] <= 0.05), key=lambda m: -null_go[m])
    rest = sorted((m for m in RANKED if worst[m] > 0.05), key=lambda m: worst[m])
    return {
        "worst_wrong_go_rate": worst,
        "mean_null_go_rate": null_go,
        "eligible": eligible,
        "primary_order": eligible + rest,
        "order_ignoring_safety": sorted(RANKED, key=lambda m: -null_go[m]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=2000)
    parser.add_argument("--fidelity", type=int, default=25)
    parser.add_argument("--seed", type=int, default=SEED, help="change only for code checks")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out: dict = {"conditions": {}, "fidelity": {}}
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        futures = [
            pool.submit(run_condition, i, name, args.runs, args.fidelity, args.seed)
            for i, name in enumerate(CONDITIONS)
        ]
        for future in futures:
            cname, counts, agree = future.result()
            out["conditions"][cname] = {
                "runs": args.runs,
                "go_rate": {m: counts[m] / args.runs for m in counts},
                "go_count": counts,
            }
            out["fidelity"][cname] = {"checked": min(args.fidelity, args.runs), "agree": agree}
    out["rank"] = rank(out)
    out["setup"] = {
        "settings": SETTINGS,
        "overall_drop": OVERALL_DROP,
        "baseline_accuracy": BASELINE_ACCURACY,
        "seed": args.seed,
        "conditions": CONDITIONS,
        "versions": {"nemo-evaluator": "0.3.0", "rift-eval": "1.0.0"},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
