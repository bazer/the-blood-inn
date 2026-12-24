"""Offline guards for the stage 12 inventory, measurements and fresh verdicts."""

from collections import Counter
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

import cost_report
import evidence
from verification_cost import AFTER, BASE, EXAMPLE, GRAPH, check_failure

ROOT = evidence.ROOT
sys.path.insert(0, str(ROOT / "scripts"))
from check_tests import HISTORIES, LISTS, require_complete, suite
from history import history


class EvidenceMap(unittest.TestCase):
    def test_scoped_results_and_replays(self):
        doc = (ROOT / "docs/rule-evidence.md").read_text()
        self.assertIn(AFTER, doc)
        rows = [line.strip("|").strip().split(" | ")
                for line in doc.splitlines() if line.startswith("| ")]
        rules = [row for row in rows if row[0].startswith("`")]
        keys = [row for row in rows if row[0].isalpha() and row[0].islower()]
        self.assertEqual(len(keys), len({row[0] for row in keys}))
        index = {row[0] for row in keys}
        for key, command, assumptions, links in keys:
            self.assertIn("`", command, key)
            self.assertTrue(assumptions and "](" in links, key)
        inventory = evidence.collect(ROOT)["properties"]
        self.assertEqual([row[0] for row in rules], [f"`{name}`" for name in inventory])
        self.assertEqual(Counter(row[2] for row in rules), {
            "Proved": 7, "Exhaustive finite": 2, "Model-checked": 11, "Tested": 23})
        used = set()
        for name, claim, result, replay, bounds in rules:
            self.assertTrue(claim and bounds, name)
            primary = replay.split(", ")[0]
            if result == "Proved":
                self.assertIn(primary, {"head", "list"}, name)
            if result == "Model-checked":
                self.assertEqual(primary, "desk", name)
            if result == "Exhaustive finite":
                self.assertIn(primary, {"codec", "caller"}, name)
            used.update(replay.split(", "))
        self.assertEqual(used, index)

    def test_local_references(self):
        for page in ("stage-12", "rule-evidence", "verification-cost", "verification-comparison"):
            path = ROOT / f"docs/{page}.md"
            for link in re.findall(r"\]\(([^)#]+)", path.read_text()):
                if not link.startswith("https://"):
                    self.assertTrue((path.parent / link).exists(), link)


class Verdicts(unittest.TestCase):
    def test_complete_native_suite(self):
        names = suite(ROOT)
        self.assertTrue(HISTORIES <= names)
        self.assertTrue({"inn.domain_" + rule for rule in evidence.collect(ROOT)["properties"]} <= names)
        self.assertTrue({"inn.desk_conformance", "inn.desk_refinement", "inn.two_room_decisions"} <= names)
        self.assertEqual(len(HISTORIES), 6)
        for group, seeds in ((names, False), (LISTS, True)):
            choices = []
            for name in group:
                n = 101 if seeds else 8 if name in LISTS else 1
                obs = dict(engine="native", stop="Complete", ran=n, budget_reached=False)
                choices.append(dict(name=name, first=0, cases=n, refusal="", observation=obs))
            report = dict(choices=choices, picked=len(group), executed=len(group), passed=len(group),
                          skipped=0, refused=0, failed=0, cached=0, omitted=0)
            require_complete(report, group, seeds)
            for key in ("picked", "executed", "passed", "skipped", "refused", "failed", "cached", "omitted"):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    require_complete({**report, key: report[key] + 1}, group, seeds)
            replacement = [dict(choices[0], name="inn.unrelated"), *choices[1:]]
            for wrong in (choices[1:], [choices[1], *choices[1:]], replacement):
                with self.assertRaises(ValueError):
                    require_complete(dict(report, choices=wrong), group, seeds)
            for change in (dict(ran=0), dict(budget_reached=True), dict(stop="Failed")):
                bad = dict(choices[0], observation={**choices[0]["observation"], **change})
                with self.assertRaises(ValueError):
                    require_complete(dict(report, choices=[bad, *choices[1:]]), group, seeds)

    def test_two_races_cannot_replace_a_lost_reply(self):
        source = ROOT / "tests/histories"
        for path in source.glob("*.jsonl"):
            history(path, suite=True)
        with tempfile.TemporaryDirectory() as folder:
            wrong = Path(folder) / "inn-lost.jsonl"
            wrong.write_text((source / "inn-race.jsonl").read_text())
            with self.assertRaises(SystemExit):
                history(wrong, suite=True)

    def test_sequential_calls_are_not_a_race(self):
        rows = list(map(json.loads, (ROOT / "tests/histories/inn-race.jsonl").read_text().splitlines()))
        rows.sort(key=lambda row: row["result"] == "no_checkout")
        # A winner, a losing competitor and an identical replay can all
        # succeed in the sequential spec without any overlap.
        rows[1], rows[2] = rows[2], rows[1]
        for i, row in enumerate(rows):
            row.update(begin=2 * i, end=2 * i + 1)
        with tempfile.TemporaryDirectory() as folder:
            trace = Path(folder) / "inn-race.jsonl"
            trace.write_text("\n".join(map(json.dumps, rows)))
            history(trace)
            with self.assertRaises(SystemExit):
                history(trace, suite=True)

    def test_expected_failure_is_specific(self):
        obs = dict(stop="Failed", detail=f"assert failed in inn:inn.{EXAMPLE}#fc")
        choice = dict(name=f"inn.{EXAMPLE}", observation=obs)
        report = dict(ok=False, choices=[choice], picked=1, executed=1, passed=0, failed=1,
                      cached=0, skipped=0, refused=0)
        check_failure(json.dumps(report), EXAMPLE)
        with self.assertRaises(ValueError):
            check_failure(json.dumps(report), GRAPH)
        obs["detail"] = "some unrelated failure"
        with self.assertRaises(ValueError):
            check_failure(json.dumps(report), EXAMPLE)


class CostReport(unittest.TestCase):
    def test_lean_is_optional_only_for_local_runs(self):
        data = json.loads(cost_report.SAMPLE.read_text())
        data["host"]["lean"] = "true (GNU coreutils)"
        with self.assertRaises(ValueError):
            cost_report.validate(data)
        data["host"]["lean"] = None
        for trial in data["trials"]:
            trial["samples"].pop("Lean", None)
        cost_report.validate(data)
        with self.assertRaises(ValueError):
            cost_report.validate(data, published=True)

    def test_measurement_integrity(self):
        data = json.loads(cost_report.SAMPLE.read_text())
        self.assertEqual(cost_report.render(data), cost_report.OUTPUT.read_text())
        first = data["trials"][0]
        self.assertEqual(first["revision"], BASE)
        for key, change in (("revision", AFTER), ("files", []), ("lines", {}), ("samples", {})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                cost_report.validate(dict(data, trials=[{**first, key: change}, *data["trials"][1:]]))
        with self.assertRaises(ValueError):
            cost_report.validate(dict(data, trials=data["trials"][:-1]))
        for metric, value in (("ms", float("nan")), ("ms", 0), ("rss_kib", -1)):
            sample = first["samples"]["clean"]
            old = sample[metric]
            sample[metric] = value
            with self.assertRaises(ValueError):
                cost_report.validate(data)
            sample[metric] = old
