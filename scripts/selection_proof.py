"""Lower the pure selector to one symbolic head step and check its certificate."""

from pathlib import Path
import re
import shutil
import tempfile

from blood_query import BLOOD, ROOT, blood

# A closed grammar for complete compiler items. Slots stand for a finite
# choice of literal fragments. Even harmless edits outside it need review.
TYPES = {
    "Phase": """@derive(Copy, Eq)
pub enum Phase { Free, Claiming, Claimed, Releasing, BlockedClaim, BlockedRelease }""",
    "Lease": """@derive(Eq)
pub struct Lease { id: str, owner: str, token: str, task: str }""",
    "Room": """@derive(Eq)
pub struct Room { phase: Phase, lease: Lease, started: u64, updated: u64 }""",
    "Event": """@derive(Copy, Eq)
pub enum Event {
    None, ClaimStarted, ClaimResumed, ClaimFinished, HeartbeatRecorded,
    ReleaseStarted, Released, ClaimFailed, ReleaseFailed,
}""",
    "Reason": """@derive(Copy, Eq)
pub enum Reason { Ok, InvalidLease, Reserved, NotReady, NotOwner, CannotResume, UnexpectedResult }""",
    "Decision": """@derive(Eq)
pub struct Decision { next: Room, event: Event, reason: Reason }""",
    "Candidate": "pub struct Candidate { name: str, room: Room, ready: bool }",
    "Selection": """@derive(Eq)
pub enum Selection {
    NoCheckout,
    Stopped { reason: Reason },
    Selected { name: str, decision: Decision },
}""",
}
REJECT = """priv fn reject(room: Room, reason: Reason) -> Decision {
    Decision { next: room.clone(), event: .<event>, reason }
}"""
CLAIM = """pub fn start_claim(room: Room, lease: Lease, ready: bool, now: u64) -> Decision {
    if room.phase <op> Phase.Free { return reject(room, .<reason>) }
    if lease.<field>.trim() == "" || lease.<field>.trim() == "" || lease.<field>.trim() == "" || lease.<field>.trim() == "" {
        return reject(room, .<reason>)
    }
    if <guard> { return reject(room, .<reason>) }
    let next = Room { phase: .<phase>, lease: <lease>.clone(), started: <time>, updated: <time> }
    Decision { next, event: .<event>, reason: .<reason> }
}"""
LOOP = """pub fn select_room(candidates: [Candidate], lease: Lease, now: u64) -> Selection {
    for c in candidates {
"""
SELECT = LOOP + """        let decision = start_claim(c.room, lease, c.ready, now)
        match decision.reason {
            .Reserved | .NotReady => <action>,
            .Ok => <action>,
            _ => <action>,
        }
    }
    <exit>
}"""
GRAMMAR = {**TYPES, "reject": REJECT, "start_claim": CLAIM, "select_room": SELECT}
CHOICES = {
    "field": ("id", "owner", "token", "task"),
    "op": ("!=", "=="),
    "guard": ("!ready", "ready"),
    "phase": ("Claiming", "Claimed"),
    "reason": ("Reserved", "InvalidLease", "NotReady", "Ok"),
    "event": ("None", "ClaimStarted", "ClaimFinished"),
    "lease": ("lease", "room.lease"),
    "time": ("now", "room.started", "room.updated"),
    "action": ("continue", "return .Selected { name: c.name.clone(), decision }",
               "return .Stopped { reason: decision.reason }"),
    "exit": (".NoCheckout", ".Stopped(Reason.InvalidLease)"),
}


class Unsupported(ValueError):
    pass


def definitions(root):
    blood(root, "check", "inn")
    names = [f"inn.{name}" for name in GRAMMAR]
    items = blood(root, "show", *names)["items"]
    if sorted(item["name"] for item in items) != sorted(names):
        raise SystemExit("Missing or ambiguous selector symbols")
    result = {}
    for item in items:
        name = item["name"].removeprefix("inn.")
        parts = re.split(r"(<[a-z]+>)", "namespace inn;\n" + GRAMMAR[name])
        pattern = "".join(
            "(?:" + "|".join(map(re.escape, CHOICES[part[1:-1]])) + ")" if i % 2 else re.escape(part)
            for i, part in enumerate(parts)
        )
        if item["file"] != "src/domain.blood" or not re.fullmatch(pattern, item["text"]):
            raise Unsupported(item["name"])
        result[name] = item["text"].removeprefix("namespace inn;\n")
    return result


def lower(items):
    # Keep guards, decision constructors, arm order and payloads. Substitute
    # free symbols for copied values and four booleans for string observations.
    types = {name: items[name].replace(": u64", ": Atom").replace(": str", ": Atom")
             for name in TYPES if name != "Lease"}
    types["Selection"] = types["Selection"].replace("enum Selection {", "enum Step {\n    Tail,")
    claim = items["start_claim"].replace("now: u64", "now: Atom, blank: Blank")
    for field in CHOICES["field"]:
        claim = claim.replace(f'lease.{field}.trim() == ""', f"blank.{field}")

    # The only back edge of this stateless for-loop consumes exactly one
    # head. The suffix is inaccessible to the generated step.
    body, exhausted = items["select_room"][len(LOOP):].split("\n    }\n")
    body = body.replace("c.ready, now)", "c.ready, now, blank)").replace("continue", "return .Tail")
    step = "pub fn step(c: Candidate, lease: Lease, now: Atom, blank: Blank) -> Step {\n" + body + "\n}"
    empty = "pub fn empty() -> Step {\n" + exhausted
    return "\n\n".join(["namespace proof", *types.values(), items["reject"], claim, step, empty]) + "\n"


def workspace(path, name):
    src = path / "src"
    src.mkdir(parents=True)
    (path / "workspace.blood").write_text('Workspace { members: ["src"] }\n')
    (src / "package.blood").write_text(f'Package {{ name: "{name}", version: "0.1.0" }}\n')
    return src


def check(src, program, verdict, controls=False):
    (src / "program.blood").write_text(program)
    (src / "theorem.blood").write_text(
        f"""namespace proof

test "certificate" {{
    let actual = prove()
    let expected = Verdict.{verdict}
    if actual == expected {{ assert true }}
    else {{ std.test.fail_msg("expected $expected, got $actual") }}
}}
"""
    )
    expected = {"proof.certificate"}
    if controls:
        expected.update(f"proof.reject_{name}" for name in (
            "false_base", "missing_branch", "duplicate_branch", "missing_induction", "induction_past_winner"))
    run = blood(src.parent, "test", "proof", "--engine", "vm")
    if (run["executed"] != len(expected) or run["passed"] != len(expected)
            or run["cached"] or {item["name"] for item in run["choices"]} != expected):
        raise SystemExit("Expected a fresh pass of every certificate test")


def controls(path, src, items, original):
    # Re-check and re-extract each edited definition with Blood. A syntax
    # error, failed test run or arbitrary rejection is never a witness.
    domain = workspace(path, "inn") / "domain.blood"
    source = "namespace inn\n\n" + "\n\n".join(items[name] for name in GRAMMAR) + "\n"
    (src / "certificate_tests.blood").unlink()
    # Swap the first two predicates in whatever order the caller used.
    fields = re.findall(r'lease\.\w+\.trim\(\) == ""', items["start_claim"])
    edits = [
        ("skip the winner", ".Ok => return .Selected { name: c.name.clone(), decision }",
         ".Ok => continue", "BadStep"),
        ("stop too early", ".Reserved | .NotReady => continue",
         ".Reserved | .NotReady => return .Stopped { reason: decision.reason }", "BadStep"),
        ("wrong exhaustion", "    .NoCheckout\n}", "    .Stopped(Reason.InvalidLease)\n}", "BadBase"),
        ("drop owner check", "lease.owner.trim()", "lease.id.trim()", "BadDecision"),
        ("wrong event", "event: .ClaimStarted", "event: .ClaimFinished", "BadDecision"),
        ("old lease", ".Claiming, lease: lease.clone()", ".Claiming, lease: room.lease.clone()", "BadDecision"),
        ("old time", "started: now, updated: now", "started: now, updated: room.updated", "BadDecision"),
        ("effect on rejection", "room.clone(), event: .None", "room.clone(), event: .ClaimStarted", "BadDecision"),
        ("equivalent guard order", " || ".join(fields[:2]), " || ".join(reversed(fields[:2])), "Proved"),
        ("skip the first input", "for c in candidates {", "for c in candidates[1..] {", "Unsupported"),
        ("length shortcut", "    for c in candidates {",
         "    if candidates.len() > 100 { return .NoCheckout }\n    for c in candidates {", "Unsupported"),
    ]
    for label, old, new, verdict in edits:
        if source.count(old) != 1:
            raise SystemExit(f"Cannot locate unique mutation site for {label}")
        domain.write_text(source.replace(old, new))
        try:
            program = lower(definitions(path))
        except Unsupported as exc:
            if verdict != "Unsupported" or str(exc) != "inn.select_room":
                raise
        else:
            if verdict == "Unsupported" or program == original:
                raise SystemExit(f"Unexpected translation for {label}")
            check(src, program, verdict)
        print(f"{label} -> {verdict}", flush=True)
    domain.write_text(source)
    restored = lower(definitions(path))
    if restored != original:
        raise SystemExit("Restored selector does not match the application")
    check(src, restored, "Proved")
    print("Restored selector accepted")


def main():
    if not BLOOD:
        raise SystemExit("Run make setup or set BLOOD to the compiler executable")
    with tempfile.TemporaryDirectory() as directory:
        src = workspace(Path(directory) / "checker", "proof")
        for file in ("selector.blood", "certificate.blood", "certificate_tests.blood"):
            shutil.copy(ROOT / "proofs" / file, src)
        try:
            items = definitions(ROOT)
        except Unsupported as exc:
            raise SystemExit(f"Unsupported definition of {exc}") from exc
        program = lower(items)
        check(src, program, "Proved", controls=True)
        print("Selector induction accepted for all 192 symbolic head cases and the empty list", flush=True)
        controls(Path(directory) / "domain", src, items, program)


if __name__ == "__main__":
    main()
