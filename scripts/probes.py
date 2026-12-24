"""Reproduce the Blood 0.0.22 type and runtime contract probes offline."""

import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
BLOOD = shutil.which(os.environ.get("BLOOD", str(ROOT / ".tools/blood/blood")))


def expect(work, command, status=0, diagnostic="", output=None):
    run = subprocess.run(command, cwd=work, text=True, capture_output=True)
    if (run.returncode != status or diagnostic not in run.stderr
            or (output is not None and run.stdout != output)
            or (status == 1 and run.stderr.count(" rejected ") != 1)):
        raise SystemExit(
            f"{work.name}: {command} expected exit {status}, diagnostic {diagnostic!r}, "
            f"stdout {output!r}\ngot exit {run.returncode}\n{run.stdout}{run.stderr}"
        )
    print(f"{work.name} {' '.join(command[1:])} -> {status} {diagnostic or run.stdout.strip()}")


def prepare(root, shared, case, diagnostic=""):
    work = root / case
    src = work / "src"
    src.mkdir(parents=True)
    (work / "workspace.blood").write_text('Workspace { members: ["src"] }\n')
    (src / "package.blood").write_text(
        'Package { name: "probe", version: "0.1.0", entry: "probe.main" }\n'
    )
    for name in (shared, case):
        shutil.copyfile(ROOT / "probes" / f"{name}.blood", src / f"{name}.blood")
    compiler = os.path.abspath(BLOOD)
    expect(work, [compiler, "check", "probe"], 1 if diagnostic else 0, diagnostic)
    if not diagnostic:
        expect(work, [compiler, "build", "probe.main", "--dev", "-o", "demo"])
    return work


def probes(root):
    valid = prepare(root, "room", "valid")
    expect(valid, ["./demo"])
    prepare(root, "room", "free", "rejected unsupported_type: `Free` has no fields")
    prepare(root, "room", "double", "rejected use_after_move: use of moved value `pending`")
    prepare(root, "room", "drop", "rejected linear_not_consumed: linear value `pending`")
    prepare(root, "refinement", "literal", "rejected contract_violation_static")
    prepare(root, "refinement", "unchecked",
            "rejected type_mismatch: expected `probe.Count`, found `u64`")

    work = prepare(root, "refinement", "count")
    for mode in ("raw", "guarded", "check", "construct", "requires", "ensures"):
        expect(work, ["./demo", mode, "1000"], output="1000\n")
    expect(work, ["./demo", "raw", "1001"], output="1001\n")
    for mode in ("guarded", "check"):
        expect(work, ["./demo", mode, "1001"], output="0\n")
    for mode, trap in (("construct", "assertion_failed"), ("requires", "requires_violation"),
                       ("ensures", "ensures_violation")):
        expect(work, ["./demo", mode, "1001"], 101, f"blood trap: {trap}", "")
    expect(work, ["./demo", "fail", "1001"], 3, "rejected 1001", "")


if __name__ == "__main__":
    if not BLOOD:
        raise SystemExit("Blood compiler missing. Run make setup or set BLOOD.")
    with TemporaryDirectory(prefix="blood-contracts-") as directory:
        probes(Path(directory))
