"""Count first-party source lines and cross-check the verification inventory."""

import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ("Blood application", "Native adapters", "Models", "General proofs",
          "Tests", "Tooling", "Completions")
MODELS = {"src/models_tests.blood", "src/history_tests.blood", "src/refinement_tests.blood",
          "src/rebooking_tests.blood"}
PROOFS = {"proofs/certificate.blood", "proofs/Selection.lean"}
SUFFIXES = {".blood", ".lean", ".c", ".h", ".py", ".sh", ".bash", ".zsh", ".fish"}


def sources(root):
    yield Path("Makefile")
    yield Path("workspace.blood")
    for folder in ("src", "tests", "scripts", "benchmarks", "completions", "probes", "proofs"):
        for path in sorted((root / folder).rglob("*")):
            if path.suffix in SUFFIXES and path.is_file() and not path.is_symlink():
                relative = path.relative_to(root)
                if relative != Path("src/observed_tests.blood"):
                    yield relative


def classify(path, lines):
    """Return disjoint consecutive spans in file order."""
    if path.as_posix() in PROOFS:
        return {"General proofs": len(lines)}
    if path.as_posix() in MODELS:
        for i, line in enumerate(lines):
            if line.startswith('test "'):
                return {"Models": i, "Tests": len(lines) - i}
        raise ValueError(f"No test boundary in {path}")
    if ("tests" in path.parts or path.parts[0] == "probes" or path.name.startswith("test_")
            or path.stem.endswith(("_test", "_tests"))):
        group = "Tests"
    elif path.parts[0] == "completions":
        group = "Completions"
    elif path.parts[0] != "src" or path.name == "package.blood":
        group = "Tooling"
    elif path.suffix in {".c", ".h"}:
        group = "Native adapters"
    elif path.suffix == ".blood":
        group = "Blood application"
    else:
        raise ValueError(f"Unclassified source {path}")
    return {group: len(lines)}


def collect(root):
    matrix = (root / "VERIFICATION.md").read_text(encoding="utf-8")
    properties = re.findall(r"^\| `(\w+)` \| .* \| Tested \|$", matrix, re.M)
    tests = (root / "src/domain_tests.blood").read_text(encoding="utf-8")
    names = re.findall(r'^test "domain_(\w+)"', tests, re.M)
    if len(properties) != 43 or len(set(properties)) != 43 or set(properties) - set(names):
        raise ValueError("Expected 43 distinct Tested rows with matching domain tests")
    files = {}
    for path in sources(root):
        with (root / path).open(encoding="utf-8") as source:
            files[path.as_posix()] = classify(path, source.readlines())
    return {"properties": properties, "files": files}


def report(sample):
    totals = dict.fromkeys(GROUPS, 0)
    for spans in sample["files"].values():
        for group, count in spans.items():
            if type(count) is not int or count < 0:
                raise ValueError(f"Invalid line count for {group}")
            totals[group] += count
    rows = ["## Verification inventory", "",
            f'{len(sample["properties"])} distinct checklist rows marked Tested have named domain tests.',
            "", "| Source | Physical lines |", "| --- | ---: |"]
    rows.extend(f"| {group} | {total:,} |" for group, total in totals.items())
    rows.append(f"| Total | {sum(totals.values()):,} |")
    return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("collect")
    commands.add_parser("report").add_argument("sample", type=Path)
    args = parser.parse_args()
    if args.action == "collect":
        print(json.dumps(collect(ROOT), indent=2))
    else:
        print(report(json.loads(args.sample.read_text(encoding="utf-8"))))


if __name__ == "__main__":
    main()
