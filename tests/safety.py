"""Blood-specific checks in private pools. No development pool is opened."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import copy
import fcntl
import json
from pathlib import Path
import sqlite3
import subprocess as sp
import tempfile
import time
import unittest

from compare import BASE, CLAIM, Fixture, RETURN


class Safety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.x = Fixture(tmp.name, "blood", Path(tmp.name) / "fault.so")

    def instrument(self):
        sp.run(["cc", "-Wall", "-Werror", "-fPIC", "-shared", BASE / "tests/pause.c",
                "-o", self.x.hook, "-ldl", "-lsqlite3"], check=True)

    def test_duplicate_stored_event(self):
        x = self.x
        rid = x.call("book", "alice")["reservation_id"]
        duplicate = copy(x)
        duplicate.db = x.root / "duplicate.db"
        with closing(sqlite3.connect(x.db)) as source, closing(sqlite3.connect(duplicate.db)) as db:
            source.backup(db)
            duplicate.check("claimed", CLAIM, rid)
            # Let SQLite assign a fresh sequence to an otherwise identical completion.
            db.execute("""
                INSERT INTO events(at,kind,checkout,reservation_id,owner,task,operation,error,
                                   head,source_id,source_json)
                SELECT at,kind,checkout,reservation_id,owner,task,operation,error,
                       head,source_id,source_json FROM events WHERE kind='claimed'
            """)
            db.commit()
        self.assertEqual(duplicate.sql("SELECT sequence,kind FROM events ORDER BY sequence"),
                         [(1, "claim_started"), (2, "claimed"), (3, "claimed")])
        with self.assertRaisesRegex(AssertionError, "^duplicate stored completion event$"):
            duplicate.check("claimed", CLAIM, rid)
        x.check("claimed", CLAIM, rid)

    def test_event_rollback(self):
        x = self.x
        self.instrument()
        x.call("book", "alice", code=3, error="storage_error",
               env=dict(LD_PRELOAD=str(x.hook), STOP_REGISTRY=str(x.db),
                        STOP_NUMBER="1", FAIL_EVENT="1"))
        x.check("free", [])
        x.call("book", "alice")
        x.check("claimed", CLAIM)

    def test_commit_rollback(self):
        x = self.x
        self.instrument()
        for index in (1, 2):
            env = dict(LD_PRELOAD=str(x.hook), STOP_NUMBER=str(index),
                       STOP_REGISTRY=str(x.db), FAIL_COMMIT="1")
            x.call("book", "alice", env=env, code=3, error="storage_error")
            if index == 1:
                x.check("free", [])
        rid = x.check("claiming", CLAIM[:1])
        self.assertEqual(x.call("retry")["reservation_id"], rid)
        x.check("claimed", ["claim_started", "claim_resumed", "claimed"], rid)

    def test_wal_contention(self):
        x = self.x
        self.assertEqual(x.sql("PRAGMA journal_mode"), [("wal",)])
        with closing(sqlite3.connect(x.db)) as db:
            db.execute("BEGIN IMMEDIATE")
            x.call("book", "alice", code=3, error="busy")
        x.check("free", [])
        x.call("book", "alice")

    def test_git_state_and_dirty_pending_claim(self):
        x = self.x
        merge = x.room / ".git/MERGE_HEAD"
        merge.write_text(x.git("rev-parse", "HEAD") + "\n")
        x.call("book", "alice", code=3, error="no_checkout")
        merge.unlink()
        self.instrument()
        x.interrupt(x.args("book", "alice"), 1, False)
        dirty = x.room / "notes"
        dirty.write_text("pending")
        result = x.call("retry", code=4, error="not_ready")
        self.assertEqual(result["error"]["details"]["reason"], "dirty_checkout")
        x.check("claiming", CLAIM[:1])
        dirty.unlink()
        x.call("retry")
        merge.write_text(x.git("rev-parse", "HEAD") + "\n")
        result = x.call("leave", code=4, error="release_blocked")
        self.assertEqual(result["error"]["details"]["reason"], "git_in_progress")
        self.assertTrue(merge.is_file())
        merge.unlink()
        x.git("switch", "--detach")
        x.git("commit", "--allow-empty", "-m", "unpublished")
        tip = x.git("rev-parse", "HEAD")
        result = x.call("retry", code=4, error="release_blocked")
        self.assertEqual(result["error"]["details"]["reason"], "detached_head")
        self.assertEqual(x.git("rev-parse", "HEAD"), tip)
        x.git("switch", "-c", "saved")
        x.call("retry")
        self.assertEqual(x.git("rev-parse", "saved"), tip)

    def test_concurrent_replay_and_path(self):
        x = self.x
        task = "fix 'quotes' and spaces – åäö"
        with ThreadPoolExecutor(2) as workers:
            a, b = workers.map(lambda _: x.call("book", task), range(2))
        self.assertEqual(a, b)
        self.assertEqual(a["task"], task)
        x.check("claimed", CLAIM)
        result = sp.run(x.args("room")[:-1] + ["--path"], env=x.env, cwd=x.root,
                        capture_output=True, check=True, text=True, timeout=10)
        self.assertEqual(result.stdout, str(x.room) + "\n")
        self.assertEqual(result.stderr, "")

    def test_external_lock_acquired_while_waiting_for_marker(self):
        x = self.x
        x.call("book", "alice")
        with closing(sqlite3.connect(x.marker)) as db, x.marker.open("rb") as file:
            db.execute("BEGIN IMMEDIATE")
            with sp.Popen(x.args("leave"), env=x.env, cwd=x.root,
                          stdout=sp.PIPE, stderr=sp.PIPE) as proc:
                # The child already holds its session writer by this point.
                try:
                    deadline = time.monotonic() + 5
                    while True:
                        with closing(sqlite3.connect(next(x.db.parent.glob("session-*.db")), timeout=0)) as gate:
                            try:
                                gate.execute("BEGIN IMMEDIATE")
                            except sqlite3.OperationalError as error:
                                self.assertIn("locked", str(error))
                                break
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(.005)
                    fcntl.flock(file, fcntl.LOCK_EX)
                    db.rollback()
                    out, err = proc.communicate(timeout=5)
                    self.assertEqual((proc.returncode, out), (3, b""))
                    self.assertEqual(json.loads(err)["error"]["code"], "busy")
                finally:
                    if proc.poll() is None:
                        proc.kill()
        x.check("claimed", CLAIM)
        x.call("leave")
        x.check("free", CLAIM + RETURN)

    def test_unfamiliar_root_and_marker(self):
        x = self.x
        for parent in ("", str(x.room), "/"):
            x.call("book", "alice", env={"BLOOD_INN_TEST_ROOT": parent}, code=3, error="invalid_pool")
        x.marker.rename(x.root / "other")
        x.marker.symlink_to(x.root / "other")
        x.call("book", "alice", code=3, error="invalid_pool")
        x.check("free", [])
        (x.db.parent / "blood-id").unlink()
        before = x.db.read_bytes()
        x.call("book", "alice", code=3, error="invalid_pool")
        self.assertEqual(x.db.read_bytes(), before)

    def test_stale_binding(self):
        x = self.x
        x.call("book", "alice")
        with closing(sqlite3.connect(x.db)) as db:
            db.execute("UPDATE sessions SET token='replacement'")
            db.commit()
        for verb in ("leave", "room", "retry", "resume"):
            x.call(verb, code=3, error="stale_binding")
        self.assertEqual(x.sql("SELECT kind FROM events"), [(k,) for k in CLAIM])

    def test_stale_completion(self):
        x = self.x
        x.call("book", "alice")
        x.topic()
        hook = x.room / ".git/hooks/post-checkout"
        hook.write_text(f"""#!/usr/bin/python3
import sqlite3
with sqlite3.connect({str(x.db)!r}) as db:
    db.execute("UPDATE sessions SET token='new'")
    db.execute("UPDATE leases SET token='new'")
""")
        hook.chmod(0o700)
        x.call("leave", code=3, error="stale_binding")
        x.check("releasing", CLAIM + ["release_started"])
        self.assertEqual(x.sql("SELECT token='new' FROM leases"), [(1,)])


if __name__ == "__main__":
    unittest.main()
