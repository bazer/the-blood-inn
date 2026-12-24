"""Record the build host and inventory the pinned archives without local checkout paths."""

from collections import Counter
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import tarfile

from reference import PINS, ROOT, digest

# These boundaries follow the inventory shipped by Cinch Inn 0.1.0.
BOUNDARIES = {
    "src/domain/readiness.cinch": "-- Local observations take precedence over tracking, then branch checks.",
    "src/domain/reservation.cinch": "-- Reservation laws",
    "src/domain/session.cinch": "-- Session identity and dispatch",
}
MODELS = {"src/concurrency.cinch", "src/phase-codec.cinch"}


def inventory(path):
    counts = Counter()
    seen = set()
    with tarfile.open(path) as archive:
        for member in archive:
            if not member.isfile():
                continue
            key = member.name.split("/", 1)[1]
            if not key.startswith(("src/", "tests/", "proofs/", "comparison/")):
                continue
            if key.startswith("comparison/bench") or (key != "tests/git-inn" and
                    Path(key).suffix not in (".bend", ".cinch", ".c", ".sh", ".py")):
                continue
            lines = archive.extractfile(member).read().decode().splitlines()
            if key in BOUNDARIES:
                index = lines.index(BOUNDARIES[key])
                counts["Proofs"] += len(lines) - index
                seen.add(key)
                lines = lines[:index]
            if key.startswith("proofs/"):
                category = "Proofs"
            elif key in MODELS:
                category = "Models"
            elif key.startswith(("tests/", "comparison/")) or key == "src/domain-tests.cinch":
                category = "Tests"
            else:
                category = "Native" if key.endswith(".c") else "Application"
            counts[category] += len(lines)
    if path.name == "cinch.tgz" and seen != BOUNDARIES.keys():
        raise ValueError("Unexpected proof layout")
    return dict(counts)


def version(*argv):
    return subprocess.check_output(argv, text=True, env=dict(PATH=os.environ["PATH"],
                                   BEND_NO_TELEMETRY="1")).splitlines()[0]


def collect():
    sources = ROOT / ".tools/baselines"
    references = {}
    for name, (key, commit, sha) in PINS.items():
        archive = sources / f"{key}.tgz"
        if digest(archive) != sha:
            raise ValueError("Different source archive")
        compiler = sources / key / ".tools" / ("bin/bend" if name == "inn" else "cinch")
        references[name] = dict(commit=commit, source_sha256=sha, compiler_sha256=digest(compiler),
                                lines=inventory(archive))
    cpu = next(s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
               if s.startswith("model name"))
    tools = {tool: version(tool, "--version") for tool in ("git", "rustc", "cargo", "node")}
    tools["bend"] = version(sources / "git/.tools/bin/bend", "version")
    tools["cinch"] = "seed 65ea4eeaa34be0b5844f7129146261ee3b74182a, dev compiler, release runtime"
    return dict(references=references, kernel=platform.release(), cpu=cpu, machine=platform.machine(),
                system=platform.freedesktop_os_release()["PRETTY_NAME"], libc=" ".join(platform.libc_ver()),
                python=platform.python_version(), sqlite=sqlite3.sqlite_version, tools=tools)


if __name__ == "__main__":
    print(json.dumps(collect(), indent=2))
