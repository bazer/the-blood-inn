"""Public multi-room commands against independent, private fixtures."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import pty
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import unittest

from compare import BASE, Fixture, normalize


class Pools(unittest.TestCase):
    def fixture(self, client="blood"):
        directory = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(directory.cleanup)
        return Fixture(directory.name, client, Path(directory.name) / "fault.so")

    def call(self, x, *args, cwd=None, pool=True, code=0, env=None):
        words = ["git", x.client, *(["--pool", x.pool] if pool else []), *args, "--json"]
        result = sp.run(words, cwd=cwd or x.root, env=x.env | (env or {}),
                        timeout=25, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stdout if code else result.stderr, "")
        for secret in ("SECRET", "PRIVATE", "old-id", "old-task", "old-owner"):
            self.assertNotIn(secret, result.stdout + result.stderr)
        return json.loads(result.stdout or result.stderr)

    def transcript(self, client):
        x = self.fixture(client)
        source = x.root / "server.git"
        results = []

        def step(*args, **kwargs):
            result = self.call(x, *args, **kwargs)
            results.append(result)
            return result

        step("pool", "expand", "to", "3")
        step("pool", "expand", "to", "2", "--source", source)
        step("pool", "set-sync", "both", "--dry-run")
        step("pool", "set-sync", "both")
        step("pool", "set-sync", "none")
        first = step("book", "fix", "--session", "a")
        step("pool", "create", source, "2", "--repo", "api", "--sync", "none")
        self.assertEqual(step("book", "fix", "--session", "a"), first)
        second = step("book", "fix", "--repo", "api", "--session", "b")
        self.assertNotEqual(first["reservation_id"], second["reservation_id"])
        step("room", "--session", "b")
        self.assertEqual(self.call(x, "book", "fix", "--session", "c", code=2)["error"]["code"], "repo_required")
        self.assertEqual(self.call(x, "pool", "set-sync", "both", "--repo", "api", code=3)["error"]["code"], "repo_busy")
        step("leave", "--session", "b")
        step("leave", "--session", "a")
        external = x.root / "external desk"
        x.git("clone", "--no-local", source, external)
        registration = ["pool", "register", external, "--name", "desk", "--repo", "api"]
        self.assertEqual(step(*registration), step(*registration))
        listing = step("pool")
        nested = x.room / "notes"
        nested.mkdir()
        self.assertEqual(step("pool", cwd=nested, pool=False), listing)
        self.assertEqual(step("pool", cwd=external, pool=False), listing)
        self.assertEqual(step("pool", pool=False, env={"REPO_POOL": "pool"}), listing)
        self.assertEqual(step("pool", "--pool", "pool", pool=False, env={"REPO_POOL": "bad"}), listing)
        return normalize(results, x.root, client)

    def test_reference_transcript(self):
        expected = self.transcript("inn")
        for client in ("cinch", "blood"):
            with self.subTest(client=client):
                self.assertEqual(self.transcript(client), expected)

    def test_terminal_summaries(self):
        def transcript(client):
            x = self.fixture(client)
            replies = []
            for args in (["pool"], ["pool", "expand", "to", "2"],
                         ["pool", "set-sync", "both", "--dry-run"],
                         ["book", "work", "--session", "worker"], ["room", "--session", "worker"],
                         ["resume", "--session", "worker"], ["leave", "--session", "worker"]):
                master, slave = pty.openpty()
                try:
                    result = sp.run(["git", client, "--pool", x.pool, *args], env=x.env, cwd=x.root,
                                    stdout=slave, stderr=sp.PIPE, check=True, timeout=20)
                    self.assertFalse(result.stderr)
                    text = os.read(master, 8192).decode().replace("\r", "")
                    replies.append(text.replace(str(x.root), "ROOT").replace("git " + client, "git CLIENT"))
                finally:
                    os.close(master)
                    os.close(slave)
            return replies
        expected = transcript("inn")
        self.assertEqual(expected, transcript("cinch"))
        self.assertEqual(expected, transcript("blood"))

    def test_growth_health_and_custom_base(self):
        x = self.fixture()
        x.git("branch", "release/one", "main", cwd=x.root / "server.git")
        result = self.call(x, "pool", "create", x.root / "server.git", "--repo", "app",
                           "--base-branch", "release/one", "--remote", "upstream")
        self.assertEqual(result["sync_mode"], "on-book")
        self.call(x, "book", "work", "--repo", "app", "--session", "worker")
        self.assertEqual(self.call(x, "room", "--session", "worker")["base"], "release/one")
        self.call(x, "leave", "--session", "worker")
        error = self.call(x, "pool", "create", x.root / "absent", "--repo", "unavailable", code=4)
        self.assertEqual(error["error"]["code"], "clone_failed")
        x.room.rename(x.root / "moved")
        result = sp.run(["git", "blood", "--pool", x.pool, "pool", "expand", "to", "1",
                         "--repo", "server", "--json"], env=x.env, cwd=x.root, capture_output=True, timeout=12)
        self.assertEqual((result.returncode, result.stderr), (4, b""))
        self.assertEqual(json.loads(result.stdout)["unavailable"], ["repo-0"])

    def test_same_clone_two_pools(self):
        x = self.fixture()
        other = x.root / "other pool"
        clone = x.root / "external"
        x.git("clone", "--no-local", x.root / "server.git", clone)
        self.call(x, "--pool", other, "pool", "create", x.root / "server.git", "--sync", "none", pool=False)
        def register(pool):
            return sp.run(["git", "blood", "--pool", pool, "pool", "register", clone, "--json"],
                          cwd=x.root, env=x.env, timeout=20, capture_output=True)
        with ThreadPoolExecutor(2) as workers:
            replies = list(workers.map(register, [x.pool, other]))
        self.assertEqual(sum(r.returncode == 0 for r in replies), 1)
        winner = (x.pool, other)[replies[0].returncode != 0]
        self.assertEqual(self.call(x, "pool", cwd=clone, pool=False)["root"], str(winner))
        self.assertEqual(len([name for pool in [x.pool, other] for name in
                              self.call(x, "--pool", pool, "pool", pool=False)["repositories"][0]["rooms"]
                              if name["name"] == "external"]), 1)


    def test_parallel_selection_and_replay(self):
        x = self.fixture()
        self.call(x, "pool", "expand", "to", "4")
        (x.room / "work").write_text("dirty")
        with ThreadPoolExecutor(6) as executor:
            results = list(executor.map(lambda worker: self.call(x, "book", "work", "--session", worker),
                                        ["a", "a", "b", "c", "c", "b"]))
        self.assertEqual({r["checkout"] for r in results}, {"repo-1", "repo-2", "repo-3"})
        self.assertEqual(len({r["reservation_id"] for r in results}), 3)
        self.assertEqual(x.sql("SELECT count(*) FROM sessions"), [(3,)])
        self.assertEqual(x.sql("SELECT count(*) FROM events"), [(6,)])
        for worker in "abc":
            self.call(x, "leave", "--session", worker)
        self.assertFalse(x.sql("SELECT * FROM leases"))

    def test_path_source_and_marker_conflicts(self):
        x = self.fixture()
        other = x.root / "other"
        x.git("clone", "--no-local", x.root / "server.git", other)
        self.call(x, "pool", "register", other, "--name", "desk")
        self.call(x, "pool", "register", other, "--name", "duplicate", code=2)
        copied = x.root / "copy"
        shutil.copytree(other, copied)
        self.call(x, "pool", cwd=copied, pool=False, code=2)
        linked = x.root / "linked"
        x.git("worktree", "add", "-b", "w", linked)
        self.call(x, "pool", "register", linked, code=2)
        self.call(x, "pool", "expand", "to", "4", "--source", x.root / "seed", code=2)
        self.call(x, "pool", "create", "http://alice:SECRET@localhost/fake.git", "--repo", "other", code=2)
        x.git("remote", "set-url", "origin", x.root / "seed")
        self.call(x, "pool", "set-sync", "on-book", code=2)
        self.assertEqual(x.sql("SELECT sync_mode FROM repositories"), [("none",)])
        foreign = self.fixture()
        marker = other / ".git/repo-pool-bend.db"
        before = marker.read_bytes()
        self.call(foreign, "pool", "register", other, "--sync", "none", code=2)
        self.assertEqual(marker.read_bytes(), before)

    def instrument(self, x):
        sp.run(["cc", "-Wall", "-Werror", "-fPIC", "-shared", BASE / "tests/pause.c",
                "-o", x.hook, "-ldl", "-lsqlite3"], check=True)

    def test_interrupted_publication(self):
        x = self.fixture()
        self.instrument(x)
        for args in (["expand", "to", "2"], ["register", x.root / "desk"]):
            if args[0] == "register":
                x.git("clone", "--no-local", x.root / "server.git", args[1])
            x.interrupt(x.args("pool", *args, who=None), 2, True)
            self.assertEqual(x.sql("SELECT count(*) FROM pending_rooms"), [(1,)])
            self.call(x, "pool", *args)
            self.assertFalse(x.sql("SELECT * FROM pending_rooms"))
        self.assertEqual(x.sql("SELECT name FROM checkouts ORDER BY name"), [("desk",), ("repo-0",), ("repo-1",)])

    def test_registration_rechecks_the_directory(self):
        x = self.fixture()
        self.instrument(x)
        path = x.root / "external"
        source = x.root / "server.git"
        x.git("clone", "--no-local", source, path)
        args = ["pool", "register", path]
        x.interrupt(x.args(*args, who=None), 1, False)
        path.rename(x.root / "original")
        x.git("clone", "--no-local", source, path)
        self.call(x, *args, code=3)
        self.assertFalse((path / ".git/repo-pool-bend.db").exists())
        self.assertEqual(x.sql("SELECT name FROM checkouts"), [("repo-0",)])
        path.rename(x.root / "replacement")
        (x.root / "original").rename(path)
        self.call(x, *args)

    def legacy(self, x):
        old = x.root / "legacy pool"
        old.mkdir()
        x.git("clone", "--no-local", x.root / "server.git", old / "vMaster-2")
        (old / "vMaster-2/draft").write_text("keep")
        doc = old / "repo-pool.json"
        event = dict(repo="vMaster-2", id="old-id", owner="old-owner", task="old-task",
                     at="2025-01-02T03:04:05.123+01:00", event="claimed", reservation_id="SECRET")
        payload = dict(version=1, leases={}, extra="PRIVATE", history=[
            event, dict(event, event="released", id="two", operation="release"),
            dict(event, id="three", repo="missing")])
        doc.write_text(json.dumps(payload))
        return ["pool", "import", doc, "--root", old, "--repo", "legacy", "--sync", "none"], payload

    def test_import_reference_and_replay(self):
        traces = []
        for client in ("inn", "cinch", "blood"):
            x = self.fixture(client)
            args, payload = self.legacy(x)
            doc = args[2]
            before = self.call(x, *args)
            self.assertEqual(before["sha256"], hashlib.sha256(doc.read_bytes()).hexdigest())
            self.assertFalse(list(doc.parent.rglob("repo-pool-bend.db*")))
            apply = self.call(x, *args, "--legacy-stopped")
            self.assertEqual(apply, dict(before, dry_run=False))
            repeat = self.call(x, *args, "--legacy-stopped")
            self.assertTrue(repeat["already_imported"])
            traces.append([before, apply, repeat])
            rows = x.sql("SELECT source_json,at,reservation_id FROM events ORDER BY sequence")
            self.assertEqual([json.loads(r[0]) for r in rows], payload["history"])
            self.assertEqual(rows[0][1], 1735783445123)
            self.assertEqual(rows[0][2], rows[1][2])
            self.assertNotEqual(rows[0][2], rows[2][2])
            self.assertNotIn("SECRET", [r[2] for r in rows])
            self.assertEqual((doc.parent / "vMaster-2/draft").read_text(), "keep")
        self.assertEqual(traces[0], traces[1])
        self.assertEqual(traces[0], traces[2])

    def test_bad_exports_and_active_reservations(self):
        x = self.fixture()
        args, payload = self.legacy(x)
        doc = args[2]
        stamp = payload["history"][0]["at"]
        lease = dict(token="SECRET", owner="old-owner", task="old-task",
                     state="claimed", claimed_at=stamp, updated_at=stamp)
        for bad in ["{", '{"version":1,"leases":{},"leases":{}}',
                    dict(payload, version=2), dict(payload, history=[42]),
                    dict(payload, history=[payload["history"][0]] * 2),
                    dict(payload, history=[dict(payload["history"][0], repo="../escape")]),
                    dict(payload, history=[dict(payload["history"][0], at="2025-02-31T12:05:00Z")]),
                    dict(payload, leases=dict(a=lease, b=lease))]:
            doc.write_text(bad if isinstance(bad, str) else json.dumps(bad))
            self.call(x, *args, "--legacy-stopped", code=2)
        doc.write_text(json.dumps(dict(payload, leases=dict(desk=lease))))
        self.assertEqual(self.call(x, *args)["reservations"], [dict(room="desk", state="claimed")])
        self.call(x, *args, "--legacy-stopped", code=2)
        self.assertFalse(x.sql("SELECT * FROM imports"))
        self.assertFalse(list(doc.parent.rglob("repo-pool-bend.db*")))
        doc.write_text(json.dumps(payload))
        self.instrument(x)
        x.interrupt(x.args(*args, "--legacy-stopped", who=None), 1, True)
        self.assertFalse(x.sql("SELECT * FROM imports"))
        self.assertFalse(x.sql("SELECT * FROM events"))
        self.call(x, *args, "--legacy-stopped")
        self.assertEqual(len(x.sql("SELECT * FROM events")), 3)


if __name__ == "__main__":
    unittest.main()
