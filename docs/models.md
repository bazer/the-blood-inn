# Concurrency checks

Run `blood test inn` with the pinned Blood 0.0.22 workspace. The tests use
the matching `verify` library. They require a proved verdict for each
positive check and the specific violation for each negative check. A
truncated graph, exhausted search or unknown verdict fails the suite.

[Stage 11](progress.md) extends the two control graphs below with a
third allocation, an explicit delayed delivery and a third worker.
A [separate history check](rebooking.md) follows a real return and
rebooking through pending states.

## Finite graphs

[RoomRace and TwoRooms](../src/models_tests.blood) use exact exploration
from one empty state, without symmetry reduction or a depth limit. The
test asserts the graph sizes and checks progress on each full graph.

| Model | Rooms | Reachable states | Edges |
| --- | ---: | ---: | ---: |
| RoomRace | 1 | 125 | 443 |
| TwoRooms | 2 | 1,005 | 5,731 |

**Model-checked** for Alice and Bob, one fixed task each, at most two
successful allocations in total and two heartbeat ages. Both rooms use
the same rules. Search takes the first free room. The room owner and
the two session bindings are stored separately and must agree both ways.
This rules out two bindings to one room and two rooms for one session.
Idle is always possible. Rejected actions are omitted. An edge counts
an enabled action, so two reply outcomes can lead to the same state.

Start and completion are separate atomic steps. Git can fail, or outlive
its client while holding the lock. A retry preserves the operation
direction. A successful claim can lose its response and require replay.
A successful return frees the room even if its reply disappears.
Heartbeat refresh and ageing do not change ownership. Only a duplicate
first claim result delivered against a subsequent claim of the same room
by the same owner is injected. The synthetic credential is constant.

These are abstract transitions. The model omits SQL, filesystem behavior,
wall time, task changes and additional generations. The state counts are
specific to these choices and cannot be compared directly with Cinch's
305 and 31 states.

### Progress and counterexamples

The temporal property requires infinitely many points where both rooms
are either free or acknowledged as claimed. It does not require holders
to return their rooms. Per room, a continuously enabled retry (including
replay) and child exit are weakly fair. Successful completion is strongly
fair, so repeatedly reaching running work cannot result in endless failures
or crashes. Neither assumption guarantees a deadline.

Replay the negative cases with `blood test inn -k 'without eventual' -k 'missing check' -k 'domain rejects'`
or run the full suite. Representative traces use room 1.

* Without retry fairness, Alice books, Git fails and the system idles
  forever in the blocked state. The test replays the reported stem and
  cycle and checks that the cycle closes on an unsettled state.
* Remove the owner guard. Alice starts and completes a claim. Bob starts
  returning Alice's room on step 3.
* Remove the ID guard. Alice starts and completes claim 1, starts and
  completes its return, then starts claim 2. On step 6 the delayed
  result of claim 1 commits against claim 2.

The tests require the latter two witnesses to succeed up to the last
step on the guarded model and then be rejected. A separate example uses
the domain functions directly to check the same two rejections.

## Observed histories

[The sequential specification](../src/history_tests.blood) is independent
of both the domain functions and the finite graphs. Each JSONL file
represents one initially free room and only booking calls, including
identical replays. Use the six [client captures](../tests/histories/)
or substitute fresh output from the comparison harness.

```sh
(
    set -e
    trap 'rm -f src/observed_tests.blood' EXIT
    python3 scripts/history.py tests/histories/*.jsonl > src/observed_tests.blood
    blood test inn -k observed
)
```

[The converter](../scripts/history.py) validates the fixed tasks and
client labels, preserves invocation and response times in monotonic
nanoseconds, and maps distinct IDs to distinct integers within each file.
It emits only enums and numbers from a closed vocabulary. Every call uses
pool key 0. A lost response becomes an optional, open-ended
`Call.indeterminate`. Its observed end time does not constrain the order.
If it took effect, the first successful replay can reveal the unknown ID.

**Tested** with one ordinary race and one lost response for each of Git
Inn, Cinch and Blood. All six histories admitted a sequential order. The
stage 12 runner checks for overlapping attempts, the correct reply pattern
and a later replay before requiring `try_linearizable` to return Proved.
Changing the loser of the Git Inn race to a successful claim with a
different ID yielded a two-call conflict. The synthetic tests retain a minimal double
win, a changed replay ID and a real-time ordering violation. They also
use separate start and finish calls around a pending observation.

A passing history only establishes a possible order of these observations.
It cannot recover an unobserved ID or establish that a database commit,
event append, heartbeat update or lock inheritance actually occurred.
Those require independent checks in the process harness.
