"""Measure native clients on independent disposable pools and render saved timings."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import platform
import re
import sqlite3
import statistics
import subprocess
import tempfile
from threading import Barrier
import time

ROOT = Path(__file__).resolve().parents[1]
CLIENTS = {"inn": ROOT / ".tools/git-inn", "cinch": ROOT / ".tools/git-cinch",
           "blood": ROOT / "bin/git-blood"}
SIZES = (1, 6, 24)
OPERATIONS = ("book", "leave", "status", "status --fast")
EXTRA = ("git fetch", "last room pair")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def order(index):
    names = list(CLIENTS)
    offset = index % len(names)
    return names[offset:] + names[:offset]


class Fixture:
    def __init__(self, base, name, size):
        self.home = base / name
        self.home.mkdir(mode=0o700)
        self.pool = self.home / "pool"
        self.binary = CLIENTS[name]
        self.rooms = {f"repo-{i}" for i in range(size)}
        self.env = dict(PATH="/usr/bin:/bin", HOME=str(self.home), BLOOD_INN_TEST_ROOT=str(self.home),
                        LC_ALL="C", GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_DATE="2025-01-01T00:00:00Z",
                        GIT_COMMITTER_DATE="2025-01-01T00:00:00Z")
        self.git("init", "-q", "-b", "main", "seed")
        self.git("-C", "seed", "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
                 "commit", "-qm", "seed", "--allow-empty")
        self.git("clone", "-q", "--bare", "--no-local", "seed", "server.git")
        self.call("pool", "create", str(self.home / "server.git"), str(size), "--sync", "none")

    def run(self, args):
        start = time.perf_counter_ns()
        p = subprocess.run(args, cwd=self.home, env=self.env, capture_output=True, timeout=60)
        return start, time.perf_counter_ns(), p

    def git(self, *args):
        start, end, p = self.run(["git", *args])
        require(p.returncode == 0, "git failed")
        return end - start

    def call(self, *args, race=False):
        start, end, p = self.run([self.binary, "--pool", self.pool, *args, "--json"])
        if race and p.returncode == 3:
            require(not p.stdout and json.loads(p.stderr)["error"]["code"] == "no_checkout",
                    "unexpected race error")
            return start, end, None
        require(p.returncode == 0 and not p.stderr, f"{args[0]} failed ({p.returncode})")
        return start, end, json.loads(p.stdout)

    def book(self, session, gate=None):
        if gate:
            gate.wait(timeout=10)
        start, end, data = self.call("book", "work", "--repo", "server", "--session", session,
                                     race=gate is not None)
        if data is not None:
            require(data["state"] == "claimed" and data["owner"] == session and
                    data["checkout"] in self.rooms and data["reservation_id"] and
                    data["pulled_at"] is None, "invalid booking")
        return start, end, data

    def leave(self, booking):
        start, end, data = self.call("leave", "--session", booking["owner"])
        require(data["status"] == "free" and data["checkout"] == booking["checkout"],
                "invalid return")
        return end - start

    def race(self, executor):
        gate = Barrier(2)
        jobs = [executor.submit(self.book, name, gate) for name in ("left", "right")]
        results = [job.result() for job in jobs]
        starts, ends, bookings = zip(*results)
        require(max(starts) < min(ends), "race did not overlap")
        winners = [b for b in bookings if b is not None]
        require(len(winners) == 1, "expected one winner")
        self.leave(winners[0])
        return max(ends) - min(starts)

    def measure(self, executor):
        start, end, booking = self.book("solo")
        timings = [end - start, self.leave(booking)]
        for fast in (False, True):
            start, end, rows = self.call("status", *(["--fast"] if fast else []))
            require(len(rows) == len(self.rooms) and {r["checkout"] for r in rows} == self.rooms,
                    "incorrect status count")
            for row in rows:
                if fast:
                    require(row["status"] == "unreserved" and row["git"]["readiness"] == "unchecked",
                            "incorrect fast status")
                else:
                    require(row["status"] == "free" and row["git"]["sync_mode"] == "none",
                            "incorrect full status")
            timings.append(end - start)
        if len(self.rooms) == 1:
            timings.append(self.git("-C", "pool/repo-0", "fetch", "origin"))
            timings.append(self.race(executor))
        return timings


def collect(sizes, rounds, warmups):
    metadata = {}
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp, ThreadPoolExecutor(2) as executor:
        for size in sizes:
            base = Path(tmp) / str(size)
            base.mkdir()
            pools = {name: Fixture(base, name, size) for name in CLIENTS}
            if not metadata:
                for name, fixture in pools.items():
                    _, _, result = fixture.run([fixture.binary, "--version"])
                    require(result.returncode == 0, "version unavailable")
                    metadata[name] = [result.stdout.decode().strip(),
                                      hashlib.sha256(fixture.binary.read_bytes()).hexdigest()]
                _, _, git = pools["inn"].run(["git", "--version"])
                require(git.returncode == 0, "Git version unavailable")
                samples = dict(clients=metadata, git=git.stdout.decode().strip(),
                               python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                               arch=platform.machine(), rounds=rounds, warmups=warmups,
                               sizes=sizes, rows=[])
            for i in range(-warmups, rounds):
                for name in order(i):
                    timings = pools[name].measure(executor)
                    if i >= 0:
                        samples["rows"].append([size, i, name, *timings])
    return samples


def validate(samples):
    rounds, warmups, sizes = (samples[k] for k in ("rounds", "warmups", "sizes"))
    require(type(rounds) is int and rounds > 0 and type(warmups) is int and warmups >= 0,
            "invalid rounds")
    require(sizes and all(type(n) is int and n in SIZES for n in sizes)
            and len(set(sizes)) == len(sizes), "invalid room sizes")
    require(set(samples["clients"]) == set(CLIENTS), "missing clients")
    for name in CLIENTS:
        version, digest = samples["clients"][name]
        require(re.fullmatch(rf"git-{name} [0-9.]+(-dev|-rc[.]1)?", version)
                and re.fullmatch("[a-f0-9]{64}", digest), "invalid client metadata")
    require(re.fullmatch(r"git version [0-9.]+", samples["git"]), "invalid Git version")
    for key in ("arch", "python", "sqlite"):
        require(re.fullmatch("[a-zA-Z0-9._-]+", samples[key]), "invalid tool metadata")
    require(len(samples["rows"]) == len(sizes) * rounds * len(CLIENTS), "wrong sample count")
    rows = iter(samples["rows"])
    for size in sizes:
        for i in range(rounds):
            for name in order(i):
                row = next(rows)
                require(row[:3] == [size, i, name], "wrong sample order")
                require(len(row) == 3 + len(OPERATIONS) + (len(EXTRA) if size == 1 else 0)
                        and all(type(v) is int and v > 0 for v in row[3:]), "invalid timings")


def report(samples):
    validate(samples)
    lines = ["# Native runtime", "",
             f"{samples['rounds']} rounds after {samples['warmups']} warmups per client and pool size. "
             "Each cell shows median / p95 in milliseconds.", "",
             f"Linux {samples['arch']}, {samples['git']}, Python {samples['python']}, "
             f"Python SQLite {samples['sqlite']}.", "",
             "| Client | SHA-256 |", "| --- | --- |"]
    for name in CLIENTS:
        version, digest = samples["clients"][name]
        lines.append(f"| {version} | `{digest}` |")

    def table(sizes, operations, offset):
        lines.extend(["", "| Rooms | Operation | git-inn | git-cinch | git-blood |",
                      "| ---: | --- | ---: | ---: | ---: |"])
        for size in sizes:
            for column, operation in enumerate(operations, offset):
                cells = [str(size), operation]
                for name in CLIENTS:
                    values = sorted(r[column] for r in samples["rows"] if r[0] == size and r[2] == name)
                    p95 = values[(95 * len(values) - 1) // 100]
                    cells.append(f"{statistics.median(values)/1e6:.2f} / {p95/1e6:.2f}")
                lines.append("| " + " | ".join(cells) + " |")

    lines.extend(["", "## Single client with sync disabled"])
    table(samples["sizes"], OPERATIONS, 3)
    if 1 in samples["sizes"]:
        lines.extend(["", "## Separate one-room measurements", "",
                      "Fetch runs Git directly in each fixture. The pair measures elapsed time "
                      "until both competing booking processes exit."])
        table([1], EXTRA, 3 + len(OPERATIONS))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("collect")
    run.add_argument("--rounds", type=int, default=30)
    run.add_argument("--warmups", type=int, default=3)
    run.add_argument("--sizes", nargs="+", type=int, choices=SIZES, default=list(SIZES))
    commands.add_parser("report").add_argument("samples", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "collect":
            require(args.rounds > 0 and args.warmups >= 0 and len(set(args.sizes)) == len(args.sizes),
                    "use positive rounds, nonnegative warmups and distinct sizes")
            samples = collect(args.sizes, args.rounds, args.warmups)
            validate(samples)
            print(json.dumps(samples, indent=2))
        else:
            print(report(json.loads(args.samples.read_text())))
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, json.JSONDecodeError):
        parser.error("could not run benchmark or decode data")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
