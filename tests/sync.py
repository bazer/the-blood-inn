"""Protocol tests with explicit, independent Git, pool and session settings."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import subprocess as sp
import tempfile
import time
import unittest

from compare import BASE, wait_until


class PoolCase(unittest.TestCase):
    def setUp(self):
        tree = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tree.cleanup)
        self.root = Path(tree.name)
        self.pool = self.root / "pool"
        self.seed = self.root / "seed"
        self.server = self.root / "server.git"
        self.room = self.pool / "repo-0"
        self.db = self.pool / ".repo-pool-bend/pool.db"
        self.env = dict(PATH=f"{BASE}/bin:/usr/bin:/bin", HOME=tree.name,
                        BLOOD_INN_TEST_ROOT=tree.name, LC_ALL="C", GIT_ALLOW_PROTOCOL="file",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null")
        self.git("init", "-q", "-b", "main", self.seed, cwd=self.root)
        self.git("commit", "--allow-empty", "-qm", "seed", cwd=self.seed)
        self.git("clone", "--bare", self.seed, self.server, cwd=self.root)

    def git(self, *args, cwd=None):
        return sp.run(["git", "-c", "user.name=Demo", "-c", "user.email=t@example.invalid", *args],
                      cwd=cwd or self.room, env=self.env, check=True, timeout=10,
                      text=True, capture_output=True).stdout.strip()

    def sql(self, query):
        with closing(sqlite3.connect(self.db, timeout=0)) as db:
            return db.execute(query).fetchall()

    def advance(self, message="next"):
        self.git("commit", "--allow-empty", "-qam", message, cwd=self.seed)
        self.git("push", self.server, "main", cwd=self.seed)
        return self.git("rev-parse", "HEAD", cwd=self.seed)

    def command(self, *args, session="alice"):
        words = ["git", "blood", "--pool", self.pool, *args, "--json"]
        if args[0] != "pool":
            words.extend(["--session", session])
        return words

    def call(self, *args, code=0, session="alice", timeout=20):
        result = sp.run(self.command(*args, session=session), cwd=self.root, env=self.env,
                        capture_output=True, timeout=timeout, text=True)
        for private in ("SECRET", "127.0.0.1", "example.invalid"):
            self.assertNotIn(private, result.stdout + result.stderr)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stdout if code else result.stderr, "")
        return json.loads(result.stdout or result.stderr)

    def create(self, mode="both", count=1, source=None):
        self.call("pool", "create", str(source or self.server), str(count), "--sync", mode, "--repo", "server")

    def blocked(self, *args, reason="fetch_failed", timeout=20):
        refusal = self.call(*args, code=4, timeout=timeout)["error"]
        self.assertEqual(refusal["details"]["reason"], reason)
        self.assertTrue(refusal["details"]["reservation_active"])
        return self.sql("SELECT reservation_id FROM leases")[0][0]


class Sync(PoolCase):
    @unittest.skipUnless(os.environ.get("TEST_FETCH_DEADLINE") == "1", "takes 120 seconds")
    def test_deadline(self):
        self.create()
        self.git("config", "remote.origin.uploadpack", "touch .git/started && exec sleep 180 #")
        start = time.monotonic()
        rid = self.blocked("book", "slow", timeout=145)
        self.assertTrue((self.room / ".git/started").exists())
        self.assertGreaterEqual(time.monotonic() - start, 119)
        self.git("config", "--unset", "remote.origin.uploadpack")
        self.assertEqual(self.call("retry")["reservation_id"], rid)

    @contextmanager
    def fetching(self):
        gate = self.room / ".git/release"
        self.git("config", "remote.origin.uploadpack",
                 'touch .git/started; while ! test -f .git/release; do sleep .05; done; exec git-upload-pack')
        with sp.Popen(self.command("book", "first"), cwd=self.root, env=self.env,
                      stdout=sp.PIPE, stderr=sp.PIPE, text=True) as proc:
            try:
                wait_until((self.room / ".git/started").exists)
                self.assertEqual(self.sql("SELECT state FROM leases"), [("claiming",)])
                yield proc
                self.assertIsNone(proc.poll())
            finally:
                gate.touch()
                self.out, self.err = proc.communicate(timeout=10)

    def test_slow_fetch_does_not_hold_registry(self):
        self.create(count=2)
        with self.fetching() as proc:
            second = self.call("book", "second", session="bob", timeout=8)
            self.assertEqual(second["checkout"], "repo-1")
            self.assertEqual(self.call("leave", session="bob")["status"], "free")
        self.assertEqual((proc.returncode, self.err), (0, ""))
        self.assertEqual(json.loads(self.out)["checkout"], "repo-0")

    def test_changed_policy_prevents_merge(self):
        self.create()
        old = self.git("rev-parse", "HEAD")
        new = self.advance()
        with self.fetching() as proc:
            with closing(sqlite3.connect(self.db, timeout=0)) as db:
                db.execute("UPDATE repositories SET sync_mode='none'")
                db.commit()
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(self.git("rev-parse", "HEAD"), old)
        self.assertEqual(self.git("rev-parse", "origin/main"), new)
        self.assertEqual(self.sql("SELECT state FROM leases"), [("claiming",)])
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE repositories SET sync_mode='both'")
            db.commit()
        self.assertEqual(self.call("retry")["state"], "claimed")
        self.assertEqual(self.git("rev-parse", "HEAD"), new)

    def test_ambiguous_tracking(self):
        self.create()
        for name in ("BISECT_START", "config.lock", "other.lock"):
            lock = self.room / ".git" / name
            lock.write_text("untouched")
            self.call("book", "work", code=3)
            self.assertEqual(lock.read_text(), "untouched")
            lock.unlink()
        self.git("remote", "set-url", "--add", "origin", self.server)
        self.call("book", "work", code=3)
        self.git("config", "--replace-all", "remote.origin.url", self.server)
        self.git("symbolic-ref", "refs/remotes/origin/main", "refs/heads/main")
        self.call("book", "work", code=3)
        self.assertFalse(self.sql("SELECT * FROM events"))

    def test_exact_refspec_and_return(self):
        self.create()
        old = self.git("rev-parse", "HEAD")
        new = self.advance()
        self.git("tag", "skip", cwd=self.server)
        self.git("config", "--add", "remote.origin.fetch", "+refs/heads/main:refs/heads/unrelated")
        self.git("update-ref", "refs/remotes/origin/absent", old)
        self.git("config", "fetch.prune", "true")
        (self.room / ".git/FETCH_HEAD").write_text("previous\n")
        saved = self.call("book", "work")
        self.assertEqual(self.git("rev-parse", "HEAD"), new)
        self.assertEqual(self.git("rev-parse", "origin/absent"), old)
        self.assertEqual(self.git("for-each-ref", "refs/tags", "refs/heads/unrelated"), "")
        self.assertEqual((self.room / ".git/FETCH_HEAD").read_text(), "previous\n")
        self.assertEqual(saved["pulled_at"], saved["updated_at"])
        self.git("switch", "-c", "topic")
        self.git("commit", "--allow-empty", "-qm", "topic")
        topic = self.git("rev-parse", "HEAD")
        offline = self.root / "offline.git"
        self.server.rename(offline)
        self.assertEqual(self.call("book", "work"), saved)
        self.assertEqual(self.blocked("leave"), saved["reservation_id"])
        self.assertEqual(self.git("branch", "--show-current"), "main")
        offline.rename(self.server)
        end = self.advance("return")
        self.assertEqual(self.call("retry")["head"], end)
        self.assertEqual(self.git("rev-parse", "topic"), topic)

    def test_missing_remote_branch_cannot_use_cache(self):
        self.create()
        old = self.git("rev-parse", "HEAD")
        new = self.advance()
        self.git("fetch", "origin", "main")
        self.git("update-ref", "-d", "refs/heads/main", cwd=self.server)
        rid = self.blocked("book", "missing")
        self.assertEqual(self.git("rev-parse", "HEAD"), old)
        self.git("update-ref", "refs/heads/main", new, cwd=self.server)
        self.assertEqual(self.call("retry")["reservation_id"], rid)
        self.assertEqual(self.git("rev-parse", "HEAD"), new)

    def test_upstream_rewind_preserves_base(self):
        self.create()
        old = self.git("rev-parse", "HEAD")
        new = self.advance()
        rid = self.call("book", "work")["reservation_id"]
        self.git("update-ref", "refs/heads/main", old, cwd=self.server)
        self.assertEqual(self.blocked("leave", reason="base_ahead"), rid)
        self.assertEqual(self.git("rev-parse", "origin/main"), old)
        self.assertEqual(self.git("rev-parse", "HEAD"), new)

    def test_on_book_no_return_fetch(self):
        self.create(mode="on-book")
        new = self.advance()
        self.call("book", "work")
        self.server.rename(self.root / "offline")
        self.assertEqual(self.call("leave")["head"], new)
        rid = self.blocked("book", "offline")
        (self.root / "offline").rename(self.server)
        self.assertEqual(self.call("retry")["reservation_id"], rid)

    def test_remote_and_upstream_before_switch(self):
        self.create()
        self.git("remote", "set-url", "origin", "https://user:SECRET@example.invalid/private")
        self.call("book", "work", code=3)
        self.assertFalse(self.sql("SELECT * FROM leases"))
        self.git("remote", "set-url", "origin", "../../server.git")
        self.call("book", "work")
        self.git("switch", "-c", "task")
        self.git("branch", "--unset-upstream", "main")
        self.blocked("leave", reason="upstream_invalid")
        self.assertEqual(self.git("branch", "--show-current"), "task")
        self.git("branch", "-u", "origin/main", "main")
        self.git("remote", "set-url", "origin", "file:///missing")
        self.blocked("retry", reason="remote_changed")
        self.assertEqual(self.git("branch", "--show-current"), "task")

    def test_protect_ignored_and_unpublished_files(self):
        self.create()
        private = self.room / "notes"
        private.write_text("private\n")
        self.call("book", "work", code=3)
        (self.room / ".git/info/exclude").write_text("notes\n")
        (self.seed / "notes").write_text("published\n")
        self.git("add", "notes", cwd=self.seed)
        new = self.advance()
        rid = self.blocked("book", "work", reason="fast_forward_failed")
        self.assertEqual(private.read_text(), "private\n")
        private.unlink()
        self.assertEqual(self.call("retry")["reservation_id"], rid)
        self.assertEqual(self.git("rev-parse", "HEAD"), new)
        self.git("commit", "--allow-empty", "-qm", "unpublished")
        tip = self.git("rev-parse", "HEAD")
        self.blocked("leave", reason="base_ahead")
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)

    def test_recheck_after_merge(self):
        self.create()
        expected = self.advance("inspected")
        hook = self.room / ".git/hooks/post-merge"
        # Publish one more commit only after the merge starts.
        later = self.advance("later")
        self.git("update-ref", "refs/heads/main", expected, cwd=self.server)
        hook.write_text(f"#!/bin/sh\ngit --git-dir={self.server} update-ref refs/heads/main {later}\n"
                        "git fetch -q origin main\n")
        hook.chmod(0o700)
        rid = self.blocked("book", "work", reason="sync_incomplete")
        self.assertEqual(self.git("rev-parse", "HEAD"), expected)
        self.assertEqual(self.git("rev-parse", "origin/main"), later)
        hook.unlink()
        self.assertEqual(self.call("retry")["reservation_id"], rid)


if __name__ == "__main__":
    unittest.main()
