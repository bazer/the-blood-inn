"""Compare the ordered selector with the real two-transaction Blood booking path."""

import fcntl
from itertools import product
import os
from pathlib import Path
import shutil
import signal
import subprocess as sp
import sys
import tempfile

from compare import BASE, Fixture, require, wait_until

sys.path.insert(0, str(BASE / "scripts"))
from blood_query import BLOOD, blood

# Stop just after the row and SQLITE_DONE, before loading or locking that room.
CANDIDATE = ("SELECT name FROM checkouts WHERE repository=? AND name>? AND "
             "NOT EXISTS(SELECT 1 FROM leases WHERE checkout=name) ORDER BY name LIMIT 1")


def build(root, name):
    binary = root / name
    sp.run([Path(BLOOD).absolute(), "build", "inn.main", "--dev", "-o", binary],
           cwd=root, check=True, timeout=120)
    return binary


def selector(root):
    # The only domain source is the application's own file, copied verbatim.
    src = root / "src"
    src.mkdir(parents=True)
    (root / "workspace.blood").write_text('Workspace { members: ["src"] }\n')
    (src / "package.blood").write_text('Package { name: "inn", version: "0.1.0", entry: "inn.main" }\n')
    shutil.copy(BASE / "src/domain.blood", src)
    shutil.copy(BASE / "tests/scan.blood", src / "main.blood")
    return build(root, "select")


def mutant(root):
    root.mkdir()
    shutil.copy(BASE / "workspace.blood", root)
    for folder in ("src", "pkg/verify"):
        shutil.copytree(BASE / folder, root / folder)
    path = root / "src/booking.blood"
    text = path.read_text()
    guard = "if s.room.phase == Phase.Free { return book(req, p, s, true)? }"
    require(text.count(guard) == 1, "expected one scan guard")
    path.write_text(text.replace(guard, guard.replace("Phase.Free", 'Phase.Free && p.name != "repo-0"')))
    binary = build(root, "skip")
    run = blood(root, "test", "inn", "-k", "selection_", "--engine", "vm")
    require(run["executed"] == run["passed"] == 2 and not run["cached"] and
            {c["name"] for c in run["choices"]} == {"inn.selection_head_and_suffix", "inn.selection_long_prefix"},
            "expected both pure selection tests to pass on the CLI mutant")
    return binary


def others(x):
    return (x.sql("SELECT * FROM leases WHERE owner!='alice' ORDER BY checkout"),
            x.sql("SELECT * FROM sessions WHERE session!='alice' ORDER BY session"),
            x.sql("SELECT * FROM events WHERE owner!='alice' ORDER BY sequence"))


def pending(x):
    rows = x.sql("""
        SELECT l.checkout,l.reservation_id,l.token,l.claimed_at FROM leases l
        JOIN sessions s USING(checkout,owner,token,reservation_id)
        JOIN events e USING(checkout,owner,task,reservation_id)
        WHERE s.session='alice' AND l.owner='alice' AND l.task='scan' AND s.repository='server'
          AND l.state='claiming' AND l.operation='claim' AND l.claimed_at=l.updated_at
          AND e.kind='claim_started' AND e.operation='claim' AND e.at=l.claimed_at
          AND length(l.token)>0 AND length(l.reservation_id)>0
    """)
    require(len(rows) == 1, "expected one matching committed claim, event and binding")
    return rows[0]


def observe(x, compete=False):
    """Stop after the first commit or let Bob claim the first SQL candidate."""
    before = others(x)
    prior = x.sql("SELECT count(*) FROM events WHERE owner='alice'")[0][0]
    env = x.env | dict(LD_PRELOAD=str(x.hook), STOP_REGISTRY=str(x.db), STOP_NUMBER="1")
    if compete:
        env.update(STOP_SQL=CANDIDATE, STOP_NUMBER="2")
    start = None
    with sp.Popen(x.args("book", "scan"), cwd=x.root, env=env, stdout=sp.PIPE, stderr=sp.PIPE) as p:
        try:
            def event():
                return os.waitid(os.P_PID, p.pid, os.WSTOPPED | os.WEXITED | os.WNOHANG | os.WNOWAIT)
            wait_until(event)
            status = event()
            if status.si_code == os.CLD_STOPPED:
                require(status.si_status == signal.SIGSTOP, "unexpected signal")
                if compete:
                    require(not before[0] and not x.sql("SELECT 1 FROM leases"), "room already taken")
                    bob = x.call("book", "other", who="bob")
                    require(bob["checkout"] == "repo-0", "Bob missed the first candidate")
                    before = others(x)
                    require(len(before[0]) == len(before[1]) == 1, "missing competing claim")
                else:
                    start = pending(x)
                p.send_signal(signal.SIGCONT)
            else:
                require(not compete, "missed the SQL scan boundary")
            out, err = p.communicate(timeout=15)
        finally:
            if p.poll() is None:
                p.kill()

    data = x.decode(p.returncode, out, err)
    require(before == others(x), "scan changed another reservation")
    events = x.sql("SELECT kind,checkout,reservation_id FROM events WHERE owner='alice' ORDER BY sequence")[prior:]
    leases = x.sql("SELECT checkout,reservation_id,token,claimed_at FROM leases WHERE owner='alice' AND state='claimed'")
    if p.returncode == 3:
        require(data["error"]["code"] == "no_checkout" and not events and start is None
                and not x.sql("SELECT 1 FROM leases WHERE owner='alice'")
                and not x.sql("SELECT 1 FROM sessions WHERE session='alice'"), "unexpected failure or effects")
        return "no_checkout"
    require(p.returncode == 0 and data["state"] == "claimed" and data["owner"] == "alice"
            and data["task"] == "scan", "unexpected booking reply")
    name, rid = data["checkout"], data["reservation_id"]
    require(len(leases) == 1 and leases[0][:2] == (name, rid), "reply and lease disagree")
    require(x.sql("SELECT checkout,reservation_id,token FROM sessions WHERE session='alice'") ==
            [leases[0][:3]], "booking and session disagree")
    require(compete or start == leases[0], "choice or identity changed between commits")
    require(events == [("claim_started", name, rid), ("claimed", name, rid)], "unexpected claim events")
    return name


class SelectionMismatch(AssertionError):
    def __init__(self, rooms, expected, actual):
        super().__init__(f"{rooms} selector={expected}, CLI={actual}")
        self.expected, self.actual = expected, actual


def compare(x, oracle, rooms):
    args = [value for pair in rooms for value in pair]
    expected = sp.check_output([oracle, *args], env=x.env, cwd=x.root, text=True, timeout=10).strip()
    require(expected in {name for name, _ in rooms} | {"no_checkout"}, "invalid selector output")
    actual = observe(x)
    if actual != expected:
        raise SelectionMismatch(rooms, expected, actual)
    return actual


def stable(x, oracle):
    # The last registered candidate sorts first. An even earlier checkout
    # belongs to another repository and must stay outside the search.
    x.call("pool", "expand", "to", "2", who=None)
    for name, repo in (("desk", "server"), ("archive", "other")):
        path = x.root / name
        x.git("clone", "--no-local", x.root / "server.git", path)
        x.call("pool", "register", path, "--name", name, "--repo", repo, "--sync", "none", who=None)
    rooms = {"desk": x.root / "desk", "repo-0": x.room, "repo-1": x.pool / "repo-1"}
    for layout in product(("held", "dirty", "ready"), repeat=3):
        states = dict(zip(rooms, layout, strict=True))
        # During setup only the intended holders' rooms are clean.
        for name, state in states.items():
            if state != "held":
                (rooms[name] / "untracked").touch()
        for name, state in states.items():
            if state == "held":
                holder = x.call("book", "held", who=f"holder-{name}")
                require(holder["checkout"] == name, "setup booked the wrong room")
        for name, state in states.items():
            if state == "ready":
                (rooms[name] / "untracked").unlink()

        actual = compare(x, oracle, states.items())
        if actual != "no_checkout":
            x.call("leave")
        for name, state in states.items():
            if state == "held":
                x.call("leave", who=f"holder-{name}")
            elif state == "dirty":
                (rooms[name] / "untracked").unlink()
    print("All 27 stable three-room layouts agree", flush=True)


def changing(x, case, spare):
    if spare:
        x.call("pool", "expand", "to", "2", who=None)
    if case == "busy":
        with x.marker.open("rb") as marker:
            fcntl.flock(marker, fcntl.LOCK_EX | fcntl.LOCK_NB)
            actual = observe(x)
    elif case == "git":
        # Make status fail, instead of merely reporting an untracked file.
        (x.room / ".git/index").write_bytes(b"invalid index")
        probe = sp.run(["git", "status", "--porcelain"], cwd=x.room, env=x.env, capture_output=True, timeout=10)
        require(probe.returncode != 0, "expected Git failure")
        actual = observe(x)
    else:
        actual = observe(x, compete=True)
    require(actual == ("repo-1" if spare else "no_checkout"), f"unexpected result after {case}")


def main():
    with tempfile.TemporaryDirectory(dir="/tmp") as work:
        root = Path(work)
        hook = root / "pause.so"
        sp.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-Wall", "-Werror",
                BASE / "tests/pause.c", "-o", hook, "-ldl", "-lsqlite3"], check=True)

        def fresh():
            return Fixture(tempfile.mkdtemp(dir=root), "blood", hook)

        oracle = selector(root / "domain")
        single = [("repo-0", "ready")]
        require(compare(fresh(), oracle, single) == "repo-0", "single-room control failed")
        stable(fresh(), oracle)
        for case in ("busy", "git", "rival"):
            for spare in (False, True):
                changing(fresh(), case, spare)
            print(f"{case} with and without a spare room passed", flush=True)

        changed = fresh()
        changed.binary = mutant(root / "mutant")
        try:
            compare(changed, oracle, single)
        except SelectionMismatch as error:
            require((error.expected, error.actual) == ("repo-0", "no_checkout"), "wrong counterexample")
            print(f"CLI-only mutation, pure tests passed, comparison rejected {error}")
        else:
            raise AssertionError("comparison accepted skipped winner")


if __name__ == "__main__":
    main()
