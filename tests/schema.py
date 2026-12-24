"""Rehearse Linux registry upgrades on offline copies of independent fixtures."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess as sp
import sys
import tempfile
import unittest

from compare import BASE, Fixture, require, wait_until
import pools


CLIENTS = ("inn", "cinch", "blood")


def registry(f):
    """Include the schema, event sequence and private rows. Never print their values."""
    with closing(sqlite3.connect(f.db.as_uri() + "?mode=ro", uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "damaged registry")
        require(not db.execute("PRAGMA foreign_key_check").fetchall(), "broken foreign key")
        tables = db.execute("SELECT name FROM sqlite_schema WHERE type='table'")
        rows = {name: db.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall()
                for name, in tables}
        layout = db.execute("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY name").fetchall()
        return db.execute("PRAGMA user_version").fetchone()[0], layout, rows


def reconstruct(f, version, bound=True):
    # Cinch 0.1.0 src/storage/layout.cinch and comparison/test_schema.py.
    # Capture the desired current layout and data *before* removing columns.
    with closing(sqlite3.connect(f.db)) as db, db:
        if not bound:
            db.execute("DROP TABLE IF EXISTS sessions")
            db.execute("DROP TABLE IF EXISTS pending_rooms")
        if version == 1:
            db.execute("UPDATE repositories SET remote_identity=''")
            db.execute("UPDATE events SET head=''")
        elif version < 5 and bound:
            db.execute("UPDATE repositories SET sync_mode='ff-only'")
        if version >= 4:
            db.execute("UPDATE settings SET time_zone='Europe/Madrid'")
    expected = registry(f)
    with closing(sqlite3.connect(f.db)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")

        def drop(table, *columns):
            for column in columns:
                db.execute(f"ALTER TABLE {table} DROP COLUMN {column}")

        if version < 4:
            drop("settings", "time_zone")
        if version < 3:
            drop("events", "source_json", "source_id")
            db.execute("DROP TABLE imports")
        if version == 1:
            drop("repositories", "sync_mode", "remote_identity", "remote")
            drop("leases", "pulled_at", "error")
            drop("events", "head", "error")
        elif version < 5:
            # The old policy constraint preceded remote_identity.
            for field in ("sync_mode", "remote_identity"):
                db.execute(f"ALTER TABLE repositories RENAME COLUMN {field} TO old_{field}")
            db.execute("ALTER TABLE repositories ADD COLUMN sync_mode TEXT NOT NULL DEFAULT 'none' "
                       "CHECK(sync_mode IN ('none','ff-only'))")
            db.execute("ALTER TABLE repositories ADD COLUMN remote_identity TEXT NOT NULL DEFAULT ''")
            db.execute("UPDATE repositories SET sync_mode=old_sync_mode,remote_identity=old_remote_identity")
            drop("repositories", "old_sync_mode", "old_remote_identity")
        db.execute(f"PRAGMA user_version={version}")
    return expected


def wal_version(f, version):
    # Exit without closing SQLite, leaving the committed version only in WAL.
    sp.run([sys.executable, "-c", """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("PRAGMA user_version=" + sys.argv[2])
os._exit(0)
""", f.db, str(version)], env=f.env, cwd=f.root, check=True, timeout=10)
    require(f.db.with_name("pool.db-wal").stat().st_size > 32, "missing WAL frames")
    require(int.from_bytes(f.db.read_bytes()[60:64], "big", signed=True) != version, "version already checkpointed")


def manifest(root):
    files = {}
    for path in [root, *root.rglob("*")]:
        content = None
        if path.is_symlink():
            content = os.readlink(path)
        elif path.is_file():
            content = hashlib.sha256(path.read_bytes()).digest()
        files[path.relative_to(root)] = path.lstat().st_mode, content
    return files


class Schema(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        work = tempfile.TemporaryDirectory(dir="/tmp", prefix="schema-")
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def fixture(self, client="blood"):
        return Fixture(tempfile.mkdtemp(dir=self.work), client, self.work / "pause.so")

    def verify(self, f, expected):
        version, layout, rows = registry(f)
        self.assertEqual(version, expected[0])
        self.assertEqual(layout, expected[1])
        self.assertEqual(rows.keys(), expected[2].keys())
        for table, records in rows.items():
            self.assertTrue(records == expected[2][table], f"changed rows in {table}")

    def test_restore_and_upgrade(self):
        for client in CLIENTS:
            for version in range(1, 6):
                with self.subTest(client=client, version=version):
                    f = self.fixture(client)
                    if version > 1:
                        f.call("pool", "set-sync", "both", who=None)
                    claim = f.call("book", "upgrade")
                    f.call("resume")
                    expected = reconstruct(f, version)
                    prior = registry(f)
                    self.assertEqual(prior[0], version)
                    if version == 1:
                        f.call("maintenance", who=None, code=2, error="schema_version")
                    self.assertTrue(f.call("doctor", "--sandbox")["healthy"])
                    if version == 1 and client == "inn":
                        f.call("room", code=1, error="sqlite_error")
                    elif version == 1 and client == "cinch":
                        f.call("room", code=3, error="session_changed")
                    else:
                        room = f.call("room")
                        self.assertEqual(room["path"], claim["path"])
                        self.assertEqual(room["base"], "main")
                    self.verify(f, prior)

                    # All workers are stopped. Back up the entire private home,
                    # including Git, markers, session files and database sidecars.
                    f.sql("PRAGMA user_version=0")
                    wal_version(f, version)
                    sessions = list(f.db.parent.glob("session-*.db"))
                    self.assertTrue(sessions)
                    for path in (f.root, f.db, f.marker, *sessions):
                        self.assertFalse(path.stat().st_mode & 0o077, "non-private fixture")
                    self.assertTrue(f.marker.is_file())
                    original = manifest(f.root)
                    backup = f.root.with_suffix(".backup")
                    shutil.copytree(f.root, backup, symlinks=True)
                    self.assertTrue(manifest(backup) == original)
                    for verb, previous in (("status", "original"), ("doctor", "upgraded")):
                        f.root.rename(f.root.with_suffix("." + previous))
                        shutil.copytree(backup, f.root, symlinks=True)
                        self.assertTrue(manifest(f.root) == original, "incomplete restore")
                        self.verify(f, prior)
                        data = f.call(verb, who=None, through_git=True)
                        if verb == "status":
                            self.assertEqual(data[0]["status"], "claimed")
                        else:
                            self.assertTrue(data["healthy"])
                        self.verify(f, expected)
                        self.assertEqual(f.call("resume")["reservation_id"], claim["reservation_id"])
                        self.assertEqual(f.call("leave")["status"], "free")

    def test_unbound_lease(self):
        for client in CLIENTS:
            for version in range(1, 6):
                with self.subTest(client=client, version=version):
                    f = self.fixture(client)
                    claim = f.call("book", "upgrade")
                    expected = reconstruct(f, version, bound=False)
                    f.call("room", code=3, error="no_session")
                    self.assertEqual(f.sql("PRAGMA user_version"), [(version,)])
                    f.call("pool", who=None)
                    self.verify(f, expected)
                    f.call("leave", code=3, error="no_session")
                    f.call("book", "upgrade", code=3, error="session_changed")
                    self.assertEqual(f.sql("SELECT reservation_id FROM leases"), [(claim["reservation_id"],)])

    def test_import_history(self):
        for client in CLIENTS:
            with self.subTest(client=client):
                f = self.fixture(client)
                args, payload = pools.Pools().legacy(f)
                f.call(*args, "--legacy-stopped", who=None)
                expected = reconstruct(f, 3)
                self.assertEqual(len(expected[2]["imports"]), 1)
                self.assertEqual(f.sql("SELECT count(*) FROM events WHERE source_json IS NOT NULL"),
                                 [(len(payload["history"]),)])
                f.call("history", "--repo", "legacy", who=None)
                self.verify(f, expected)

    def test_blocked_return(self):
        for client in CLIENTS:
            with self.subTest(client=client):
                f = self.fixture(client)
                f.call("book", "upgrade")
                draft = f.room / "notes"
                draft.write_text("pending")
                f.call("leave", code=4, error="release_blocked")
                expected = reconstruct(f, 4)
                sp.run(["git", client, "--pool", f.pool, "instructions"], cwd=f.root, env=f.env,
                       capture_output=True, check=True, timeout=15)
                self.verify(f, expected)
                self.assertEqual(draft.read_text(), "pending")
                draft.unlink()
                self.assertEqual(f.call("retry")["status"], "free")

    def test_pool_commands(self):
        for client in CLIENTS:
            for operation in ("set-sync", "import", "register", "expand"):
                with self.subTest(client=client, operation=operation):
                    f = self.fixture(client)
                    reconstruct(f, 2, bound=False)
                    prior = registry(f)
                    if operation == "set-sync":
                        f.call("maintenance", who=None)
                        f.call("pool", "set-sync", "none", who=None)
                        f.call("pool", "set-sync", "both", "--dry-run", who=None)
                        self.verify(f, prior)
                        f.call("pool", "set-sync", "both", who=None)
                        self.assertEqual(f.sql("SELECT sync_mode FROM repositories"), [("both",)])
                    elif operation == "import":
                        args, _ = pools.Pools().legacy(f)
                        f.call(*args, who=None)
                        self.verify(f, prior)
                        f.call(*args, "--legacy-stopped", who=None)
                        self.assertEqual(f.sql("SELECT count(*) FROM imports"), [(1,)])
                    elif operation == "register":
                        external = f.root / "desk"
                        f.git("clone", "--no-local", f.root / "server.git", external)
                        f.call("pool", "register", external, "--name", "desk", "--repo", "server", who=None)
                        self.assertEqual(f.sql("SELECT path FROM checkouts WHERE name='desk'"), [(str(external),)])
                    else:
                        f.call("pool", "expand", "to", "2", who=None)
                        self.assertEqual(f.sql("SELECT count(*) FROM checkouts"), [(2,)])
                    self.assertEqual(registry(f)[0], 5)

    def compile_hook(self):
        sp.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-Wall", "-Werror",
                BASE / "tests/pause.c", "-o", self.work / "pause.so", "-ldl", "-lsqlite3"], check=True)

    def test_refused_booking_still_upgrades(self):
        for client in CLIENTS:
            with self.subTest(client=client):
                f = self.fixture(client)
                f.call("book", "upgrade")
                expected = reconstruct(f, 2)
                f.call("book", "other", code=3, error="session_conflict")
                self.verify(f, expected)

    def test_interruption(self):
        self.compile_hook()
        for sql, before in (("ALTER TABLE repositories DROP COLUMN previous_mode", False),
                            ("PRAGMA user_version=5", False), ("COMMIT", True), ("COMMIT", False)):
            with self.subTest(sql=sql, before=before):
                f = self.fixture()
                claim = f.call("book", "upgrade")
                expected = reconstruct(f, 4 if sql.startswith("ALTER") else 1)
                prior = registry(f)
                f.env["STOP_SQL"] = sql
                f.interrupt(f.args("resume"), 1, before)
                self.verify(f, expected if sql == "COMMIT" and not before else prior)
                self.assertEqual(f.call("resume")["reservation_id"], claim["reservation_id"])
                self.assertEqual(registry(f)[0], 5)
                self.assertEqual(f.call("leave")["status"], "free")

    def test_recheck_under_writer(self):
        self.compile_hook()
        for concurrent in ("upgrade", "unknown"):
            with self.subTest(concurrent=concurrent):
                f = self.fixture()
                f.call("book", "upgrade")
                expected = reconstruct(f, 4)
                env = f.env | dict(LD_PRELOAD=str(f.hook), STOP_REGISTRY=str(f.db),
                                   STOP_SQL="BEGIN IMMEDIATE", STOP_NUMBER="1", STOP_BEFORE="1")
                with sp.Popen(f.args("status", who=None), cwd=f.root, env=env,
                              stdout=sp.PIPE, stderr=sp.PIPE) as first:
                    try:
                        def paused():
                            event = os.waitid(os.P_PID, first.pid, os.WSTOPPED | os.WEXITED | os.WNOHANG)
                            if event:
                                self.assertEqual(event.si_code, os.CLD_STOPPED)
                            return event
                        wait_until(paused)
                        if concurrent == "upgrade":
                            f.call("history", who=None)
                        else:
                            f.sql("PRAGMA user_version=6")
                            expected = registry(f)
                        # pause.c stops again when BEGIN succeeds.
                        first.send_signal(signal.SIGCONT)
                        wait_until(paused)
                        first.send_signal(signal.SIGCONT)
                        out, err = first.communicate(timeout=10)
                    finally:
                        if first.poll() is None:
                            first.kill()
                self.assertEqual(first.returncode, 0 if concurrent == "upgrade" else 3)
                data = f.decode(first.returncode, out, err)
                if concurrent == "unknown":
                    self.assertEqual(data["error"]["code"], "invalid_pool")
                self.verify(f, expected)

    def test_atomic_policy_upgrade(self):
        self.compile_hook()
        for before in (True, False):
            with self.subTest(before=before):
                f = self.fixture()
                reconstruct(f, 2, bound=False)
                prior = registry(f)
                f.interrupt(f.args("pool", "set-sync", "both", who=None), 1, before)
                if before:
                    self.verify(f, prior)
                else:
                    self.assertEqual(registry(f)[0], 5)
                    self.assertEqual(f.sql("SELECT sync_mode FROM repositories"), [("both",)])
                f.call("pool", "set-sync", "both", who=None)
                self.assertEqual(registry(f)[0], 5)

    def test_unknown_version(self):
        for client, code, error in (("inn", 2, "schema_version"), ("cinch", 2, "pool_not_found"),
                                    ("blood", 3, "invalid_pool")):
            for version in (0, 6, -1):
                for wal in (False, True):
                    with self.subTest(client=client, version=version, wal=wal):
                        f = self.fixture(client)
                        f.call("book", "upgrade")
                        expected = (version, *registry(f)[1:])
                        if wal:
                            wal_version(f, version)
                        else:
                            f.sql(f"PRAGMA user_version={version}")
                        prior = manifest(f.pool)
                        f.call("status", who=None, code=code, error=error)
                        # Git Inn can checkpoint on refusal, changing physical files.
                        if client != "inn" or not wal:
                            self.assertTrue(manifest(f.pool) == prior, "unsupported registry was modified")
                        self.verify(f, expected)

    def test_invalid_layout(self):
        for change in (
                "PRAGMA user_version=5",
                "DROP INDEX events_checkout",
                "ALTER TABLE sessions DROP COLUMN root",
                "ALTER TABLE settings DROP COLUMN time_zone",
                "CREATE TRIGGER unexpected AFTER UPDATE ON repositories BEGIN DELETE FROM events; END",
                "UPDATE settings SET root='/wrong'"):
            with self.subTest(change=change):
                f = self.fixture()
                f.call("book", "upgrade")
                reconstruct(f, 4)
                with closing(sqlite3.connect(f.db)) as db, db:
                    db.execute(change)
                prior = registry(f)
                f.call("history", who=None, code=3, error="invalid_pool")
                self.verify(f, prior)


if __name__ == "__main__":
    unittest.main()
