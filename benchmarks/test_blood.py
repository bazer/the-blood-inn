"""Offline unit tests for the benchmark and its Markdown report."""

import contextlib
import io
from pathlib import Path
import tempfile
import unittest

import blood


class BloodBenchmark(unittest.TestCase):
    def test_signature_updates_public_declaration_and_all_callers(self):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / "src"
            src.mkdir()
            for name in ("domain", "domain_tests", "sync"):
                file = f"{name}.blood"
                (src / file).write_bytes((blood.ROOT / "src" / file).read_bytes())
            blood.edit(src.parent, "Signature")
            self.assertIn("fn preflight(mismatch: str,", (src / "domain.blood").read_text())
            for path in src.glob("*.blood"):
                for line in path.read_text().splitlines():
                    if "preflight(" in line and "fn preflight(" not in line:
                        self.assertIn(f'preflight("{blood.MARKER}", ', line)

    def test_combined_report(self):
        def sample(n, ms):
            values = dict(ms=ms, rss_kib=100, bytes=12345678)
            return dict(metadata=dict(profile="--dev", tools={}, source_sha256="hash"),
                        rounds=[dict(round=n, samples={"Cold": values})])

        files = [sample(1, 3), sample(2, 1), sample(3, 10)]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            blood.report(files)
        self.assertIn("| Cold | 3.00 [1.00, 10.00] |", output.getvalue())
        self.assertIn("12345678 [12345678, 12345678]", output.getvalue())
        with self.assertRaises(ValueError):
            blood.report(files + files)
        files[-1]["metadata"]["profile"] = "--release"
        with self.assertRaises(ValueError):
            blood.report(files)


if __name__ == "__main__":
    unittest.main()
