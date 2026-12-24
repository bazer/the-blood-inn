#!/usr/bin/env python3
"""Compare maintenance in independent disposable clones, always through Git."""
from contextlib import closing
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import signal
import sqlite3
import subprocess as sp
import sys
import tempfile
import time

from compare import BASE, Fixture, require, wait_until


def snapshot(pool):
    return {f.relative_to(pool): (f.read_bytes(), f.stat().st_mtime_ns)
            for f in pool.rglob("*") if f.is_file()}


def approve(f, answers):
    master, slave = pty.openpty()
    args = ["git", f.client, "--pool", f.pool, "maintenance", "remove"]
    with sp.Popen(args, cwd=f.root, env=f.env, stdin=slave, stdout=slave, stderr=slave) as child:
        try:
            output = b""
            for prompt, answer in answers:
                deadline = time.monotonic() + 10
                while prompt not in output:
                    require(time.monotonic() < deadline and child.poll() is None, "missing prompt")
                    if select.select([master], [], [], .1)[0]:
                        output += os.read(master, 8192)
                if callable(answer):
                    answer = answer()
                os.write(master, answer + b"\n")
            require(child.wait(timeout=10) == 0, "approval process failed")
            while select.select([master], [], [], 0)[0]:
                output += os.read(master, 8192)
            return output
        finally:
            if child.poll() is None:
                child.kill()
            os.close(slave)
            os.close(master)


def scenario(client):
    with tempfile.TemporaryDirectory(prefix="blood-maintenance-", dir="/tmp") as root:
        f = Fixture(root, client, None)

        def invoke(*args, **kw):
            return f.call(*args, who=None, through_git=True, **kw)

        def remove(*args, **kw):
            return invoke("maintenance", "remove", *args, **kw)

        tip = f.git("rev-parse", "HEAD")
        ref = "refs/heads/topic/saved"
        item = ("repo-0", ref, tip)
        f.git("branch", "topic/saved")
        f.git("config", "branch.topic/saved.description", "keep")
        f.git("pack-refs", "--all")
        require(invoke("maintenance")["rooms"][0]["git"]["reason"] == "upstream_unverified", "local only")
        invoke("pool", "set-sync", "on-book")
        before = snapshot(f.pool)
        preview = invoke("maintenance", "--repo", "server")
        require(preview["rooms"][0]["git"]["branches"][-1] == {
            "ref": ref, "tip": tip, "candidate": True, "reason": "fully_merged"}, "missing candidate")
        plan = remove(*item, "--dry-run")
        require(plan["planned"][0]["tip"] == tip, "incorrect tip")
        require(before == snapshot(f.pool), "dry run changed files")
        for extra in [item, ("repo-1", ref, tip[:6]), ("repo-1", ref, tip.upper()),
                      ("repo-1", "refs/heads/bad\ncommit", tip), ("--dry-run",)]:
            remove("--apply", *item, *extra, code=2, error="usage")
        remove(*item, code=2, error="usage")
        remove("repo-0", "topic/saved", code=2, error="usage")

        def skip(reason):
            report = remove("--apply", *item)
            require(report["skipped"][0]["reason"] == reason, f"expected {reason}")
            require(f.git("rev-parse", ref) == tip, "protected ref changed")

        with f.marker.open("rb") as file:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            skip("busy")
        with closing(sqlite3.connect(f.marker)) as db:
            db.execute("BEGIN IMMEDIATE")
            skip("busy")
        f.git("symbolic-ref", "ORIG_HEAD", ref)
        skip("symbolic")
        f.git("symbolic-ref", "--delete", "ORIG_HEAD")
        if client == "blood":
            for suffix in ("-wal", "-journal"):
                sidecar = Path(str(f.marker) + suffix)
                sidecar.write_bytes(b"unfinished transaction")
                sidecar.chmod(0o600)
                before = snapshot(f.pool)
                require(not invoke("maintenance")["rooms"][0]["git"]["branches"], "interrupted marker")
                skip("unavailable")
                require(snapshot(f.pool) == before, "sidecar changed")
                sidecar.unlink()
            f.git("config", "filter.test.clean", "cat")
            skip("unavailable_or_changed")
            f.git("config", "--unset", "filter.test.clean")
            f.git("remote", "set-url", "origin", "https://SECRET@example.invalid/path")
            skip("remote_changed")
            require("SECRET" not in json.dumps(invoke("maintenance")), "remote leaked")
            f.git("remote", "set-url", "origin", str(f.root / "server.git"))
        dirty = f.room / "dirty"
        dirty.write_text("unsaved")
        skip("dirty_checkout")
        dirty.unlink()
        f.call("book", "SECRET", through_git=True)
        skip("reserved")
        reserved = invoke("maintenance")
        require("SECRET" not in json.dumps(reserved), "private task in preview")
        f.call("leave", through_git=True)

        pick = (b"Select branches by number", b"1")
        confirm = b"Remove this local branch and its reflog?"
        require(b"Cancelled" in approve(f, [pick, (confirm, b"")]), "missing cancellation")
        require(b"Cancelled" in approve(f, [(pick[0], b"1 1")]), "duplicate accepted")

        def move_tip():
            f.git("switch", "-q", "topic/saved")
            f.git("commit", "--allow-empty", "-qm", "changed")
            f.git("switch", "-q", "main")
            return b"yes"

        require(b"tip_changed" in approve(f, [pick, (confirm, move_tip)]), "late change")
        moved = f.git("rev-parse", ref)
        require(moved != tip, "lost private commit")
        unmerged = remove("--apply", "repo-0", ref, moved)
        require(unmerged["skipped"][0]["reason"] == "unmerged", "unmerged deletion")
        f.git("branch", "preserved", moved)
        f.git("update-ref", ref, tip, moved)
        f.git("branch", "second")
        hook = f.room / ".git/hooks/reference-transaction"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        report = remove("--apply", *item, "repo-0", "refs/heads/main", tip, "missing", ref, tip)
        require(report["removed"][0]["ref"] == ref, "missing removal")
        require([i["reason"] for i in report["skipped"]] == ["base", "checkout_not_found"], "wrong skips")
        require(f.git("config", "--get", "branch.topic/saved.description") == "keep", "branch config")
        require(not (f.room / ".git/logs" / ref).exists(), "reflog remains")
        require(b"Removed second" in approve(f, [pick, (confirm, b"y")]), "interactive approval")
        require(f.git("rev-parse", "HEAD") == tip and f.git("rev-parse", "preserved") == moved, "wrong deletion")
        return preview, plan, report


def prepared_transaction():
    # Three data_version reads bracket the gate and the initial Git checks.
    # Each yields one row plus SQLITE_DONE. The fourth starts after prepare.
    with tempfile.TemporaryDirectory(prefix="blood-prepare-", dir="/tmp") as root:
        hook = Path(root) / "pause.so"
        sp.run(["cc", "-shared", "-fPIC", BASE / "tests/pause.c", "-o", hook,
                "-ldl", "-lsqlite3"], check=True, cwd=root,
               env={"PATH": "/usr/bin:/bin", "HOME": root})
        f = Fixture(root, "blood", hook)
        f.call("pool", "set-sync", "on-book", who=None, through_git=True)
        f.git("branch", "topic")
        tip = f.git("rev-parse", "HEAD")
        args = f.args("maintenance", "remove", "--apply", "repo-0", "refs/heads/topic", tip, who=None)
        env = f.env | dict(LD_PRELOAD=str(hook), STOP_REGISTRY=str(f.db),
                           STOP_NUMBER="7", STOP_BEFORE="1", STOP_SQL="PRAGMA data_version")
        for kill in (True, False):
            with sp.Popen(args, cwd=root, env=env, stdout=sp.PIPE, stderr=sp.PIPE) as child:
                try:
                    wait_until(lambda: os.waitid(os.P_PID, child.pid, os.WSTOPPED | os.WEXITED |
                                                 os.WNOHANG | os.WNOWAIT))
                    lock = f.room / ".git/refs/heads/topic.lock"
                    require(lock.is_file(), "transaction was not prepared")
                    with closing(sqlite3.connect(f.marker, timeout=0)) as gate:
                        try:
                            gate.execute("BEGIN IMMEDIATE")
                        except sqlite3.OperationalError as error:
                            require("locked" in str(error), "unexpected SQLite error")
                        else:
                            raise AssertionError("room gate open during prepare")
                    if kill:
                        child.kill()
                        require(child.communicate(timeout=10) == (b"", b""), "unexpected reply")
                    else:
                        with closing(sqlite3.connect(f.db)) as db:
                            db.execute("UPDATE settings SET time_zone='Europe/Stockholm'")
                            db.commit()
                        child.send_signal(signal.SIGCONT)
                        out, err = child.communicate(timeout=10)
                        require(child.returncode == 4 and err == b"", "unexpected failure stream")
                        require(json.loads(out)["failed"][0]["reason"] == "failed", "late registry change")
                    wait_until(lambda: not lock.exists())
                    require(f.git("rev-parse", "topic") == tip, "interrupted transaction lost branch")
                finally:
                    if child.poll() is None:
                        child.kill()


def installation():
    with tempfile.TemporaryDirectory(prefix="blood-prefix-", dir="/tmp") as home:
        prefix = Path(home) / "my tools"
        env = dict(PATH=f"{prefix}/bin:/usr/bin:/bin", HOME=home, BLOOD_INN_TEST_ROOT=home,
                   GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")
        tool = BASE / "scripts/install.sh"
        (prefix / "bin").mkdir(parents=True)
        for other in ("git-inn", "git-cinch"):
            (prefix / "bin" / other).write_text("keep")

        def run(*argv, code=0):
            proc = sp.run(argv, env=env, cwd=home, text=True, capture_output=True, timeout=15)
            require(proc.returncode == code, f"unexpected exit from {argv[0]}")
            return proc.stderr if code else proc.stdout

        run(tool, "install", prefix)
        require("git-blood" in run("git", "blood", "--version", "--details"), "version")
        require("maintenance remove ROOM REF TIP" in run("git", "blood", "help", "commands"), "catalog")
        for command in ["book", "room", "leave", "resume", "retry", "status", "history", "doctor",
                        "pool", "pool create", "pool register", "pool expand", "pool set-sync", "pool import",
                        "maintenance", "maintenance remove", "instructions"]:
            page = run("git", "blood", "help", *command.split())
            require(page.startswith("git blood " + command), "help heading")
            require(page == run("git", "blood", *command.split(), "-h"), "help alias")
        require("git blood book" in run("git", "blood", "boook", code=2), "suggestion")
        require("SECRET" not in run("git", "blood", "help", "SECRET", code=2), "diagnostic leak")
        directory = prefix / "share/git-blood/completions"
        script = """
        source "$1/git-blood.bash"
        COMP_WORDS=(git blood room --pa); COMP_CWORD=3; _git_blood; echo "${COMPREPLY[@]}"
        COMP_WORDS=(git-blood --pool abc pool set-sync on); COMP_CWORD=5; _git_blood; echo "${COMPREPLY[@]}"
        """
        require(run("bash", "-c", script, "_", directory) == "--path\non-book\n", "completion")
        run(tool, "uninstall", prefix)
        require(not (prefix / "bin/git-blood").exists() and not directory.exists(), "uninstall")
        for other in ("git-inn", "git-cinch"):
            require((prefix / "bin" / other).read_text() == "keep", "other client changed")


if __name__ == "__main__":
    installation()
    prepared_transaction()
    sample = scenario("blood")
    for reference in sys.argv[1:]:
        require(reference in ("inn", "cinch"), "unknown reference")
        require(scenario(reference) == sample, f"{reference}: unexpected maintenance difference")
    print("ok: maintenance, approval, help, installation and completion")
