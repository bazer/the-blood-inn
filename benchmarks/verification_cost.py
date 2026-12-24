"""Measure the same verification loop in two immutable, local Git snapshots."""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

import evidence

ROOT = evidence.ROOT
BASE = "500022e4cd26d7701d167013eab1a975916c42f1"
AFTER = "1d390a2c2d0a947545eab1d1087b3adb3c2308aa"
ORDER = ((BASE, AFTER), (AFTER, BASE), (BASE, AFTER))
BLOOD = ".tools/blood/blood"
LEAN = "Lean (version 4.12.0, x86_64-unknown-linux-gnu, commit dc2533473114, Release)"
EDITS = {
    "src/domain.blood": (r"^    if !ready \{ return reject\(room, \.NotReady\) \}$", 1),
    "src/domain_tests.blood": (r"^    assert start_claim.*\.NotReady\)$", 2),
    "src/refinement_tests.blood": (r"^.*RequestStep.Unready.*\.NotReady.*$", 1),
    "proofs/selector.blood": (r"^        \.Unready => \.NotReady,$", 1),
}
DECISION = "src/domain.blood"
EXAMPLE = "domain_unready_cannot_start"
GRAPH = "desk_refinement"


def version(*command):
    return subprocess.check_output(command, text=True, cwd=ROOT).splitlines()[0]


def prepare(work, revision, env):
    archive = subprocess.check_output(["git", "archive", revision], cwd=ROOT)
    subprocess.run(["tar", "-xf", "-"], cwd=work, input=archive, check=True)
    (work / ".tools").mkdir()
    (work / ".home").mkdir()
    for name in ("compiler.tar.gz", "source.tar.gz"):
        shutil.copyfile(ROOT / ".tools" / name, work / ".tools" / name)
    # Both pinned revisions verify the hashes before extraction.
    subprocess.run(["make", "setup"], cwd=work, env=env, check=True, stdout=sys.stderr)
    totals = dict.fromkeys(evidence.GROUPS, 0)
    for spans in evidence.collect(work)["files"].values():
        for group, count in spans.items():
            totals[group] += count
    return totals


def edit_rule(work, revision):
    original = {}
    for path, (pattern, expected) in EDITS.items():
        if revision == BASE and path not in (DECISION, "src/domain_tests.blood"):
            continue
        original[path] = (work / path).read_text()
        changed, count = re.subn(pattern, lambda m: m[0].replace(".NotReady", ".Reserved"),
                                 original[path], flags=re.M)
        if count != expected:
            raise ValueError(f"{path} expected {expected} substitutions, got {count}")
        (work / path).write_text(changed)
    return original


def check_failure(log, test):
    result = json.loads(log)
    expected = dict(picked=1, executed=1, passed=0, failed=1, skipped=0, refused=0, cached=0)
    if result["ok"] is not False or any(result[k] != v for k, v in expected.items()):
        raise ValueError(log)
    choice, = result["choices"]
    obs = choice["observation"]
    detail = ("observations unready conform.output / unready" if test == GRAPH
              else f"assert failed in inn:inn.{test}#")
    if choice["name"] != f"inn.{test}" or obs["stop"] != "Failed" or detail not in obs["detail"]:
        raise ValueError(log)


def trial(work, revision, lean):
    env = dict(PATH=os.environ["PATH"], HOME=str(work / ".home"),
               LC_ALL="C", BLOOD_NO_VERDICT_CACHE="1")
    totals = prepare(work, revision, env)
    samples = {}

    def run(label, *command, code=0, messages=()):
        with tempfile.TemporaryFile() as output:
            start = time.perf_counter_ns()
            with subprocess.Popen(command, cwd=work, env=env, stdout=output,
                                  stderr=subprocess.STDOUT) as child:
                _, status, usage = os.wait4(child.pid, 0)
                elapsed = time.perf_counter_ns() - start
                child.returncode = os.waitstatus_to_exitcode(status)
            output.seek(0)
            log = output.read().decode()
        if child.returncode != code or any(message not in log for message in messages):
            raise ValueError(f"{label} exited {child.returncode}\n{log}")
        samples[label] = dict(ms=round(elapsed / 1e6, 3), rss_kib=usage.ru_maxrss)
        print(revision[:7], label, samples[label], file=sys.stderr, flush=True)
        return log

    def verify(label):
        count = 61 if revision == BASE else 73
        required = [f"ok listed=0 picked={n} executed={n} passed={n} failed=0 skipped=0 refused=0"
                    for n in (count, 3)]
        log = run(label, "make", "verify", messages=required)
        if log.count("pass cases=101") != 3:
            raise ValueError(log)

    verify("clean")
    verify("repeat")
    original = edit_rule(work, revision)
    verify("edit")
    if revision == AFTER:
        run("edited induction", "make", "induction", messages=["Restored selector accepted"])

    # Leave only the changed implementation. Reproduce the same red test twice.
    for path, source in original.items():
        if path != DECISION:
            (work / path).write_text(source)
    for label in ("failure", "replay"):
        check_failure(run(label, BLOOD, "--json", "test", "inn", "-k", EXAMPLE, code=1), EXAMPLE)
    if revision == AFTER:
        check_failure(run("graph failure", BLOOD, "--json", "test", "inn", "-k", GRAPH,
                          code=1), GRAPH)
        run("induction failure", "make", "induction", code=2,
            messages=["proof.certificate assertion_failed: expected Verdict.Proved, got Verdict.BadDecision"])
        (work / DECISION).write_text(original[DECISION])
        run("formal", "make", "formal", messages=[
            "Restored selector accepted", "restored decisions: pass",
            "Special-task shortcut passed all 24 helper inputs and failed the caller check"])
        run("scan and rebooking", "make", "scan", "rebooking", messages=[
            "All 27 stable three-room layouts agree", "CLI-only mutation, pure tests passed",
            "14 observed steps"])
        if lean:
            run("Lean", lean, "proofs/Selection.lean")
    return dict(revision=revision, lines=totals, files=list(original), samples=samples)


def collect(lean):
    host = dict(kernel=platform.release(), arch=platform.machine(),
                cpu=next(line.split(":")[1].strip() for line in Path("/proc/cpuinfo").read_text()
                         .splitlines() if line.startswith("model name")),
                blood=version(BLOOD, "--version"), cc=version("cc", "--version"),
                clang=version("clang", "--version"), git=version("git", "--version"),
                python=platform.python_version(), lean=version(lean, "--version") if lean else None)
    if lean is not None and host["lean"] != LEAN:
        raise ValueError(f"Expected {LEAN}")
    trials = []
    for order in ORDER:
        for revision in order:
            with tempfile.TemporaryDirectory() as work:
                trials.append(trial(Path(work), revision, lean))
    return dict(host=host, trials=trials)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", help="also check the independent Lean control")
    print(json.dumps(collect(parser.parse_args().lean), indent=2))
