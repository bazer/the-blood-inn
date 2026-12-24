"""Measure Blood builds and edits in disposable, offline Linux workspaces."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
BLOOD = ROOT / ".tools/blood/blood"
EXE = Path("bin/git-blood")
BUILD = (BLOOD, "build", "inn.main", "--dev", "-o", EXE)
TEST = (BLOOD, "test", "inn", "--dev")
HELP = "Show the installed version"
MARKER = "bench_wrong_branch"
EDITS = ("Help", "Domain body", "Signature")
STEPS = ("Check", "One test", "Build", "Fast suite")


def metadata():
    tools = {}
    for tool in (BLOOD, "clang", "cc", "ld", "make", "install", "python3"):
        tools[Path(tool).name] = subprocess.check_output(
            [tool, "--version"], text=True
        ).splitlines()[0]
    digest = hashlib.sha256()
    for path in sorted((ROOT / "src").glob("*")) + [
        ROOT / name for name in ("Makefile", "workspace.blood", "scripts/install.sh")
    ]:
        if path.is_file():
            digest.update(path.name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return dict(tools=tools, source_sha256=digest.hexdigest(), profile="--dev")


def run(work, *command, expected=0):
    home = work / "home"
    env = dict(PATH=os.environ["PATH"], HOME=str(home), XDG_CACHE_HOME=str(home / ".cache"),
               LC_ALL="C")
    with tempfile.TemporaryFile() as output:
        start = time.perf_counter_ns()
        with subprocess.Popen(command, cwd=work, env=env, stdout=output,
                              stderr=subprocess.STDOUT) as child:
            _, status, usage = os.wait4(child.pid, 0)
            elapsed = time.perf_counter_ns() - start
            child.returncode = os.waitstatus_to_exitcode(status)
        output.seek(0)
        text = output.read().decode(errors="replace")
    if child.returncode != expected:
        raise RuntimeError(f"{Path(command[0]).name} exited {child.returncode}\n{text}")
    return dict(ms=elapsed / 1e6, rss_kib=usage.ru_maxrss), text


def prepare(work):
    for folder in ("src", "pkg/verify", "completions", "scripts"):
        shutil.copytree(ROOT / folder, work / folder,
                        ignore=shutil.ignore_patterns(".blood", "__pycache__"))
    for name in ("Makefile", "workspace.blood", "package.lock"):
        if (ROOT / name).is_file():
            shutil.copy2(ROOT / name, work)
    (work / "home").mkdir()
    (work / "bin").mkdir()
    (work / ".tools").mkdir()
    (work / ".tools/blood").symlink_to(BLOOD.parent)


def replace(path, old, new):
    source = path.read_text()
    if old not in source:
        raise ValueError(f"Missing edit anchor in {path.name} for {old!r}")
    path.write_text(source.replace(old, new))


def edit(work, kind):
    src = work / "src"
    if kind == "Help":
        replace(src / "help.blood", HELP, HELP + " (benchmark)")
        return "bench_help"
    domain = src / "domain.blood"
    tests = src / "domain_tests.blood"
    if kind == "Domain body":
        replace(domain, 'return "wrong_branch"', f'return "{MARKER}"')
    elif kind == "Signature":
        replace(domain, 'return "wrong_branch"', "return mismatch.clone()")
        for path in (domain, tests, src / "sync.blood"):
            replace(path, "preflight(", f'preflight("{MARKER}", ')
        replace(domain, f'fn preflight("{MARKER}", ', "fn preflight(mismatch: str, ")
    else:
        raise ValueError(kind)
    replace(tests, '== "wrong_branch"', f'== "{MARKER}"')
    return "domain_wrong_branch"


def verify_binary(work, path, kind=None):
    _, output = run(work, work / path, "help")
    if HELP not in output or ((HELP + " (benchmark)" in output) != (kind == "Help")):
        raise ValueError("Unexpected help text")
    if (MARKER.encode() in (work / path).read_bytes()) != (kind in EDITS[1:]):
        raise ValueError("Unexpected domain diagnostic in executable")


def collect(work):
    prepare(work)
    samples = {}
    exe = work / EXE
    for label in ("Cold", "Warm", "Repeat"):
        if label == "Warm":
            exe.unlink()
        samples[label], _ = run(work, *BUILD)
        verify_binary(work, EXE)
        samples[label]["bytes"] = exe.stat().st_size
    prefix = work / "prefix"
    samples["Install"], _ = run(work, "./scripts/install.sh", "install", prefix)
    verify_binary(work, prefix / EXE)
    samples["Install"]["bytes"] = (prefix / EXE).stat().st_size

    # Prime all four tasks before freezing a common baseline.
    with (work / "src/help.blood").open("a") as source:
        source.write(f'\ntest "bench_help" {{ assert HELP_SUMMARY.contains("{HELP}") }}\n')
    run(work, BLOOD, "check", "inn")
    run(work, *TEST)
    run(work, *BUILD)
    snapshot = work.parent / "snapshot"
    work.rename(snapshot)
    for kind in EDITS:
        for step in STEPS:
            shutil.copytree(snapshot, work, symlinks=True)
            test = edit(work, kind)
            command = {
                "Check": (BLOOD, "check", "inn"),
                "One test": (*TEST, "-k", test),
                "Build": BUILD,
                "Fast suite": TEST,
            }[step]
            if step == "Build":
                (work / EXE).unlink()
            samples[f"{kind} / {step}"], output = run(work, *command)
            if step == "One test" and "picked=1 executed=1 passed=1" not in output:
                raise ValueError(f"Expected one fresh test\n{output}")
            if step == "Fast suite" and not re.search(r"picked=(\d{2,}) executed=[1-9]\d* passed=\1 ", output):
                raise ValueError(f"Expected passing suite\n{output}")
            if step == "Build":
                verify_binary(work, EXE, kind)
            shutil.rmtree(work)

    snapshot.rename(work)
    main = work / "src/main.blood"
    original = main.read_text()
    anchor = "let args = std.os.args()"
    replace(main, anchor, "let broken: u64 = true\n    " + anchor)
    samples["Type error"], output = run(work, "make", "build", expected=2)
    if "type_mismatch" not in output or "broken: u64" not in output or exe.exists():
        raise ValueError("Expected type error and no launchable target")
    main.write_text(original)
    edit(work, "Help")
    samples["Repair"], _ = run(work, "make", "build")
    verify_binary(work, EXE, "Help")
    return samples


def report(files):
    first = files[0]["metadata"]
    if any(data["metadata"] != first for data in files):
        raise ValueError("Different tools, flags or source")
    rows = [row for data in files for row in data["rounds"]]
    if not rows or len(set(row["round"] for row in rows)) != len(rows):
        raise ValueError("Missing or repeated rounds")
    unit = "round" if len(rows) == 1 else "rounds"
    print(f"## Blood {first['profile']} ({len(rows)} {unit})\n")
    print("Median [minimum, maximum] for each measurement.\n")
    print("| Task | Wall ms | Peak RSS KiB | Executable bytes |")
    print("| --- | ---: | ---: | ---: |")
    for label in rows[0]["samples"]:
        cells = [label]
        for field in ("ms", "rss_kib", "bytes"):
            if field not in rows[0]["samples"][label]:
                cells.append("—")
                continue
            values = [row["samples"][label][field] for row in rows]
            fmt = ".2f" if field == "ms" else ""
            cells.append(f"{statistics.median(values):{fmt}} [{min(values):{fmt}}, {max(values):{fmt}}]")
        print("| " + " | ".join(cells) + " |")
    print(f"\nSource digest (SHA-256) `{first['source_sha256']}`\n")
    for version in first["tools"].values():
        print(f"- `{version}`")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    group = commands.add_parser("collect").add_mutually_exclusive_group()
    group.add_argument("--rounds", default=3, type=int)
    group.add_argument("--round", type=int)
    commands.add_parser("report").add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    if args.action == "report":
        report([json.loads(path.read_text()) for path in args.files])
        return
    if args.rounds < 1 or (args.round is not None and args.round < 1):
        parser.error("Round numbers and counts must be positive")
    data = dict(metadata=metadata(), rounds=[])
    for number in [args.round] if args.round else range(1, args.rounds + 1):
        with tempfile.TemporaryDirectory(prefix="blood-build-") as directory:
            samples = collect(Path(directory) / "work")
        data["rounds"].append(dict(round=number, samples=samples))
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
