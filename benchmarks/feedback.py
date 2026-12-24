"""Time diagnostics and domain tests on the pinned Bend and Cinch sources."""

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

from reference import EDITS, PINS, change, edit, measure, prepare


def feedback(base, name):
    bend = name == "inn"
    work = base / "work"
    work.mkdir()
    prepare(work, name)
    compiler = ".tools/bin/bend" if bend else ".tools/cinch"
    tests = "tests/tests.bend" if bend else "src/domain-tests.cinch"
    focus = "tests/focus.bend" if bend else "src/focus.cinch"
    domain = "src/domain/pool.bend" if bend else "src/domain/reservation.cinch"
    catalog = "src/cli/catalog.bend" if bend else "src/cli/catalog.cinch"

    def check(path):
        return [compiler, path, "--check-only"] if bend else [compiler, "check", "--deny-todo", path]

    def run(path):
        return [compiler, path] if bend else [compiler, "run", path]

    source = (work / tests).read_text()
    if bend:
        head, _ = source.split("def main() -> IO(Unit):")
        selected = head + 'def main() -> IO(Unit):\n  check("required fields", inputs())\n'
    else:
        head, _ = source.split("main = run [")
        selected = head + 'main = run [("lease validation", validation)]\n'
    (work / focus).write_text(selected)

    for command in [check(catalog), check(domain), run(focus), run(tests)]:
        measure(work, command)
    snapshot = base / "snapshot"
    work.rename(snapshot)

    def restore():
        if work.exists():
            shutil.rmtree(work)
        shutil.copytree(snapshot, work, symlinks=True)

    result = {}
    for kind in EDITS:
        # The help assertion uses the freshly rebuilt CLI in reference.py.
        commands = {"Check": check(catalog if kind == "Help" else domain),
                    "Fast suite": run(tests)}
        if kind != "Help":
            commands["One test"] = run(focus)
        for label, command in commands.items():
            restore()
            edit(work, name, kind)
            key = f"{kind} / {label}"
            result[key], _ = measure(work, command)
            print(name, key, result[key]["ms"], file=sys.stderr, flush=True)

    restore()
    target = work / domain
    clean = target.read_text()
    if bend:
        change(target, "present(id) && present(owner)", "present(42n) && present(owner)")
    else:
        change(target, "nonblank lease.key.id", "nonblank False")
    result["Type error"], text = measure(work, check(domain), fail=True)
    if "String" not in text or ("Nat" if bend else "Bool") not in text:
        raise ValueError(f"Unexpected diagnostic {text[:500]}")
    target.write_text(clean)
    result["Repair"], _ = measure(work, check(domain))
    return dict(client=name, commit=PINS[name][1], samples=result)


def blood_feedback(base):
    from blood import BLOOD, metadata, prepare as prepare_blood, run

    work = base / "work"
    prepare_blood(work)
    check = (BLOOD, "check", "inn")
    run(work, *check)
    target = work / "src/domain.blood"
    clean = target.read_text()
    change(target, 'lease.id.trim() == ""', 'lease.id.trim() == true')
    error, text = run(work, *check, expected=1)
    if "type_mismatch" not in text or "domain.blood" not in text:
        raise ValueError(f"Unexpected diagnostic {text[:500]}")
    target.write_text(clean)
    repair, _ = run(work, *check)
    return dict(client="blood", metadata=metadata(), samples={"Type error": error, "Repair": repair})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", choices=[*PINS, "blood"])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        result = blood_feedback(Path(directory)) if args.client == "blood" else feedback(Path(directory), args.client)
        print(json.dumps(result, indent=2))
