"""Exercise inspection through Git, using independent disposable fixtures."""
from contextlib import closing
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import shlex
import signal
import sqlite3
import struct
import subprocess as sp
import tempfile
import termios
import time
import unittest

from compare import Fixture


def command(f, *args):
    return ["git", f.client, "--pool", str(f.pool), *args]


class Views(unittest.TestCase):
    def fixture(self, client="blood", prefix="views "):
        directory = tempfile.TemporaryDirectory(prefix=prefix, dir="/tmp")
        self.addCleanup(directory.cleanup)
        return Fixture(directory.name, client, None)

    def invoke(self, f, *args, exit=0):
        proc = sp.run(command(f, *args), cwd=f.root, env=f.env, text=True,
                      capture_output=True, timeout=15)
        self.assertNotIn("PLANTED", proc.stdout + proc.stderr)
        self.assertEqual(proc.returncode, exit, args)
        self.assertFalse(proc.stdout if exit == 2 else proc.stderr)
        return proc.stderr if exit == 2 else proc.stdout

    def data(self, f, *args, **kwargs):
        return json.loads(self.invoke(f, *args, **kwargs))

    def test_comparison(self):
        def capture(f):
            view = lambda *a, **kw: self.data(f, *a, **kw)
            data = [view("status"), view("status", "--fast"), view("history"), view("doctor"),
                    view("doctor", "--sandbox", "--session", "PLANTED"),
                    view("doctor", "--sandbox", exit=4)]
            owner = ["--session", "Alice's session"]
            view("book", "Task ✓", *owner)
            view("resume", *owner)
            with closing(sqlite3.connect(f.db)) as db, db:
                db.execute("UPDATE leases SET claimed_at=1,updated_at=2")
                db.execute("UPDATE events SET at=1,source_id='PLANTED',source_json='PLANTED'")
            data += [view("status", "--fast"), view("doctor", exit=4), view("history"),
                     view("history", "--include-heartbeats"), view("history", "--details"),
                     view("history", "repo-0", "--before", "03", "--owner", owner[1], "--limit", "1"),
                     view("history", "--owner", "x' OR 1=1 --"), view("history", "missing"),
                     view("status", "missing", "--json", exit=2), view("history", "--before", "0", exit=2),
                     self.invoke(f, "status", "--width", "80"), self.invoke(f, "history", "--table")]
            (f.room / "draft").touch()
            data.append(view("status", "repo-0"))
            token, rid = f.sql("SELECT token,reservation_id FROM leases")[0]
            text = json.dumps(data, sort_keys=True)
            self.assertNotIn(token, text)
            return text.replace(str(f.root), "ROOT").replace(rid, "RID")
        expected = capture(self.fixture("inn"))
        for client in ("cinch", "blood"):
            with self.subTest(client=client):
                self.assertEqual(capture(self.fixture(client)), expected)

    def test_modes(self):
        f = self.fixture(prefix="views ' ` # ")
        guide = self.invoke(f, "instructions")
        self.assertEqual(len(guide.splitlines()), 7)
        example = guide.splitlines()[2].split(" Run ")[1].split(" and confirm")[0].strip("`")
        self.assertEqual(shlex.split(example), command(f, "book", "Describe the task", "--repo", "server"))
        self.data(f, "pool", "create", str(f.root / "server.git"), "1", "--repo", "other", "--sync", "both")
        self.assertEqual(self.data(f, "instructions", exit=2)["error"]["code"], "repo_required")
        self.assertEqual(self.data(f, "status", "--repo", "other")[0]["git"]["ahead"], 0)
        sandbox = ["doctor", "--sandbox", "--session", "PLANTED", "--probe-remote"]
        self.assertTrue(self.data(f, *sandbox)["healthy"])
        f.git("remote", "set-url", "origin", "https://x:PLANTED@example.invalid", cwd=f.pool / "repo-1")
        self.assertFalse(self.data(f, *sandbox, exit=4)["healthy"])
        self.assertEqual(self.data(f, "status", "repo-1")[0]["note"], "remote_changed")
        f.room.rename(f.root / "moved")
        self.assertEqual(self.data(f, "status", "repo-0", "--fast")[0]["status"], "unreserved")
        self.assertEqual(self.data(f, "status", "repo-0")[0]["status"], "unavailable")
        self.assertFalse(f.room.exists())

    def test_history(self):
        f = self.fixture()
        maximum = 2**63 - 1
        with closing(sqlite3.connect(f.db)) as db, db:
            db.execute("UPDATE settings SET time_zone='Europe/Stockholm'")
            db.executemany("INSERT INTO events(sequence,at,kind,checkout,reservation_id,owner,task,operation) "
                           "VALUES(?,?,'released','repo-0','id','x',?,'release')",
                           [(maximum - i, 1711846800000 - i * 1000, "task\x1b\u202e\n✓") for i in range(35)])
        page = self.data(f, "history")
        self.assertEqual([e["sequence"] for e in page], list(range(maximum, maximum - 30, -1)))
        rest = self.data(f, "history", "--before", str(page[-1]["sequence"]))
        self.assertEqual(len(rest), 5)
        table = self.invoke(f, "history", "--color", "never", "--details", "--limit", "2")
        self.assertIn("03-31 01:59:59", table)
        self.assertIn("03-31 03:00:00", table)
        self.assertIn(str(maximum), table)
        self.assertNotIn("\x1b", table)
        self.assertNotIn("\u202e", table)
        for args in [("history", "--watch"), ("history", "--before", str(maximum+1)),
                     ("status", "--width", "30"), ("history", "--limit", "-1"),
                     ("status", "--table", "--json"), ("status", "--stale-minutes", "0")]:
            self.assertEqual(self.data(f, *args, exit=2)["error"]["code"], "usage")

    def test_sandbox_is_read_only(self):
        f = self.fixture()
        self.data(f, "book", "Task", "--session", "alice")
        initial = self.data(f, "status", "--fast")
        events = self.data(f, "history", "--details", "--include-heartbeats")
        for path, capability in [(f.db, "database_write"), (f.marker, "marker_write")]:
            with closing(sqlite3.connect(path)) as db:
                db.execute("BEGIN IMMEDIATE")
                result = self.data(f, "doctor", "--sandbox", "--session", "PLANTED", exit=4)
                self.assertIn(capability, [c["capability"] for c in result["checks"]
                                          if c["status"] == "unavailable"])
                self.assertTrue(db.in_transaction)
        self.assertTrue(self.data(f, "doctor", "--sandbox", "--session", "PLANTED")["healthy"])
        self.assertEqual(self.data(f, "status", "--fast"), initial)
        self.assertEqual(self.data(f, "history", "--details", "--include-heartbeats"), events)

    def test_watch(self):
        f = self.fixture()
        self.data(f, "book", "Current work", "--session", "alice")
        for verb, stop, code in [("status", b"q", 0), ("history", b"\x03", 130),
                                 ("history", signal.SIGTERM, 130), ("history", None, 1)]:
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
            saved = termios.tcgetattr(slave)
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 18, 110, 0, 0))
            proc = sp.Popen(command(f, verb, "--watch", "--interval", ".15"), cwd=f.root,
                            stdin=slave, stdout=slave, stderr=slave, env=f.env | {"TERM": "xterm", "NO_COLOR": ""})
            def expect(marker):
                data = b""
                until = time.monotonic() + 6
                while marker not in data:
                    if time.monotonic() > until or proc.poll() is not None and not select.select([master], [], [], .01)[0]:
                        self.fail(f"watch missing {marker}, exit {proc.poll()}, received {data[-200:]}")
                    if select.select([master], [], [], .1)[0]:
                        data += os.read(master, 16384)
                self.assertNotIn(b"\x1b[96m", data)
            try:
                expect(b"Current work")
                if stop == b"\x03":
                    os.write(master, b"d")
                    expect(b"claim_started")
                    os.write(master, b"\x1b")
                    time.sleep(.01)
                    os.write(master, b"[B")
                    expect(b"BROWSING")
                    self.data(f, "resume", "--session", "alice")
                    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 14, 80, 0, 0))
                    expect("claim_star…".encode())
                os.write(master, b"\r")
                expect(b'"sequence": 1' if stop == b"\x03" else b"DETAILS")
                os.write(master, b"l")
                expect(b"LIVE")
                if isinstance(stop, bytes):
                    os.write(master, stop)
                elif stop:
                    # Git can run the external subcommand as a separate child.
                    children = Path(f"/proc/{proc.pid}/task/{proc.pid}/children").read_text().split()
                    os.kill(int(children[0]) if children else proc.pid, stop)
                else:
                    with closing(sqlite3.connect(f.db)) as db:
                        db.execute("ALTER TABLE events RENAME TO unavailable_events")
                expect(b"\x1b[?1049l")
                self.assertEqual(proc.wait(timeout=5), code)
                self.assertEqual(termios.tcgetattr(slave), saved)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()


if __name__ == "__main__":
    unittest.main()
