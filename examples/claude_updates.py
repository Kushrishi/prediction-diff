"""Two Claude updates on public medical exam questions, each version rerun as its own control.

Carries out examples/claude_updates/PROTOCOL.md.

    python examples/claude_updates.py data OUT          # public questions, no model call
    python examples/claude_updates.py design            # power and interval check, simulated
    python examples/claude_updates.py dry-run OUT       # whole pipeline on a local fake server
    python examples/claude_updates.py freeze OUT        # after the independent check
    python examples/claude_updates.py preflight OUT     # models exist, free
    python examples/claude_updates.py run OUT --stage pilot --confirm-spend
    python examples/claude_updates.py run OUT --stage a --confirm-spend --console-cost X
    python examples/claude_updates.py run OUT --stage b --confirm-spend --console-cost X
    python examples/claude_updates.py summary OUT examples/claude_updates/result.json \\
        --console-cost X

Only ``run`` can spend money. It needs the frozen plan, ``--confirm-spend``, the key in
``PD_STUDY_API_KEY`` and ``--prices-checked`` with today's date. ``--console-cost`` is what
the Console shows for the workspace, in US dollars. The spend limit of that workspace is the
hard cap; the log kept here is a second line of defence. The Message Batches API is called
with the standard library. After a lost reply, creating a batch is never tried again
automatically, because that could pay twice.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import datetime
import hashlib
import json
import math
import os
import re
import string
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from prediction_diff.flip_metrics import clopper_pearson, paired_difference_interval

HERE = Path(__file__).resolve().parent / "claude_updates"
API = "https://api.anthropic.com"
API_VERSION = "2026-10-21"
KEY_NAME = "PD_STUDY_API_KEY"

# Batch prices in USD per million tokens (input, output), read 24 December 2026 from
# https://platform.claude.com/docs/en/about-claude/pricing. Rechecked before the first call.
PRICES = {
    "claude-haiku-4-5": (0.50, 2.50),
    "claude-haiku-5-5": (0.05, 0.25),
    "claude-sonnet-5-5": (1.00, 5.00),
    "claude-sonnet-5-6": (1.00, 5.00),
}
CAP_USD = 30.00
# The log and the Console may differ by this share of the log, or this many dollars if larger.
CONSOLE_SHARE, CONSOLE_USD = 0.05, 0.25
STATE = Path.home() / ".pd-study"  # one lock and one registered OUT folder per machine
SEED = 20270103
PARTS = {
    "a": {
        "old": "claude-haiku-4-5",
        "new": "claude-haiku-5-5",
        "runs": 3,
        "max_tokens": 16,
        "extra": {"thinking": {"type": "disabled"}},
        "chunk": 250,
    },
    "b": {
        "old": "claude-sonnet-5-5",
        "new": "claude-sonnet-5-6",
        "runs": 2,
        "max_tokens": 4096,
        "extra": {"thinking": {"type": "adaptive"}, "output_config": {"effort": "medium"}},
        "chunk": 25,
    },
}
B_SIZES = (1000, 500)
PILOT_SET = "pilot"  # "pilot2" only after an amendment, for the one repeat allowed
PILOT_QUESTIONS = 50
PILOT_MIN_READABLE = 49
PILOT_MAX_TRUNCATED = 1
MAX_MISSING = 0.01
MAX_ATTEMPTS = 3
OPEN_BATCHES = 8
LIMIT = 0.01
NO_ANSWER = "no answer"
INSTRUCTION = (
    "Answer this multiple-choice question. Reply with only the letter of the single best option."
)
MEDXPERT = (
    "https://huggingface.co/datasets/TsinghuaC3I/MedXpertQA/resolve/"
    "7e7c465a68eb2b866926bfa59c8c9d17a8daba65/Text/test.jsonl",
    "07ea977f7e326909b51c883b65f6ad7f399fc6db07408ef3630f4e3048ec71b2",
)
MEDQA_TEST = (
    "https://huggingface.co/datasets/GBaker/MedQA-USMLE-4-options/resolve/main/"
    "phrases_no_exclude_test.jsonl",
    "c3b905ccfa66152dc25afbcb2c10e86c0bdb208824f0658fcdb2c040f60a2beb",
)


class Stop(RuntimeError):
    """A pre-set stop rule fired, or the state on disk is not safe to continue from."""


# --- questions -----------------------------------------------------------------------------


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pinned(url: str, sha256: str) -> list[dict]:
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    if digest(data) != sha256:
        raise Stop(f"{url}: contents changed since the plan was written")
    return [json.loads(line) for line in data.decode().splitlines() if line.strip()]


def stem(text: str) -> str:
    return re.sub(r"\W+", "", text.lower())[:120]


def order(ids: list[str]) -> list[str]:
    """A fixed random order, so any cut-off leaves a random subset of the questions."""
    return sorted(ids, key=lambda k: digest(f"{SEED}/{k}".encode()))


def lettered(question: str, options: list[str]) -> str:
    lines = [f"{string.ascii_uppercase[k]}. {text}" for k, text in enumerate(options)]
    return "\n".join([question.strip(), "", *lines])


def helm_questions(run: str, prefix: str, source: str) -> list[dict]:
    import helm_medical_updates as helm

    rows = []
    for item in helm.get(f"{run}/instances.json"):
        options = [ref["output"]["text"] for ref in item["references"]]
        (right,) = [k for k, ref in enumerate(item["references"]) if "correct" in ref["tags"]]
        rows.append(
            {
                "id": prefix + item["id"],
                "set": source,
                "text": lettered(item["input"]["text"], options),
                "options": len(options),
                "expected": string.ascii_uppercase[right],
            }
        )
    return rows


def data(args: argparse.Namespace) -> None:
    import helm_medical_updates as helm

    model = "openai_gpt-4o-2024-08-06"
    medqa = helm_questions(helm.medqa_run("v1.10.0", model), "medqa/", "MedQA")
    mmlu = []
    for subject in helm.SUBJECTS:
        run = helm.mmlu_run("v1.10.0", model, subject)
        mmlu += helm_questions(run, f"{subject}/", "medical MMLU")
    expert = [
        {
            "id": f"medxpertqa/{row['id']}",
            "set": "MedXpertQA",
            "text": row["question"].strip(),
            "options": len(row["options"]),
            "expected": row["label"],
        }
        for row in pinned(*MEDXPERT)
    ]
    kept, seen, dropped = [], set(), []
    for row in medqa + mmlu + expert:
        # MMLU's short stems are shared by different questions, so its key is the whole text.
        # MMLU itself holds 78 questions twice, in clinical knowledge and college medicine.
        key = digest(row["text"].encode()) if row["set"] == "medical MMLU" else stem(row["text"])
        if key in seen:
            dropped.append(row["id"])
        else:
            seen.add(key)
            kept.append(row)
    pilot = []
    for k, row in enumerate(pinned(*MEDQA_TEST)):
        if stem(row["question"]) not in seen:
            letters = sorted(row["options"])
            text = lettered(row["question"], [row["options"][x] for x in letters])
            pilot.append(
                {
                    "id": f"pilot/{k}",
                    "set": "pilot",
                    "text": text,
                    "options": len(letters),
                    "expected": row["answer_idx"],
                }
            )
    first = order([row["id"] for row in pilot])[: 2 * PILOT_QUESTIONS]
    chosen = {k: "pilot" if n < PILOT_QUESTIONS else "pilot2" for n, k in enumerate(first)}
    args.out.mkdir(parents=True, exist_ok=True)
    pilot = [{**row, "set": chosen[row["id"]]} for row in pilot if row["id"] in chosen]
    lines = [json.dumps(row) for row in kept + pilot]
    (args.out / "questions.jsonl").write_text("\n".join(lines) + "\n")
    sizes: dict[str, int] = {}
    for row in kept:
        sizes[row["set"]] = sizes.get(row["set"], 0) + 1
    record = {
        "main": sizes,
        "pilot": PILOT_QUESTIONS,
        "pilot_spare": len(chosen) - PILOT_QUESTIONS,
        "dropped_as_duplicates": sorted(dropped),
        "questions_sha256": digest((args.out / "questions.jsonl").read_bytes()),
    }
    (args.out / "data.json").write_text(json.dumps(record, indent=1) + "\n")
    print(json.dumps(record, indent=1))


def load_questions(out: Path) -> dict[str, dict]:
    rows = [json.loads(x) for x in (out / "questions.jsonl").read_text().splitlines()]
    return {row["id"]: row for row in rows}


# --- answers -------------------------------------------------------------------------------


def read_letter(text: str, options: int) -> str:
    """The option letter if the reply starts with one standing alone, else NO_ANSWER."""
    match = re.match(r"[\s*(\[]*([A-Z])(?=\s*$|[.):\]*\n])", text)
    if match and match.group(1) in string.ascii_uppercase[:options]:
        return match.group(1)
    return NO_ANSWER


# --- budget --------------------------------------------------------------------------------


class Ledger:
    """Append-only cost log. Money is reserved at its upper bound before a batch is created."""

    def __init__(self, path: Path, cap: float = CAP_USD):
        self.path, self.cap = path, cap
        self.rows = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    def add(self, **row: object) -> None:
        row["time"] = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
        with self.path.open("a") as handle:
            handle.write(json.dumps(row) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.rows.append(row)

    def state(self) -> dict[str, dict]:
        """Latest facts for each chunk."""
        chunks: dict[str, dict] = {}
        for row in self.rows:
            if "chunk" in row:
                chunks.setdefault(row["chunk"], {}).update(row)
        return chunks

    def spent(self) -> float:
        return sum(c["cost"] for c in self.state().values() if c["event"] == "settled")

    def committed(self) -> float:
        """Settled cost, plus the full reservation of every batch not yet settled."""
        chunks = self.state().values()
        held = sum(c["reserve"] for c in chunks if c["event"] in ("reserved", "created"))
        return self.spent() + held

    def fits(self, reserve: float) -> bool:
        return self.committed() + reserve <= self.cap

    def reserve(self, chunk: str, amount: float, requests: int) -> None:
        if not self.fits(amount):
            raise Stop(f"{chunk}: reserving ${amount:.2f} would pass the ${self.cap:.2f} cap")
        self.add(event="reserved", chunk=chunk, reserve=amount, requests=requests)


def upper_bound(requests: list[dict]) -> float:
    """Most a batch can cost: a token is at least one byte, and output stops at max_tokens."""
    total = 0.0
    for request in requests:
        params = request["params"]
        price_in, price_out = PRICES[params["model"]]
        size = len(params["messages"][0]["content"].encode()) + 1000
        total += (size * price_in + params["max_tokens"] * price_out) / 1e6
    return total


def actual_cost(model: str, usage: dict) -> float:
    if usage.get("cache_creation_input_tokens") or usage.get("cache_read_input_tokens"):
        raise Stop("the reply reports cached tokens, which this plan does not price")
    price_in, price_out = PRICES[model]
    return (usage["input_tokens"] * price_in + usage["output_tokens"] * price_out) / 1e6


def check_console(ledger: Ledger, console: float | None, before: str) -> dict:
    """Stop if the log and the bill disagree, which would mean the log cannot guard the cap."""
    if console is None:
        raise Stop("read the workspace's cost in the Console and pass --console-cost")
    allowed = max(CONSOLE_SHARE * ledger.spent(), CONSOLE_USD)
    row = {"before": before, "log": ledger.spent(), "console": console}
    ledger.add(event="console", **row)
    if abs(ledger.spent() - console) > allowed:
        raise Stop(
            f"the log says ${ledger.spent():.2f} and the Console ${console:.2f}, "
            f"more than ${allowed:.2f} apart. The Console can lag; look again, then find out why"
        )
    return row


@contextlib.contextmanager
def only_run(out: Path):
    """One process at a time and one OUT folder ever, so that there is one log and one cap."""
    import fcntl

    STATE.mkdir(mode=0o700, exist_ok=True)
    with (STATE / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Stop("another run of this study is going on") from None
        record = STATE / "folder"
        if not record.exists():
            if (out / "ledger.jsonl").exists():
                raise Stop(f"{out} has a cost log but was never registered in {STATE}")
            (out / "ledger.jsonl").touch()
            record.write_text(f"{out.resolve()}\n")
        if record.read_text().strip() != str(out.resolve()):
            raise Stop(f"this study already runs in {record.read_text().strip()}")
        if not (out / "ledger.jsonl").exists():
            raise Stop(f"the cost log of {out} is gone, so what was spent is unknown")
        yield


# --- API -----------------------------------------------------------------------------------


class Client:
    def __init__(self, base: str, key: str, wait: float = 60.0):
        local = base.startswith("http://127.0.0.1:")
        if base != API and not local:
            raise Stop("requests may go only to Anthropic's API or the local fake server")
        self.base, self.key, self.wait = base, key, wait

    def call(self, method: str, url: str, body: dict | None = None, tries: int = 4) -> bytes:
        if not url.startswith(self.base + "/"):
            raise Stop(f"refusing to send the key to {url}")
        headers = {"x-api-key": self.key, "anthropic-version": API_VERSION}
        payload = None
        if body is not None:
            headers["content-type"] = "application/json"
            payload = json.dumps(body).encode()
        for attempt in range(tries):
            request = urllib.request.Request(url, payload, headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=300) as response:
                    return response.read()
            except urllib.error.HTTPError as error:
                if attempt + 1 == tries or error.code < 500 and error.code != 429:
                    raise
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt + 1 == tries:
                    raise
            time.sleep(self.wait * 2**attempt / 4)
        raise AssertionError("unreachable")

    def model(self, name: str) -> dict:
        return json.loads(self.call("GET", f"{self.base}/v1/models/{name}"))

    def create(self, requests: list[dict]) -> dict:
        # One try only: a second could create, and pay for, the same batch again.
        url = f"{self.base}/v1/messages/batches"
        return json.loads(self.call("POST", url, {"requests": requests}, tries=1))

    def batch(self, batch_id: str) -> dict:
        return json.loads(self.call("GET", f"{self.base}/v1/messages/batches/{batch_id}"))

    def results(self, batch: dict) -> list[dict]:
        raw = self.call("GET", batch["results_url"]).decode()
        return [json.loads(line) for line in raw.splitlines() if line.strip()]


def same_model(asked: str, answered: str) -> bool:
    """The name asked for, or that name with a snapshot date."""
    return re.fullmatch(re.escape(asked) + r"(-20\d{6})?", answered) is not None


# --- running -------------------------------------------------------------------------------


def request_for(part: str, model: str, question: dict, custom_id: str) -> dict:
    spec = PARTS[part]
    return {
        "custom_id": custom_id,
        "params": {
            "model": model,
            "max_tokens": spec["max_tokens"],
            **spec["extra"],
            "messages": [{"role": "user", "content": f"{INSTRUCTION}\n\n{question['text']}"}],
        },
    }


def jobs_for(stage: str, questions: dict[str, dict], size: int | None = None) -> list[tuple]:
    """Chunks of (part, model, run, question id). A chunk holds whole questions."""
    if stage == "pilot":
        ids = order([k for k, q in questions.items() if q["set"] == PILOT_SET])
        return [
            (
                f"{PILOT_SET}-{part}",
                [(part, PARTS[part][v], 1, k) for k in ids for v in ("old", "new")],
            )
            for part in PARTS
        ]
    spec = PARTS[stage]
    sets = {"MedQA"} if stage == "b" else {"MedQA", "medical MMLU", "MedXpertQA"}
    ids = order([k for k, q in questions.items() if q["set"] in sets])[:size]
    chunks = []
    for start in range(0, len(ids), spec["chunk"]):
        jobs = [
            (stage, spec[v], run, k)
            for k in ids[start : start + spec["chunk"]]
            for run in range(1, spec["runs"] + 1)
            for v in ("old", "new")
        ]
        chunks.append((f"{stage}-{start // spec['chunk']:03d}", jobs))
    return chunks


def settle(out: Path, ledger: Ledger, chunk: str, jobs: list, rows: list[dict], qs: dict) -> list:
    """Save the answers of a finished batch, log its cost, and return the jobs to send again."""
    by_id = {row["custom_id"]: row["result"] for row in rows}
    if set(by_id) != {f"q{n}" for n in range(len(jobs))} or len(rows) != len(jobs):
        raise Stop(f"{chunk}: results do not match the requests")
    cost, answers, again = 0.0, [], []
    for n, job in enumerate(jobs):
        part, model, run, key = job
        result = by_id[f"q{n}"]
        if result["type"] != "succeeded":
            again.append(job)
            continue
        message = result["message"]
        if not same_model(model, message["model"]):
            raise Stop(f"{chunk}: asked for {model}, answered by {message['model']}")
        cost += actual_cost(model, message["usage"])
        text = "".join(b["text"] for b in message["content"] if b["type"] == "text")
        answers.append(
            {
                "part": part,
                "model": model,
                "run": run,
                "id": key,
                "answer": read_letter(text, qs[key]["options"]),
                "stop_reason": message["stop_reason"],
                "answered_by": message["model"],
                "input_tokens": message["usage"]["input_tokens"],
                "output_tokens": message["usage"]["output_tokens"],
            }
        )
    reserve = ledger.state()[chunk]["reserve"]
    if cost > reserve:
        ledger.add(event="settled", chunk=chunk, cost=cost)
        raise Stop(f"{chunk}: cost ${cost:.4f} passed its upper bound ${reserve:.4f}")
    folder = out / "answers"
    folder.mkdir(exist_ok=True)
    (folder / f"{chunk}.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers))
    ledger.add(event="settled", chunk=chunk, cost=cost, answered=len(answers), failed=len(again))
    return again


def void(out: Path, ledger: Ledger, chunk: str, **why: object) -> None:
    """Close a batch that was never created: nothing was billed and every job is still open."""
    (out / "answers").mkdir(exist_ok=True)
    (out / f"answers/{chunk}.jsonl").write_text("")
    count = ledger.state()[chunk]["requests"]
    ledger.add(event="settled", chunk=chunk, cost=0.0, answered=0, failed=count, **why)


def run_chunks(out: Path, client: Client, ledger: Ledger, chunks: list, qs: dict) -> bool:
    """Send every chunk within the cap. Returns False if the cap stopped new chunks."""
    jobs_path = out / "jobs"
    jobs_path.mkdir(exist_ok=True)
    state = ledger.state()
    stage = {name.split("-")[0] for name, _jobs_ in chunks}
    unsure = [c for c, row in state.items() if row["event"] == "reserved"]
    if unsure:
        raise Stop(f"{unsure}: sent but no reply was seen. Use `reconcile` before going on")
    waiting = [c for c in chunks if c[0] not in state]
    active = {}
    for name, row in state.items():
        if name.split("-")[0] not in stage:  # an earlier stage is closed, failed requests too
            continue
        jobs = [tuple(j) for j in json.loads((jobs_path / f"{name}.json").read_text())]
        if row["event"] == "created":
            active[name] = (row["batch"], jobs)
        elif row.get("failed"):
            done = [json.loads(x) for x in (out / f"answers/{name}.jsonl").open()]
            have = {(a["part"], a["model"], a["run"], a["id"]) for a in done}
            base, _, attempt = name.partition("-try")
            follow_up = f"{base}-try{int(attempt or 1) + 1}"
            if follow_up not in state and int(attempt or 1) < MAX_ATTEMPTS:
                waiting.insert(0, (follow_up, [j for j in jobs if j not in have]))
    capped = False
    while waiting or active:
        while waiting and len(active) < OPEN_BATCHES:
            name, jobs = waiting[0]
            requests = [request_for(p, m, qs[k], f"q{n}") for n, (p, m, _run, k) in enumerate(jobs)]
            amount = upper_bound(requests)
            if not ledger.fits(amount):
                if not active:
                    capped, waiting = True, []
                break
            waiting.pop(0)
            (jobs_path / f"{name}.json").write_text(json.dumps(jobs))
            ledger.reserve(name, amount, len(requests))
            try:
                batch = client.create(requests)
            except urllib.error.HTTPError as error:
                if 400 <= error.code < 500:  # refused, so nothing was created or billed
                    void(out, ledger, name, refused=error.code)
                raise Stop(f"{name}: the API answered {error.code}: {error.read()[:300]}") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                raise Stop(
                    f"{name}: no reply ({error}). Check the Console, then reconcile"
                ) from None
            ledger.add(event="created", chunk=name, batch=batch["id"])
            active[name] = (batch["id"], jobs)
        if not active:
            break
        for name, (batch_id, jobs) in list(active.items()):
            batch = client.batch(batch_id)
            if batch["processing_status"] != "ended":
                continue
            again = settle(out, ledger, name, jobs, client.results(batch), qs)
            del active[name]
            print(f"{name}: settled, ${ledger.spent():.2f} spent of ${ledger.cap:.2f}", flush=True)
            base, _, attempt = name.partition("-try")
            if again and int(attempt or 1) < MAX_ATTEMPTS:
                waiting.insert(0, (f"{base}-try{int(attempt or 1) + 1}", again))
        if active:
            time.sleep(client.wait)
    return not capped


def answers_of(out: Path, prefix: str) -> list[dict]:
    files = sorted((out / "answers").glob(f"{prefix}*.jsonl"))
    return [json.loads(line) for path in files for line in path.read_text().splitlines()]


def per_question_costs(rows: list[dict]) -> np.ndarray:
    costs: dict[str, float] = {}
    for a in rows:
        usage = {"input_tokens": a["input_tokens"], "output_tokens": a["output_tokens"]}
        costs[a["id"]] = costs.get(a["id"], 0.0) + actual_cost(a["model"], usage)
    return np.array(list(costs.values()))


def pilot_decision(out: Path) -> dict:
    """Readable answers, cut-off answers and cost. Whether answers were right is not looked at."""
    record: dict = {"models": {}, "stop": []}
    for part, spec in PARTS.items():
        rows = answers_of(out, f"{PILOT_SET}-{part}")
        for model in (spec["old"], spec["new"]):
            mine = [a for a in rows if a["model"] == model]
            readable = sum(a["answer"] != NO_ANSWER for a in mine)
            cut = sum(a["stop_reason"] == "max_tokens" for a in mine) if part == "b" else 0
            record["models"][model] = {
                "answers": len(mine),
                "readable": readable,
                "cut_off": cut,
                "refused": sum(a["stop_reason"] == "refusal" for a in mine),
                "mean_output_tokens": float(np.mean([a["output_tokens"] for a in mine])),
            }
            if readable < PILOT_MIN_READABLE or cut > PILOT_MAX_TRUNCATED:
                record["stop"].append(part)
    record["stop"] = sorted(set(record["stop"]))
    costs = per_question_costs(answers_of(out, f"{PILOT_SET}-b"))
    high = costs.mean() + 1.96 * costs.std(ddof=1) / math.sqrt(len(costs))
    record["b_cost_per_question_upper"] = float(high * PARTS["b"]["runs"])
    (out / "pilot.json").write_text(json.dumps(record, indent=1) + "\n")
    return record


def size_of_b(out: Path, ledger: Ledger, questions: dict[str, dict]) -> int:
    """Largest pre-set size whose projected cost, plus one open batch, stays inside the cap."""
    path = out / "size_b.json"
    if path.exists():
        return json.loads(path.read_text())["questions"]
    pilot = json.loads((out / "pilot.json").read_text())
    margin = max(
        upper_bound([request_for(p, m, questions[k], "x") for p, m, _r, k in jobs])
        for _name, jobs in jobs_for("b", questions)
    )
    chosen = 0
    for size in B_SIZES:
        projected = ledger.spent() + size * pilot["b_cost_per_question_upper"] + margin
        if projected <= ledger.cap:
            chosen = size
            break
    path.write_text(json.dumps({"questions": chosen, "spent_before": ledger.spent()}) + "\n")
    return chosen


def run_stage(out: Path, client: Client, ledger: Ledger, stage: str) -> None:
    questions = load_questions(out)
    if stage == "pilot":
        run_chunks(out, client, ledger, jobs_for("pilot", questions), questions)
        print(json.dumps(pilot_decision(out), indent=1))
        return
    if not (out / "pilot.json").exists():
        raise Stop("the pilot has not been run")
    if stage in json.loads((out / "pilot.json").read_text())["stop"]:
        raise Stop(f"the pilot stopped part {stage}")
    size = None
    if stage == "b":
        if not (out / "done_a.json").exists():
            raise Stop("part a comes first, because part b's size depends on what is left")
        size = size_of_b(out, ledger, questions)
        if size == 0:
            raise Stop("part b does not fit in the cap and is dropped, as planned")
    complete = run_chunks(out, client, ledger, jobs_for(stage, questions, size), questions)
    note = {"complete": complete, "spent": ledger.spent()}
    (out / f"done_{stage}.json").write_text(json.dumps(note) + "\n")
    print(json.dumps(note))


# --- statistics ----------------------------------------------------------------------------


def letter_matrix(rows: list[dict], model: str, runs: int, ids: list[str]) -> list[list[str]]:
    table = {(a["id"], a["run"]): a["answer"] for a in rows if a["model"] == model}
    return [[table[k, r] for r in range(1, runs + 1)] for k in ids]


def per_question(old: np.ndarray, new: np.ndarray, right: np.ndarray) -> dict[str, np.ndarray]:
    """Per-question terms, averaged over run pairs. ``old`` and ``new``: questions by runs.

    Letters are numbers from 0; a negative number is a reply with no readable answer.

    Two asks are always two different runs, so every term is an unbiased estimate of its
    expected value for that question.
    """
    runs = old.shape[1]
    if runs < 2 or new.shape != old.shape:
        raise ValueError("each version needs the same number of runs, at least two")
    ok_old, ok_new = old == right[:, None], new == right[:, None]
    a, b = ok_old.mean(1), ok_new.mean(1)
    pairs = runs * (runs - 1)
    k_old = ok_old.sum(1)
    rerun_wrong = k_old * (runs - k_old) / pairs
    none_old, none_new = (old < 0).sum(1), (new < 0).mean(1)
    lost_to_none = a * none_new - k_old * none_old / pairs
    cross = (old[:, :, None] != new[:, None, :]).mean((1, 2))
    within_old = (old[:, :, None] != old[:, None, :]).sum((1, 2)) / pairs
    within_new = (new[:, :, None] != new[:, None, :]).sum((1, 2)) / pairs
    return {
        "old_accuracy": a,
        "new_accuracy": b,
        "accuracy_change": b - a,
        "newly_wrong_update": a * (1 - b),
        "newly_wrong_rerun": rerun_wrong,
        "newly_wrong_beyond_rerun": a * (1 - b) - rerun_wrong,
        "newly_wrong_beyond_rerun_wrong_letter": a * (1 - b) - rerun_wrong - lost_to_none,
        "newly_wrong_beyond_rerun_no_answer": lost_to_none,
        "newly_wrong_update_wrong_letter": a * (1 - b - none_new),
        "newly_wrong_update_no_answer": a * none_new,
        "newly_right_update": b * (1 - a),
        "newly_right_beyond_rerun": b * (1 - a) - rerun_wrong,
        "changed_update": cross,
        "changed_rerun_old": within_old,
        "changed_rerun_new": within_new,
        "changed_beyond_rerun": cross - (within_old + within_new) / 2,
    }


def mean_interval(values: np.ndarray) -> list[float]:
    mean, half = values.mean(), 1.96 * values.std(ddof=1) / math.sqrt(len(values))
    return [float(mean), float(mean - half), float(mean + half)]


def limit_verdict(change: list[float]) -> str:
    if change[1] >= -LIMIT:
        return "met"
    return "violated" if change[2] < -LIMIT else "inconclusive"


def permutation_p(old: np.ndarray, new: np.ndarray, right: np.ndarray, draws: int) -> float:
    """Exchange run labels within each question: exact if the update changed no answer's odds."""
    rng = np.random.default_rng(SEED)
    both, runs = np.concatenate([old, new], axis=1), old.shape[1]
    seen = per_question(old, new, right)["changed_beyond_rerun"].mean()
    hits = 0
    for _ in range(draws):
        mixed = rng.permuted(both, axis=1)
        value = per_question(mixed[:, :runs], mixed[:, runs:], right)
        hits += value["changed_beyond_rerun"].mean() >= seen - 1e-12
    return (hits + 1) / (draws + 1)


def reliable_flips(before: np.ndarray, after: np.ndarray) -> dict:
    """Questions right in every run of one version and wrong in every run of the other.

    If the versions had the same chance on each question, any split of its 2r replies into
    two sets of r would be as likely as any other. Only questions with exactly r right
    replies can then give a reliable flip, each with chance 1 in C(2r, r).
    """
    runs = before.shape[1]
    seen = int((before.all(1) & ~after.any(1)).sum())
    able = int((before.sum(1) + after.sum(1) == runs).sum())
    chance = 1 / math.comb(2 * runs, runs)
    below = sum(
        math.comb(able, k) * chance**k * (1 - chance) ** (able - k) for k in range(min(seen, able))
    )
    return {"questions": seen, "expected_by_chance": able * chance, "p": max(0.0, 1 - below)}


def headline(everything: dict, readable: dict) -> dict:
    """What the result must say first: measures 1 and 3, with and without unreadable replies."""
    names = ("update_beyond_rerun", "one_point_limit")
    keep = [k for k in everything["estimates"] if k.startswith("newly_wrong")]
    return {
        "verdict_depends_on_unreadable_replies": any(everything[n] != readable[n] for n in names),
        "all_replies": {n: everything[n] for n in names},
        "readable_only": {n: readable[n] for n in names},
        "newly_wrong": {k: everything["estimates"][k] for k in keep},
        "reliably_lost": everything["reliably_lost"],
    }


def analyse(old: np.ndarray, new: np.ndarray, right: np.ndarray, draws: int = 9999) -> dict:
    terms = {name: mean_interval(v) for name, v in per_question(old, new, right).items()}
    verdicts: dict[str, int] = {}
    for i in range(old.shape[1]):
        for j in range(new.shape[1]):
            was, now = old[:, i] == right, new[:, j] == right
            bad, good = int((was & ~now).sum()), int((~was & now).sum())
            low, high = paired_difference_interval(bad, good, len(right))
            word = limit_verdict([0.0, low, high])
            verdicts[word] = verdicts.get(word, 0) + 1
    return {
        "questions": len(right),
        "estimates": terms,
        "update_beyond_rerun": terms["newly_wrong_beyond_rerun"][1] > 0,
        "one_point_limit": limit_verdict(terms["accuracy_change"]),
        "single_run_verdicts": verdicts,
        "reliably_lost": reliable_flips(old == right[:, None], new == right[:, None]),
        "reliably_gained": reliable_flips(new == right[:, None], old == right[:, None]),
        "any_change_p": permutation_p(old, new, right, draws) if draws else None,
    }


def codes(rows: list[list[str]]) -> np.ndarray:
    return np.array(
        [[string.ascii_uppercase.find(x) if len(x) == 1 else -1 for x in r] for r in rows]
    )


def summarize(out: Path, draws: int = 9999) -> dict:
    questions, ledger = load_questions(out), Ledger(out / "ledger.jsonl")
    result: dict = {"protocol": "examples/claude_updates/PROTOCOL.md", "spent_usd": ledger.spent()}
    result["console_checks"] = [r for r in ledger.rows if r["event"] == "console"]
    result["batches"] = {r["chunk"]: r["batch"] for r in ledger.rows if r["event"] == "created"}
    result["pilot"] = json.loads((out / "pilot.json").read_text())
    for part, spec in PARTS.items():
        if not (out / f"done_{part}.json").exists():
            result[part] = {"status": "not run"}
            continue
        rows = answers_of(out, f"{part}-")
        counts: dict[str, int] = {}
        for a in rows:
            counts[a["id"]] = counts.get(a["id"], 0) + 1
        asked = {j[3] for path in (out / "jobs").glob(f"{part}-*.json") for j in _jobs(path)}
        ids = sorted(k for k, n in counts.items() if n == 2 * spec["runs"])
        missing = 1 - len(ids) / len(asked)
        old = codes(letter_matrix(rows, spec["old"], spec["runs"], ids))
        new = codes(letter_matrix(rows, spec["new"], spec["runs"], ids))
        right = np.array([string.ascii_uppercase.find(questions[k]["expected"]) for k in ids])
        sets = np.array([questions[k]["set"] for k in ids])
        used = [a for a in rows if a["id"] in set(ids)]
        quality = {}
        for model in (spec["old"], spec["new"]):
            mine = [a for a in used if a["model"] == model]
            unread = sum(a["answer"] == NO_ANSWER for a in mine)
            quality[model] = {
                "answered_by": sorted({a["answered_by"] for a in mine}),
                "answers": len(mine),
                "unreadable": unread,
                "unreadable_interval": list(clopper_pearson(unread, len(mine))),
                "refused": sum(a["stop_reason"] == "refusal" for a in mine),
                "cut_off": sum(a["stop_reason"] == "max_tokens" for a in mine),
                "mean_output_tokens": float(np.mean([a["output_tokens"] for a in mine])),
            }
        readable = ((old >= 0).all(1)) & ((new >= 0).all(1))
        everything = analyse(old, new, right, draws)
        only_readable = analyse(old[readable], new[readable], right[readable], 0)
        result[part] = {
            "status": "run",
            "headline": headline(everything, only_readable),
            "descriptive_only": part == "b" and len(asked) < B_SIZES[0],
            "old": spec["old"],
            "new": spec["new"],
            "runs_each": spec["runs"],
            "stopped_by_cap": not json.loads((out / f"done_{part}.json").read_text())["complete"],
            "questions_asked": len(asked),
            "share_missing": missing,
            "enough_answers": missing <= MAX_MISSING,
            "quality": quality,
            "all": everything,
            "only_readable": only_readable,
            "by_set": {
                s: analyse(old[sets == s], new[sets == s], right[sets == s], 0)
                for s in sorted(set(sets))
            },
        }
    return result


def _jobs(path: Path) -> list:
    return json.loads(path.read_text())


def export(out: Path, folder: Path) -> None:
    """The publishable record: question ids, letters and token counts. No question text."""
    with (folder / "answers.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        fields = ("part", "model", "run", "id", "answer", "stop_reason", "input_tokens")
        writer.writerow([*fields, "output_tokens"])
        for part in PARTS:
            for a in sorted(
                answers_of(out, f"{part}-"), key=lambda a: (a["model"], a["run"], a["id"])
            ):
                writer.writerow([a[f] for f in (*fields, "output_tokens")])


# --- design check --------------------------------------------------------------------------


# Assumed spread of the chance of a right answer: averages of 30%, 76% and 93%.
LEVELS = {"hard": (0.6, 1.4), "middle": (1.6, 0.5), "easy": (1.4, 0.1)}


def simulate(
    rng: np.random.Generator,
    groups: dict[str, int],
    runs: int,
    shift: float,
    spread: float,
) -> tuple:
    """Letters 0-3, right answer 0. Each question has its own chance of a right answer.

    ``spread`` moves chances up and down without changing the average much; ``shift`` lowers
    them all. With both zero the update changes nothing. ``groups`` gives the number of
    questions at each assumed level of LEVELS.
    """
    p_old = np.concatenate([rng.beta(*LEVELS[level], size) for level, size in groups.items()])
    n = len(p_old)
    p_new = np.clip(p_old + spread * rng.choice([-1, 1], n) - shift, 0, 1)

    def draw(p: np.ndarray) -> np.ndarray:
        wrong = rng.integers(1, 4, (n, runs))
        return np.where(rng.random((n, runs)) < p[:, None], 0, wrong)

    truth = (p_old * (1 - p_new) - p_old * (1 - p_old)).mean()
    return draw(p_old), draw(p_new), np.zeros(n, dtype=int), truth, (p_new - p_old).mean()


def design(args: argparse.Namespace) -> None:
    rng = np.random.default_rng(SEED)
    print("questions runs shift spread | half-width  coverage  beyond-rerun  limit met/violated")
    designs = (
        ({"middle": 2011, "hard": 2447}, 3),
        ({"middle": 1000}, 2),
        ({"easy": 1000}, 2),
        ({"middle": 500}, 2),
        ({"easy": 500}, 2),
    )
    for groups, runs in designs:
        print(groups)
        n = sum(groups.values())
        for shift, spread in ((0, 0), (0, 0.1), (0.01, 0), (0.02, 0), (0.03, 0.1)):
            half, cover, beyond, verdicts = [], 0, 0, []
            for _ in range(args.draws):
                old, new, right, truth, _change = simulate(rng, groups, runs, shift, spread)
                terms = per_question(old, new, right)
                mean, low, high = mean_interval(terms["newly_wrong_beyond_rerun"])
                half.append(high - mean)
                cover += low <= truth <= high
                beyond += low > 0
                verdicts.append(limit_verdict(mean_interval(terms["accuracy_change"])))
            m, d = verdicts.count("met"), verdicts.count("violated")
            print(
                f"{n:9d} {runs:4d} {shift:5.2f} {spread:6.2f} | {np.mean(half):.4f}"
                f"     {cover / args.draws:.3f}     {beyond / args.draws:.3f}"
                f"         {m / args.draws:.2f} / {d / args.draws:.2f}"
            )


# --- local fake server ---------------------------------------------------------------------


def fake_server(output_tokens: int = 800, fail_rate: float = 0.002) -> ThreadingHTTPServer:
    """Answers the few endpoints used here with made-up replies. Nothing leaves the machine."""
    batches: dict[str, list[dict]] = {}

    def reply(request: dict, batch_id: str) -> dict:
        params, text = request["params"], request["params"]["messages"][0]["content"]
        rng = np.random.default_rng(
            int(digest(f"{batch_id}{request['custom_id']}".encode())[:12], 16)
        )
        if rng.random() < fail_rate:
            return {"type": "expired"}
        fixed = np.random.default_rng(int(digest(text.encode())[:12], 16))
        favourite, wobble = "ABCD"[fixed.integers(4)], fixed.beta(0.5, 3)
        if params["model"] in ("claude-haiku-5-5", "claude-sonnet-5-6") and fixed.random() < 0.05:
            favourite = "ABCD"[fixed.integers(4)]
        letter = favourite if rng.random() > wobble else "ABCD"[rng.integers(4)]
        thinks = params["thinking"]["type"] == "adaptive"
        out = min(int(rng.gamma(2, output_tokens / 2)) + 5, params["max_tokens"]) if thinks else 5
        blocks = [{"type": "thinking", "thinking": "", "signature": "x"}] if thinks else []
        cut = out == params["max_tokens"]
        return {
            "type": "succeeded",
            "message": {
                "model": params["model"],
                "content": blocks + ([] if cut else [{"type": "text", "text": letter}]),
                "stop_reason": "max_tokens" if cut else "end_turn",
                "usage": {"input_tokens": len(text) // 4 + 20, "output_tokens": out},
            },
        }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_: object) -> None:
            pass

        def send(self, body: bytes) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            name = f"msgbatch_{len(batches)}"
            batches[name] = body["requests"]
            self.send(json.dumps({"id": name, "processing_status": "in_progress"}).encode())

        def do_GET(self) -> None:
            base = f"http://127.0.0.1:{self.server.server_port}/v1/"
            tail = self.path.removeprefix("/v1/")
            if tail.startswith("models/"):
                self.send(json.dumps({"id": tail.removeprefix("models/")}).encode())
            elif tail.endswith("/results"):
                name = tail.split("/")[-2]
                rows = [
                    {"custom_id": r["custom_id"], "result": reply(r, name)} for r in batches[name]
                ]
                self.send("\n".join(json.dumps(r) for r in reversed(rows)).encode())
            else:
                name = tail.split("/")[-1]
                url = f"{base}messages/batches/{name}/results"
                state = {"id": name, "processing_status": "ended", "results_url": url}
                self.send(json.dumps(state).encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def dry_run(args: argparse.Namespace) -> None:
    folder = args.out / f"dry-run-{args.output_tokens}"
    if folder.exists():
        raise Stop(f"{folder} exists; remove it to start again")
    folder.mkdir()
    (folder / "questions.jsonl").write_bytes((args.out / "questions.jsonl").read_bytes())
    server = fake_server(args.output_tokens)
    client = Client(f"http://127.0.0.1:{server.server_port}", "not-a-key", wait=0.0)
    ledger = Ledger(folder / "ledger.jsonl")
    for stage in ("pilot", "a", "b"):
        try:
            run_stage(folder, client, ledger, stage)
        except Stop as stop:
            print(f"stopped: {stop}")
    server.shutdown()
    check_console(ledger, ledger.spent(), "summary")
    result = summarize(folder, 199)
    result["warning"] = "SIMULATED replies from a local fake server. Not a result."
    (folder / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(f"made-up replies only; simulated spend ${ledger.spent():.2f}")


# --- commands ------------------------------------------------------------------------------


def frozen_state(out: Path) -> dict:
    return {
        "protocol_sha256": digest((HERE / "PROTOCOL.md").read_bytes()),
        "script_sha256": digest(Path(__file__).read_bytes()),
        "questions_sha256": digest((out / "questions.jsonl").read_bytes()),
    }


def freeze(args: argparse.Namespace) -> None:
    path = HERE / "FROZEN.json"
    if path.exists():
        raise Stop("the plan is already frozen")
    path.write_text(json.dumps(frozen_state(args.out), indent=1) + "\n")


def real_client() -> Client:
    key = os.environ.get(KEY_NAME)
    if not key:
        raise Stop(f"{KEY_NAME} is not set")
    return Client(API, key)


def preflight(_args: argparse.Namespace) -> None:
    client = real_client()
    for model in PRICES:
        found = client.model(model)["id"]
        if not same_model(model, found):
            raise Stop(f"asked for {model}, the API offers {found}")
        print(model, "available as", found)


def run(args: argparse.Namespace) -> None:
    path = HERE / "FROZEN.json"
    if not path.exists() or json.loads(path.read_text()) != frozen_state(args.out):
        raise Stop("the plan, script or questions are not the frozen ones")
    if not args.confirm_spend:
        raise Stop("this stage spends money; add --confirm-spend")
    if args.prices_checked != datetime.date.today().isoformat():
        raise Stop("check the pricing page today and pass --prices-checked YYYY-MM-DD")
    client = real_client()
    with only_run(args.out):
        ledger = Ledger(args.out / "ledger.jsonl")
        started = any(name.startswith(f"{args.stage}-") for name in ledger.state())
        if args.stage != "pilot" and not started:
            check_console(ledger, args.console_cost, args.stage)
        run_stage(args.out, client, ledger, args.stage)


def reconcile(args: argparse.Namespace) -> None:
    """After a lost reply: name the batch found in the Console, or say that none was created."""
    ledger = Ledger(args.out / "ledger.jsonl")
    if ledger.state().get(args.chunk, {}).get("event") != "reserved":
        raise Stop(f"{args.chunk} is not waiting for a reply")
    if args.batch == "none":
        void(args.out, ledger, args.chunk)
    else:
        ledger.add(event="created", chunk=args.chunk, batch=args.batch)


def summary(args: argparse.Namespace) -> None:
    check_console(Ledger(args.out / "ledger.jsonl"), args.console_cost, "summary")
    args.result.write_text(json.dumps(summarize(args.out), indent=1) + "\n")
    export(args.out, args.result.parent)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    stages = parser.add_subparsers(dest="command", required=True)
    actions = {
        "data": data,
        "design": design,
        "dry-run": dry_run,
        "freeze": freeze,
        "preflight": preflight,
        "run": run,
        "reconcile": reconcile,
        "summary": summary,
    }
    commands = {name: stages.add_parser(name) for name in actions}
    for name, command in commands.items():
        if name != "design":
            command.add_argument("out", type=Path)
    commands["design"].add_argument("--draws", type=int, default=1000)
    commands["dry-run"].add_argument("--output-tokens", type=int, default=800)
    commands["run"].add_argument("--stage", choices=("pilot", "a", "b"), required=True)
    commands["run"].add_argument("--confirm-spend", action="store_true")
    commands["run"].add_argument("--prices-checked", default="")
    for name in ("run", "summary"):
        commands[name].add_argument("--console-cost", type=float)
    commands["reconcile"].add_argument("chunk")
    commands["reconcile"].add_argument("batch")
    commands["summary"].add_argument("result", type=Path)
    args = parser.parse_args()
    try:
        actions[args.command](args)
    except Stop as stop:
        raise SystemExit(f"stopped: {stop}") from None


if __name__ == "__main__":
    main()
