"""Check the runtime report without running a client."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import runtime


class RuntimeReport(unittest.TestCase):
    def setUp(self):
        self.samples = dict(
            clients={name: [f"git-{name} 0.1.0", "0" * 64] for name in runtime.CLIENTS},
            rounds=30, warmups=3, sizes=[1, 6, 24], arch="x86_64", python="3.12.0",
            sqlite="3.40.1", git="git version 2.43.0",
            rows=[[size, i, name] + [(i + 1) * 1_000_000] * (6 if size == 1 else 4)
                  for size in (1, 6, 24) for i in range(30) for name in runtime.order(i)])

    def test_rotation_and_nearest_rank(self):
        self.assertEqual([runtime.order(i)[0] for i in range(4)], ["inn", "cinch", "blood", "inn"])
        report = runtime.report(self.samples)
        self.assertEqual(report.count("15.50 / 29.00"), 42)
        self.assertIn("| 1 | last room pair |", report)
        self.assertIn("| 24 | status --fast |", report)

    def test_reject_incomplete_or_duplicate_round(self):
        rows = self.samples["rows"]
        rows[-1] = rows[-2]
        with self.assertRaisesRegex(ValueError, "order"):
            runtime.report(self.samples)
        rows.pop()
        with self.assertRaisesRegex(ValueError, "count"):
            runtime.report(self.samples)

    def test_reject_invalid_timing(self):
        row = self.samples["rows"][0]
        for value in (0, -1, True, 1.1, "private"):
            row[-1] = value
            with self.assertRaisesRegex(ValueError, "timings"):
                runtime.report(self.samples)
        row.pop()
        with self.assertRaisesRegex(ValueError, "timings"):
            runtime.report(self.samples)

    def test_reject_unexpected_version_output(self):
        self.samples["clients"]["blood"][0] += " /private/path"
        with self.assertRaisesRegex(ValueError, "^invalid client metadata$"):
            runtime.report(self.samples)


if __name__ == "__main__":
    unittest.main()
