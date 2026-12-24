"""Switch real clients on an active schema 5 reservation in a private pool."""
from contextlib import closing
import hashlib
import json
import os
import sqlite3
import stat
import subprocess as sp
import unittest

from sync import BASE, PoolCase


class Handoff(PoolCase):
    def setUp(self):
        super().setUp()
        self.env.update(PATH=f"{BASE}/bin:{BASE}/.tools:/usr/bin:/bin", BLOOD_INN_HANDOFF="1")
        self.registry = self.db.parent
        self.session = self.registry / ("session-" + hashlib.sha256(b"alice").hexdigest() + ".db")
        self.credentials = set()

    def invoke(self, client, *args, session="alice", error=None):
        directory = "bin" if client == "blood" else ".tools"
        self.assertTrue(os.access(BASE / directory / ("git-" + client), os.X_OK))
        words = ["git", client, "--pool", self.pool, *args, "--json"]
        if args[0] in ("book", "room", "leave", "resume"):
            words += ["--session", session]
        result = sp.run(words, cwd=self.root, env=self.env, umask=0o077,
                        timeout=20, text=True, capture_output=True)
        if args[0] == "book" and not result.returncode:
            self.credentials.add(self.sql("SELECT token FROM leases")[0][0])
        public = result.stdout + result.stderr
        self.assertFalse(any(secret in public for secret in self.credentials))
        self.assertFalse('"token"' in public)
        self.assertEqual(result.returncode, 3 if error else 0, f"{client} {args[0]}")
        self.assertEqual(result.stdout if error else result.stderr, "")
        data = json.loads(public)
        if error:
            self.assertEqual(data["error"]["code"], error)
        return data

    def files(self):
        self.assertEqual(stat.S_IMODE(self.registry.stat().st_mode), 0o700)
        for file in [self.marker, *self.registry.glob("*.db"), *self.registry.glob("pool.db-*")]:
            info = file.lstat()
            self.assertTrue(stat.S_ISREG(info.st_mode))
            self.assertEqual(info.st_uid, os.getuid())
            self.assertEqual(stat.S_IMODE(info.st_mode), 0o600, file.name)
        rooms = self.registry / "rooms.db"
        for lock in (rooms, self.session):
            self.assertEqual(lock.stat().st_size, 0)
        return [(p.stat().st_dev, p.stat().st_ino) for p in (rooms, self.session, self.db, self.marker)]

    def binding(self, reservation):
        self.assertEqual(self.sql("PRAGMA user_version"), [(5,)])
        self.assertEqual(self.sql("PRAGMA integrity_check"), [("ok",)])
        self.assertEqual(self.sql("PRAGMA foreign_key_check"), [])
        self.assertEqual(self.sql("""
            SELECT session FROM sessions s JOIN leases l USING(checkout,reservation_id,owner,token)
            JOIN settings p ON p.id=s.pool_id AND p.root=s.root
            JOIN checkouts c ON c.name=s.checkout AND c.repository=s.repository
            WHERE s.session=s.owner AND length(s.token)>0 AND s.token<>s.reservation_id
              AND l.state='claimed' AND l.operation='' AND c.repository='server'
        """), [("alice",)])
        self.assertEqual(self.sql("SELECT checkout, reservation_id FROM leases"), [("repo-0", reservation)])
        return self.sql("SELECT * FROM sessions")

    def constraints(self):
        # Exercise enforcement without committing any fixture mutations.
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN")
            for sql in ("UPDATE leases SET operation='release'",
                        "UPDATE sessions SET reservation_id='absent'",
                        "INSERT INTO sessions SELECT 'bob',pool_id,root,repository,checkout,"
                        "reservation_id,owner,token FROM sessions"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            db.execute("DELETE FROM leases")
            self.assertEqual(db.execute("SELECT session FROM sessions").fetchall(), [])
            db.rollback()

    def register(self, client):
        self.room = self.root / "repo-0"
        self.git("clone", "--no-local", self.server, self.room, cwd=self.root)
        self.git("remote", "remove", "origin")
        self.invoke(client, "pool", "register", self.room, "--repo", "server", "--sync", "none")

    def handoff(self, first, second, tracked):
        if tracked:
            self.invoke(first, "pool", "create", self.server, "1", "--sync", "both")
        else:
            self.register(first)
        self.marker = self.room / ".git/repo-pool-bend.db"
        pool_id, root = self.sql("SELECT id,root FROM settings")[0]
        self.assertEqual(root, str(self.pool))
        with closing(sqlite3.connect(self.marker)) as marker:
            self.assertEqual(marker.execute("SELECT pool_id,checkout FROM binding").fetchall(),
                             [(pool_id, "repo-0")])
            self.assertEqual(marker.execute("SELECT root FROM location").fetchall(), [(root,)])

        # Pin the empty snapshot. The second process must see the first
        # process's committed WAL frames even before a checkpoint can run.
        with closing(sqlite3.connect(self.db)) as reader:
            self.assertEqual(reader.execute("PRAGMA journal_mode").fetchone(), ("wal",))
            reader.execute("BEGIN")
            self.assertEqual(reader.execute("SELECT 1 FROM leases").fetchall(), [])
            original = self.invoke(first, "book", "fix")
            self.assertGreater((self.registry / "pool.db-wal").stat().st_size, 32)
            self.assertTrue((self.registry / "pool.db-shm").exists())
            files = self.files()
            rid = original["reservation_id"]
            binding = self.binding(rid)
            heartbeat = self.sql("SELECT updated_at FROM leases")
            self.assertEqual(self.invoke(second, "pool")["root"], root)
            self.assertTrue(self.invoke(second, "doctor")["healthy"])
            self.assertEqual(self.invoke(second, "status")[0]["lease"], original)
            self.assertEqual(self.invoke(second, "history")[0]["reservation_id"], rid)
            self.assertEqual(self.invoke(second, "book", "fix"), original)
            self.assertEqual(self.invoke(second, "room")["path"], str(self.room))
            self.invoke(second, "book", "other", error="session_conflict")
            self.invoke(second, "leave", session="bob", error="no_session")
            self.assertEqual(self.sql("SELECT updated_at FROM leases"), heartbeat)
            self.assertEqual(self.sql("SELECT kind FROM events ORDER BY sequence"),
                             [("claim_started",), ("claimed",)])
            resumed = self.invoke(second, "resume")
            self.assertEqual(resumed["reservation_id"], rid)
            self.assertGreater(resumed["updated_at"], original["updated_at"])
            self.assertGreater(self.sql("SELECT updated_at FROM leases"), heartbeat)
            self.assertTrue(self.binding(rid) == binding, "changed private binding")
            self.assertEqual(self.files(), files)
            self.assertEqual(reader.execute("SELECT 1 FROM leases").fetchall(), [])
            reader.rollback()
            self.assertEqual(reader.execute("SELECT reservation_id FROM leases").fetchall(), [(rid,)])

        self.constraints()
        tip = self.advance() if tracked else self.git("rev-parse", "HEAD")
        self.git("switch", "-c", "topic")
        self.assertEqual(self.invoke(second, "leave")["status"], "free")
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)
        self.assertEqual(self.sql("SELECT 1 FROM sessions UNION ALL SELECT 1 FROM leases"), [])
        kinds = ["claim_started", "claimed", "heartbeat", "release_started", "released"]
        self.assertEqual(self.sql("SELECT reservation_id,kind FROM events ORDER BY sequence"),
                         [(rid, kind) for kind in kinds])
        self.assertEqual(self.files(), files)

        # Reuse the same session and persistent lock, swapping roles.
        new = self.invoke(second, "book", "next")
        self.assertNotEqual(new["reservation_id"], rid)
        self.assertEqual(len(self.credentials), 2)
        self.assertEqual(self.invoke(first, "book", "next"), new)
        self.assertEqual(self.invoke(first, "leave")["status"], "free")
        self.assertEqual(self.files(), files)
        self.assertEqual(self.sql("SELECT 1 FROM sessions UNION ALL SELECT 1 FROM leases"), [])
        self.assertEqual((self.registry / "blood-id").exists(), first == "blood")
        self.assertEqual((self.registry / "cinch-preview").exists(), first == "cinch")

    def test_reference_requires_opt_in_and_private_files(self):
        self.invoke("inn", "pool", "create", self.server, "1", "--sync", "none")
        original = self.invoke("inn", "book", "fix")
        binding = self.binding(original["reservation_id"])
        del self.env["BLOOD_INN_HANDOFF"]
        self.invoke("blood", "resume", error="invalid_pool")
        self.env["BLOOD_INN_HANDOFF"] = "1"
        for path, error in [(self.registry, "invalid_pool"),
                            (self.registry / "rooms.db", "invalid_pool"),
                            (self.db, "invalid_pool"), (self.session, "storage_error")]:
            with self.subTest(path=path.name):
                mode = stat.S_IMODE(path.stat().st_mode)
                path.chmod(mode | 0o044)
                try:
                    self.invoke("blood", "resume", error=error)
                finally:
                    path.chmod(mode)
        self.assertFalse((self.registry / "blood-id").exists())
        self.assertTrue(self.binding(original["reservation_id"]) == binding)
        self.assertEqual(self.invoke("inn", "book", "fix"), original)
        self.assertEqual(self.invoke("inn", "leave")["status"], "free")

    def test_first_booking_on_fresh_inn_registry(self):
        self.invoke("inn", "pool", "create", self.server, "1", "--sync", "none")
        self.assertEqual(self.sql("SELECT 1 FROM sqlite_master WHERE name='sessions'"), [])
        original = self.invoke("blood", "book", "fix")
        self.binding(original["reservation_id"])
        self.constraints()
        self.assertEqual(self.invoke("inn", "book", "fix"), original)
        self.assertEqual(self.invoke("inn", "leave")["status"], "free")
        self.assertEqual(self.sql("SELECT 1 FROM sessions UNION ALL SELECT 1 FROM leases"), [])

    def test_inn_tracked(self):
        self.handoff("inn", "blood", True)

    def test_inn_register_without_inventory_lock(self):
        self.register("inn")
        original = self.invoke("inn", "book", "fix")
        self.assertFalse((self.registry / "rooms.db").exists())
        self.invoke("blood", "resume", error="invalid_pool")
        self.assertFalse((self.registry / "rooms.db").exists())
        self.assertEqual(self.invoke("inn", "book", "fix"), original)
        self.assertEqual(self.invoke("inn", "leave")["status"], "free")

    def test_cinch_tracked(self):
        self.handoff("cinch", "blood", True)

    def test_cinch_local(self):
        self.handoff("cinch", "blood", False)

    def test_blood_inn_tracked(self):
        self.handoff("blood", "inn", True)

    def test_blood_inn_local(self):
        self.handoff("blood", "inn", False)

    def test_blood_cinch_tracked(self):
        self.handoff("blood", "cinch", True)

    def test_blood_cinch_local(self):
        self.handoff("blood", "cinch", False)


if __name__ == "__main__":
    unittest.main()
