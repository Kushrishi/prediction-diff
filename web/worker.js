// Runs Pyodide and Prediction Diff off the page's main thread, so the page stays
// responsive while Python loads and while a large comparison runs. A module worker.

// Pinned Pyodide release. The loader script is checked against this SHA-384 before it
// runs; Pyodide then checks each package it loads against the hashes in its lock file.
const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const PYODIDE_SHA384 = "VR+eYp8LZKGhhQ7Nql3TONJIMizM0VRxz87k6V7IyuQHElicjy7ULmkOuB2LFR3b";

const GLUE = `
import json, shutil
from pathlib import Path
from prediction_diff.input_errors import InputError, describe, sample, within
from prediction_diff.import_predictions import import_predictions, gate_failed, verdict
from prediction_diff.slice_finder import find_regressed_slices, parse_metadata_csv
from prediction_diff.outcomes import parse_table, to_inputs

WORK = Path("/work")
GATE = "violation"

def _error(error, names):
    text = str(error).replace("; use --pass-at for numeric grades", "")
    for path, name in names.items():
        text = text.replace(path, name)
    return json.dumps({"error": text})

def convert_outcomes(name):
    path = WORK / "outcomes.csv"
    try:
        outcomes, expected = within(name, parse_table, path.read_bytes())
        policy, predictions = to_inputs(outcomes, expected=expected)
    except ValueError as error:
        return _error(error, {})
    (WORK / "policy.json").write_text(json.dumps(policy))
    (WORK / "predictions.csv").write_text(predictions)
    return json.dumps({"ok": True})

def run(has_metadata, names_json):
    names = json.loads(names_json)
    paths = {str(WORK / key): value for key, value in names.items()}
    out = WORK / "report"
    shutil.rmtree(out, ignore_errors=True)
    try:
        report = import_predictions(WORK / "policy.json", WORK / "predictions.csv", out)
    except (OSError, ValueError) as error:
        return _error(error, paths)
    candidate = report.get("candidate", report.get("regressed"))
    result = {
        "paired": candidate["paired_outcomes"],
        "limits": candidate["limit_evidence"],
        "passed": candidate["passed"],
        "verdict": verdict(candidate, GATE),
        "blocked": gate_failed(candidate, GATE),
        "html": (out / "index.html").read_text(encoding="utf-8"),
        "groups": None,
    }
    if has_metadata:
        policy = json.loads((WORK / "policy.json").read_bytes())
        expected = {c["case_id"]: c["expected"] for c in policy["cases"]}
        records = {}
        for index in (0, 1):
            data = json.loads((out / f"execution-{index:03d}.json").read_text())
            records[data["release"]["release_id"]] = {
                p["case_id"]: p["observed"] for p in data["release"]["predictions"]
            }
        name = names.get("metadata.csv", "metadata")
        try:
            metadata = within(name, parse_metadata_csv, (WORK / "metadata.csv").read_bytes())
            if missing := set(expected) - set(metadata):
                raise InputError(name, f"no row for {len(missing)} policy case(s): {sample(missing)}")
        except ValueError as error:
            return _error(error, paths)
        found = find_regressed_slices(expected, records["baseline"], records["candidate"], metadata)
        for item in found["regressed_slices"]:
            item.pop("case_ids")
        result["groups"] = found
    return json.dumps(result)
`;

let pyodide = null;
const progress = (value, text) => postMessage({ type: "progress", value, text });

async function boot(wheelUrl) {
  if (!self.crypto || !crypto.subtle) throw new Error("this page needs HTTPS (or localhost) to check the Python download");
  progress(5, "Checking the Python loader...");
  const source = await (await fetch(PYODIDE_URL + "pyodide.mjs", { cache: "force-cache" })).arrayBuffer();
  const digest = btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.digest("SHA-384", source))));
  if (digest !== PYODIDE_SHA384) throw new Error("the Python loader did not match its pinned checksum");
  const loader = URL.createObjectURL(new Blob([source], { type: "text/javascript" }));
  const { loadPyodide } = await import(loader);
  URL.revokeObjectURL(loader);
  progress(15, "Loading Python in your browser (about 15 MB the first time)...");
  pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
  progress(55, "Loading Python packages...");
  await pyodide.loadPackage(["micropip", "pydantic"]);
  progress(85, "Installing Prediction Diff...");
  const micropip = pyodide.pyimport("micropip");
  await micropip.install.callKwargs(wheelUrl, { deps: false });
  pyodide.runPython(GLUE);
  pyodide.FS.mkdirTree("/work");
  progress(100, "Ready.");
}

function lastLine(error) {
  const lines = String(error.message || error).trim().split("\n");
  return lines[lines.length - 1].replace(/^\w+Error: /, "");
}

function compare({ policy, predictions, outcomes, metadata, names }) {
  const FS = pyodide.FS;
  if (outcomes) {
    FS.writeFile("/work/outcomes.csv", outcomes);
    const converted = JSON.parse(pyodide.globals.get("convert_outcomes")(names["outcomes.csv"]));
    if (converted.error) return converted;
  } else {
    FS.writeFile("/work/policy.json", policy);
    FS.writeFile("/work/predictions.csv", predictions);
  }
  if (metadata) FS.writeFile("/work/metadata.csv", metadata);
  return JSON.parse(pyodide.globals.get("run")(Boolean(metadata), JSON.stringify(names)));
}

self.onmessage = async ({ data }) => {
  if (data.type === "boot") {
    try {
      await boot(data.wheel);
      postMessage({ type: "ready" });
    } catch (error) {
      postMessage({ type: "boot-error", message: lastLine(error) });
    }
  } else if (data.type === "compare") {
    try {
      postMessage({ type: "result", id: data.id, result: compare(data) });
    } catch (error) {
      postMessage({ type: "result", id: data.id, result: { error: lastLine(error) } });
    }
  }
};
