"""Require complete native test executions, including all six capture replays."""

import argparse

from blood_query import ROOT, blood


LISTS = {"inn.domain_auto_" + suffix for suffix in (
    "skips_unavailable", "exhausted", "stops_at_first_ready")}
HISTORIES = {f"inn.observed {client} race {i}" for i, client in
             enumerate(("inn", "inn", "cinch", "cinch", "blood", "blood"), 1)}


def suite(root):
    # Keep the required names independent of test discovery and source edits.
    manifest = (root / "tests/native-tests.txt").read_text().splitlines()
    names = {"inn." + name for name in manifest}
    if len(names) != len(manifest) or len(names) < 67 or not LISTS <= names:
        raise ValueError("Incomplete or duplicate native test manifest")
    return names | HISTORIES


def require_complete(result, expected, seeds=False):
    totals = dict(picked=len(expected), executed=len(expected), passed=len(expected),
                  cached=0, failed=0, refused=0, skipped=0, omitted=0)
    actual = {item["name"] for item in result["choices"]}
    if actual != expected or len(result["choices"]) != len(expected):
        raise ValueError(f"Unexpected test set, missing {expected - actual}, extra {actual - expected}")
    for key, count in totals.items():
        if result[key] != count:
            raise ValueError(f"Expected {key}={count}, got {result[key]}")
    for item in result["choices"]:
        count = 101 if seeds else 8 if item["name"] in LISTS else 1
        obs = item["observation"]
        if (item["first"] != 0 or item["cases"] != count or item["refusal"] or not obs
                or obs["engine"] != "native" or obs["stop"] != "Complete"
                or obs["budget_reached"] is not False or obs["ran"] != count):
            raise ValueError(f"Incomplete execution of {item['name']}, expected {count} native cases")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", action="store_true")
    if parser.parse_args().seeds:
        require_complete(blood(ROOT, "test", "inn", "-k", "domain_auto", "--seeds", "0:101"),
                         LISTS, seeds=True)
        print("All three selection tests passed seeds 0 through 100")
    else:
        expected = suite(ROOT)
        require_complete(blood(ROOT, "test", "inn"), expected)
        print(f"All {len(expected)} native tests passed including six history replays")
