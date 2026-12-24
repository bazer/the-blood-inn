# Stage 7 verification review

The most useful separation was between deciding what may happen and
checking what survives a crash. A missing binding was visible in a single
domain call. A stale completion needed two successive reservations to
expose the missing ID check. Neither exercise could tell us whether a
surviving Git child still excluded a second client.

The results below use [57801d9](https://github.com/bazer/the-blood-inn/commit/57801d9059b4a8fe4ac4b827a26bd590afdeef31)
on Linux x86-64, Blood 0.0.22 in the development build, Git Inn 0.8.0
and Cinch 0.1.0. See the [toolchain](../scripts/toolchain.sh) and
[reference pins](recovery.md). From a clean checkout run

```sh
make setup references build verify compare
python3 tests/safety.py
python3 tests/handoff_crash.py
```

## Evidence by question

| Question | Observed result | Scope |
| --- | --- | --- |
| Can the decision functions lose ownership? | [43 tested properties](../VERIFICATION.md) across 24 reservation, 12 session and 7 Git rules. All 44 domain tests passed including command dispatch. The separate selection run passed 303 cases. | [Input matrix](domain.md#evidence) including list lengths 0–100. Callers still supply ordered candidates, identities and Git observations. |
| Can two workers own a room or one worker hold both? | [RoomRace and TwoRooms](models.md#finite-graphs) exhausted 125 states and 443 edges, then 1,005 states and 5,731 edges. Both passed ownership and progress checks. | Two sessions, one fixed task each, two allocations total. Progress requires weak fairness for retry and child exit and strong fairness for successful completion. A holder can keep a room indefinitely. |
| Can the replies fit a sequential order? | Both verification runs passed 61 tests each. Each included six histories, first [saved](../tests/histories), then freshly captured, with one race and one lost reply per client. | [One free room and booking calls](models.md#observed-histories). A lost reply can take effect or be omitted. Events and lock state are invisible to this checker. |
| Do service failures reach callers? | [Two Blood tests](../src/services_tests.blood) covered clock jumps and Git, event and commit failures. All nine [process safety tests](../tests/safety.py) passed, including rollback and replacement of a token during checkout. | Injected failures at selected calls. A process can encounter other combinations of I/O failures. |

## Replay the counterexamples

Run the [two mutation commands](domain.md#reproducing-two-counterexamples)
in a disposable copy after setup with `export PATH="$PWD/.tools/blood:$PATH"`.
Each mutant failed one selected assertion with exit 1. Restoring the file
returned all 44 domain tests to green.

| Deliberate change in [domain.blood](../src/domain.blood) | Small input | Assertion that failed |
| --- | --- | --- |
| Clear the binding on ClaimFailed | Fail the pending claim at time 7. The lease remains blocked. | [domain_binding_lifetime](../src/domain_tests.blood#L319) |
| Encode BlockedClaim as a release | Round-trip the blocked claim through storage encoding. | [domain_phase_roundtrip](../src/domain_tests.blood#L156) |

For the model faults and impossible histories run

```sh
.tools/blood/blood test inn -k 'without eventual' -k 'missing check' -k 'domain rejects' -k 'two winners'
```

All four tests passed by detecting the expected violations or rejections.

- [Removing the owner guard](../src/models_tests.blood#L189) allowed Bob
  to start returning Alice's room on step 3. Skipping the ID check let claim 1
  complete against claim 2 on step 6 after a return and rebooking. The
  guarded model rejected each final step. The domain also rejected both
  with a reused token.
- [Dropping retry fairness](../src/models_tests.blood#L165) permitted a
  stalled booking forever. For example, start a claim, fail Git and idle
  in the blocked state. The test replays the reported cycle to closure.
- [The history checker](../src/history_tests.blood#L80) rejected overlapping
  winners with IDs 41 and 42, a changed replay ID and a loser that finished
  before the first booking started.

Only the first two mutations changed application code. The others exercise
the model assumptions and the checker. These selected faults give no
estimate of the fraction of defects the suite would detect.

## Real crashes

The [comparison harness](../tests/compare.py) passed 24 process kills at
[commit boundaries](recovery.md#killing-the-client). For each client it
stopped both book and leave before and after each of two commits. Before
the first commit the previous state survived. Between commits the original
session resumed the pending operation. After the second commit the booking
replayed without changing ID, events or heartbeat, and a completed return
left no session. The last-room race with a lost reply also passed for
each client. Dirty files and unpublished commits survived the return
fixtures. Retry reported busy while a surviving Git child held the lock.

The [handoff run](handoff-crash.md) passed another 32 boundary cases in
four directions between Blood and each reference. Isolated locks exposed
real differences. With only a marker flock on main, Blood refused to
return the room and both references freed it. Keep each real pool under
one manager. Process kills on local storage leave power loss, network
filesystems and arbitrary schedules open. The matrix also leaves general
proofs and universal credential omission open.

## Reproduce the source counts

Run in a clean stage 7 source tree. The report reads only the saved JSON.

```sh
python3 benchmarks/evidence.py collect > samples.json
python3 benchmarks/evidence.py report samples.json > report.md
python3 -m unittest discover -s benchmarks -p 'test_evidence.py'
```

The [collector](../benchmarks/evidence.py) checks that each Tested row has
a matching domain test name. This inventory check does not execute Blood.
The sample records relative paths and physical lines including comments
and blanks. It counts first-party Blood, C, Python and shell sources under
src, tests, scripts, benchmarks and completions, plus Makefile and
workspace.blood. Generated history tests, captures, external packages,
toolchains, CI configuration and documentation are excluded.

- Blood application covers production Blood under src. Native adapters
  cover its C bindings. Build manifests, scripts and benchmark drivers
  count as tooling. Completions have their own row.
- In models_tests.blood and history_tests.blood the prefix up to the
  first test contains the model, specification and helpers. The first
  test and everything after it count as tests. Other test files count
  wholly as tests, including the C interruption hook and benchmark tests.
- General proofs total zero. The verify library's finite verdicts are
  bounded evidence. The inventory includes each line once.
