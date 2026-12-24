"""The offline stage report must reject missing or mixed evidence."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

import report


class StageReport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "samples"
        shutil.copytree(report.SAMPLES, self.folder)

    def corrupt(self, name, mutate):
        path = self.folder / (name + ".json")
        data = json.loads(path.read_text())
        mutate(data)
        path.write_text(json.dumps(data))
        with self.assertRaises((ValueError, KeyError)):
            report.render(self.folder)

    def test_reference_binary(self):
        self.corrupt("runtime", lambda r: r["clients"]["cinch"].__setitem__(1, "0" * 64))

    def test_wrong_compiler(self):
        self.corrupt("inn-2", lambda r: r.update(compiler="0" * 64))

    def test_missing_observation(self):
        self.corrupt("blood-3", lambda r: r["rounds"][0]["samples"].pop("Signature / Check"))

    def test_incomplete_trial(self):
        self.corrupt("cinch-3", lambda r: r.update(round=2))

    def test_foreign_host(self):
        self.corrupt("metadata", lambda r: r.update(sqlite="different"))

    def test_invalid_timings(self):
        self.corrupt("blood-feedback", lambda r: r["samples"]["Repair"].update(ms=-1))

    def test_public_samples(self):
        for path in self.folder.glob("*.json"):
            self.assertNotRegex(path.read_text(), r"/(?:home|tmp|data|work)/|reservation_id|session-|@|://")


if __name__ == "__main__":
    unittest.main()
