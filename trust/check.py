"""Check this project's trust report and write its readable page.

A trust report answers, for each headline result: what was measured, the
number, how uncertain it is, what data it was checked on, and what it does
not show. Every number in it is read from the result file that produced it,
so the report cannot drift from the results.

    python trust/check.py          # check report.json and README.md, exit 1 if wrong
    python trust/check.py --write  # rewrite trust/README.md from report.json
    python trust/check.py --json   # print the report with every number resolved

Format: trust-report/1, shared by all of Kush Rishi's projects
(https://kushrishi.com/trust). Standard library only.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

FORMAT = "trust-report/1"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

LEVELS = {
    1: ("Simulated", "the right answer was made by a program"),
    2: ("Development data", "real data used while building or tuning the method"),
    3: (
        "Held-out or reused data",
        "real data kept aside until the method was fixed,"
        " or data an earlier test had already examined",
    ),
    4: (
        "Independent data",
        "real data from a different source that no earlier test had examined,"
        " kept aside until the method was fixed",
    ),
    5: ("Outside use", "someone else ran it on their own data"),
}
STATUSES = {
    "shown": "Criterion met",
    "not shown": "Criterion not met",
    "unclear": "Inconclusive",
    "reported": "Reported, no pass mark",
}


def status_label(c) -> str:
    """Status as shown to readers; a criterion set after the result is marked.

    "reported" is for a measured amount or a rank that had no pass mark, so it
    is neither met nor missed.
    """
    label = STATUSES[c["status"]]
    if c["status"] != "reported" and not c["evidence"]["plan_fixed_first"]:
        label += " (criterion set afterwards)"
    return label


RANGE_KINDS = {
    "confidence interval": "where the true value probably lies",
    "prediction range": "where a single new reading probably falls",
    "spread": "how results varied across cases; not an uncertainty",
}
BANNED = (
    "—",
    "– ",
    "leverage",
    "robust",
    "seamless",
    "cutting-edge",
    "state-of-the-art",
)


INTRO = (
    "Each result below says what was measured, the number, how uncertain it is,"
    " what data it was checked on and what it does not show. Every number is read"
    " from the result file that produced it by [`check.py`](check.py), which runs"
    " with the tests, so this page cannot drift from the results."
    " Machine-readable version: [`report.json`](report.json)."
    " The same format is used in all of Kush Rishi's projects:"
    " [kushrishi.com/trust](https://kushrishi.com/trust)."
)


class ReportError(Exception):
    pass


def load_json(path: Path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def pointer(doc, ptr: str):
    if ptr in ("", "/"):
        return doc
    for raw in ptr.lstrip("/").split("/"):
        key = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(doc, list):
            doc = doc[int(key)]
        elif isinstance(doc, dict):
            if key not in doc:
                raise ReportError(f"missing key {key!r} in pointer {ptr}")
            doc = doc[key]
        else:
            raise ReportError(f"pointer {ptr} goes past a value")
    return doc


class Sources:
    """Loads result files and, when the report asks, runs commands that make them."""

    def __init__(self, runs: dict):
        self.runs = runs or {}
        self.cache: dict[str, object] = {}
        self.tmp = None
        self.done: dict[str, Path] = {}

    def run_dir(self, name: str) -> Path:
        if name in self.done:
            return self.done[name]
        spec = self.runs.get(name)
        if spec is None:
            raise ReportError(f"unknown run {name!r}")
        if self.tmp is None:
            self.tmp = tempfile.TemporaryDirectory()
        out = Path(self.tmp.name) / name
        out.mkdir()
        cmd = [
            sys.executable if c == "python" else c.replace("{out}", str(out))
            for c in spec["command"]
        ]
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise ReportError(f"run {name!r} failed: {proc.stderr.strip()[-500:]}")
        (out / "stdout.json").write_text(proc.stdout, encoding="utf-8")
        self.done[name] = out
        return out

    def value(self, ref: str):
        if "#" not in ref:
            raise ReportError(f"source {ref!r} needs a #/json/pointer")
        file, ptr = ref.split("#", 1)
        if file not in self.cache:
            if file.startswith("run:"):
                name, _, rel = file[4:].partition("/")
                path = self.run_dir(name) / rel
            else:
                path = ROOT / file
            if not path.exists():
                raise ReportError(f"source file {file} not found")
            self.cache[file] = load_json(path)
        return pointer(self.cache[file], ptr)


def fmt(x: float, digits: int) -> str:
    s = f"{x:,.{digits}f}"
    return s.replace("-", "−") if x < 0 else s


def resolve_number(spec, sources: Sources, where: str) -> dict:
    """Check one number against its source.

    A number is {"from": "file#/pointer", "shown": 0.61}, with optional
    "digits" (default 0), "scale" (default 1) and "count" (use the length).
    """
    if not isinstance(spec, dict) or "from" not in spec or "shown" not in spec:
        raise ReportError(f"{where}: a number needs 'from' and 'shown'")
    raw = sources.value(spec["from"])
    if spec.get("count"):
        raw = len(raw)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ReportError(f"{where}: source value {raw!r} is not a number")
    digits = int(spec.get("digits", 0))
    actual = raw * float(spec.get("scale", 1))
    shown = round(float(spec["shown"]), digits)
    if not math.isfinite(actual) or round(actual, digits) != shown:
        raise ReportError(
            f"{where}: report shows {spec['shown']} but {spec['from']} gives {actual:.6g}"
        )
    return {
        "value": round(actual, digits),
        "text": fmt(round(actual, digits), digits),
        "source": spec["from"],
    }


def need(obj: dict, key: str, where: str, kind=str):
    if key not in obj or not isinstance(obj[key], kind) or obj[key] in ("", []):
        raise ReportError(f"{where}: missing or empty {key!r}")
    return obj[key]


def check_text(text: str, where: str) -> None:
    low = text.lower()
    for bad in BANNED:
        if bad in low:
            raise ReportError(f"{where}: avoid {bad!r} in report text")


def resolve(report: dict) -> dict:
    if report.get("format") != FORMAT:
        raise ReportError(f"format must be {FORMAT!r}")
    for key in ("project", "question", "next_check"):
        need(report, key, "report")
    sources = Sources(report.get("runs", {}))
    claims = need(report, "claims", "report", list)
    seen = set()
    out_claims = []
    for i, c in enumerate(claims):
        where = f"claim {c.get('id', i)}"
        cid = need(c, "id", where)
        if cid in seen:
            raise ReportError(f"{where}: duplicate id")
        seen.add(cid)
        for key in ("question", "answer", "measure"):
            need(c, key, where)
        if c.get("status") not in STATUSES:
            raise ReportError(f"{where}: status must be one of {sorted(STATUSES)}")
        value = resolve_number(need(c, "value", where, dict), sources, where + " value")
        rng = c.get("range")
        rng_out = None
        if rng is not None:
            if rng.get("kind") not in RANGE_KINDS:
                raise ReportError(f"{where}: range kind must be one of {sorted(RANGE_KINDS)}")
            need(rng, "method", where + " range")
            level = rng.get("level")
            if rng["kind"] != "spread" and not (isinstance(level, (int, float)) and 0 < level < 1):
                raise ReportError(f"{where}: range needs a level between 0 and 1")
            low = resolve_number(rng.get("low"), sources, where + " range low")
            high = resolve_number(rng.get("high"), sources, where + " range high")
            if low["value"] > high["value"]:
                raise ReportError(f"{where}: range low is above high")
            rng_out = {**rng, "low": low, "high": high}
        else:
            need(c, "no_range_because", where)
        ev = need(c, "evidence", where, dict)
        if ev.get("level") not in LEVELS:
            raise ReportError(f"{where}: evidence level must be 1 to 5")
        need(ev, "data", where + " evidence")
        if not isinstance(ev.get("plan_fixed_first"), bool):
            raise ReportError(f"{where}: evidence.plan_fixed_first must be true or false")
        limits = need(c, "limits", where, list)
        need(c, "details", where)
        if not (ROOT / c["details"].split("#")[0]).exists():
            raise ReportError(f"{where}: details file {c['details']} not found")
        for text in [
            c["question"],
            c["answer"],
            c["measure"],
            ev["data"],
            *limits,
            c.get("no_range_because", ""),
        ]:
            check_text(text, where)
        out_claims.append({**c, "value": {**c["value"], **value}, "range": rng_out})
    check_text(report["question"] + report["next_check"], "report")
    return {**report, "claims": out_claims}


def range_text(r: dict, unit: str) -> str:
    if r["kind"] == "spread":
        label = r.get("label", "Spread")
    else:
        word = "interval" if r["kind"] == "confidence interval" else "range"
        label = f"{round(r['level'] * 100):g}% {word}"
    u = f" {unit}" if unit else ""
    return f"{label}: {r['low']['text']} to {r['high']['text']}{u} ({r['method']})"


def render(rep: dict) -> str:
    lines = [
        f"# How far to trust {rep['project']}",
        "",
        f"**{rep['question']}**",
        "",
        INTRO,
        "",
        "| Question | Answer | Checked on |",
        "| --- | --- | --- |",
    ]
    for c in rep["claims"]:
        lvl = c["evidence"]["level"]
        link = f"[{c['question']}](#{c['id']})"
        level = f"Level {lvl}, {LEVELS[lvl][0].lower()}"
        lines.append(f"| {link} | {status_label(c)} | {level} |")
    lines += ["", f"**Next check:** {rep['next_check']}", ""]
    for c in rep["claims"]:
        unit = c.get("unit", "")
        u = f" {unit}" if unit else ""
        ev = c["evidence"]
        lvl = ev["level"]
        lines += [
            f'<a id="{c["id"]}"></a>',
            "",
            f"## {c['question']}",
            "",
            f"**{status_label(c)}.** {c['answer']}",
            "",
        ]
        lines += ["| | |", "| --- | --- |"]
        lines.append(f"| Number | {c['value']['text']}{u}: {c['measure']} |")
        if c["range"]:
            lines.append(f"| Uncertainty | {range_text(c['range'], unit)} |")
        else:
            lines.append(f"| Uncertainty | None given: {c['no_range_because']} |")
        plan = (
            "Plan fixed before the result was seen."
            if ev["plan_fixed_first"]
            else "Plan not fixed in advance."
        )
        level = f"Level {lvl} of 5, {LEVELS[lvl][0].lower()} ({LEVELS[lvl][1]})"
        lines.append(f"| Checked on | {level}: {ev['data']}. {plan} |")
        limits = " ".join(x if x.endswith(".") else x + "." for x in c["limits"])
        lines.append(f"| Does not show | {limits} |")
        details = f"[{c['details']}](../{c['details']})"
        lines.append(f"| Details | {details} |")
        lines.append("")
    lines += [
        "## Evidence levels",
        "",
        "Every project uses these five levels. Higher levels are harder to reach.",
        "",
    ]
    for n, (name, desc) in LEVELS.items():
        lines.append(f"{n}. **{name}:** {desc}.")
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true", help="rewrite trust/README.md")
    ap.add_argument("--json", action="store_true", help="print the resolved report as JSON")
    args = ap.parse_args(argv)
    try:
        rep = resolve(load_json(HERE / "report.json"))
    except (ReportError, KeyError, IndexError, ValueError) as e:
        print(f"trust report: {e}", file=sys.stderr)
        return 1
    page = render(rep)
    readme = HERE / "README.md"
    if args.write:
        readme.write_text(page, encoding="utf-8")
    elif not readme.exists() or readme.read_text(encoding="utf-8") != page:
        print(
            "trust report: trust/README.md is out of date; run python trust/check.py --write",
            file=sys.stderr,
        )
        return 1
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        n = len(rep["claims"])
        print(f"trust report: {n} results checked against their sources")
    return 0


if __name__ == "__main__":
    sys.exit(main())
