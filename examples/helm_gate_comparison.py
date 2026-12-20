"""Release gates on real vendor model updates: HELM medical MMLU, MedQA and reruns.

Carries out docs/helm-gate-comparison.md. Uses the folders written by
``examples/helm_medical_updates.py fetch OUT`` (HELM's public per-question runs).

    python examples/helm_gate_comparison.py OUT --draws 1000 \\
        --out docs/assets/helm-gate-comparison.json

Part A applies each gate once to every real pair. Part B subsamples half of the
questions of every subject (without replacement) from each update and scores each
gate against that update's own full-set changes, which are known.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_gate_rematch as gates  # noqa: E402

SEED = 20261218
FRACTION = 0.5
OVERALL_DROP = 0.01
SUBJECT_DROP = 0.05
WRONG_GO_LIMIT = 0.05
RANKED = ["prediction_diff", "nemo_gate", "rift", "threshold"]


def load(folder: Path, subjects: bool) -> tuple[np.ndarray, np.ndarray, list]:
    """Correct (1) or not (0) per question for baseline and candidate, and the limits."""
    pol = json.loads((folder / ("policy_subjects.json" if subjects else "policy.json")).read_text())
    expected = {c["case_id"]: c["expected"] for c in pol["cases"]}
    ids = sorted(expected)
    pos = {k: i for i, k in enumerate(ids)}
    obs: dict[str, dict] = {"baseline": {}, "candidate": {}}
    with (folder / "predictions.csv").open() as handle:
        for row in csv.DictReader(handle):
            obs[row["release_id"]][row["case_id"]] = row["observed"]
    base = np.array([int(obs["baseline"][k] == expected[k]) for k in ids])
    cand = np.array([int(obs["candidate"][k] == expected[k]) for k in ids])
    named = [("all", list(range(len(ids))), OVERALL_DROP)]
    if subjects:
        named += [
            (s["name"], sorted(pos[k] for k in s["case_ids"]), SUBJECT_DROP) for s in pol["slices"]
        ]
    return base, cand, named


def decide(base: np.ndarray, cand: np.ndarray, named: list) -> dict:
    out = gates.evidence(base, cand, named)
    return {
        "prediction_diff": bool(out["prediction_diff"]),
        "nemo_gate": bool(gates.nemo_go(base, cand, named)),
        "rift": bool(gates.rift_go(base, cand)),
        "threshold": bool(gates.threshold_go(base, cand, named)),
    }


def truth(base: np.ndarray, cand: np.ndarray, named: list) -> dict:
    drops = {n: float(base[i].mean() - cand[i].mean()) for n, i, _ in named}
    harmful = any(drops[n] > d + 1e-12 for n, _, d in named)
    return {"harmful": harmful, "drops": drops}


def subsample(rng: np.random.Generator, named: list) -> tuple[np.ndarray, list]:
    """Half of each subject's questions; 'all' is the union."""
    keep, out = [], []
    for n, idx, _ in named:
        if n == "all":
            continue
        k = int(round(FRACTION * len(idx)))
        keep.append(np.sort(rng.choice(idx, k, replace=False)))
    rows = np.concatenate(keep)
    where = {q: i for i, q in enumerate(rows)}
    out.append(("all", list(range(len(rows))), OVERALL_DROP))
    for (n, _, d), chosen in zip([x for x in named if x[0] != "all"], keep, strict=True):
        out.append((n, [where[q] for q in chosen], d))
    return rows, out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("--draws", type=int, default=1000)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result: dict = {"plan": "docs/helm-gate-comparison.md", "seed": SEED}
    result.update(part_a={}, part_b={})
    for kind, subjects in (
        ("updates", True),
        ("pooled_medqa", False),
        ("control", False),
    ):
        for folder in sorted((a.data / kind).iterdir()):
            prov = json.loads((folder / "provenance.json").read_text())
            if kind == "control" and prov["copied"]:
                continue
            base, cand, named = load(folder, subjects)
            result["part_a"][f"{kind}/{folder.name}"] = {
                "questions": int(len(base)),
                "newly_wrong": int(((base == 1) & (cand == 0)).sum()),
                "newly_right": int(((base == 0) & (cand == 1)).sum()),
                "go": decide(base, cand, named),
                **truth(base, cand, named),
            }
    rng = np.random.default_rng(SEED)
    for folder in sorted((a.data / "updates").iterdir()):
        base, cand, named = load(folder, True)
        t = truth(base, cand, named)
        go = {m: 0 for m in RANKED}
        for _ in range(a.draws):
            rows, sub = subsample(rng, named)
            for m, v in decide(base[rows], cand[rows], sub).items():
                go[m] += int(v)
        result["part_b"][folder.name] = {
            "population_harmful": t["harmful"],
            "population_drops": t["drops"],
            "draws": a.draws,
            "go_rate": {m: go[m] / a.draws for m in RANKED},
        }
        print(
            folder.name,
            t["harmful"],
            result["part_b"][folder.name]["go_rate"],
            flush=True,
        )
    harm = [k for k, v in result["part_b"].items() if v["population_harmful"]]
    null = [k for k, v in result["part_b"].items() if not v["population_harmful"]]
    cond = result["part_b"]
    worst = {m: max((cond[c]["go_rate"][m] for c in harm), default=0.0) for m in RANKED}
    null_go = {m: sum(cond[c]["go_rate"][m] for c in null) / max(len(null), 1) for m in RANKED}
    safe = [m for m in RANKED if worst[m] <= WRONG_GO_LIMIT]
    eligible = sorted(safe, key=lambda m: -null_go[m])
    rest = sorted((m for m in RANKED if worst[m] > WRONG_GO_LIMIT), key=lambda m: worst[m])
    result["rank"] = {
        "harmful_populations": harm,
        "harmless_populations": null,
        "worst_wrong_go_rate": worst,
        "mean_harmless_go_rate": null_go,
        "eligible": eligible,
        "primary_order": eligible + rest,
    }
    a.out.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result["rank"], indent=1))


if __name__ == "__main__":
    main()
