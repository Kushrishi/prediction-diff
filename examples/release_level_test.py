"""Release decision at its stated level, on held-out HELM questions (docs/release-level-plan.md).

python examples/release_level_test.py fetch CACHE        # 51 non-medical MMLU subjects
python examples/release_level_test.py run CACHE --out docs/assets/release-level-test.json
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import helm_medical_updates as helm  # noqa: E402
import update_gate_rematch as gates  # noqa: E402

from prediction_diff.release_compare import _release_decision  # noqa: E402

MMLU = (
    "abstract_algebra anatomy astronomy business_ethics clinical_knowledge college_biology "
    "college_chemistry college_computer_science college_mathematics college_medicine "
    "college_physics computer_security conceptual_physics econometrics electrical_engineering "
    "elementary_mathematics formal_logic global_facts high_school_biology high_school_chemistry "
    "high_school_computer_science high_school_european_history high_school_geography "
    "high_school_government_and_politics high_school_macroeconomics high_school_mathematics "
    "high_school_microeconomics high_school_physics high_school_psychology high_school_statistics "
    "high_school_us_history high_school_world_history human_aging human_sexuality "
    "international_law jurisprudence logical_fallacies machine_learning management marketing "
    "medical_genetics miscellaneous moral_disputes moral_scenarios nutrition philosophy "
    "prehistory professional_accounting professional_law professional_medicine "
    "professional_psychology public_relations security_studies sociology us_foreign_policy "
    "virology world_religions"
).split()
HELD_OUT = [s for s in MMLU if s not in helm.SUBJECTS]
SEED = 20261219
SUBJECT_DRAWS = 200
HALF_SAMPLES = 5
PER_CHECK = 6
OVERALL_DROP, SUBJECT_DROP = 0.01, 0.05
LEVELS = {"prediction_diff_95": 0.95, "prediction_diff_90": 0.90}
OTHERS = ["nemo_gate", "rift", "threshold"]
METHODS = list(LEVELS) + OTHERS


def fetch(cache: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    jobs = [(u, s) for u in helm.UPDATES for s in HELD_OUT]

    def one(job):
        (r_old, old, r_new, new, _), subject = job
        name = f"{helm.short(old)}__{helm.short(new)}"
        out = cache / name / f"{subject}.json"
        if out.exists():
            return
        try:
            a = helm.load_subject((r_old, old, subject))
            b = helm.load_subject((r_new, new, subject))
        except (
            ValueError,
            SystemExit,
        ) as exc:  # e.g. a question with two keyed answers
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({"same_prompts": False, "error": str(exc)[:200]}))
            return
        same = a["prompt"] == b["prompt"] and a["expected"] == b["expected"]
        ids = sorted(a["expected"])
        rec = {
            "same_prompts": same,
            "base": [int(a["observed"][k] == a["expected"][k]) for k in ids],
            "cand": [int(b["observed"][k] == b["expected"][k]) for k in ids],
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rec))

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, jobs))


def decide(base, cand, named) -> dict:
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
            }
        )
    out = {m: bool(_release_decision(rows, lvl)["shown_met"]) for m, lvl in LEVELS.items()}
    out["nemo_gate"] = bool(gates.nemo_go(base, cand, named))
    out["rift"] = bool(gates.rift_go(base, cand))
    out["threshold"] = bool(gates.threshold_go(base, cand, named))
    return out


def check(subjects: list, data: dict, rng) -> tuple[bool, dict]:
    """One release check: population = all questions of the drawn subjects."""
    pop = [(np.array(data[s]["base"]), np.array(data[s]["cand"])) for s in subjects]
    b_all, c_all = np.concatenate([p[0] for p in pop]), np.concatenate([p[1] for p in pop])
    harmful = b_all.mean() - c_all.mean() > OVERALL_DROP + 1e-12 or any(
        b.mean() - c.mean() > SUBJECT_DROP + 1e-12 for b, c in pop
    )
    go = {m: 0 for m in METHODS}
    for _ in range(HALF_SAMPLES):
        bs, cs, named, start = [], [], [], 0
        for s, (b, c) in zip(subjects, pop, strict=True):
            k = int(round(len(b) / 2))
            pick = np.sort(rng.choice(len(b), k, replace=False))
            bs.append(b[pick])
            cs.append(c[pick])
            named.append((s, list(range(start, start + k)), SUBJECT_DROP))
            start += k
        base, cand = np.concatenate(bs), np.concatenate(cs)
        named.insert(0, ("all", list(range(start)), OVERALL_DROP))
        for m, v in decide(base, cand, named).items():
            go[m] += int(v)
    return harmful, {m: go[m] / HALF_SAMPLES for m in METHODS}


def simulation_safety() -> dict:
    """Worst go rate of the 90% decision on the rematch's harmful conditions."""
    out = {}
    for c_index, cname in enumerate(gates.CONDITIONS):
        setting, rest, harmed = gates.CONDITIONS[cname]
        groups = gates.SETTINGS[setting]
        total = sum(size for size, _ in groups)
        rng = np.random.default_rng([gates.SEED, c_index])
        go = 0
        for _ in range(2000):
            base, cand, index_lists = gates.simulate(rng, groups, rest, harmed)
            named = gates.limits(groups, index_lists, total)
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
                    }
                )
            go += bool(_release_decision(rows, 0.90)["shown_met"])
        out[cname] = go / 2000
        print(cname, out[cname], file=sys.stderr, flush=True)
    return out


def run(cache: Path, out_path: Path) -> None:
    rng = np.random.default_rng(SEED)
    result: dict = {"plan": "docs/release-level-plan.md", "seed": SEED, "updates": {}}
    harm_go = {m: [] for m in METHODS}
    harmless_diff = []
    harmless_go = {m: [] for m in METHODS}
    for u in helm.UPDATES:
        name = f"{helm.short(u[1])}__{helm.short(u[3])}"
        data = {s: json.loads((cache / name / f"{s}.json").read_text()) for s in HELD_OUT}
        usable = [s for s in HELD_OUT if data[s]["same_prompts"]]
        rows = []
        for _ in range(SUBJECT_DRAWS):
            subjects = list(rng.choice(usable, PER_CHECK, replace=False))
            harmful, go = check(subjects, data, rng)
            rows.append({"subjects": subjects, "harmful": harmful, "go": go})
        h = [r for r in rows if r["harmful"]]
        n = [r for r in rows if not r["harmful"]]
        for r in h:
            for m in METHODS:
                harm_go[m].append(r["go"][m])
        for r in n:
            for m in METHODS:
                harmless_go[m].append(r["go"][m])
            harmless_diff.append(r["go"]["prediction_diff_90"] - r["go"]["prediction_diff_95"])
        result["updates"][name] = {
            "subjects_dropped": {
                s: data[s].get("error", "prompts differ") for s in HELD_OUT if s not in usable
            },
            "harmful_checks": len(h),
            "harmless_checks": len(n),
            "harmless_go": {
                m: float(np.mean([r["go"][m] for r in n])) if n else None for m in METHODS
            },
            "harmful_go": {
                m: float(np.mean([r["go"][m] for r in h])) if h else None for m in METHODS
            },
        }
        print(name, len(h), len(n), result["updates"][name]["harmless_go"], flush=True)
    d = np.array(harmless_diff)
    boot = np.random.default_rng(SEED)
    means = [d[boot.integers(0, len(d), len(d))].mean() for _ in range(10000)]
    worst = {m: float(np.mean(harm_go[m])) if harm_go[m] else None for m in METHODS}
    mean_ok = {m: float(np.mean(harmless_go[m])) for m in METHODS}
    sim = simulation_safety()
    sim_worst = max(v for c, v in sim.items() if c in gates.HARM)
    rule1 = bool(np.percentile(means, 2.5) > 0)
    rule2 = worst["prediction_diff_90"] is None or worst["prediction_diff_90"] <= 0.05
    rule3 = sim_worst <= 0.05
    safe = [m for m in METHODS if worst[m] is None or worst[m] <= 0.05]
    order = sorted(safe, key=lambda m: -mean_ok[m]) + sorted(
        (m for m in METHODS if m not in safe), key=lambda m: worst[m]
    )
    result.update(
        pooled_harmless_go=mean_ok,
        pooled_harmful_go=worst,
        diff_90_minus_95={
            "mean": float(d.mean()),
            "ci95": [
                float(np.percentile(means, 2.5)),
                float(np.percentile(means, 97.5)),
            ],
        },
        simulation_go_rate_90=sim,
        simulation_worst_harmful=sim_worst,
        rules={
            "more_harmless_ship": rule1,
            "safe_held_out": rule2,
            "safe_simulation": rule3,
            "harmful_checks_exist": bool(harm_go["rift"]),
        },
        passes=bool(rule1 and rule2 and rule3),
        rank=order,
    )
    out_path.write_text(json.dumps(result, indent=1) + "\n")
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "pooled_harmless_go",
                    "pooled_harmful_go",
                    "diff_90_minus_95",
                    "simulation_worst_harmful",
                    "rules",
                    "passes",
                    "rank",
                )
            },
            indent=1,
        )
    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("fetch", "run"))
    p.add_argument("cache", type=Path)
    p.add_argument("--out", type=Path, default=Path("docs/assets/release-level-test.json"))
    a = p.parse_args()
    fetch(a.cache) if a.action == "fetch" else run(a.cache, a.out)


if __name__ == "__main__":
    main()
