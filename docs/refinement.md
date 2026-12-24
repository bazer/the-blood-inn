# Stage 9B · The reservation model and the real decisions

How much of a booking can we check against the code that runs in the
client? On Blood 0.0.22, the [one-room experiment](../src/refinement_tests.blood)
uses an independent transition table and drives five [domain functions](../src/domain.blood)
through the [verify library](https://github.com/anomalyco/blood/blob/v0.0.22/pkg/verify/README.md#conformance-and-refinement).

## Reproduce

From the repository root on Linux, `make setup` installs the pinned compiler
and library. Run `make formal` to include the [format](phase-codec.md),
[type experiments](probes.md), [saved caller check](saved-booking.md)
and all negative controls. To run just the domain comparison and then
the mutations, use

```sh
BLOOD_NO_VERDICT_CACHE=1 .tools/blood/blood test inn -k desk_ -k two_room_decisions
python3 scripts/mutations.py
```

The first command runs four native tests. The second runs the VM in
disposable workspaces, copies the production domain without editing the
checkout, changes one behavior at a time and requires specific failures
and passing controls. The reported action names give a replay from reset.
Run `make compare` separately to capture real processes and histories.

## What the comparison covers

- The specification records occupancy, number of allocations and update
  time. It assigns an expected decision and a successor to each available
  input. Its transition table calls none of the five functions under test.
- The adapter calls `booking` for repeated requests, `start_claim` for
  competing, ready or unready claims, `plan` and `act` for heartbeat,
  return and retry, and `complete` for Git results. It also calls `act`
  directly with a changed owner, token or task. Return and recovery of a
  return both dispatch the same release action. The test compares the
  chosen plan as well as the reason and event from that action.
- One session can allocate at most twice. The second allocation uses the
  original token or a fresh one. The ID changes in both cases. The adapter
  saves the actual room and binding separately. Observation checks their
  identity, lease fields, phase and timestamps, including the empty state.
  Token choice is hidden in the abstract state and retained in snapshots.
- Probe a changed saved ID and a changed live ID separately on copies of
  the current state. Each rejection must preserve its input. Delivering
  the first claim's success during the second claim changes only the
  expected binding. The same-token case isolates the old ID.
- An ordinary error is a step with an observable reply. Only unavailable
  inputs, such as a third allocation, receive `verify.Refused`. The output
  slot is cleared before each action and excluded from snapshot identity.

## Counts enforced by the tests

| Check | States | Edges | What is compared |
| --- | ---: | ---: | --- |
| Exact exploration | 17 | 287 | All available steps among 20 requests per state |
| `try_conform` | 17 | 287 | Projected state after replaying each path to an edge |
| `try_refine_out` | 25 | 427 | Distinct reachable snapshots, projected successors and replies |

Of 340 abstract input pairs, 53 are unavailable. The 287 edges include
161 rejected domain decisions and 42 denied or conflicting booking
queries. Both kinds preserve state. The remaining edges include plan
advice, successful changes and other booking replies. The obsolete result
is available in both second-claim states, before and after retry. All
checks completed with zero mismatches. The tests require exact counts
and a `Proved` graph verdict. Sampling, truncation and budget exhaustion
cannot satisfy these assertions.

The explicit recovery test starts a claim, fails Git, retries, completes,
returns the room and books it again. It checks all seven events. The old
completion produces no event and leaves the new binding and lease intact.
Completing the new claim and restoring its pending snapshot checks the
snapshot implementation separately.

## What breaks

The [runner](../scripts/mutations.py) keeps the specification fixed while
editing the implementation. A wrong verdict, unexpected failure, missing
test or wrong witness fails the run.

| Implementation change | Short witness or distinguishing observation |
| --- | --- |
| Clear the binding on failed claim | Take, fail the claim. Both engines detect state drift. |
| Remove the owner guard | Take, attempt a foreign return. Both detect drift in the direct action, before command dispatch. |
| Remove the saved-versus-expected comparison | The one-room checks still pass. An otherwise identical binding from the other room can complete a claim. |
| Also remove the reservation ID guard in `act` | Take, finish, leave, finish, take again, deliver the old result. Both detect drift. |
| Report denial for a task conflict | Take, change task. State conformance passes. Output comparison fails. |
| Return a recovery plan for an ordinary leave | Take, finish, leave. Both plans issue the same action. Only the reply differs. |
| Fail a successful completion only with the fresh token | Take, finish, leave, finish, take with a fresh token, finish. The shortest replay uses the original token. Exploring the second concrete snapshot exposes the drift. |

## Two rooms and limits

The [two-room check](../src/two_room_tests.blood) enumerates all seven
consistent assignments of two ready rooms to Alice and Bob, with at most
one room per session. Eight existing bindings must replay and permit a
return. Six new searches must select the first free room. In each new
claim an expected binding that differs only in the room name must be
rejected before the correct result is accepted.

These are finite checks of pure functions on supplied inputs. The
two-room check examines individual operations from each assignment.
It assumes a stable ordered list for `select_room`. The running CLI's
[SQL scan and locking](../src/booking.blood#L79-L110), arbitrary strings,
longer histories and concurrent persistence remain separate questions.
[Stage 10](selection-proof.md) treats the pure selector on arbitrary
finite lists separately. See the [earlier concurrency models](models.md)
for conditional progress and the [process tests](recovery.md) for crash
recovery.
