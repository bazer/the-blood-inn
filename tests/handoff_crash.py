#!/usr/bin/env python3
"""Kill one schema 5 client and recover with a different executable."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import fcntl
import os
from pathlib import Path
import signal
import sqlite3
import subprocess as sp
import tempfile

from compare import BASE, CLAIM, RETURN, Fixture, require, wait_until


@contextmanager
def writer(path):
    require(path.is_file(), "missing lock database")
    with closing(sqlite3.connect(path, timeout=0)) as db:
        db.execute("BEGIN IMMEDIATE")
        yield


def writer_held(path):
    try:
        with writer(path):
            return False
    except sqlite3.OperationalError as error:
        if "locked" not in str(error):
            raise
        return True


def flock_available(path):
    with path.open("rb") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True


class Handoff(Fixture):
    def __init__(self, path, source, target, hook):
        super().__init__(path, source, hook)
        self.target = target
        require(self.sql("PRAGMA user_version") == [(5,)], "expected schema 5")

    def handoff(self):
        require(self.client != self.target, "duplicate handoff")
        self.client = self.target
        tools = BASE / ("bin" if self.client == "blood" else ".tools")
        self.binary = tools / ("git-" + self.client)
        self.env.update(PATH=f"{tools}:/usr/bin:/bin", BLOOD_INN_HANDOFF="1")

    def interrupt(self, *args):
        # Fixture.crash and Fixture.dirty run the recovery checks after this kill.
        super().interrupt(*args)
        self.handoff()

    def contention(self):
        rid = self.call("book", "alice")["reservation_id"]
        session, = self.db.parent.glob("session-*.db")
        self.handoff()
        with writer(self.marker):
            self.call("leave", code=3, error="busy")
        self.check("claimed", CLAIM, rid)
        with writer(session):
            # Git Inn 0.8.0 serializes book but permits leave under this lock.
            if self.client == "inn":
                self.call("leave")
            else:
                self.call("leave", code=3, error="busy")
                self.check("claimed", CLAIM, rid)
        if self.client != "inn":
            self.call("leave")
        self.check("free", CLAIM + RETURN, rid)
        with writer(session):
            self.call("book", "again", code=3, error="busy")
        self.check("free", CLAIM + RETURN, rid)

    def bare_flock(self, on_topic):
        rid = self.call("book", "alice")["reservation_id"]
        if on_topic:
            tip = self.topic()
        self.handoff()
        events = CLAIM
        with self.marker.open("rb") as file:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.client == "blood":
                self.call("leave", code=3, error="busy")
                self.check("claimed", CLAIM, rid)
            elif on_topic:
                result = self.call("leave", code=4, error="release_blocked")
                require(result["error"]["details"]["reason"] == "switch_failed" and
                        self.git("branch", "--show-current") == "topic", "unexpected switch")
                events = CLAIM + ["release_started", "blocked"]
                self.check("blocked", events, rid)
            else:
                self.call("leave")
                self.check("free", CLAIM + RETURN, rid)
                return
        self.call("leave" if self.client == "blood" else "retry")
        self.check("free", events + RETURN, rid)
        if on_topic:
            self.check_topic(tip)

    def surviving_child(self):
        rid = self.call("book", "alice")["reservation_id"]
        session, = self.db.parent.glob("session-*.db")
        tip = self.topic()
        git = self.room / ".git"
        hook = git / "hooks/post-checkout"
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
                      stdout=sp.PIPE, stderr=sp.PIPE) as proc:
            try:
                wait_until((git / "running").exists)
                require(not writer_held(self.db), "registry locked during Git")
                require(writer_held(self.marker), "marker writer missing during Git")
                require(writer_held(session) == (self.client != "inn"),
                        "unexpected session writer during Git")
                self.handoff()
                before = self.heartbeat()
                self.call("retry", code=3, error="busy")
                self.check("releasing", started, rid)
                proc.kill()
                require(proc.wait(timeout=5) == -signal.SIGKILL, "client escaped")
                require(not writer_held(self.marker) and not writer_held(session),
                        "writer survived parent death")
                require(not flock_available(self.marker), "Git child lost marker lock")
                self.call("retry", code=3, error="busy")
                self.check("releasing", started, rid)
                require(self.heartbeat() == before, "busy retry changed heartbeat")
                require(not flock_available(self.marker), "Git child exited early")
            finally:
                (git / "finish").touch()
                if proc.poll() is None:
                    proc.kill()
                out, err = proc.communicate(timeout=10)
                wait_until(lambda: flock_available(self.marker))
        require(not (out or err), "reply escaped")
        self.call("retry")
        self.check("free", started + RETURN, rid)
        self.check_topic(tip)


def exercise(work, hook, source, target):
    def fixture():
        return Handoff(tempfile.mkdtemp(dir=work), source, target, hook)

    for command in ("book", "leave"):
        for index in (1, 2):
            for before in (True, False):
                fixture().crash(command, index, before)
    fixture().dirty()
    fixture().surviving_child()
    for on_topic in (True, False):
        fixture().bare_flock(on_topic)
    fixture().contention()
    print(source, "->", target, "interruptions, dirty return, surviving Git and locks passed")


def main():
    sp.run([BASE / "scripts/references.sh"], check=True)
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir="/tmp") as work:
        hook = Path(work) / "pause.so"
        sp.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-Wall", "-Werror",
                BASE / "tests/pause.c", "-o", hook, "-ldl", "-lsqlite3"], check=True)
        # Session lock timeouts run concurrently in independent homes.
        with ThreadPoolExecutor(4) as workers:
            cases = {workers.submit(exercise, work, hook, source, target): (source, target)
                     for reference in ("inn", "cinch")
                     for source, target in (("blood", reference), (reference, "blood"))}
            for case, (source, target) in cases.items():
                try:
                    case.result()
                except Exception as error:
                    raise AssertionError(f"{source} -> {target} handoff failed") from error


if __name__ == "__main__":
    main()
