"""Recheck of every result that used the 1,089 medical MMLU questions, without the repeats.

MMLU lists 78 questions under both clinical knowledge and college medicine, so the
"1,089 questions" of docs/vendor-updates-medical.md, docs/open-medical-models.md and
docs/helm-gate-comparison.md are 1,011 different ones. This post hoc correction keeps
every limit, level, seed and rule of those studies and changes one thing: a question
is counted once in any figure over the whole set. A subject keeps all the questions
MMLU lists under it. See docs/mmlu-repeats-correction.md.

    python examples/helm_medical_updates.py fetch HELM
    python examples/open_medical_models.py fetch OPEN
    python examples/mmlu_repeats_correction.py fetch HELD_OUT.json
    python examples/mmlu_repeats_correction.py run HELM OPEN HELD_OUT.json WORK \\
        --out docs/assets/mmlu-repeats-correction.json

Each study is computed twice, first with the repeats kept. That first pass must equal
the published result files, or the script stops. NeMo Evaluator's and rift-eval's
rules are written out here from their 0.3.0 and 1.0.0 sources (both depend only on
the counts of newly wrong and newly right answers), so neither package is needed.
WORK holds question texts for the group search and must not be committed.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path
from statistics import NormalDist

import numpy as np

from prediction_diff.flip_metrics import (
    clopper_pearson,
    mcnemar_exact_p,
    paired_difference_interval,
)
from prediction_diff.release_compare import add_limit_evidence

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import helm_medical_updates as helm  # noqa: E402
from release_level_test import HELD_OUT  # noqa: E402

ASSETS = HERE.parent / "docs" / "assets"
OVERALL_DROP, SUBJECT_DROP = 0.01, 0.05
GATE_SEED, GATE_DRAWS = 20261218, 1000
GATES = ("prediction_diff", "nemo_gate", "rift", "threshold")
LEVEL_SEED, SUBJECT_DRAWS, HALF_SAMPLES, PER_CHECK = 20261219, 200, 5, 6
LEVEL_METHODS = ("prediction_diff_95", "prediction_diff_90", "nemo_gate", "rift", "threshold")


def normal_text(text: str) -> str:
    return " ".join(text.split()).lower()


def first_copies(ids: list[str], text: dict[str, str], last: bool = False) -> list[str]:
    """One id per different question: the first copy (or the last) in id order."""
    kept: dict[str, str] = {}
    for k in ids:
        key = normal_text(text[k])
        if last or key not in kept:
            kept[key] = k
    return sorted(kept.values())


# The four gates. Every one depends only on counts: newly wrong, newly right, questions.


@cache
def shown_met(wrong: int, right: int, n: int, drop: float, level: float) -> bool:
    return paired_difference_interval(wrong, right, n, level)[0] >= -drop


@cache
def t_quantile(df: int) -> float:
    """97.5% point of Student's t (Cornish-Fisher expansion, error below 1e-6 for df >= 40)."""
    z = NormalDist().inv_cdf(0.975)
    return (
        z
        + (z**3 + z) / (4 * df)
        + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * df**2)
        + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * df**3)
        + (79 * z**9 + 776 * z**7 + 1482 * z**5 - 1920 * z**3 - 945 * z) / (92160 * df**4)
    )


@cache
def nemo_pass(wrong: int, right: int, n: int, drop: float) -> bool:
    """NeMo Evaluator 0.3.0: the paired t interval on the change lies within the limit."""
    mean = (right - wrong) / n
    variance = ((right + wrong) - n * mean**2) / (n - 1)
    lower = round(mean - t_quantile(n - 1) * math.sqrt(max(variance, 0.0) / n), 6)
    return -lower <= drop


@cache
def rift_pass(wrong: int, right: int) -> bool:
    """rift-eval 1.0.0: no significant drop by McNemar's exact test."""
    return not (mcnemar_exact_p(wrong, right) < 0.05 and right < wrong)


def decide(base: np.ndarray, cand: np.ndarray, named: list, level: float) -> dict:
    counts = []
    for _, idx, drop in named:
        change = cand[idx] - base[idx]
        counts.append((int((change < 0).sum()), int((change > 0).sum()), len(idx), drop))
    whole = next(c for c, (name, _, _) in zip(counts, named, strict=True) if name == "all")
    return {
        "prediction_diff": all(shown_met(*c, level) for c in counts),
        "nemo_gate": all(nemo_pass(*c) for c in counts),
        "rift": rift_pass(whole[0], whole[1]),
        "threshold": all((w - r) / n <= d + 1e-12 for w, r, n, d in counts),
    }


def truth(base: np.ndarray, cand: np.ndarray, named: list) -> dict:
    drops = {n: float(base[i].mean() - cand[i].mean()) for n, i, _ in named}
    return {"harmful": any(drops[n] > d + 1e-12 for n, _, d in named), "drops": drops}


# One pair of runs, as written by the two fetch scripts.


class Pair:
    def __init__(self, folder: Path):
        policy = json.loads((folder / "policy.json").read_text())
        self.expected = {c["case_id"]: c["expected"] for c in policy["cases"]}
        self.ids = sorted(self.expected)
        self.name = folder.name
        self.label = policy["declared_changes"]
        self.answers: dict[str, dict] = {"baseline": {}, "candidate": {}}
        with (folder / "predictions.csv").open(newline="") as handle:
            for row in csv.DictReader(handle):
                self.answers[row["release_id"]][row["case_id"]] = row["observed"]
        with (folder / "texts.csv").open(newline="") as handle:
            self.text = {row["case_id"]: row["text"] for row in csv.DictReader(handle)}
        self.subjects = {}
        if (folder / "policy_subjects.json").exists():
            slices = json.loads((folder / "policy_subjects.json").read_text())["slices"]
            self.subjects = {s["name"]: sorted(s["case_ids"]) for s in slices}
        self.once = first_copies(self.ids, self.text)
        self.other_copy = first_copies(self.ids, self.text, last=True)
        self.pos = {k: i for i, k in enumerate(self.ids)}
        self.base, self.cand = (
            np.array([int(self.answers[r][k] == self.expected[k]) for k in self.ids])
            for r in ("baseline", "candidate")
        )

    def named(self, whole: list[str]) -> list:
        out = [("all", [self.pos[k] for k in whole], OVERALL_DROP)]
        for name, members in self.subjects.items():
            out.append((name, [self.pos[k] for k in members], SUBJECT_DROP))
        return out

    def release_95(self, named: list) -> bool:
        return decide(self.base, self.cand, named, 0.95)["prediction_diff"]

    def figures(self, ids: list[str]) -> dict:
        old, new = self.answers["baseline"], self.answers["candidate"]
        row = self.limits({"all": ids}, OVERALL_DROP)[0]
        n = len(ids)
        return {
            "questions": n,
            "answers_changed": sum(old[k] != new[k] for k in ids),
            "newly_wrong": row["newly_wrong"],
            "newly_right": row["newly_right"],
            "accuracy_change": (row["newly_right"] - row["newly_wrong"]) / n,
            "negative_flip_rate": row["newly_wrong"] / n,
            "negative_flip_rate_interval": list(clopper_pearson(row["newly_wrong"], n)),
            "limit": row,
        }

    def limits(self, groups: dict[str, list[str]], drop: float) -> list[dict]:
        rows = []
        for name, members in groups.items():
            right = {
                r: {k for k in members if self.answers[r][k] == self.expected[k]}
                for r in ("baseline", "candidate")
            }
            rows.append(
                {
                    "name": name,
                    "count": len(members),
                    "baseline_accuracy": len(right["baseline"]) / len(members),
                    "candidate_accuracy": len(right["candidate"]) / len(members),
                    "regressed_case_ids": sorted(right["baseline"] - right["candidate"]),
                    "improved_case_ids": sorted(right["candidate"] - right["baseline"]),
                    "maximum_accuracy_drop": drop,
                }
            )
        add_limit_evidence(rows)
        return [
            {
                "name": r["name"],
                "questions": r["count"],
                "baseline_accuracy": r["baseline_accuracy"],
                "candidate_accuracy": r["candidate_accuracy"],
                "newly_wrong": len(r["regressed_case_ids"]),
                "newly_right": len(r["improved_case_ids"]),
                "accuracy_change_interval": r["accuracy_change_interval"],
                "evidence": r["evidence"],
                "cases_to_decide": r["cases_to_decide"],
            }
            for r in rows
        ]

    def discover(self, work: Path, ids: list[str]) -> dict:
        folder = work / self.name
        shutil.rmtree(folder, ignore_errors=True)
        policy = {
            "cases": [{"case_id": k, "expected": self.expected[k]} for k in ids],
            "slices": [{"name": "all", "case_ids": ids, "maximum_accuracy_drop": OVERALL_DROP}],
            "declared_changes": self.label,
        }
        folder.mkdir(parents=True)
        (folder / "policy.json").write_text(json.dumps(policy))
        with (folder / "predictions.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["release_id", "case_id", "observed"])
            for role in ("baseline", "candidate"):
                writer.writerows((role, k, self.answers[role][k]) for k in ids)
        with (folder / "texts.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["case_id", "text"])
            writer.writerows((k, self.text[k]) for k in ids)
        command = [
            *(sys.executable, "-m", "prediction_diff", "discover"),
            *(folder / "policy.json", folder / "predictions.csv"),
            *("--texts", folder / "texts.csv", "--seed", "0", "--json", folder / "found.json"),
        ]
        done = subprocess.run([str(c) for c in command], capture_output=True, text=True)
        if not (folder / "found.json").exists():
            raise SystemExit(f"{self.name}: {done.stderr}")
        found = json.loads((folder / "found.json").read_text())
        return {
            "groups_searched": found["groups_enumerated"],
            "groups_testable": found["groups_testable"],
            "groups_found_worse": len(found["regressed_groups"]),
        }


def must_equal(what: str, ours: object, published: object) -> None:
    same = (
        abs(ours - published) < 1e-9
        if isinstance(ours, float) and isinstance(published, (int, float))
        else ours == published
    )
    if not same:
        raise SystemExit(f"{what}: {ours} does not reproduce the published {published}")


def check_update(pair: Pair, whole: dict, subjects: list[dict], published: dict) -> None:
    for key in ("questions", "answers_changed", "newly_wrong", "newly_right"):
        must_equal(f"{pair.name} {key}", whole[key], published[key])
    rows = [(whole["limit"], published["limits"][0])]
    rows += list(zip(subjects, published.get("subject_limits", []), strict=bool(subjects)))
    for ours, theirs in rows:
        for key in ("evidence", "cases_to_decide", "baseline_accuracy", "candidate_accuracy"):
            must_equal(f"{pair.name} {ours['name']} {key}", ours[key], theirs[key])
        for a, b in zip(
            ours["accuracy_change_interval"], theirs["accuracy_change_interval"], strict=True
        ):
            must_equal(f"{pair.name} {ours['name']} interval", a, b)


def study(folder: Path, published: list[dict], work: Path | None) -> dict:
    """Overall limit, subject limits, group search and release decision of each update.

    WORK is None for the sets pooled with MedQA, which had no group search.
    """
    pairs = {p.name: Pair(p) for p in sorted(folder.iterdir())}
    out = {}
    for row in published:
        name = "__".join(row[k].split("/")[-1] for k in ("baseline", "candidate"))
        pair = pairs[name]
        shared = set(pair.ids) - set(pair.once)
        kept = pair.figures(pair.ids)
        subjects = pair.limits(pair.subjects, SUBJECT_DROP) if pair.subjects else []
        check_update(pair, kept, subjects, row)
        out[name] = {
            "with_repeats": kept,
            "corrected": pair.figures(pair.once),
            "corrected_other_copy": pair.figures(pair.other_copy),
        }
        if pair.subjects:
            without = {s: [k for k in m if k not in shared] for s, m in pair.subjects.items()}
            out[name]["subject_limits"] = subjects
            out[name]["subject_limits_repeats_left_out_of_college_medicine"] = pair.limits(
                without, SUBJECT_DROP
            )
            named = {"with_repeats": pair.named(pair.ids), "corrected": pair.named(pair.once)}
            for key, limits in named.items():
                out[name][key]["release_95"] = pair.release_95(limits)
            left_out = [
                (n, [i for i in idx if pair.ids[i] not in shared], d)
                for n, idx, d in named["corrected"]
            ]
            out[name]["release_95_repeats_left_out_of_college_medicine"] = pair.release_95(left_out)
    if work is not None:
        with ThreadPoolExecutor(4) as pool:
            jobs = [
                (n, key, pool.submit(pairs[n].discover, work / key, ids))
                for n in out
                for key, ids in (("with_repeats", pairs[n].ids), ("corrected", pairs[n].once))
            ]
        for name, key, job in jobs:
            out[name][key]["group_search"] = job.result()
    return out


def rank(go: dict[str, dict], harmful: dict[str, bool]) -> dict:
    """The rematch's rule: safe gates by mean harmless go rate, then the rest."""
    harm = [k for k in go if harmful[k]]
    fine = [k for k in go if not harmful[k]]
    worst = {m: max((go[k][m] for k in harm), default=0.0) for m in GATES}
    mean = {m: sum(go[k][m] for k in fine) / max(len(fine), 1) for m in GATES}
    safe = sorted((m for m in GATES if worst[m] <= 0.05), key=lambda m: -mean[m])
    rest = sorted((m for m in GATES if worst[m] > 0.05), key=lambda m: worst[m])
    return {
        "harmful_populations": harm,
        "worst_wrong_go_rate": worst,
        "mean_harmless_go_rate": mean,
        "primary_order": safe + rest,
    }


def gate_comparison(data: Path, once: bool, level: float) -> dict:
    """docs/helm-gate-comparison.md. The same draws are used with and without repeats."""
    part_a = {}
    for kind in ("updates", "pooled_medqa", "control"):
        for folder in sorted((data / kind).iterdir()):
            if kind == "control" and json.loads((folder / "provenance.json").read_text())["copied"]:
                continue
            pair = Pair(folder)
            named = pair.named(pair.once if once else pair.ids)
            part_a[f"{kind}/{folder.name}"] = {
                "questions": len(named[0][1]),
                "go": decide(pair.base, pair.cand, named, level),
                **truth(pair.base, pair.cand, named),
            }
    rng = np.random.default_rng(GATE_SEED)
    part_b, harmful = {}, {}
    for folder in sorted((data / "updates").iterdir()):
        pair = Pair(folder)
        harmful[folder.name] = part_a[f"updates/{folder.name}"]["harmful"]
        question = np.array([normal_text(pair.text[k]) for k in pair.ids])
        _, question = np.unique(question, return_inverse=True)
        go = dict.fromkeys(GATES, 0)
        for _ in range(GATE_DRAWS):
            drawn = [
                (n, np.sort(rng.choice(idx, int(round(0.5 * len(idx))), replace=False)), d)
                for n, idx, d in pair.named(pair.ids)[1:]
            ]
            whole = np.concatenate([idx for _, idx, _ in drawn])
            if once:
                whole = whole[np.unique(question[whole], return_index=True)[1]]
            for m, v in decide(
                pair.base, pair.cand, [("all", whole, OVERALL_DROP), *drawn], level
            ).items():
                go[m] += v
        part_b[folder.name] = {m: go[m] / GATE_DRAWS for m in GATES}
    return {"part_a": part_a, "part_b_go_rate": part_b, "rank": rank(part_b, harmful)}


def fetch(path: Path) -> None:
    """The held-out answers of docs/release-level-plan.md, with the question texts."""
    published = json.loads((ASSETS / "release-level-test.json").read_text())["updates"]

    def one(job: tuple) -> tuple:
        (r_old, old, r_new, new, _), subject = job
        name = f"{helm.short(old)}__{helm.short(new)}"
        a = helm.load_subject((r_old, old, subject))
        b = helm.load_subject((r_new, new, subject))
        if a["prompt"] != b["prompt"] or a["expected"] != b["expected"]:
            raise SystemExit(f"{name} {subject}: prompts differ")
        ids = sorted(a["expected"])
        return (
            name,
            subject,
            {
                "text": [a["text"][k] for k in ids],
                "base": [int(a["observed"][k] == a["expected"][k]) for k in ids],
                "cand": [int(b["observed"][k] == b["expected"][k]) for k in ids],
            },
        )

    jobs = [
        (u, s)
        for u in helm.UPDATES
        for s in HELD_OUT
        if s not in published[f"{helm.short(u[1])}__{helm.short(u[3])}"]["subjects_dropped"]
    ]
    out: dict = defaultdict(dict)
    with ThreadPoolExecutor(12) as pool:
        for name, subject, record in pool.map(one, jobs):
            out[name][subject] = record
    path.write_text(json.dumps(out))


def release_level(data: dict, order: list[str], once: bool) -> dict:
    """docs/release-level-plan.md on held-out subjects, repeats within a subject removed."""
    rng = np.random.default_rng(LEVEL_SEED)
    go = {True: defaultdict(list), False: defaultdict(list)}
    checks = {}
    for name in order:
        arrays = {}
        for subject, d in data[name].items():
            keep = np.arange(len(d["text"]))
            if once:
                texts = np.array([normal_text(t) for t in d["text"]])
                keep = np.sort(np.unique(texts, return_index=True)[1])
            arrays[subject] = (np.array(d["base"])[keep], np.array(d["cand"])[keep])
        usable = list(arrays)
        harmful_checks = 0
        for _ in range(SUBJECT_DRAWS):
            pop = [arrays[s] for s in rng.choice(usable, PER_CHECK, replace=False)]
            whole = [np.concatenate(side) for side in zip(*pop, strict=True)]
            harmful = bool(
                whole[0].mean() - whole[1].mean() > OVERALL_DROP + 1e-12
                or any(b.mean() - c.mean() > SUBJECT_DROP + 1e-12 for b, c in pop)
            )
            harmful_checks += harmful
            total = dict.fromkeys(LEVEL_METHODS, 0)
            for _ in range(HALF_SAMPLES):
                bs, cs, named, start = [], [], [], 0
                for i, (b, c) in enumerate(pop):
                    k = int(round(len(b) / 2))
                    pick = np.sort(rng.choice(len(b), k, replace=False))
                    bs.append(b[pick])
                    cs.append(c[pick])
                    named.append((str(i), np.arange(start, start + k), SUBJECT_DROP))
                    start += k
                base, cand = np.concatenate(bs), np.concatenate(cs)
                named.insert(0, ("all", np.arange(start), OVERALL_DROP))
                found = decide(base, cand, named, 0.95)
                found["prediction_diff_95"] = found.pop("prediction_diff")
                found["prediction_diff_90"] = decide(base, cand, named, 0.90)["prediction_diff"]
                for m, v in found.items():
                    total[m] += v
            for m in LEVEL_METHODS:
                go[harmful][m].append(total[m] / HALF_SAMPLES)
        checks[name] = harmful_checks
    gain = np.array(go[False]["prediction_diff_90"]) - np.array(go[False]["prediction_diff_95"])
    boot = np.random.default_rng(LEVEL_SEED)
    means = [gain[boot.integers(0, len(gain), len(gain))].mean() for _ in range(10000)]
    harmless = {m: float(np.mean(go[False][m])) for m in LEVEL_METHODS}
    harm = {m: float(np.mean(go[True][m])) for m in LEVEL_METHODS}
    safe = sorted((m for m in LEVEL_METHODS if harm[m] <= 0.05), key=lambda m: -harmless[m])
    rest = sorted((m for m in LEVEL_METHODS if harm[m] > 0.05), key=lambda m: harm[m])
    return {
        "harmful_checks": checks,
        "pooled_harmless_go": harmless,
        "pooled_harmful_go": harm,
        "gain_of_90_over_95": [float(gain.mean()), *map(float, np.percentile(means, [2.5, 97.5]))],
        "rank": safe + rest,
    }


def open_control(folder: Path, published: dict, key: str) -> dict:
    total = {"questions": 0, "answers_changed": 0, "newly_wrong": 0}
    repeats = {}
    for path in sorted(folder.iterdir()):
        pair = Pair(path)
        row = pair.figures(getattr(pair, key))
        repeats[pair.name] = {k: row[k] for k in total}
        for k in total:
            total[k] += row[k]
    n = total["questions"]
    if key == "ids":
        must_equal("control questions", n, published["questions"])
        must_equal("control changed", total["answers_changed"], published["answers_changed"])
    return {
        **total,
        "repeats": repeats,
        "answers_changed_rate": total["answers_changed"] / n,
        "answers_changed_rate_interval": list(clopper_pearson(total["answers_changed"], n)),
        "negative_flip_rate": total["newly_wrong"] / n,
        "negative_flip_rate_interval": list(clopper_pearson(total["newly_wrong"], n)),
        "above_the_1_percent_ceiling": total["answers_changed"] / n > 0.01,
    }


def run(args: argparse.Namespace) -> None:
    vendor = json.loads((HERE / "helm_medical_updates" / "result.json").read_text())
    openm = json.loads((HERE / "open_medical_models" / "result.json").read_text())
    gates = json.loads((ASSETS / "helm-gate-comparison.json").read_text())
    level = json.loads((ASSETS / "release-level-test.json").read_text())
    held_out = json.loads(args.held_out.read_text())
    order = list(level["updates"])
    pooled = [
        {**u["with_medqa"], **{k: u[k] for k in ("baseline", "candidate")}}
        for u in vendor["updates"]
        if "with_medqa" in u
    ]
    result = {
        "note": "docs/mmlu-repeats-correction.md",
        "status": "post hoc correction; the original result files are unchanged",
        "vendor_updates": study(args.helm / "updates", vendor["updates"], args.work / "helm"),
        "vendor_updates_with_medqa": study(args.helm / "pooled_medqa", pooled, None),
        "open_models": study(args.open / "updates", openm["updates"], args.work / "open"),
        "open_models_control": {
            "with_repeats": open_control(args.open / "control", openm["control"], "ids"),
            "corrected": open_control(args.open / "control", openm["control"], "once"),
        },
        "gate_comparison": {
            "with_repeats": gate_comparison(args.helm, False, 0.95),
            "corrected": gate_comparison(args.helm, True, 0.95),
            "corrected_at_the_90_level_used_since": gate_comparison(args.helm, True, 0.90),
        },
        "release_level_test": {
            "with_repeats": release_level(held_out, order, False),
            "corrected": release_level(held_out, order, True),
        },
    }
    kept = result["gate_comparison"]["with_repeats"]
    for name, row in gates["part_a"].items():
        must_equal(f"gates {name}", kept["part_a"][name]["go"], row["go"])
    for name, row in gates["part_b"].items():
        must_equal(f"gates {name}", kept["part_b_go_rate"][name], row["go_rate"])
    kept = result["release_level_test"]["with_repeats"]
    for key in ("pooled_harmless_go", "pooled_harmful_go"):
        for m in LEVEL_METHODS:
            must_equal(f"release level {key} {m}", kept[key][m], level[key][m])
    must_equal("release level rank", kept["rank"], level["rank"])
    result["published_results_reproduced"] = True
    args.out.write_text(json.dumps(result, indent=1) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    stages = parser.add_subparsers(dest="stage", required=True)
    one = stages.add_parser("fetch")
    one.add_argument("held_out", type=Path)
    two = stages.add_parser("run")
    for name in ("helm", "open", "held_out", "work"):
        two.add_argument(name, type=Path)
    two.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    fetch(args.held_out) if args.stage == "fetch" else run(args)


if __name__ == "__main__":
    main()
