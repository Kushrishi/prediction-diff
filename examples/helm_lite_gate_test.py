"""Release gates on HELM Lite updates outside medicine (docs/helm-lite-gate-plan.md).

python examples/helm_lite_gate_test.py fetch CACHE            # the three test updates
python examples/helm_lite_gate_test.py run CACHE --out docs/assets/helm-lite-gate-test.json
python examples/helm_lite_gate_test.py fetch CACHE --dry-run  # Claude 3.5 Sonnet, not test data

A group enters only if both runs exist under the same run name apart from the model
and every question's stored prompt is identical; anything else is dropped and listed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import helm_medical_updates as helm  # noqa: E402
import release_level_test as rlt  # noqa: E402

LITE = "lite/benchmark_output/runs/"
MATH = (
    "algebra counting_and_probability geometry intermediate_algebra number_theory "
    "prealgebra precalculus"
).split()
LEGAL = (
    "abercrombie corporate_lobbying function_of_decision_section "
    "international_citizenship_questions proa"
).split()
# group -> (run name before ",model=" or with {model}, HELM's per-question main metric)
GROUPS = {
    "openbookqa": (
        "commonsense:dataset=openbookqa,method=multiple_choice_joint,model={model}",
        "exact_match",
    ),
    "gsm8k": ("gsm:model={model}{gsm}", "final_number_exact_match"),
    **{
        f"math_{s}": (
            f"math:subject={s},level=1,use_official_examples=False,"
            "use_chain_of_thought=True,model={model}",
            "math_equiv_chain_of_thought",
        )
        for s in MATH
    },
    **{
        f"legal_{s}": (f"legalbench:subset={s},model={{model}}", "quasi_exact_match") for s in LEGAL
    },
}
# (old release, old model, new release, new model), fixed in the plan.
UPDATES = (
    ("v1.4.0", "openai_gpt-4o-2024-05-13", "v1.10.0", "openai_gpt-4o-2024-08-06"),
    ("v1.5.0", "google_gemini-1.5-pro-001", "v1.10.0", "google_gemini-1.5-pro-002"),
    ("v1.5.0", "google_gemini-1.5-flash-001", "v1.10.0", "google_gemini-1.5-flash-002"),
)
# Not a test update: used only to check the loader before the test data is fetched.
DRY_RUN = (
    (
        "v1.5.0",
        "anthropic_claude-3-5-sonnet-20240620",
        "v1.10.0",
        "anthropic_claude-3-5-sonnet-20241022",
    ),
)
SEED = 20261220
PER_CHECK = 4


def run_name(group: str, model: str, gsm: str) -> str:
    template, _ = GROUPS[group]
    return template.format(model=model, gsm=gsm)


def find_run(release: str, group: str, model: str) -> str | None:
    """The stored run of this group; GSM8K runs differ only in a ',stop=none' suffix."""
    for gsm in ("", ",stop=none"):
        name = run_name(group, model, gsm)
        try:
            helm.get(f"{LITE}{release}/{name}/run_spec.json")
            return name
        except urllib.error.HTTPError:
            continue
    return None


def read_run(path: str, metric: str) -> dict:
    """instance id -> (prompt hash, 0/1 correct) from one stored run."""
    requests = helm.get(f"{path}/display_requests.json")
    predictions = helm.get(f"{path}/display_predictions.json")
    return parse_run(requests, predictions, metric)


def parse_run(requests: list, predictions: list, metric: str) -> dict:
    prompts: dict[str, str] = {}
    for r in requests:
        if r.get("train_trial_index", 0) != 0:
            continue
        text = json.dumps([r["request"].get("prompt"), r["request"].get("messages")])
        if r["instance_id"] in prompts:
            raise ValueError(f"instance {r['instance_id']} requested twice")
        prompts[r["instance_id"]] = hashlib.sha256(text.encode()).hexdigest()
    correct: dict[str, int] = {}
    for p in predictions:
        if p.get("train_trial_index", 0) != 0:
            continue
        value = p["stats"].get(metric)
        if value is None:
            raise ValueError(f"instance {p['instance_id']} has no {metric}")
        if value not in (0, 1, 0.0, 1.0):
            raise ValueError(f"{metric} is not 0 or 1: {value}")
        correct[p["instance_id"]] = int(value)
    if set(correct) != set(prompts):
        raise ValueError("predictions and requests cover different questions")
    return {k: (prompts[k], correct[k]) for k in sorted(correct)}


def pair_group(old: dict, new: dict) -> dict:
    """Aligned 0/1 answers if the two runs asked the same questions with the same prompts."""
    if set(old) != set(new):
        return {"same_prompts": False, "error": "different questions"}
    ids = sorted(old)
    same = all(old[k][0] == new[k][0] for k in ids)
    return {
        "same_prompts": same,
        "ids": ids,
        "base": [old[k][1] for k in ids],
        "cand": [new[k][1] for k in ids],
        **({} if same else {"error": "prompts differ"}),
    }


def fetch(cache: Path, updates) -> None:
    for old_rel, old_model, new_rel, new_model in updates:
        folder = cache / f"{helm.short(old_model)}__{helm.short(new_model)}"
        folder.mkdir(parents=True, exist_ok=True)
        for group, (_, metric) in GROUPS.items():
            out = folder / f"{group}.json"
            if out.exists():
                continue
            a = find_run(old_rel, group, old_model)
            b = find_run(new_rel, group, new_model)
            if a is None or b is None:
                record = {"same_prompts": False, "error": "run missing"}
            elif a.replace(old_model, "M") != b.replace(new_model, "M"):
                record = {"same_prompts": False, "error": f"run names differ: {a} / {b}"}
            else:
                try:
                    record = pair_group(
                        read_run(f"{LITE}{old_rel}/{a}", metric),
                        read_run(f"{LITE}{new_rel}/{b}", metric),
                    )
                except ValueError as exc:
                    record = {"same_prompts": False, "error": str(exc)}
                record["runs"] = [f"{old_rel}/{a}", f"{new_rel}/{b}"]
            out.write_text(json.dumps(record) + "\n")
            note = record["error"] if "error" in record else f"{len(record['ids'])} questions"
            print(folder.name, group, note)


def run(cache: Path, out_path: Path, updates) -> dict:
    rng = np.random.default_rng(SEED)
    result: dict = {"plan": "docs/helm-lite-gate-plan.md", "seed": SEED, "updates": {}}
    harm_go = {m: [] for m in rlt.METHODS}
    harmless_go = {m: [] for m in rlt.METHODS}
    for _, old_model, _, new_model in updates:
        name = f"{helm.short(old_model)}__{helm.short(new_model)}"
        data = {g: json.loads((cache / name / f"{g}.json").read_text()) for g in GROUPS}
        usable = [g for g in GROUPS if data[g]["same_prompts"]]
        rows = []
        if len(usable) >= PER_CHECK:
            for _ in range(rlt.SUBJECT_DRAWS):
                groups = list(rng.choice(usable, PER_CHECK, replace=False))
                harmful, go = rlt.check(groups, data, rng)
                rows.append({"groups": groups, "harmful": harmful, "go": go})
        h = [r for r in rows if r["harmful"]]
        n = [r for r in rows if not r["harmful"]]
        for r in h:
            for m in rlt.METHODS:
                harm_go[m].append(r["go"][m])
        for r in n:
            for m in rlt.METHODS:
                harmless_go[m].append(r["go"][m])
        result["updates"][name] = {
            "groups_used": {g: len(data[g]["ids"]) for g in usable},
            "groups_dropped": {g: data[g].get("error") for g in GROUPS if g not in usable},
            "harmful_checks": len(h),
            "harmless_checks": len(n),
            "harmless_go": {
                m: float(np.mean([r["go"][m] for r in n])) if n else None for m in rlt.METHODS
            },
            "harmful_go": {
                m: float(np.mean([r["go"][m] for r in h])) if h else None for m in rlt.METHODS
            },
        }
        print(name, len(h), len(n), result["updates"][name]["harmless_go"], flush=True)
    worst = {m: float(np.mean(harm_go[m])) if harm_go[m] else None for m in rlt.METHODS}
    mean_ok = {m: float(np.mean(harmless_go[m])) if harmless_go[m] else None for m in rlt.METHODS}
    boot = np.random.default_rng(SEED)
    interval = {}
    for m in rlt.METHODS:
        v = np.array(harmless_go[m])
        if v.size:
            means = [v[boot.integers(0, v.size, v.size)].mean() for _ in range(10000)]
            interval[m] = [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]
    ranked = [m for m in rlt.METHODS if m != "prediction_diff_95"]
    safe = [m for m in ranked if worst[m] is None or worst[m] <= 0.05]
    order = sorted(safe, key=lambda m: -(mean_ok[m] or 0)) + sorted(
        (m for m in ranked if m not in safe), key=lambda m: worst[m]
    )
    result.update(
        pooled_harmless_go=mean_ok,
        pooled_harmless_go_ci95=interval,
        pooled_harmful_go=worst,
        harmful_checks_exist=bool(harm_go["rift"]),
        rank=order,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=1) + "\n")
    print(
        json.dumps(
            {k: result[k] for k in ("pooled_harmless_go", "pooled_harmful_go", "rank")}, indent=1
        )
    )
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("fetch", "run"))
    p.add_argument("cache", type=Path)
    p.add_argument("--out", type=Path, default=Path("docs/assets/helm-lite-gate-test.json"))
    p.add_argument(
        "--dry-run", action="store_true", help="Claude 3.5 Sonnet update only (not test data)"
    )
    a = p.parse_args()
    updates = DRY_RUN if a.dry_run else UPDATES
    if a.action == "fetch":
        fetch(a.cache, updates)
    else:
        run(a.cache, a.out, updates)


if __name__ == "__main__":
    main()
