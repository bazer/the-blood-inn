"""Build the pinned reference sources. Each trial gets a new home and source tree."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "inn": ("git", "831357f7cad778ad6e586af0617261400cd78b6c",
            "307a7e4641b8a19eb8a87051532149e722d07339e83dd9e355e4bcf50f3093d0"),
    "cinch": ("cinch", "ad61712c839fdf3dc886b7bfdce4e9942d33560c",
              "d532722d4b8e3e90409e6e2f8b92eb683f769a18db65b5667e914c13e47c7eb3"),
}
EDITS = ("Help", "Domain body", "Signature")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(base, command, fail=False):
    env = dict(PATH="/usr/local/bin:/usr/bin:/bin", HOME=str(base / "home"), LC_ALL="C",
               GIT_CONFIG_NOSYSTEM="1", BEND_NO_TELEMETRY="1", XDG_CACHE_HOME=str(base / "cache"))
    with tempfile.TemporaryFile() as output:
        start = time.perf_counter_ns()
        with subprocess.Popen(command, cwd=base, env=env, stdout=output,
                              stderr=subprocess.STDOUT) as child:
            _, status, usage = os.wait4(child.pid, 0)
            elapsed = time.perf_counter_ns() - start
            child.returncode = os.waitstatus_to_exitcode(status)
        output.seek(0)
        text = output.read().decode(errors="replace")
    if (child.returncode != 0) != fail or child.returncode < 0:
        raise RuntimeError(f"{command[0]} exited {child.returncode}\n{text[-1100:]}")
    return dict(ms=elapsed / 1e6, rss_kib=usage.ru_maxrss), text


def change(path, old, new):
    text = path.read_text()
    if old not in text:
        raise ValueError(f"Unexpected source in {path.name}")
    path.write_text(text.replace(old, new))


def edit(repo, name, kind):
    bend = name == "inn"
    catalog = repo / "src/cli" / ("catalog.bend" if bend else "catalog.cinch")
    domain = repo / "src/domain" / ("pool.bend" if bend else "reservation.cinch")
    if kind == "Help":
        change(catalog, f"Usage  git {name}", f"Benchmark usage  git {name}")
        return catalog
    if kind == "Domain body":
        if bend:
            change(domain, "present(id) && present(owner)", "present(owner) && present(id)")
        else:
            change(domain, "nonblank lease.key.id && nonblank lease.key.owner",
                   "nonblank lease.key.owner && nonblank lease.key.id")
    elif kind == "Signature":
        if bend:
            change(domain, "valid(lease: Lease)", "valid(lease: Lease, check: Bool)")
            change(domain, "  present(id) &&", "  check && present(id) &&")
            change(domain, "valid(lease)", "valid(lease, True{})")
        else:
            change(domain, "valid: Lease -> Bool\nvalid lease =\n  nonblank",
                   "valid: Lease -> Bool -> Bool\nvalid lease check =\n  check && nonblank")
            change(domain, "(valid lease)", "(valid lease True)")
    return domain


def prepare(work, name):
    key, _, checksum = PINS[name]
    sources = ROOT / ".tools/baselines"
    archive = sources / f"{key}.tgz"
    if digest(archive) != checksum:
        raise ValueError("Source archive mismatch")
    subprocess.run(["tar", "-xzf", archive, "--strip-components=1"], cwd=work, check=True)
    (work / ".tools").symlink_to(sources / key / ".tools", target_is_directory=True)
    (work / "home").mkdir()
    if name == "inn":
        shutil.copytree(sources / "home/.bend/lib", work / "home/.bend/lib")


def build(work, name, number):
    bend = name == "inn"
    kind = EDITS[number - 1]
    make = ["make"] if bend else ["make", "-o", ".tools/cinch"]
    target = make + ["build" if bend else "all"]
    binary = work / "bin" / f"git-{name}"
    compiler = work / (".tools/bin/bend" if bend else ".tools/cinch")
    result = dict(client=name, commit=PINS[name][1], compiler=digest(compiler), round=number,
                  edit=kind, target=target, samples={})
    samples = result["samples"]

    def record(label, command):
        samples[label], _ = measure(work, command)
        samples[label].update(bytes=binary.stat().st_size, sha256=digest(binary))
        print(name, number, label, samples[label]["ms"], file=sys.stderr, flush=True)

    record("Cold", target)
    before = binary.stat().st_mtime_ns
    record("Repeat", target)
    if before != binary.stat().st_mtime_ns:
        raise ValueError("Unchanged target rebuilt")
    record("Install", make + ["install", "PREFIX=" + str(work / "prefix")])
    if digest(work / "prefix/bin" / binary.name) != digest(binary):
        raise ValueError("Install changed the executable")
    edit(work, name, kind)
    record("Warm edit", target)
    if before == binary.stat().st_mtime_ns:
        raise ValueError("Stale executable after edit")
    samples["Help launch"], text = measure(work, [binary, "--help"])
    if ("Benchmark usage  git " if kind == "Help" else "Usage  git ") + name not in text:
        raise ValueError("Help edit missing")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", choices=PINS)
    parser.add_argument("round", type=int, choices=range(1, 4))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir="/tmp") as path:
        root = Path(path)
        prepare(root, args.client)
        print(json.dumps(build(root, args.client, args.round), indent=2))


if __name__ == "__main__":
    main()
