"""Run named negative controls against private copies of the real domain code."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BLOOD = shutil.which(os.environ.get("BLOOD", str(ROOT / ".tools/blood/blood")))
DOMAIN = (ROOT / "src/domain.blood").read_text()


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected one mutation site for {old!r}")
    return text.replace(old, new)


def check(work, label, source, count, failures=(), diagnostic=None, filters=()):
    (work / "src/domain.blood").write_text(source)
    args = [BLOOD, "test", "inn", "--engine", "vm"]
    for test in filters:
        args.extend(["-k", test])
    result = subprocess.run(args, cwd=work,
                            env=dict(os.environ, BLOOD_NO_VERDICT_CACHE="1"),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    log = result.stdout
    if diagnostic:
        ok = (result.returncode == 2 and diagnostic in log and
              "inn.wire_index" in log and "src/codec_tests.blood" in log)
    else:
        summary = (f"picked={count} executed={count} passed={count - len(failures)} "
                   f"failed={len(failures)} skipped=0 refused=0")
        ok = result.returncode == int(bool(failures)) and summary in log
        for test, detail in failures:
            ok &= bool(re.search(rf"^inn\.{test} .*\n  fail cases=1: .*{re.escape(detail)}", log, re.M))
    if not ok:
        raise SystemExit(f"{label}: unexpected result ({result.returncode})\n{log}")
    detail = diagnostic or ", ".join(f"{name} ({why})" for name, why in failures) or "pass"
    print(f"{label}: {detail}", flush=True)


def codec(work):
    shutil.copy(ROOT / "src/codec_tests.blood", work / "src")
    check(work, "original codec", DOMAIN, 3)
    collision = replace_once(DOMAIN, '.Claiming | .BlockedClaim => "claim"', '.Claiming => "claim"')
    collision = replace_once(collision, '.Releasing | .BlockedRelease => "release"',
                             '.Releasing | .BlockedClaim | .BlockedRelease => "release"')
    wrong = [("codec_encoding", '"release" != "claim"'), ("codec_decoding", "assertion_failed")]
    check(work, "BlockedClaim aliases BlockedRelease", collision, 3,
          wrong + [("codec_roundtrip", "assertion_failed")])

    # The decoder searches the encoder's output. Swapping both directions
    # changes the format while leaving their composition the identity.
    swap = replace_once(DOMAIN, '.Claiming | .BlockedClaim => "claim"',
                        '.Claiming | .BlockedRelease => "claim"')
    swap = replace_once(swap, '.Releasing | .BlockedRelease => "release"',
                        '.Releasing | .BlockedClaim => "release"')
    check(work, "swapped blocked directions (round trip still passes)", swap, 3, wrong)

    # Extend production matches so only the independent inventory is stale.
    extra = replace_once(DOMAIN, "enum Phase { Free,", "enum Phase { Extra, Free,")
    extra = replace_once(extra, '.Free => "free"', '.Free | .Extra => "free"')
    extra = replace_once(extra, '.Free | .Claimed => ""', '.Free | .Extra | .Claimed => ""')
    check(work, "unlisted phase", extra, 3, diagnostic="non_exhaustive_match: no arm matches `Extra`")
    check(work, "restored codec", DOMAIN, 3)


def decisions(work):
    (work / "src/codec_tests.blood").unlink()
    shutil.copy(ROOT / "src/refinement_tests.blood", work / "src")
    shutil.copy(ROOT / "src/two_room_tests.blood", work / "src")
    shutil.copytree(ROOT / "pkg/verify", work / "pkg/verify")
    shutil.copy(ROOT / "workspace.blood", work)
    (work / "src/package.blood").write_text(
        'Package { name: "inn", version: "0.1.0", test_deps: [Dep { name: "verify" }] }\n'
    )
    tests = ("desk_conformance", "desk_refinement")
    check(work, "original decisions", DOMAIN, 4)

    def drift(label, mutant, op, steps):
        failures = [(test, f"{suite} {op} conform.drift / {steps}")
                    for test, suite in zip(tests, ("decisions", "observations"))]
        check(work, label, mutant, 2, failures, filters=tests)

    lost = replace_once(DOMAIN, "if decision.event == Event.Released",
                        "if decision.event == Event.Released || decision.event == Event.ClaimFailed")
    drift("drop the binding on failed claim", lost, "claim-error", "take / claim-error")
    foreign = replace_once(DOMAIN, "room.lease.owner != lease.owner || ", "")
    drift("allow a foreign return", foreign, "foreign-return", "take / foreign-return")

    # The saved binding comparison and act's lease ID guard overlap.
    one = replace_once(DOMAIN, "saved != expected || ", "")
    # All one-room cases still pass, but the other room can present an
    # identical lease. Only the comparison of the qualified bindings stops it.
    check(work, "remove only the binding comparison", one, 4,
          [("two_room_decisions", "accepted completion from the other room")])
    stale = replace_once(one, " || room.lease.id != lease.id", "")
    drift("allow a late claim result", stale, "old-result",
          "take / claim-ok / leave / return-ok / take / old-result")

    # This mutation leaves every projected state unchanged.
    output = replace_once(DOMAIN, "if !identical { return .Conflict }",
                          "if !identical { return .Denied }")
    check(work, "wrong conflict reply", output, 2,
          [("desk_refinement", "observations change-task conform.output / take / change-task")],
          filters=tests)
    # Both plans issue Release. Check the original plan as well as its effect.
    plan = replace_once(DOMAIN, ".Leave => .Return,", ".Leave => .RecoverRelease,")
    check(work, "confuse leave with recovery", plan, 2,
          [("desk_refinement", "observations leave conform.output / take / claim-ok / leave")],
          filters=tests)

    # The shortest path to the second claim uses the original token. Only
    # snapshot exploration tries its completion with the alternative token.
    token = replace_once(DOMAIN, "if !success {", 'if !success || lease.token == "fresh" {')
    check(work, "fail only after token rotation", token, 2,
          [("desk_refinement", "observations claim-ok conform.drift / take / claim-ok / leave / "
            "return-ok / take-fresh / claim-ok")], filters=tests)
    check(work, "restored decisions", DOMAIN, 4)


if __name__ == "__main__":
    if not BLOOD:
        raise SystemExit("Run make setup or set BLOOD to the compiler path")
    BLOOD = str(Path(BLOOD).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "src").mkdir()
        (work / "workspace.blood").write_text('Workspace { members: ["src"] }\n')
        (work / "src/package.blood").write_text('Package { name: "inn", version: "0.1.0" }\n')
        codec(work)
        decisions(work)
