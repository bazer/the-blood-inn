# Stage 12 · What should we maintain?

**Keep the Blood checks in CI. Keep Lean as a small independent experiment.**
The most useful regression checks compare the real decision, its caller
and the effect recorded by a process. A change to just the live scan can
skip the only ready room while the selector theorem still holds.

[All 43 rules](rule-evidence.md) · [Measured costs](verification-cost.md) ·
[Comparison with Bend and Cinch](verification-comparison.md)

## What is established

The [release checklist](../VERIFICATION.md) keeps the 43 named tests as
a baseline. The [evidence map](rule-evidence.md) gives the strongest
result for each specified subject at [stage 11][after]. Count each rule
once, even where several checks exercise it.

| Result | Rules | What the scope buys |
| --- | ---: | --- |
| Proved | 7 | Four properties of `start_claim` by complete symbolic case analysis and three of `select_room` by induction on arbitrary finite lists. Both rely on the same restricted translation and [semantic assumptions](selection-proof.md#trusted-assumptions). |
| Exhaustive finite | 2 | All six phase values and the specified wire vocabulary, and exclusion of Search on all 24 repeat-helper inputs. Caller control flow still needs review. |
| Model-checked | 11 | The real decision functions agree with independent expected replies and state changes on the specified reachable snapshots. One room and at most two allocations. |
| Tested | 23 | Examples or matrices over selected values. These include all seven Git rules. General coverage of input strings and agreement between probes and snapshots remain open. |

Seven rows share **one certificate**. The four head results hold because
the admitted code can only inspect phase, readiness and four blank-field
predicates. The 192 cases retain symbolic payloads, so replacing them by
concrete leases, names and times preserves equality. The three list results
also require a valid lease, ordered iteration and fixed inputs. The
[Lean lemma](../proofs/Selection.lean) assumes the three local equations.
Its successful check confirms the list reasoning in isolation. It cannot
detect an incorrect translation of Blood or a changed SQL query.

For the same selection question, [Bend and Cinch](verification-comparison.md#which-room-wins)
use their domain functions in the proof. Blood adds a trusted translation.
For saved bookings, both references express caller laws directly. Here a
reviewed definition connects the 24 helper results to normal caller returns.
An early Search on a special task passes all 24 and breaks that connection.
A useful next proof would connect the actual transaction's eligible row
order and its observations to the selector's premises.

## Protocol evidence beyond the checklist

All rows below target [1d390a2][after] with Blood and verify 0.0.22 on
Linux x86-64. The Python drivers and translations, compiler, runtime,
value semantics and local operating system are trusted. Use
`make setup references` for the [pinned binaries](../scripts/references.sh) of Git Inn
0.8.0 and Cinch Inn 0.1.0, then `export BLOOD_NO_VERDICT_CACHE=1`. Run
each command at the root. The linked reports give fixtures and witnesses.

| Subject and result | Checker and replay | Bounds, interpretation and counterexamples |
| --- | --- | --- |
| [Ownership and binding](progress.md) · Model-checked | Blood exact exploration, `make verify` | Five graphs from empty, up to three workers, two rooms and three allocations. Largest 17,950 states and 109,633 edges. Abstract steps assume atomic updates. Removing the owner or ID guard admits a foreign return or stale completion. |
| [Progress](progress.md#observed-stalls) · Model-checked under fairness, failed without each premise | Blood liveness, `make verify` | Infinitely often all rooms together are free or acknowledged. Assume weak fairness of retry and child exit and strong fairness of acknowledged success. Each dropped premise yields a replayed infinite stall in the 125-state graph. No individual waiting bound. |
| [Booking replies](models.md#observed-histories) · Tested histories | Blood linearizability, `make verify` for six saved traces, `make compare` for six new ones | One race and one lost response per client. One room, two fixed tasks. Normalize IDs within a history, allow an indeterminate call to take effect or disappear. Each trace admits an order. Two distinct winners do not. |
| [Observed recovery](rebooking.md) · Tested history and injection | SQLite pause hook and Blood linearizability, `make rebooking` | Fourteen real steps in one room, two IDs. Use committed reads to split starts from finishes. A separate copy injects an old success with a synthetic shared token. Six invalid prefixes fail. The two-room example uses one pool key. |
| [Live choice](stage-11.md#stable-inventory) · Tested | Python harness, compiled Blood oracle and client, `make scan` | Fixed order, readiness and available locks for 27 layouts and one room. Six other schedules vary a busy lock, Git failure or competitor with and without a spare. A CLI-only skip leaves the pure tests green. General correspondence remains open. |
| [Durable effects and exclusion](durability.md) · Tested | Linux process kills, SQL and lock probes, `make compare safety handoff` | Eight kill points per client, local filesystems and explicit retry. The checker detects an inserted duplicate event. With only the marker flock on main, Blood refuses leave while both references free the room. No power-loss or arbitrary-schedule guarantee. |
| [Public projections](../tests/views.py) · Tested | Python process and terminal fixtures, `make compare cli` | Look for [known credentials](../tests/compare.py) and synthetic private values in selected replies, views and diagnostics. General information flow remains open. |
| [Compiler experiments](probes.md) · Tested | Blood checker and development executables, `python3 scripts/probes.py` | Separate programs. Double consumption is rejected. At 1001 a normal return trips the tested postcondition while an error exit bypasses it. These examples give no cross-process ownership theorem. |

A violation **fails** the corresponding claim. A fault injection passes
only on the specified failure. See the [distinguishing examples](rule-evidence.md#counterexamples-and-limits)
for the blocked-phase swap, wrong completion binding and wrong reply
that state-only comparison misses.

## Where to run each check

| When | Action | Why |
| --- | --- | --- |
| While editing | Start with `.tools/blood/blood test inn -k domain_unready_cannot_start` or the affected test, then `make verify`. For selector or claim changes also run `make induction`. | Fast feedback includes graphs, recorded histories and 303 extra list cases. A focused pass leaves all other scenarios open. |
| Every pull request | `make setup references` then `TEST_FETCH_DEADLINE=1 make test` with the [CI prerequisites](../.github/workflows/linux.yml). | Includes `make formal` with negative controls, live process tests, synchronization, storage, release checks and the offline evidence audit. Check the caller and the durable effects even when the pure checks pass. |
| When changing the argument or evaluating a toolchain | `lean proofs/Selection.lean` with Lean 4.12.0, and the timing run below as needed. | Keep an independent check of the induction argument. Avoid a second required toolchain for a lemma whose local hypotheses still need the Blood checker. |

The stage 12 [native runner](../scripts/check_tests.py) requires a fresh
completed observation for every [registered test](../tests/native-tests.txt)
and the exact seed counts. Update the manifest when adding or renaming
a native test. The [converter](../scripts/history.py) requires overlapping
calls and a later replay in each ordinary and lost-reply capture.
The graph checks require `assert_proved`
or an explicit `Proof.Proved` match. Positive histories also require
`assert_proved` explicitly. `assert_ok` would admit sampling. Bounded,
Unknown, sampled, missing, refused or skipped checks leave the relevant
claim open. A finite Proved verdict only covers that graph or history.
Skipped platform tests need a separate run on a suitable host.

## What the extra checks cost

In [three paired runs](verification-cost.md), the median clean
`make verify` took 10.29 s at release and 10.62 s at stage 11. Repeats
took 2.87 and 3.00 s. After the same rule change, verification took 7.45
and 7.90 s. Replaying the failing assertion took about 0.88 s in both.
That makes the native suite practical between edits here. The restored
formal suite including fault injection took 86.83 s. Reserve that full
run for CI or a change to the checks themselves.

The larger cost was maintaining independent expectations. Stages 8–11
added 2,085 net source lines across models, proofs, tooling and tests.
A change to the rejection reason touched four files instead of two.
The extra two expectations caught the changed reply independently, even
though the selector still skipped the same room. Keep those checks
independent when updating a rule. Generating every expectation from the
implementation would lose this protection.

## Measurement protocol

Compare [0.1.0][base] and [stage 11][after] before the stage 12 harness
changes. Both have identical production domain source. The [collector](../benchmarks/verification_cost.py)
exports each commit from a full clone into a separate temporary directory
with a new home. It verifies the cached toolchain archives outside the
timers. Run three pairs serially, reversing order in the middle pair.
Keep the same host and disable verdict reuse throughout. Compiler artifacts
persist within each trial. OS file caches are left alone.

1. Time `make verify` in a clean export, then again unchanged. Both runs
   include native tests (61 or 73) and three selections × 101 seeds.
2. In `start_claim` alone, change the reply for a valid free but unready
   room from `NotReady` to `Reserved`. Update the two direct assertions.
   Stage 11 also needs the independent transition table and symbolic
   expected decision. Time `make verify` on the coordinated edit, then
   `make induction` separately where available. Two files become four
   for this change. The selector skips both reasons.
3. Restore the expectations while retaining the changed function. Time
   the failing named test and its immediate unchanged replay. Require its
   actual assertion failure. At stage 11 also require the graph's
   `unready` output mismatch and the certificate's `BadDecision`.
4. Restore the function. At stage 11 time `make formal`, then
   `make scan rebooking` and the independent Lean command. The first includes
   verification and induction again. The second includes a CLI build.
   These timings overlap in scope and should not be added to estimate CI.

Use monotonic wall time and Linux `wait4` peak RSS for the largest
process in each reaped command tree. RSS excludes concurrent sums.
[Source counts](../benchmarks/evidence.py) use the same physical-line
classifier at both revisions, including blanks and comments. Checker and
translation code count as tooling. The certificate and Lean lemma count
as general proofs. Generated tests, documentation and this stage's reporting
code are excluded. Three runs describe this host, with no speed threshold
or claim of statistical significance.

With both commits available locally, a Linux x86-64 build environment and
the real Lean 4.12.0 binary on PATH, reproduce in a fresh output file.

```sh
make setup
python3 benchmarks/verification_cost.py --lean lean > /tmp/verification-cost.json
python3 benchmarks/cost_report.py /tmp/verification-cost.json
```

Omit `--lean lean` to skip that experiment. The saved run includes it.
`make benchmark-check` validates the stored samples and tables offline
without either compiler or Git history.

[base]: https://github.com/bazer/the-blood-inn/tree/500022e4cd26d7701d167013eab1a975916c42f1
[after]: https://github.com/bazer/the-blood-inn/tree/1d390a2c2d0a947545eab1d1087b3adb3c2308aa
