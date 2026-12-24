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


def check(work, label, source, count, failures=(), diagnostic=None):
    (work / "src/domain.blood").write_text(source)
    result = subprocess.run([BLOOD, "test", "inn", "--engine", "vm"], cwd=work,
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
    print(f"{label}: {diagnostic or ', '.join(name for name, _ in failures) or 'pass'}", flush=True)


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
