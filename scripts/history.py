"""Convert one disposable, one-room race per JSONL file to Blood test inputs."""

import argparse
import json
from pathlib import Path


def history(path, suite=False):
    ids = {}
    clients = {"alice": 1, "bob": 2}
    answers = {"claimed": "Claimed", "no_checkout": "NoCheckout", "indeterminate": "Unknown"}
    binary = None
    participants = set()
    calls = []
    results = []
    for line, raw in enumerate(path.read_text().splitlines(), 1):
        try:
            row = json.loads(raw)
            begin, end = row["begin"], row["end"]
            if not (type(begin) is type(end) is int and 0 <= begin <= end < 2**64):
                raise ValueError("invalid interval")
            if binary is None:
                binary = row["client"]
            if binary not in ("inn", "cinch", "blood") or row["client"] != binary:
                raise ValueError("expected one binary per pool")
            client = clients[row["session"]]
            participants.add(client)
            if row["operation"] != "book" or row["task"] != row["session"]:
                raise ValueError("expected book with one fixed task per session")
            answer = answers[row["result"]]
            reservation = row["reservation_id"]
            identity = 0
            if answer == "Claimed":
                if not isinstance(reservation, str) or not reservation:
                    raise ValueError("missing reservation")
                identity = ids.setdefault(reservation, len(ids) + 1)
            elif reservation is not None:
                raise ValueError("unexpected reservation")
            results.append((client, row["result"], begin, end))
            calls.append(f"        observed({client}, {begin}u64, {end}u64, .{answer}, {identity}),")
        except (ValueError, KeyError, TypeError) as error:
            raise SystemExit(f"{path}:{line}: invalid booking record") from error
    if participants != {1, 2}:
        raise SystemExit(f"{path}: expected two participants")
    if suite:
        # A second ordinary race would be linearizable too, but cannot
        # substitute for the missing reply scenario.
        winner = {"race": "claimed", "lost": "indeterminate"}.get(
            path.stem.removeprefix(binary + "-"))
        if not winner or len(results) != 3:
            raise SystemExit(f"{path}: expected a named race and one replay")
        first, second, replay = results
        if (first[0] == second[0] or replay[1] != "claimed"
                or max(first[2], second[2]) >= min(first[3], second[3])
                or replay[2] < max(first[3], second[3])
                or any(result != (winner if who == replay[0] else "no_checkout")
                       for who, result, _, _ in (first, second))):
            raise SystemExit(f"{path}: incomplete race, lost reply or replay")
    return binary, calls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", action="store_true")
    parser.add_argument("paths", type=Path, nargs="+")
    args = parser.parse_args()
    histories = [history(path, args.suite) for path in args.paths]
    print("namespace inn")
    for number, (binary, calls) in enumerate(histories, 1):
        print(f'\ntest "observed {binary} race {number}" {{')
        print("    check_history([", *calls, "    ])", "}", sep="\n")


if __name__ == "__main__":
    main()
