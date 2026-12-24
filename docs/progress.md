# Stage 11 concurrency checks

The [Blood model](../src/models_tests.blood) extends the [two controls](models.md)
from `697f7c2`. Run the following after `make setup` with the pinned Blood
0.0.22 compiler and matching verify library.

```sh
BLOOD_NO_VERDICT_CACHE=1 .tools/blood/blood test inn \
  -k RoomRace -k 'stage 11' -k 'without eventual' -k 'missing check' \
  -k 'domain rejects' -k 'old heartbeat'
```

## Exhaustive finite results

Each row passed the safety and fair progress checks. The tests use
`verify.spec` in exact mode from one empty state, without symmetry reduction,
depth limit or state cap. They require `Proof.Proved`, an exhausted space
and the listed counts before checking liveness on that space. Only
`Proof.Proved` passes the positive liveness check.

| Run | Rooms | Allocation limit | Delayed delivery | Workers | States | Edges |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| RoomRace | 1 | 2 | omitted | 2 | 125 | 443 |
| TwoRooms | 2 | 2 | omitted | 2 | 1,005 | 5,731 |
| Third allocation | 2 | 3 | omitted | 2 | 4,527 | 26,889 |
| Old result | 2 | 3 | explicit | 2 | 4,527 | 27,061 |
| Cara joins Alice and Bob | 2 | 3 | explicit | 3 | 17,950 | 109,633 |

Each worker has one session and one fixed task. Booking takes the first
free room and spends one allocation at claim start, even if Git fails.
IDs increase across the pool. Retries preserve direction and ID. Heartbeats
have two ages. Idle, failure, crashes, retries and age changes can repeat
without bound. Edges count enabled actions, including self-loops.

The old result duplicates the successful claim of ID 1 in room 1 during
a running claim of ID 2 or 3 by the original owner. Task, direction and
synthetic token match. The controls omit rejected actions. Explicit delivery
counts each such rejection as an unchanged-state edge, adding 172 edges
with two workers. The tests check equality of the whole state on delivery
and require a reachable third claim after both earlier leases have ended.
The existing missing-ID mutant demonstrates an erroneous commit on ID 2.

## Safety and progress

Safety needs no fairness. Each occupied slot stores one valid owner and
one allocated ID. Neither can occur in two slots. Free slots have neither.
Independently stored session room numbers must be in range or absent
and agree with ownership in both directions. Foreign returns and obsolete
commits are forbidden.

Progress means that infinitely often **all rooms together** are free or
acknowledged as claimed. Per room, a continuously enabled owner retry
(including lost-reply replay) or child exit must eventually run. Successful
completion with acknowledgement (`Finish`) is strongly fair whenever
enabled infinitely often, even across intermittent failures and crashes.
This last assumption covers reply delivery as well as Git success.

### Observed stalls

Each run below removes one fairness condition from RoomRace while keeping
all actions and the other conditions. Safety still passes on all 125 states
and 443 edges. The tests require a liveness violation and replay the
reported prefix and nonempty cycle from the empty state. Every cycle
stays unsettled and returns to its exact entry state. Alice acts in room 1.

| Removed assumption | Prefix | Repeating cycle |
| --- | --- | --- |
| Eventual retry | Book, Lose | Idle with an unacknowledged claim |
| Eventual child exit | Book, Crash | Idle with the child holding the lock |
| Eventual Git success | Book | Fail, Retry, Crash, Exit, Retry |

The last cycle returns to running work and satisfies both remaining
conditions. The witness checks pin the traversal order of the current
checker. A different valid witness requires review if the checker changes.

These results concern abstract transitions. They give no deadline,
guarantee of a room for a waiting worker, or obligation to return a claim.
They do not establish progress for unbounded allocation, the CLI, SQLite,
real locks or a particular Git process.
