"""Check refusal before normal SQLite open, including uncheckpointed fixtures."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
import sqlite3
import subprocess as sp
import tempfile
from threading import Barrier
import unittest

from compare import BASE, CLAIM, RETURN, Fixture
from schema import manifest, reconstruct, registry, wal_version


class StorageGuard(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))

    def fixture(self, client="blood", prefix="guard-"):
        home = tempfile.TemporaryDirectory(dir="/tmp", prefix=prefix)
        self.addCleanup(home.cleanup)
        return Fixture(home.name, client, None)

    def refuse(self, f, *args, pool=True):
        # Record the sidecars without opening the database from Python.
        folder = f.db.parent

        def snapshot():
            return manifest(folder), {path: path.lstat().st_ctime_ns
                                      for path in [folder, *folder.iterdir()]}

        before = snapshot()
        words = [BASE / "bin/git-blood"]
        if pool:
            words += ["--pool", f.pool if pool is True else pool]
        result = sp.run([*words, *args, "--json"], cwd=f.root,
                        env=dict(f.env, BLOOD_INN_HANDOFF="1", REPO_POOL=str(f.pool)),
                        capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 3)
        data = f.decode(3, result.stdout, result.stderr)
        self.assertEqual(data["error"]["code"], "invalid_pool")
        self.assertTrue(before == snapshot(), "registry files changed on refusal")

    def test_foreign_access_scope(self):
        for client in ("inn", "cinch"):
            with self.subTest(client=client):
                f = self.fixture(client)
                f.call("book", "active")
                self.refuse(f, "status", pool=False)
                self.refuse(f, "status", pool="pool")
                self.refuse(f, "maintenance")
                self.refuse(f, "pool", "expand", "to", "2")
                self.refuse(f, "pool", "set-sync", "both")
                reconstruct(f, 4)
                self.refuse(f, "resume", "--session", "alice")
                self.assertEqual(registry(f)[0], 4)
                f.check("claimed", CLAIM)

    def test_gates_cannot_fall_back_to_handoff(self):
        for client, gate in (("blood", "blood-id"), ("cinch", "cinch-preview")):
            f = self.fixture(client)
            f.call("book", "private")
            path = f.db.parent / gate
            backup = f.root / "gate"
            path.rename(backup)
            for case in ("dangling", "symlink", "hardlink", "wrong", "public"):
                with self.subTest(client=client, case=case):
                    if case == "dangling":
                        path.symlink_to(f.root / "missing")
                    elif case == "symlink":
                        path.symlink_to(backup)
                    elif case == "hardlink":
                        path.hardlink_to(backup)
                    elif case == "wrong":
                        path.write_text("0" * 32)
                    else:
                        path.write_bytes(backup.read_bytes())
                        path.chmod(0o644)
                    self.refuse(f, "resume", "--session", "alice")
                    path.unlink()
            backup.rename(path)
            f.check("claimed", CLAIM)
            f.call("leave")

    def test_current_schema_requires_exact_definitions(self):
        for change in ("CREATE TRIGGER unexpected AFTER INSERT ON events BEGIN DELETE FROM leases; END",
                       "ALTER TABLE pending_rooms DROP COLUMN nonce",
                       "ALTER TABLE sessions DROP COLUMN root",
                       "UPDATE settings SET id=lower(hex(randomblob(16)))"):
            with self.subTest(change=change):
                f = self.fixture()
                with closing(sqlite3.connect(f.db)) as db, db:
                    db.execute(change)
                self.refuse(f, "book", "test", "--session", "alice")

    def test_failed_integrity_check_rolls_back_upgrade(self):
        f = self.fixture()
        f.call("book", "broken")
        reconstruct(f, 2)
        with closing(sqlite3.connect(f.db)) as db, db:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("UPDATE checkouts SET repository='missing'")
        f.call("status", who=None, code=3, error="invalid_pool")
        self.assertEqual(f.sql("PRAGMA user_version"), [(2,)])
        self.assertFalse(f.sql("SELECT 1 FROM sqlite_schema WHERE name='imports'"))
        self.assertTrue(f.sql("PRAGMA foreign_key_check"))
        with closing(sqlite3.connect(f.db)) as db, db:
            db.execute("UPDATE checkouts SET repository='server'")
        f.check("claimed", CLAIM)
        f.call("leave")

    def test_existing_blood_pool_without_inventory_lock(self):
        f = self.fixture()
        # Stage 5 used setup.db. Its gate and registry remain valid.
        lock = f.db.parent / "rooms.db"
        old = lock.with_name("setup.db")
        lock.rename(old)
        f.call("pool", "set-sync", "both", "--dry-run", who=None)
        self.assertFalse(lock.exists())
        f.call("book", "existing")
        f.call("leave")
        f.call("pool", "expand", "to", "2", who=None)
        self.assertTrue(lock.is_file() and old.is_file())
        self.assertEqual(f.sql("SELECT count(*) FROM checkouts"), [(2,)])

    def test_wal_without_shared_memory(self):
        for version in (3, 6):
            with self.subTest(version=version):
                f = self.fixture()
                claim = f.call("book", "wal")
                reconstruct(f, 3)
                # The main file alone reports the opposite admission decision.
                f.sql(f"PRAGMA user_version={6 if version == 3 else 3}")
                wal_version(f, version)
                f.db.with_name("pool.db-shm").unlink(missing_ok=True)
                if version == 6:
                    self.refuse(f, "resume", "--session", "alice")
                    self.assertEqual(registry(f)[0], 6)
                else:
                    self.assertEqual(f.call("resume")["reservation_id"], claim["reservation_id"])
                    self.assertEqual(registry(f)[0], 5)
                    f.call("leave")

    def test_private_path_with_uri_delimiters(self):
        f = self.fixture(prefix="guard-?x=%23#")
        f.call("book", "uri")
        f.call("leave")
        f.sql("PRAGMA user_version=9")
        self.refuse(f, "status")

    def test_concurrent_bookings(self):
        # Each pair shares one last room. Check both competing sessions and
        # replay of the same request through different client executables.
        for client in ("inn", "cinch"):
            for other in ("alice", "bob"):
                with self.subTest(client=client, other=other):
                    f = self.fixture(client)
                    ready = Barrier(2)

                    def book(binary, who):
                        words = f.args("book", who, who=who)
                        words[0] = binary
                        ready.wait(timeout=10)
                        result = sp.run(words, env=dict(f.env, BLOOD_INN_HANDOFF="1"),
                                        cwd=f.root, capture_output=True, timeout=15)
                        data = f.decode(result.returncode, result.stdout, result.stderr)
                        if result.returncode:
                            self.assertEqual(result.returncode, 3)
                            self.assertEqual(data["error"]["code"], "no_checkout")
                            return None
                        self.assertEqual(data["owner"], who)
                        return who, data["reservation_id"]

                    with ThreadPoolExecutor(2) as workers:
                        first, second = workers.map(book, (f.binary, BASE / "bin/git-blood"),
                                                    ("alice", other))
                    if other == "alice":
                        self.assertIsNotNone(first)
                        self.assertEqual(first, second)
                    else:
                        self.assertNotEqual(first is None, second is None)
                    who, rid = first or second
                    f.check("claimed", CLAIM, rid, who)
                    f.call("leave", who=who)
                    f.check("free", CLAIM + RETURN, rid, who)


if __name__ == "__main__":
    unittest.main()
