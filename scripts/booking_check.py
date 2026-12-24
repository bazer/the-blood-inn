"""Check the finite helper and the exact saved-binding path in Blood 0.0.22."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BLOOD = shutil.which(os.environ.get("BLOOD", str(ROOT / ".tools/blood/blood")))
TEST = "domain_no_second_search"

# Compare complete compiler-selected items. Never search for a call in raw
# source or discard comments, strings, delimiters or extra statements.
EXPECTED = {
    "inn.Phase": """@derive(Copy, Eq)
pub enum Phase { Free, Claiming, Claimed, Releasing, BlockedClaim, BlockedRelease }""",
    "inn.repeat_booking": """priv fn repeat_booking(allowed: bool, identical: bool, phase: Phase) -> Booking {
    if !allowed || phase == Phase.Free { return .Denied }
    if !identical { return .Conflict }
    if phase == Phase.Claimed { return .Reuse }
    .Recover
}""",
    "inn.domain_no_second_search": """test "domain_no_second_search" {
    for p in [Phase.Free, Phase.Claiming, Phase.Claimed, Phase.Releasing, Phase.BlockedClaim, Phase.BlockedRelease] {
        for allowed in [true, false] {
            for identical in [true, false] {
                assert repeat_booking(allowed, identical, p) != Booking.Search
            }
        }
    }
}""",
    "inn.booking": """pub fn booking(saved: Option<Binding>, room: Room, pool: str, session: str, task: str, matches_repo: bool) -> Booking {
    let .Some(binding) = saved else { return .Search }
    repeat_booking(verified(binding, room, pool, session), matches_repo && task == room.lease.task, room.phase)
}""",
}


def blood(root, *args):
    result = subprocess.run(
        [str(Path(BLOOD).absolute()), "--json", *args], cwd=root,
        env={**os.environ, "BLOOD_NO_VERDICT_CACHE": "1"}, text=True, stdout=subprocess.PIPE,
    )
    if result.returncode:
        raise SystemExit(f"Blood {' '.join(args)} failed\n{result.stdout}")
    report = json.loads(result.stdout)
    if report["ok"] is not True:
        raise SystemExit(result.stdout)
    return report


def check_helper_and_get_caller(root):
    blood(root, "check", "inn")
    items = blood(root, "show", *EXPECTED)["items"]
    if sorted(item["name"] for item in items) != sorted(EXPECTED):
        raise SystemExit("Missing or ambiguous booking symbols")
    for item in items:
        name = item["name"]
        source = "src/domain_tests.blood" if name == f"inn.{TEST}" else "src/domain.blood"
        if item["file"] != source:
            raise SystemExit(f"Unexpected source for {name}")
        if name == "inn.booking":
            caller = item["text"]
        elif item["text"] != "namespace inn;\n" + EXPECTED[name]:
            raise SystemExit(f"Unsupported definition of {name} in {item['file']}")
    run = blood(root, "test", "inn", "-k", TEST)
    if (run["executed"] != 1 or run["passed"] != 1
            or [choice["name"] for choice in run["choices"]] != [f"inn.{TEST}"]):
        raise SystemExit(f"Expected one fresh pass of {TEST}")
    return caller


def supported_caller(caller):
    return caller == "namespace inn;\n" + EXPECTED["inn.booking"]


def main():
    if not BLOOD:
        raise SystemExit("Run make setup or set BLOOD to the compiler executable")
    caller = check_helper_and_get_caller(ROOT)
    print("repeat_booking passed all 24 inputs")
    if not supported_caller(caller):
        raise SystemExit("Unsupported definition of inn.booking")
    print("booking(Some) returns through repeat_booking")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        shutil.copy(ROOT / "workspace.blood", root)
        for folder in ("src", "pkg"):
            shutil.copytree(ROOT / folder, root / folder)
        domain = root / "src/domain.blood"
        original = domain.read_text()
        anchor = "    let .Some(binding) = saved else { return .Search }"
        if original.count(anchor) != 1:
            raise SystemExit("Cannot locate unique mutation site")
        shortcut = '\n    if task == "special-saved-task" { return .Search }'
        domain.write_text(original.replace(anchor, anchor + shortcut))
        mutant = check_helper_and_get_caller(root)
        if mutant != caller.replace(anchor, anchor + shortcut):
            raise SystemExit("Blood did not report the expected shortcut")
        if supported_caller(mutant):
            raise SystemExit("Caller check accepted the shortcut")
        print("Special-task shortcut passed all 24 helper inputs and failed the caller check")


if __name__ == "__main__":
    main()
