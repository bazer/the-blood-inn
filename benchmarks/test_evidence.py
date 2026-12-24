import json
from pathlib import Path
import tempfile
import unittest

import evidence


class EvidenceTests(unittest.TestCase):
    def test_inventory(self):
        sample = evidence.collect(evidence.ROOT)
        files = sample["files"]
        self.assertEqual(len(sample["properties"]), 43)
        self.assertEqual(set(files["src/domain.blood"]), {"Blood application"})
        self.assertEqual(set(files["src/platform.c"]), {"Native adapters"})
        self.assertEqual(set(files["tests/pause.c"]), {"Tests"})
        self.assertEqual(set(files["probes/double.blood"]), {"Tests"})
        self.assertEqual(set(files["benchmarks/test_evidence.py"]), {"Tests"})
        self.assertEqual(set(files["benchmarks/evidence.py"]), {"Tooling"})
        for model in evidence.MODELS:
            self.assertEqual(set(files[model]), {"Models", "Tests"})
        total = 0
        for path, spans in files.items():
            with (evidence.ROOT / path).open(encoding="utf-8") as source:
                lines = sum(1 for _ in source)
            self.assertEqual(sum(spans.values()), lines, path)
            total += lines
        report = evidence.report(json.loads(json.dumps(sample)))
        self.assertIn(f"| Total | {total:,} |", report)
        for proof in evidence.PROOFS:
            self.assertEqual(set(files[proof]), {"General proofs"})
        self.assertEqual(set(files["proofs/selector.blood"]), {"Tooling"})
        self.assertEqual(set(files["proofs/certificate_tests.blood"]), {"Tests"})
        baseline = evidence.ROOT / "benchmarks/samples/evidence.json"
        self.assertIn("| General proofs | 0 |", evidence.report(json.loads(baseline.read_text())))

    def test_boundary_and_generated_files(self):
        lines = ['namespace inn', '', 'test "case" {', '}']
        self.assertEqual(evidence.classify(Path("src/models_tests.blood"), lines),
                         {"Models": 2, "Tests": 2})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src").mkdir()
            (root / "src/observed_tests.blood").touch()
            (root / "benchmarks").mkdir()
            (root / "benchmarks/samples.json").touch()
            (root / "benchmarks/runner.py").touch()
            self.assertEqual(list(evidence.sources(root)),
                             [Path("Makefile"), Path("workspace.blood"),
                              Path("benchmarks/runner.py")])
