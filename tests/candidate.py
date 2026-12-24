"""Install the actual archive beside both pinned clients, exercise Git and roll back."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess as sp
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from candidate import ARCHIVE, DIST, NAME, VERSION, files, package


def snapshot(prefix):
    return {f.relative_to(prefix): (stat.S_IMODE(f.stat().st_mode), hashlib.sha256(f.read_bytes()).digest())
            for f in prefix.rglob("*") if f.is_file()}


class Candidate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp", prefix="candidate test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.prefix = self.root / "private tools"
        self.path = self.prefix / "bin"
        self.path.mkdir(parents=True)
        self.env = dict(PATH=f"{self.path}:/usr/bin:/bin", GIT_EXEC_PATH=str(self.path),
                        HOME=str(self.root), BLOOD_INN_TEST_ROOT=str(self.root),
                        GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file", LC_ALL="C")
        self.install = self.root / NAME / "scripts/install.sh"

    def call(self, *args, success=True):
        proc = sp.run(args, cwd=self.root, env=self.env, umask=0o077, capture_output=True,
                      text=True, timeout=30)
        self.assertEqual(proc.returncode == 0, success, str(args[0]))
        return proc.stdout.strip()

    def test_archive(self):
        package(self.root)
        self.assertTrue((DIST / ARCHIVE).read_bytes() == (self.root / ARCHIVE).read_bytes())
        self.assertEqual((self.root / "SHA256SUMS").read_text(), (DIST / "SHA256SUMS").read_text())
        self.call("sha256sum", "--strict", "-c", "SHA256SUMS")
        with (self.root / ARCHIVE).open("ab") as out:
            out.write(b"altered")
        self.call("sha256sum", "--strict", "-c", "SHA256SUMS", success=False)

    def test_side_by_side(self):
        expected = files()
        with tarfile.open(DIST / ARCHIVE) as archive:
            members = archive.getmembers()
            self.assertEqual([x.name for x in members], sorted(f"{NAME}/{k}" for k in expected))
            for member in members:
                key = member.name[len(NAME)+1:]
                self.assertTrue(member.isfile())
                self.assertEqual((member.uid, member.gid, member.mtime), (0, 0, 0))
                self.assertTrue(archive.extractfile(member).read() == expected[key].read_bytes())
        self.call("tar", "-xzf", DIST / ARCHIVE)
        for name in ("inn", "cinch"):
            shutil.copy2(ROOT / ".tools" / f"git-{name}", self.path)
        (self.path / "blood").write_text("compiler placeholder")
        (self.root / ".gitconfig").write_text("[alias]\n  co = checkout\n")
        before = snapshot(self.prefix)
        self.call(self.install, "install", self.prefix)
        staged = snapshot(self.prefix)
        self.assertEqual(self.call("git", "blood", "--version"), f"git-blood {VERSION}")
        # Git handles "git blood --help" itself via its manual viewer.
        help_text = self.call("git", "blood", "help")
        self.assertTrue(help_text.startswith(f"The Blood Inn {VERSION} "))
        self.assertEqual(self.call(self.path / "git-blood", "--help"), help_text)
        self.assertEqual(staged[Path("bin/git-blood")][0], 0o755)
        self.assertEqual(len(staged) - len(before), 5)
        self.call("git", "init", "-q", "-b", "main", "seed")
        self.call("git", "-C", "seed", "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
                  "commit", "-qm", "seed", "--allow-empty")
        remote = self.root / "server.git"
        self.call("git", "clone", "-q", "--bare", "--no-local", "seed", remote)
        for name in ("inn", "cinch", "blood"):
            pool = self.root / f"{name}-pool"

            def client(*args):
                return json.loads(self.call("git", name, "--pool", pool, *args, "--json"))

            client("pool", "create", remote, "1", "--sync", "none")
            claimed = client("book", "candidate", "--session", "worker")
            self.assertEqual(claimed["path"], str(pool / "repo-0"))
            self.assertTrue(client("book", "candidate", "--session", "worker") == claimed)
            self.assertEqual(client("leave", "--session", "worker")["status"], "free")
        self.call(self.install, "uninstall", self.prefix)
        self.assertEqual(snapshot(self.prefix), before)
        self.call("git", "blood", "--version", success=False)
        self.assertEqual(self.call("git", "config", "--get", "alias.co"), "checkout")
        self.assertEqual(self.call("git", "inn", "--version"), "git-inn 0.8.0")
        self.assertEqual(self.call("git", "cinch", "--version"), "git-cinch 0.1.0")
        self.call(self.install, "install", self.prefix)
        self.assertEqual(snapshot(self.prefix), staged)


if __name__ == "__main__":
    unittest.main()
