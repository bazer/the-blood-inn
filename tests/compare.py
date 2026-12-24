#!/usr/bin/env python3
"""Exercise the same one-room scenarios in independent Linux processes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess as sp
import tempfile
from threading import Barrier
import time

BASE = Path(__file__).resolve().parents[1]
CLAIM = ["claim_started", "claimed"]
RETURN = ["release_started", "released"]


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def normalize(trace, root, client):
    # First occurrence labels retain references, including equal heartbeats
    # across commands. Initial claim and completion may share a millisecond.
    labels = {}

    def visit(value, field=""):
        if isinstance(value, dict):
            return {k: visit(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [visit(v) for v in value]
        if isinstance(value, str):
            if field in ("reservation_id", "claimed_at", "updated_at"):
                ids = labels.setdefault(field, {})
                return ids.setdefault(value, len(ids))
            return value.replace(str(root), "<home>").replace("git " + client, "git CLIENT")
        return value

    return [json.dumps(item, sort_keys=True) for item in visit(trace)]


def self_test():
    def example(second="a", extra=False, code=0, updated="t"):
        return normalize([{"reservation_id": "a", "updated_at": "t"},
                          {"reservation_id": second, "updated_at": updated},
                          CLAIM + ["heartbeat"] * extra, code], "/tmp/test", "inn")
    for changed in (example("b"), example(extra=True), example(code=3), example(updated="u")):
        require(changed != example(), "normalization masked a mutation")


def wait_until(predicate):
    deadline = time.monotonic() + 15
    while not predicate():
        require(time.monotonic() < deadline, "test deadline exceeded")
        time.sleep(0.005)


class Durable:
    """Expected clean, single-reservation history across kills and recovery."""

    def __init__(self, fixture):
        self.x = fixture
        self.main = fixture.git("rev-parse", "main")
        self.settings = fixture.sql("SELECT * FROM settings")
        self.token = None
        self.prefix = []

    def check(self, state, events, rid=None):
        x = self.x
        rid = x.check(state, events, rid)
        require(x.sql("SELECT * FROM settings") == self.settings and
                x.sql("SELECT * FROM checkouts") == [("repo-0", "server", str(x.room))],
                "pool identity or checkout changed")
        rows = x.sql("SELECT * FROM events ORDER BY sequence")
        require(rows[:len(self.prefix)] == self.prefix, "committed history changed")
        self.prefix = rows
        history = []
        for i, (row, kind) in enumerate(zip(rows, events, strict=True), 1):
            at = row[1]
            require(type(at) is int and at > 0, "invalid event time")
            op = {"claim_started": "claim", "claim_resumed": "claim", "claimed": "",
                  "release_started": "release", "released": "release"}[kind]
            head = self.main if kind in ("claimed", "released") else ""
            require(row == (i, at, kind, "repo-0", rid, "alice", "alice", op, "", head, None, None),
                    f"wrong stored event at sequence {i}")
            stamp = datetime.fromtimestamp(at / 1000, timezone.utc).isoformat(timespec="milliseconds")
            history.append(dict(sequence=i, at=stamp.replace("+00:00", "Z"), event=kind,
                                repository="server", checkout="repo-0", reservation_id=rid,
                                owner="alice", task="alice", operation=op, id=None, error=None,
                                head=head or None))
        if state != "free":
            if self.token is None:
                self.token = x.sql("SELECT token FROM leases")[0][0]
            require(all(re.fullmatch("[a-f0-9]{32}", value) for value in (rid, self.token)),
                    "invalid reservation ID or token")
            op = {"claiming": "claim", "claimed": "", "releasing": "release"}[state]
            require(x.sql("SELECT * FROM leases") == [
                ("repo-0", rid, "alice", self.token, "alice", rows[0][1], rows[-1][1],
                 state, op, "", None)], "unexpected durable lease")
            require(x.sql("SELECT * FROM sessions") == [
                ("alice", self.settings[0][1], str(x.pool), "server", "repo-0", rid,
                 "alice", self.token)], "unexpected durable binding")
        require(x.call("history", "--details", "--include-heartbeats", who=None) == history[::-1],
                "CLI history differs from committed events")
        return rid


def writers_available(x):
    session, = x.db.parent.glob("session-*.db")
    for path in (x.db, session, x.marker):
        require(path.is_file(), "missing writer database")
        with closing(sqlite3.connect(path, timeout=0)) as db:
            db.execute("BEGIN IMMEDIATE")


def marker_available(marker):
    with marker.open("rb") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True


class Fixture:
    def __init__(self, path, client, hook):
        self.root = Path(path)
        self.pool = self.root / "pool"
        self.room = self.pool / "repo-0"
        self.db = self.pool / ".repo-pool-bend/pool.db"
        self.marker = self.room / ".git/repo-pool-bend.db"
        self.client = client
        self.hook = hook
        self.trace = []
        self.history = []
        tools = BASE / ("bin" if client == "blood" else ".tools")
        self.binary = tools / ("git-" + client)
        require(self.binary.is_file() and os.access(self.binary, os.X_OK), f"missing {self.binary.name}")
        self.env = dict(PATH=f"{tools}:/usr/bin:/bin", HOME=path, GIT_CONFIG_NOSYSTEM="1",
                        BLOOD_INN_TEST_ROOT=path, GIT_ALLOW_PROTOCOL="file", LC_ALL="C",
                        GIT_AUTHOR_DATE="2025-01-01T00:00:00Z", GIT_COMMITTER_DATE="2025-01-01T00:00:00Z")
        self.git("init", "-q", "-b", "main", "seed", cwd=self.root)
        self.git("commit", "--allow-empty", "-qm", "seed", cwd=self.root / "seed")
        self.git("clone", "-q", "--bare", "seed", "server.git", cwd=self.root)
        self.call("pool", "create", str(self.root / "server.git"), "1", "--sync", "none", who=None)
        require(self.db.is_file() and self.marker.is_file(), "missing database")
        if client == "blood":
            for file in (self.db, self.marker):
                require(not (file.stat().st_mode & 0o077), "public database")

    def git(self, *args, cwd=None):
        return sp.run(["git", "-c", "user.name=Test", "-c", "user.email=t@example.invalid", *args],
                      env=self.env, cwd=cwd or self.room, check=True, text=True,
                      capture_output=True, timeout=15).stdout.strip()

    def args(self, command, *args, who="alice", through_git=False):
        words = ["git", self.client] if through_git else [self.binary]
        words += ["--pool", self.pool, command, *args]
        if command == "book":
            words += ["--repo", "server"]
        if who:
            words += ["--session", who]
        return words + ["--json"]

    def decode(self, code, out, err):
        require((not out if code else not err), "unexpected output stream")
        payload = err if code else out
        require(b"token" not in payload.lower(), "credential field in output")
        data = json.loads(payload)
        self.trace.append([code, data])
        return data

    def call(self, *args, code=0, error=None, env=None, **options):
        result = sp.run(self.args(*args, **options), env=self.env | (env or {}),
                        cwd=self.root, capture_output=True, timeout=15)
        require(result.returncode == code, f"{args[0]} returned {result.returncode}, expected {code}")
        data = self.decode(code, result.stdout, result.stderr)
        if error:
            require(data["error"]["code"] == error, f"expected {error}")
        return data

    def sql(self, query):
        with closing(sqlite3.connect(self.db, timeout=0)) as db:
            return db.execute(query).fetchall()

    def check(self, state, events, rid=None, who="alice"):
        require(self.sql("PRAGMA integrity_check") == [("ok",)] and
                not self.sql("PRAGMA foreign_key_check"), "damaged registry")
        rows = self.sql("SELECT sequence,kind,owner,reservation_id,operation FROM events ORDER BY sequence")
        completions = [(kind, reservation) for _, kind, _, reservation, _ in rows
                       if kind in ("claimed", "released")]
        require(len(completions) == len(set(completions)), "duplicate stored completion event")
        if rows and rid is None:
            rid = rows[0][3]
        ops = {"claim_started": "claim", "claim_resumed": "claim", "release_started": "release",
               "released": "release", "blocked": "release"}
        require(rows == [(i, e, who, rid, ops.get(e, "")) for i, e in enumerate(events, 1)],
                f"expected events {events}")
        self.trace.append([state, list(events)])
        leases = self.sql("SELECT state,operation,owner,reservation_id,checkout FROM leases")
        if state == "free":
            has_sessions = self.sql("SELECT 1 FROM sqlite_master WHERE name='sessions'")
            require(not leases and ((not events and not has_sessions) or
                                    not self.sql("SELECT 1 FROM sessions")), "binding survived return")
        else:
            op = {"claiming": "claim", "claimed": "", "releasing": "release", "blocked": "release"}[state]
            require(leases == [(state, op, who, rid, "repo-0")], f"expected {state} lease")
            require(self.sql("SELECT count(*) FROM sessions") == [(1,)] and self.sql("""
                SELECT session FROM sessions s JOIN leases l USING(reservation_id,checkout,token,owner)
                JOIN settings p ON p.id=s.pool_id AND p.root=s.root
                WHERE s.repository='server' AND length(l.token)>0 AND l.token<>l.reservation_id""") == [(who,)], "invalid binding")
        return rid

    def heartbeat(self):
        return self.sql("SELECT updated_at FROM leases")[0][0]

    def lifecycle(self):
        env = {"CODEX_THREAD_ID": "bob", "GIT_INN_SESSION": "carol"}
        first = self.call("book", "alice", through_git=True, env=env)
        rid = first["reservation_id"]
        initial = self.heartbeat()
        self.check("claimed", CLAIM, rid)
        require(first == self.call("book", "alice"), "replay changed response")
        self.call("book", "other", code=3, error="session_conflict")
        self.call("leave", who=None, env=env, code=3, error="no_session")
        self.call("book", "bob", who="bob", code=3, error="no_checkout")
        self.call("room", who=None, env=env | {"CODEX_THREAD_ID": "alice"})
        self.call("room", who=None, env={"GIT_INN_SESSION": "alice"})
        before = self.heartbeat()
        require(initial == before, "heartbeat changed without resume")
        resumed = self.call("resume")
        require(resumed["updated_at"] > first["updated_at"] and self.heartbeat() > before,
                "resume did not advance heartbeat")
        self.check("claimed", CLAIM + ["heartbeat"], rid)
        self.call("leave")
        self.check("free", CLAIM + ["heartbeat"] + RETURN, rid)
        return normalize(self.trace, self.root, self.client)

    def interrupt(self, words, index, before, allow_loser=False):
        env = self.env | dict(LD_PRELOAD=str(self.hook), BEND_LIBSQLITE=str(self.hook), STOP_REGISTRY=str(self.db),
                              STOP_NUMBER=str(index))
        if before:
            env["STOP_BEFORE"] = "1"
        with sp.Popen(words, cwd=self.root, env=env, stdout=sp.PIPE, stderr=sp.PIPE) as p:
            try:
                def observed():
                    return os.waitid(os.P_PID, p.pid, os.WSTOPPED | os.WEXITED | os.WNOHANG | os.WNOWAIT)
                wait_until(observed)
                event = observed()
                if event.si_code == os.CLD_EXITED and allow_loser:
                    out, err = p.communicate(timeout=5)
                    return p.returncode, out, err
                require((event.si_code, event.si_status) == (os.CLD_STOPPED, signal.SIGSTOP),
                        "missed SQLite commit boundary")
                p.kill()
                out, err = p.communicate(timeout=5)
                require(not (out or err) and p.returncode == -signal.SIGKILL, "reply escaped")
            finally:
                if p.poll() is None:
                    p.kill()

    def race(self, lost):
        barrier = Barrier(2)

        def compete(who, replay=False):
            words = self.args("book", who, who=who)
            if not replay:
                barrier.wait(timeout=10)
            begin = time.monotonic_ns()
            if lost and not replay:
                result = self.interrupt(words, 2, False, allow_loser=True)
            else:
                r = sp.run(words, cwd=self.root, env=self.env, capture_output=True, timeout=15)
                result = r.returncode, r.stdout, r.stderr
            end = time.monotonic_ns()
            rid = None
            if result is None:
                outcome = "indeterminate"
            else:
                data = self.decode(*result)
                if result[0] == 3:
                    outcome = data["error"]["code"]
                    require(outcome == "no_checkout", "wrong loser result")
                else:
                    require(result[0] == 0 and data["state"] == "claimed" and data["owner"] == who
                            and data["path"] == str(self.room), "wrong winner result")
                    outcome, rid = "claimed", data["reservation_id"]
            self.history.append(dict(operation="book", client=self.client, session=who, task=who,
                                     result=outcome, reservation_id=rid, begin=begin, end=end))
            return outcome, rid

        with ThreadPoolExecutor(2) as workers:
            a, b = workers.map(compete, ("alice", "bob"))
        winner, loser = ("alice", "bob") if b[0] == "no_checkout" else ("bob", "alice")
        require(sorted([a[0], b[0]]) == ["indeterminate" if lost else "claimed", "no_checkout"],
                "expected one winner")
        rid = self.check("claimed", CLAIM, who=winner)
        require(re.fullmatch("[a-f0-9]{32}", rid), "invalid reservation ID")
        if not lost:
            require((a[1] or b[1]) == rid, "wrong committed ID")
        before = self.heartbeat()
        self.call("leave", who=loser, code=3, error="no_session")
        self.call("book", "different", who=winner, code=3, error="session_conflict")
        require(compete(winner, replay=True) == ("claimed", rid), "replay changed ID")
        room = self.call("room", who=winner)
        require(room["state"] == "claimed" and self.heartbeat() == before, "heartbeat changed")
        self.check("claimed", CLAIM, rid, winner)
        time.sleep(0.01)
        resumed = self.call("resume", who=winner)
        require(self.heartbeat() > before and resumed["reservation_id"] == rid, "no heartbeat")
        require(self.call("leave", who=winner)["status"] == "free", "return failed")
        self.check("free", CLAIM + ["heartbeat"] + RETURN, rid, winner)
        new = self.call("book", loser, who=loser)
        require(new["reservation_id"] != rid, "reused ID")
        require(self.sql("SELECT owner,reservation_id FROM leases") ==
                [(loser, new["reservation_id"])], "second booking missing")
        self.call("leave", who=loser)
        require(not self.sql("SELECT 1 FROM sessions"), "second binding survived")

    def topic(self):
        self.git("switch", "-c", "topic")
        (self.room / "feature").write_text("unpublished")
        self.git("add", "feature")
        self.git("commit", "-qm", "topic")
        (self.room / ".git/info/exclude").write_text("/notes\n")
        (self.room / "notes").write_bytes(b"ignored")
        return self.git("rev-parse", "HEAD")

    def check_topic(self, tip):
        require(self.git("branch", "--show-current") == "main" and
                self.git("rev-parse", "topic") == tip and
                (self.room / "notes").read_bytes() == b"ignored", "lost work during return")

    def crash(self, command, index, before):
        durable = Durable(self)
        commits = index - int(before)
        booking = command == "book"
        if booking:
            words = self.args("book", "alice")
            rid = None
            events = CLAIM[:commits]
            state = ["free", "claiming", "claimed"][commits]
        else:
            rid = self.call("book", "alice")["reservation_id"]
            durable.check("claimed", CLAIM, rid)
            tip = self.topic()
            words = self.args("leave")
            events = CLAIM + RETURN[:commits]
            state = ["claimed", "releasing", "free"][commits]
        self.interrupt(words, index, before)
        writers_available(self)
        require(marker_available(self.marker), "marker flock survived a quiescent kill")
        rid = durable.check(state, events, rid)
        if not booking:
            require(self.git("branch", "--show-current") == ("topic" if index == 1 else "main"),
                    "Git switch at wrong boundary")
        if commits == 1:
            self.call("retry", who="bob", code=3, error="no_session")
            if booking:
                self.call("book", "alice", code=4, error="session_pending")
            durable.check(state, events, rid)
            recovered = self.call("retry")
            if booking:
                require(recovered["reservation_id"] == rid, "claim changed")
                events += ["claim_resumed", "claimed"]
            else:
                require(recovered["status"] == "free", "retry failed")
                events += RETURN
        if booking:
            before_replay = self.heartbeat() if commits else None
            claimed = self.call("book", "alice")
            if commits:
                require(claimed["reservation_id"] == rid and self.heartbeat() == before_replay,
                        "replay changed reservation")
            else:
                rid = claimed["reservation_id"]
                events = CLAIM
            durable.check("claimed", events, rid)
        if booking or commits == 0:
            self.call("leave")
            events = events + RETURN
        elif commits == 2:
            self.call("retry", code=3, error="no_session")
        durable.check("free", events, rid)
        if not booking:
            self.check_topic(tip)

    def dirty(self):
        rid = self.call("book", "alice")["reservation_id"]
        tip = self.topic()
        feature = self.room / "feature"
        draft = self.room / "draft"
        feature.write_text("indexed")
        self.git("add", "feature")
        feature.write_text("changed")
        draft.write_bytes(b"binary\0draft")
        self.interrupt(self.args("leave"), 2, True)
        started = CLAIM + ["release_started"]
        self.check("releasing", started, rid)
        reply = self.call("retry", code=4, error="release_blocked")
        require(reply["error"]["details"]["reason"] == "dirty_checkout", "wrong reason")
        blocked = started + ["release_started", "blocked"]
        self.check("blocked", blocked, rid)
        require(self.git("rev-parse", "HEAD") == tip and self.git("show", ":feature") == "indexed"
                and feature.read_text() == "changed" and draft.read_bytes() == b"binary\0draft",
                "dirty work altered")
        self.git("add", "feature", "draft")
        self.git("commit", "-qm", "saved")
        saved = self.git("rev-parse", "HEAD")
        self.call("retry")
        self.check("free", blocked + RETURN, rid)
        self.check_topic(saved)

    def child(self):
        durable = Durable(self)
        rid = self.call("book", "alice")["reservation_id"]
        durable.check("claimed", CLAIM, rid)
        tip = self.topic()
        hook = self.room / ".git/hooks/post-checkout"
        hook.write_text("""#!/bin/sh
touch .git/running
i=0
while [ ! -f .git/finish ]; do
    i=$((i + 1))
    [ "$i" -lt 1500 ] || exit 1
    sleep 0.02
done
""")
        hook.chmod(0o700)
        started = CLAIM + ["release_started"]

        with sp.Popen(self.args("leave"), cwd=self.root, env=self.env,
                      stdout=sp.PIPE, stderr=sp.PIPE) as p:
            try:
                wait_until((self.room / ".git/running").exists)
                self.sql("BEGIN IMMEDIATE")  # Registry writer released during Git.
                p.kill()
                require(p.wait(timeout=5) == -signal.SIGKILL, "client escaped")
                writers_available(self)
                require(not marker_available(self.marker), "child lost file lock")
                durable.check("releasing", started, rid)
                self.call("retry", code=3, error="busy")
                durable.check("releasing", started, rid)
                require(not marker_available(self.marker), "child exited during retry")
            finally:
                (self.room / ".git/finish").touch()
                if p.poll() is None:
                    p.kill()
                out, err = p.communicate(timeout=10)
                wait_until(lambda: marker_available(self.marker))
        require(not (out or err), "reply escaped during Git")
        self.call("retry")
        durable.check("free", started + RETURN, rid)
        self.check_topic(tip)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clients", nargs="*", default=["inn", "cinch"])
    parser.add_argument("--histories", type=Path)
    args = parser.parse_args()
    require(set(args.clients) <= {"inn", "cinch", "blood"}, "invalid client")
    if set(args.clients) & {"inn", "cinch"}:
        sp.run([BASE / "scripts/references.sh"], check=True)
    self_test()
    baseline = None
    with tempfile.TemporaryDirectory(dir="/tmp") as work:
        hook = Path(work) / "pause.so"
        sp.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-Wall", "-Werror",
                BASE / "tests/pause.c", "-o", hook, "-ldl", "-lsqlite3"], check=True)
        for client in args.clients:
            def fixture():
                return Fixture(tempfile.mkdtemp(dir=work), client, hook)
            observed = fixture().lifecycle()
            if baseline is None:
                baseline = observed
            for i, (actual, expected) in enumerate(zip(observed, baseline, strict=True)):
                require(actual == expected, f"normalized lifecycle differs at step {i+1}")
            for lost in [False, True]:
                case = fixture()
                case.race(lost)
                name = "lost" if lost else "race"
                if args.histories:
                    args.histories.mkdir(parents=True, exist_ok=True)
                    path = args.histories / f"{client}-{name}.jsonl"
                    trace = sorted(case.history, key=lambda x: x["begin"])
                    path.write_text("".join(json.dumps(row) + "\n" for row in trace))
                print(client, name, "passed")
            for command in ["book", "leave"]:
                for index in (1, 2):
                    for before in (True, False):
                        fixture().crash(command, index, before)
                print(client, command, "four interruptions passed")
            fixture().dirty()
            fixture().child()
            print(client, "dirty work and child lock passed")


if __name__ == "__main__":
    main()
