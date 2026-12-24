"""Rebuild the stage 12 comparison offline from six complete trials."""

import argparse
import json
from math import isfinite
from pathlib import Path
from statistics import median

import evidence
from verification_cost import AFTER, BASE, EDITS, LEAN, ORDER, ROOT

SAMPLE = ROOT / "benchmarks/samples/verification-cost.json"
OUTPUT = ROOT / "docs/verification-cost.md"
COMMON = {
    "clean": "Clean verify",
    "repeat": "Repeat verify",
    "edit": "Verify coordinated edit",
    "failure": "Detect stale test",
    "replay": "Replay same failure",
}
EXTRA = {
    "edited induction": "Induction on coordinated edit",
    "graph failure": "Detect stale graph reply",
    "induction failure": "Detect stale symbolic rule",
    "formal": "Restored formal suite",
    "scan and rebooking": "Scan and rebooking",
    "Lean": "Independent Lean lemma",
}


def validate(data, published=False):
    host = data["host"]
    for field in ("kernel", "arch", "cpu", "git", "python", "cc", "clang", "blood"):
        if not isinstance(host[field], str) or not host[field].strip():
            raise ValueError(f"Missing host field {field}")
    if not host["blood"].startswith("blood 0.0.22 "):
        raise ValueError("Unexpected Blood version")
    if host["lean"] != LEAN and (published or host["lean"] is not None):
        raise ValueError(f"Expected {LEAN}")
    trials = data["trials"]
    if [t["revision"] for t in trials] != [rev for pair in ORDER for rev in pair]:
        raise ValueError("Expected three alternating pairs of the pinned revisions")
    lines = {}
    for trial in trials:
        rev = trial["revision"]
        paths = list(EDITS) if rev == AFTER else list(EDITS)[:2]
        if trial["files"] != paths:
            raise ValueError("Unexpected decision or expectation edits")
        counts = trial["lines"]
        if (counts != lines.setdefault(rev, counts) or set(counts) != set(evidence.GROUPS)
                or any(type(n) is not int or n < 0 for n in counts.values())):
            raise ValueError("Missing or inconsistent source counts")
        expected = set(COMMON)
        if rev == AFTER:
            expected.update(EXTRA)
            if host["lean"] is None:
                expected.remove("Lean")
        if set(trial["samples"]) != expected:
            raise ValueError("Missing or unexpected timing")
        for sample in trial["samples"].values():
            ms, rss = sample["ms"], sample["rss_kib"]
            if (type(ms) not in (int, float) or not isfinite(ms) or ms <= 0
                    or type(rss) is not int or rss <= 0):
                raise ValueError("Invalid elapsed time or peak RSS")
    return lines


def render(data, published=False):
    lines = validate(data, published)
    host = data["host"]

    def numbers(rev, key, metric):
        values = [t["samples"][key][metric] for t in data["trials"] if t["revision"] == rev]
        divisor, digits = (1000, 3) if metric == "ms" else (1024, 1)
        mid, lo, hi = [format(x / divisor, f".{digits}f") for x in
                       (median(values), min(values), max(values))]
        return f"{mid} ({lo}–{hi})"

    def row(rev, key):
        return f'{numbers(rev, key, "ms")} | {numbers(rev, key, "rss_kib")}'

    out = [
        "# Stage 12 · Cost of verification",
        "",
        "Generated from the [six trials](../benchmarks/samples/verification-cost.json).",
        "See the [protocol and decision](stage-12.md#measurement-protocol) for the",
        "edit, timing boundaries, RSS definition and replay instructions.",
        "",
        "Each cell gives the median (minimum–maximum) across three runs.",
        "",
        "| Same operation | 0.1.0 seconds | 0.1.0 peak MiB | Stage 11 seconds | Stage 11 peak MiB |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for key, label in COMMON.items():
        out.append(f"| {label} | {row(BASE, key)} | {row(AFTER, key)} |")
    out.extend(["", "| Additional stage 11 work | Seconds | Peak MiB |", "| --- | ---: | ---: |"])
    for key, label in EXTRA.items():
        if key != "Lean" or host["lean"]:
            out.append(f"| {label} | {row(AFTER, key)} |")
    out.extend(["", "## Physical source lines", "",
                "| Category | 0.1.0 | Stage 11 | Net change |", "| --- | ---: | ---: | ---: |"])
    for group in evidence.GROUPS:
        a, b = (lines[rev][group] for rev in (BASE, AFTER))
        out.append(f"| {group} | {a:,} | {b:,} | {b - a:+,} |")
    a, b = (sum(lines[rev].values()) for rev in (BASE, AFTER))
    out.append(f"| Total | {a:,} | {b:,} | {b - a:+,} |")
    out.extend(["", "## Inputs", ""])
    for rev in (BASE, AFTER):
        paths = next(t["files"] for t in data["trials"] if t["revision"] == rev)
        files = ", ".join(f"`{path}`" for path in paths)
        out.append(f"- [{rev[:7]}](https://github.com/bazer/the-blood-inn/tree/{rev}) "
                   f"needed {len(paths)} files for this edit. {files}.")
    out.extend(["", f'Linux {host["kernel"]} {host["arch"]}, {host["cpu"]}.', ""])
    for name in ("blood", "cc", "clang", "git", "python", "lean"):
        if host[name]:
            out.append(f"- {name} `{host[name]}`")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare with the tracked report")
    parser.add_argument("sample", nargs="?", type=Path, default=SAMPLE)
    args = parser.parse_args()
    rendered = render(json.loads(args.sample.read_text()), published=args.check)
    if args.check:
        if OUTPUT.read_text() != rendered:
            raise SystemExit("Stage 12 report differs from the saved measurements")
    else:
        print(rendered, end="")
