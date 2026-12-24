"""Measure Blood's edit cycle in fresh local copies. Run at the repository root."""

import argparse
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import time


TITLE = "The Blood Inn 0.1.0-rc.1"
EDIT = TITLE + " (timing sample)"
ARGS = "let args = std.os.args()"


def measure(blood, tmp):
    work = tmp / "workspace"
    home = tmp / "home"
    home.mkdir()
    work.mkdir()
    for folder in ("src", "pkg/verify"):
        shutil.copytree(folder, work / folder, ignore=shutil.ignore_patterns(".blood"))
    for name in ("workspace.blood", "package.lock"):
        if Path(name).is_file():
            shutil.copyfile(name, work / name)

    source = work / "src/main.blood"
    original = source.read_text()
    if TITLE not in original or ARGS not in original:
        raise SystemExit("Update the usage text or main argument anchor in measure.py")
    edited = original.replace(TITLE, EDIT, 1)
    broken = edited.replace(ARGS, "let broken: u64 = true\n    " + ARGS, 1)
    executable = work / "git-blood"
    build = ("build", "inn.main", "--dev", "-o", executable.name)
    timings = {}
    env = dict(PATH=os.environ["PATH"], HOME=str(home), XDG_CACHE_HOME=str(home / ".cache"))

    def run(label, *args, error=False):
        if args == build:
            # Always demand a newly materialized output, even on a compiler cache hit.
            executable.unlink(missing_ok=True)
        start = time.perf_counter_ns()
        result = subprocess.run(
            [blood, *args], cwd=work, env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        timings[label] = (time.perf_counter_ns() - start) / 1e6
        if error:
            if result.returncode == 1 and "type_mismatch" in result.stdout and "broken: u64" in result.stdout:
                return
        elif result.returncode == 0:
            if args != build or executable.is_file():
                return
        raise SystemExit(f"{label} unexpected result (exit {result.returncode})\n{result.stdout}")

    run("cold_build", *build)
    run("warm_build", *build)
    source.write_text(edited)
    run("help_edit", *build)
    if EDIT.encode() not in executable.read_bytes():
        raise SystemExit("Edited usage string missing from built executable")
    source.write_text(broken)
    run("type_error", *build, error=True)
    source.write_text(edited)
    run("repair", *build)
    if EDIT.encode() not in executable.read_bytes():
        raise SystemExit("Repaired executable missing edited usage string")
    source.write_text(original)
    run("check", "check")
    run("test", "test", "inn")
    return timings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    compiler = os.environ.get("BLOOD", ".tools/blood/blood")
    path = shutil.which(compiler)
    if not path:
        parser.error(f"Cannot find {compiler}. Set BLOOD to the compiler executable.")
    blood = Path(path).resolve()
    version = subprocess.check_output([blood, "--version"], text=True).strip()
    samples = []
    for _ in range(args.rounds):
        with tempfile.TemporaryDirectory(prefix="blood-timing-") as directory:
            samples.append(measure(blood, Path(directory)))
    summary = {}
    for key in samples[0]:
        values = [sample[key] for sample in samples]
        summary[key] = dict(median=statistics.median(values), min=min(values), max=max(values))
    print(json.dumps({
        "compiler": version,
        "profile": "dev",
        "cold_scope": "fresh workspace, HOME and XDG_CACHE_HOME per round, shared toolchain and OS caches",
        "sequence": list(samples[0]),
        "samples_ms": samples,
        "summary_ms": summary,
    }, indent=2))


if __name__ == "__main__":
    main()
