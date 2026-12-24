"""Capture committed recovery steps and check them with Blood after make build."""

from dataclasses import dataclass, replace
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
from time import monotonic_ns

from compare import BASE, Fixture, require

sys.path.insert(0, str(BASE / "scripts"))
from blood_query import blood
from check_tests import require_complete


@dataclass(frozen=True)
class Step:
    start: int
    end: int
    answer: str
    rid: str | None
    owner: int = 1


def capture(x):
    steps = []

    def lease(expected):
        [(state, owner, checkout, rid)] = x.sql("SELECT state,owner,checkout,reservation_id FROM leases")
        require((state, owner, checkout) == (expected, "alice", "repo-0")
                and re.fullmatch("[a-f0-9]{32}", rid), "unexpected committed lease")
        return rid

    def start(returning=False):
        words = x.args("leave") if returning else x.args("book", "alice")
        state = "releasing" if returning else "claiming"
        begin = monotonic_ns()
        x.interrupt(words, 1, before=False)
        steps.append(Step(begin, monotonic_ns(), "StartReturn" if returning else "Start", lease(state)))

        begin = monotonic_ns()
        x.call("room", code=4, error="session_pending")
        rid = lease(state)  # The pending error alone has no ID or phase.
        steps.append(Step(begin, monotonic_ns(), "PendingReturn" if returning else "PendingClaim", rid))

        begin = monotonic_ns()
        x.call("book", "bob", who="bob", code=3, error="no_checkout")
        steps.append(Step(begin, monotonic_ns(), "NoCheckout", None, 2))

    def claimed(command, *args):
        begin = monotonic_ns()
        result = x.call(command, *args)
        end = monotonic_ns()
        require((result["owner"], result["state"], result["path"]) == ("alice", "claimed", str(x.room))
                and result["reservation_id"] == lease("claimed"), "claim disagrees with lease")
        steps.append(Step(begin, end, "Finish" if command == "retry" else "Replay", result["reservation_id"]))

    start()
    claimed("retry")
    claimed("book", "alice")
    start(returning=True)
    begin = monotonic_ns()
    result = x.call("retry")
    end = monotonic_ns()
    require(result["status"] == "free" and result["checkout"] == "repo-0"
            and not x.sql("SELECT 1 FROM leases"), "return did not free room")
    [(rid,)] = x.sql("SELECT reservation_id FROM events WHERE kind='released'")
    steps.append(Step(begin, end, "Returned", rid))

    start()
    # Reserve an interval for a hypothetical delayed result, outside the real trace.
    stale = Step(monotonic_ns(), monotonic_ns(), "StaleClaim", steps[0].rid)
    claimed("retry")
    claimed("book", "alice")
    return steps, stale


def generate(steps, stale):
    ids = {}

    def test(name, history, reject=False):
        check = "assert rejects_recovery" if reject else "accepts_recovery"
        lines = [f'test "rebooking {name}" {{', f"    {check}(["]
        for s in history:
            identity = 0 if s.rid is None else ids.setdefault(s.rid, len(ids) + 1)
            room = 0 if s.answer == "NoCheckout" else 1
            answer = f".{s.answer}"
            if s.answer == "StaleClaim":
                answer = f"delayed_result({identity}, {ids[steps[rebook].rid]})"
            lines.append(f"        recovery({s.owner}, {s.start}u64, {s.end}u64, {answer}, {identity}, {room}),")
        return "\n".join([*lines, "    ], false)", "}", ""])

    # End each faulty history at the changed observation so later calls
    # cannot mask an accepted bad step by failing for a different reason.
    answers = [s.answer for s in steps]
    leave = answers.index("StartReturn")
    rebook = answers.index("Start", leave)
    finish = answers.index("Finish", rebook)
    prefix = steps[:finish]
    require(prefix[-1].answer == "NoCheckout" and steps[-1].answer == "Replay", "wrong control targets")
    yield "namespace inn\n"
    yield test("observed recovery", steps)
    yield test("injected stale rejection", [*prefix, stale, *steps[finish:]])
    yield test("reject old success", [*prefix, replace(stale, answer="Finish")], True)
    yield test("reject changed replay", [*steps[:-1], replace(steps[-1], rid=steps[0].rid)], True)
    yield test("reject double win", [*prefix[:-1], replace(prefix[-1], answer="Start", rid="third")], True)
    yield test("reject reused identity", [*steps[:rebook], replace(steps[rebook], rid=steps[0].rid)], True)
    yield test("reject pending before start", [steps[answers.index("PendingClaim")]], True)
    yield test("reject pending before return", [*steps[:leave], steps[answers.index("PendingReturn")]], True)


def main():
    with tempfile.TemporaryDirectory(dir="/tmp") as work:
        root = Path(work)
        hook = root / "pause.so"
        sp.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-Wall", "-Werror",
                BASE / "tests/pause.c", "-o", hook, "-ldl", "-lsqlite3"], check=True)
        steps, stale = capture(Fixture(tempfile.mkdtemp(dir=root), "blood", hook))
        shutil.copy(BASE / "workspace.blood", root)
        for directory in ("src", "pkg/verify"):
            shutil.copytree(BASE / directory, root / directory)
        (root / "src/capture_tests.blood").write_text("\n".join(generate(steps, stale)))
        run = blood(root, "test", "inn", "-k", "rebooking")
        require(len(steps) == 14, "expected 14 recovery steps")
        require_complete(run, {"inn.rebooking " + name for name in (
            "observed recovery", "injected stale rejection", "reject old success",
            "reject changed replay", "reject double win", "reject reused identity",
            "reject pending before start", "reject pending before return",
            "uses one pool for two competing rooms")})
        print(f"Blood rebooking: {len(steps)} observed steps, injected stale rejection, six negative controls, "
              "two-room check passed")


if __name__ == "__main__":
    main()
