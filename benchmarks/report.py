"""Reconstruct the Stage 7 tables from sanitized files. No compiler or network required."""

import argparse
from contextlib import redirect_stdout
import io
import json
import math
from pathlib import Path
import re
from statistics import median

import blood
import chart
import evidence
from metadata import BASELINE, SOURCE
from reference import EDITS, PINS, ROOT
import runtime
from runtime import require

SAMPLES = ROOT / "benchmarks/samples"
OUTPUT = ROOT / "docs/measurements-stage-7.md"
DIGESTS = {
    "inn": ["git-inn 0.8.0", "5ebf5762ac11767b3bca9c1cf3e20b9663fa7bd0892090234e784de789f0e464"],
    "cinch": ["git-cinch 0.1.0", "9f7ecb097148c907e2abdaf0c674ad44d99e97ba25ca1aa0e3cd5f5888938d80"],
}
TASKS = [f"{edit} / {step}" for edit in EDITS for step in blood.STEPS]
ROUNDS = (1, 2, 3)


def check_measurements(rows, keys):
    require(set(rows) == set(keys), "Unexpected measurement set")
    for row in rows.values():
        for key in ("ms", "rss_kib"):
            v = row[key]
            require(type(v) in (float, int) and math.isfinite(v) and v > 0, "Invalid measurement")
        if "bytes" in row:
            require(type(row["bytes"]) is int and row["bytes"] > 0, "Invalid size")


def check_run(host, data):
    runtime.validate(data)
    require((host["candidate"]["source_commit"], host["candidate"]["source_sha256"]) ==
            (BASELINE, SOURCE), "Unexpected candidate source")
    require((data["rounds"], data["warmups"], data["sizes"]) == (30, 3, list(runtime.SIZES)),
            "A published comparison needs the full workload")
    require(data["clients"] == DIGESTS | {"blood": ["git-blood 0.1.0-rc.1",
                                                    host["candidate"]["binary_sha256"]]},
            "Different runtime binaries")
    require(data["arch"] == host["machine"] == "x86_64" and data["git"] == host["tools"]["git"]
            and all(data[k] == host[k] for k in ("python", "sqlite")), "Mixed runtime environments")


def summary(rows, key, scale=1, digits=2):
    values = [row[key] / scale for row in rows]
    return (f"{median(values):,.{digits}f} "
            f"[{min(values):,.{digits}f}, {max(values):,.{digits}f}]")


def render(folder):
    def load(stem):
        return json.loads((folder / f"{stem}.json").read_text())

    host, data, counts = load("metadata"), load("runtime"), load("evidence")
    check_run(host, data)
    inputs = [load(f"blood-{i}") for i in ROUNDS]
    builds = {"blood": []}
    for i, sample in enumerate(inputs, 1):
        info = sample["metadata"]
        require(info["profile"] == "--dev" and info["tools"]["python3"] == "Python " + host["python"],
                "Unexpected Blood build environment")
        require(len(sample["rounds"]) == 1 and sample["rounds"][0]["round"] == i, "Missing Blood run")
        row = sample["rounds"][0]["samples"]
        check_measurements(row, ["Cold", "Warm", "Repeat", "Install", "Type error", "Repair", *TASKS])
        require(len({row[k]["bytes"] for k in ("Cold", "Warm", "Repeat", "Install")}) == 1,
                "Unexpected binary size change")
        builds["blood"].append(row)
    detail = io.StringIO()
    with redirect_stdout(detail):
        blood.report(inputs)
    check = load("blood-feedback")
    require(check["metadata"] == inputs[0]["metadata"] and check["client"] == "blood",
            "Wrong diagnostic baseline")
    check_measurements(check["samples"], ["Type error", "Repair"])
    timings = {}
    for name, (_, commit, archive) in PINS.items():
        ref = host["references"][name]
        require((ref["commit"], ref["source_sha256"]) == (commit, archive), "Wrong release input")
        builds[name] = []
        feedback = load(f"{name}-feedback")
        require((feedback["client"], feedback["commit"]) == (name, commit), "Wrong edit baseline")
        timings[name] = feedback["samples"]
        check_measurements(timings[name], [task for task in TASKS if not task.endswith("Build") and
                                          task != "Help / One test"] + ["Type error", "Repair"])
        for i in ROUNDS:
            trial = load(f"{name}-{i}")
            require((trial["client"], trial["commit"], trial["round"], trial["edit"], trial["compiler"])
                    == (name, commit, i, EDITS[i-1], ref["compiler_sha256"]), "Mixed build trials")
            require(trial["target"] == (["make", "build"] if name == "inn" else
                                        ["make", "-o", ".tools/cinch", "all"]), "Wrong target")
            row = trial["samples"]
            check_measurements(row, ["Cold", "Repeat", "Install", "Warm edit", "Help launch"])
            require(re.fullmatch("[a-f0-9]{64}", row["Cold"]["sha256"])
                    and all(row[k][field] == row["Cold"][field] for k in ("Repeat", "Install")
                            for field in ("sha256", "bytes")), "Changed executable")
            builds[name].append(row)
            timings[name][f"{trial['edit']} / Build"] = row["Warm edit"]
            if i == 1:
                timings[name]["Help / One test"] = row["Help launch"]

    lines = ["# Stage 7 measurements", "",
             "Generated from the [saved observations](../benchmarks/samples). "
             "See [method and interpretation](stage-7.md) for scope and workload differences.", "",
             runtime.report(data).replace("# Native runtime", "## Native runtime")
             .replace("## Single client", "### Single client").replace("## Separate one-room", "### Separate one-room"),
             "", "## Native builds and installation", "",
             "Three runs per client. Cells show median [minimum, maximum]. The warm row combines "
             "one rebuild per edit. Peak RSS covers the largest process. Short Make checks and "
             "installation can include the launcher’s pre-exec memory, so RSS is shown only for builds.", "",
             "| Client | Task | Elapsed ms | Peak RSS MiB | Executable bytes |",
             "| --- | --- | ---: | ---: | ---: |"]
    for name in runtime.CLIENTS:
        for step in ("Cold", "Warm edit", "Repeat", "Install"):
            if name == "blood" and step == "Warm edit":
                rows = [run[f"{kind} / Build"] for run, kind in zip(builds[name], EDITS)]
                size = "—"
            else:
                rows = [run[step] for run in builds[name]]
                size = summary(rows, "bytes", digits=0)
            rss = summary(rows, "rss_kib", 1024, 1) if step in ("Cold", "Warm edit") else "—"
            lines.append(f"| {name} | {step} | {summary(rows, 'ms')} | {rss} | {size} |")
    lines += ["", "## Feedback after edits", "",
              "Milliseconds for each reference observation and the median of three Blood runs. "
              "The tests and check commands have different scopes. Help includes a launch of the "
              "rebuilt reference client. Blood runs a focused test through its compiler. "
              "Type error and repair each use one warm typecheck per client.", "",
              "| Task | Bend | Cinch | Blood |", "| --- | ---: | ---: | ---: |"]
    for task in TASKS + ["Type error", "Repair"]:
        values = [timings[name][task]["ms"] for name in PINS]
        values.append(median(r[task]["ms"] for r in builds["blood"]) if task in TASKS
                      else check["samples"][task]["ms"])
        lines.append("| " + task + " | " + " | ".join(f"{n:,.2f}" for n in values) + " |")
    lines += ["", "## Physical lines by role", "",
              "See the [verification review](verification-stage-7.md) for classification and limits.", "",
              "| Category | Git Inn | Cinch Inn | Blood Inn |", "| --- | ---: | ---: | ---: |"]
    for key, group in zip(("Application", "Native", "Models", "Proofs", "Tests"), evidence.GROUPS):
        values = [host["references"][n]["lines"].get(key, 0) for n in PINS]
        values.append(sum(file.get(group, 0) for file in counts["files"].values()))
        lines.append(f"| {key} | " + " | ".join(f"{v:,}" for v in values) + " |")
    lines += ["", evidence.report(counts), "", "## Reproduction inputs", "",
              f"{host['cpu']}, Linux {host['kernel']}, {host['system']}, {host['libc']}.", ""]
    for name in ("inn", "cinch", "blood"):
        ref = host["candidate"] if name == "blood" else host["references"][name]
        commit = ref.get("commit") or ref["source_commit"]
        lines.append(f"- {name} at `{commit}` with compiler SHA-256 `{ref['compiler_sha256']}`.")
    lines.extend(f"- `{version}`" for version in host["tools"].values())
    lines += ["", "In the Blood detail below, Type error and Repair include Make and the "
              "executable freshness checks described in the [edit method](blood-method.md).", "",
              detail.getvalue().strip(), ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=Path, default=SAMPLES)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = render(args.samples)
    if args.check:
        expected = chart.draw(json.loads((args.samples / "runtime.json").read_text()))
        if (OUTPUT.with_name("runtime.svg")).read_text() != expected:
            raise SystemExit("Saved chart differs from the measured samples")
        if OUTPUT.read_text() != text:
            raise SystemExit("Saved report differs from the measured samples")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
