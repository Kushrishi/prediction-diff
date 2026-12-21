"""Updates of open medical language models on 1,089 medical MMLU questions, with a control.

Carries out examples/open_medical_models/PROTOCOL.md. The answers are the
per-question records that the Open LLM Leaderboard (v1) published on Hugging
Face for each model it ran.

    python examples/open_medical_models.py fetch OUT
    # then, for each folder P in OUT/updates and OUT/control:
    prediction-diff import P/policy.json P/predictions.csv P/report
    # and for each folder P in OUT/updates:
    prediction-diff import P/policy_subjects.json P/predictions.csv P/report_subjects
    prediction-diff discover P/policy.json P/predictions.csv \\
        --texts P/texts.csv --seed 0 --json P/discover.json
    python examples/open_medical_models.py summary OUT examples/open_medical_models/result.json

Question texts (MMLU, MIT licence) are written to ``texts.csv`` for the group
search only. Per-question files stay in OUT and are not committed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "helm_medical_updates", HERE / "helm_medical_updates.py"
)
helm = importlib.util.module_from_spec(_spec)
sys.modules["helm_medical_updates"] = helm
_spec.loader.exec_module(helm)

API = (
    "https://huggingface.co/api/datasets/open-llm-leaderboard-old/details_{}/tree/main?recursive=1"
)
FILE = "https://huggingface.co/datasets/open-llm-leaderboard-old/details_{}/resolve/main/{}"
SUBJECTS = helm.SUBJECTS
LETTERS = "ABCD"

# (old model, old run, new model, new run, kind), fixed in the protocol. A run is
# the timestamp folder of the leaderboard's details dataset.
UPDATES = (
    (
        "mistralai/Mistral-7B-Instruct-v0.1",
        "2023-10-10T06-38-48.353025",
        "BioMistral/BioMistral-7B",
        "2024-02-18T15-52-02.890599",
        "medical training of a general model",
    ),
    (
        "BioMistral/BioMistral-7B",
        "2024-02-18T15-52-02.890599",
        "BioMistral/BioMistral-7B-DARE",
        "2024-02-18T15-00-58.166641",
        "release by the same team",
    ),
    (
        "BioMistral/BioMistral-7B",
        "2024-02-18T15-52-02.890599",
        "BioMistral/BioMistral-7B-TIES",
        "2024-02-18T15-11-02.781867",
        "release by the same team",
    ),
    (
        "meta-llama/Meta-Llama-3-8B",
        "2024-04-19T01-26-07.544774",
        "aaditya/Llama3-OpenBioLLM-8B",
        "2024-04-29T05-04-48.709057",
        "medical training of a general model",
    ),
    (
        "meta-llama/Meta-Llama-3-8B",
        "2024-04-19T01-26-07.544774",
        "johnsnowlabs/JSL-MedLlama-3-8B-v2.0",
        "2024-05-25T10-20-35.334340",
        "medical training of a general model",
    ),
)
# The older-layout run whose gold answers fill in later runs that leave them empty.
GOLD_SOURCE = ("mistralai/Mistral-7B-Instruct-v0.1", "2023-10-10T06-38-48.353025")
GOLD: dict[str, str] = {}
# No-update control: the same model run again by the leaderboard.
CONTROL = (
    ("meta-llama/Meta-Llama-3-8B", "2024-04-19T01-26-07.544774", "2024-04-19T01-30-21.111444"),
    ("meta-llama/Meta-Llama-3-8B", "2024-04-19T01-26-07.544774", "2024-05-28T19-40-23.721752"),
    (
        "johnsnowlabs/JSL-MedLlama-3-8B-v2.0",
        "2024-05-25T10-20-35.334340",
        "2024-05-25T22-53-42.846462",
    ),
)


def repo(model: str) -> str:
    return model.replace("/", "__")


def short(model: str) -> str:
    return model.split("/")[1]


def listing(model: str) -> list[dict]:
    with urllib.request.urlopen(API.format(repo(model)), timeout=60) as response:
        return json.load(response)


def subject_file(files: list[dict], run: str, subject: str) -> dict:
    tag = f"hendrycksTest-{subject}|5_{run}.parquet"
    hits = [f for f in files if f["path"].startswith(run + "/") and f["path"].endswith(tag)]
    if len(hits) != 1:
        raise SystemExit(f"{run} {subject}: {len(hits)} files")
    return hits[0]


def load_subject(job: tuple[str, str, str, list[dict]]) -> dict:
    model, run, subject, files = job
    entry = subject_file(files, run, subject)
    url = FILE.format(repo(model), urllib.parse.quote(entry["path"]))
    with urllib.request.urlopen(url, timeout=300) as response:
        table = pq.read_table(io.BytesIO(response.read())).to_pylist()
    out: dict = {k: {} for k in ("prompt", "expected", "text", "observed", "runtime")}
    out["mismatches"] = 0
    out["file_sha256"] = (entry.get("lfs") or {}).get("oid", entry.get("oid"))
    seen: dict[str, int] = {}
    for row in table:
        digest = hashlib.sha256(row["full_prompt"].encode()).hexdigest()[:16]
        seen[digest] = seen.get(digest, 0) + 1
        case = f"{subject}/{digest}" + (f"-{seen[digest]}" if seen[digest] > 1 else "")
        # Two layouts: older runs store "gold" and "acc"; later ones "gold_index",
        # "metrics" and log-likelihoods that may be [value, is_greedy] pairs.
        scores = [p[0] if isinstance(p, (list, tuple)) else p for p in row["predictions"]]
        observed = LETTERS[max(range(len(scores)), key=scores.__getitem__)]
        prompt = hashlib.sha256(row["full_prompt"].encode()).hexdigest()
        gold = row["gold_index"] if "gold_index" in row else row["gold"]
        if isinstance(gold, list):
            gold = gold[0] if gold else None
        if gold is None:
            # Later runs leave the gold index empty. Take it from the older-layout run
            # with the same prompt; the "acc" check below still tests it per run.
            if prompt not in GOLD:
                raise SystemExit(f"{model} {run} {subject}: no gold answer for a prompt")
            expected = GOLD[prompt]
        else:
            expected = LETTERS[int(gold)]
        acc = row["metrics"]["acc"] if "metrics" in row else row["acc"]
        out["prompt"][case] = prompt
        out["expected"][case] = expected
        out["text"][case] = row["example"]
        out["observed"][case] = observed
        out["runtime"][case] = None
        out["mismatches"] += int(acc) != int(observed == expected)
    return out


def load_run(pool: ThreadPoolExecutor, model: str, run: str) -> tuple[dict, list[dict], str]:
    files = listing(model)
    parts = list(pool.map(load_subject, [(model, run, s, files) for s in SUBJECTS]))
    subjects = {
        s.replace("_", " "): set(p["expected"]) for s, p in zip(SUBJECTS, parts, strict=True)
    }
    shas = "".join(p.pop("file_sha256") or "" for p in parts)
    return helm.merge(parts), [subjects], shas


def fetch(args: argparse.Namespace) -> None:
    with ThreadPoolExecutor(6) as pool:
        gold_run, _, _ = load_run(pool, *GOLD_SOURCE)
        GOLD.update({gold_run["prompt"][k]: v for k, v in gold_run["expected"].items()})
        for old, old_run, new, new_run, _kind in UPDATES:
            a, (subjects,), _ = load_run(pool, old, old_run)
            b, _, _ = load_run(pool, new, new_run)
            name = f"{short(old)}__{short(new)}"
            label = f"{short(new)} replaces {short(old)}"
            print(name, helm.write_pair(args.out / "updates" / name, a, b, label, subjects))
        for model, first, second in CONTROL:
            a, _, sha_a = load_run(pool, model, first)
            b, _, sha_b = load_run(pool, model, second)
            name = f"{short(model)}__{second}"
            label = f"{short(model)} again, {second}"
            folder = args.out / "control" / name
            provenance = helm.write_pair(folder, a, b, label, None)
            provenance["copied"] = sha_a == sha_b
            (folder / "provenance.json").write_text(json.dumps(provenance, indent=1) + "\n")
            print(name, provenance)


def release_decision(folder: Path) -> dict | None:
    report = json.loads((folder / "report_subjects" / "report.json").read_text())
    candidate = report["candidate"]
    return (candidate.get("limit_evidence") or {}).get("release_decision")


def summary(args: argparse.Namespace) -> None:
    control = []
    for model, _first, second in CONTROL:
        folder = args.out / "control" / f"{short(model)}__{second}"
        provenance = json.loads((folder / "provenance.json").read_text())
        control.append({"model": short(model), "run": second, **provenance, **helm.counts(folder)})
    repeats = [c for c in control if not c["copied"]]
    wrong = sum(c["newly_wrong"] for c in repeats)
    questions = sum(c["questions"] for c in repeats)
    changed = sum(c["answers_changed"] for c in repeats)
    control_summary = {
        "repeats": len(control),
        "copied": len(control) - len(repeats),
        "questions": questions,
        "answers_changed": changed,
        "answers_changed_rate_interval": helm.exact_interval(changed, questions)
        if repeats
        else None,
        "negative_flip_rate": wrong / questions if repeats else None,
        "negative_flip_rate_interval": helm.exact_interval(wrong, questions) if repeats else None,
        "too_noisy": (changed / questions > 0.01) if repeats else None,
    }
    updates = []
    for old, old_run, new, new_run, kind in UPDATES:
        name = f"{short(old)}__{short(new)}"
        folder = args.out / "updates" / name
        provenance = json.loads((folder / "provenance.json").read_text())
        discover = json.loads((folder / "discover.json").read_text())
        row = {
            "baseline": old,
            "candidate": new,
            "kind": kind,
            "runs": [old_run, new_run],
            **helm.counts(folder),
            **helm.limit_row(folder),
            "subject_limits": helm.limit_row(folder, "report_subjects")["limits"],
            "release_decision": release_decision(folder),
            "groups_searched": discover["groups_enumerated"],
            "groups_testable": discover["groups_testable"],
            "groups_found_worse": len(discover["regressed_groups"]),
            "leaderboard_acc_disagreements": provenance["helm_exact_match_disagreements"],
        }
        reference = control_summary["negative_flip_rate_interval"]
        row["beyond_control"] = (
            None if reference is None else row["negative_flip_rate_interval"][0] > reference[1]
        )
        updates.append(row)
    result = {
        "protocol": "examples/open_medical_models/PROTOCOL.md",
        "control": control_summary,
        "control_repeats": control,
        "updates": updates,
    }
    args.result.write_text(json.dumps(result, indent=1) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    stages = parser.add_subparsers(dest="stage", required=True)
    one = stages.add_parser("fetch")
    one.add_argument("out", type=Path)
    two = stages.add_parser("summary")
    two.add_argument("out", type=Path)
    two.add_argument("result", type=Path)
    args = parser.parse_args()
    {"fetch": fetch, "summary": summary}[args.stage](args)


if __name__ == "__main__":
    main()
