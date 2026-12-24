# Stage 11 · Does the client choose the same room?

**Yes, in all 27 stable three-room layouts tested.** One change confined
to the CLI breaks agreement with a single ready room. The
[stage 10 theorem](selection-proof.md) still applies to the pure selector.
The client makes its own decision across several reads, and a competing
booking can change the answer between them.

Run from the repository root on Linux with [the pinned tools](../README.md#build).
The production sources are unchanged from
[697f7c2](https://github.com/bazer/the-blood-inn/tree/697f7c20c454c8b2be6772f2e88ca5b3f1314821).

```sh
make setup references
make scan rebooking
make test
```

The first two test targets exercise real Blood processes in disposable
pools. The full suite includes both targets, the model checks, the earlier
history captures, all three clients and interruption tests.

## Shortest distinguishing run

Run `make scan`. The [test](../tests/scan.py) builds a private copy of
the CLI. In [`claim_available`](../src/booking.blood#L79-L110) it changes
only the condition after the lease recheck to require
`s.room.phase == Phase.Free && p.name != "repo-0"`.

1. Create a one-room pool with sync disabled. The checkout is clean on
   its base branch, free and unlocked.
2. Alice calls `book scan` for repository `server` with no existing binding.

| Observation | Original | Changed scan |
| --- | --- | --- |
| Pure selector | Select `repo-0` | Select `repo-0` |
| CLI | Exit 0, claimed `repo-0` | Exit 3, `no_checkout` |
| New events | `claim_started`, `claimed` | None |
| Lease and session | One matching pair | Neither |

One eligible candidate and one booking suffice. Without a candidate the
changed branch cannot execute. Both [pure regression tests](../src/selection_tests.blood)
must pass uncached in the changed workspace. The same comparison used on
the original client must then report exactly this mismatch. A compiler
error, a different failure or a missing observation fails the experiment.

## Stable inventory

[The test driver](../tests/scan.blood) compiles with a verbatim copy of
[the domain](../src/domain.blood). It calls `select_room` with a valid
synthetic lease and fixed time. On selection it checks the full decision,
including both timestamps and `ClaimStarted`, before emitting a name.
On exhaustion it emits `no_checkout`.

The harness adds `repo-0`, `repo-1` and `desk` to the same repository,
in that order. The expected scan order is `desk`, `repo-0`, `repo-1`.
A fourth checkout, `archive`, sorts earlier but belongs to another
repository. The harness independently sets each candidate to held, free
with an untracked file, or free and ready. It creates held leases through
real bookings. Once the layout is set, membership, Git state and other
leases stay fixed. All locks are available.

For each of the 27 layouts the harness compares the name or exhaustion
with the domain result. On success a [SQLite hook](../tests/pause.c)
stops the real process after the first registry commit. The durable
`claiming` lease, session and `claim_started` event must agree on their
shared fields, with the event time equal to both lease timestamps. The
harness resumes the process and checks the public reply, final lease,
session and event pair. On exhaustion Alice must leave no reservation,
binding or new event. The other workers' rows and events stay unchanged.
Generated IDs, credentials and clock values are checked for consistency
within a run. Their concrete values differ from the driver's synthetic
inputs.

## When observations change

Each row runs once with only `repo-0` and once with a clean, unlocked
`repo-1` after it. The listed result is required for that schedule.

| Observation at the first candidate | With a spare | Without a spare |
| --- | --- | --- |
| Another process holds the marker flock | Claim `repo-1` | `no_checkout` |
| Git status fails on an invalid index | Claim `repo-1` | `no_checkout` |
| Bob finishes booking `repo-0` after Alice reads its name | Claim `repo-1` | `no_checkout` |

For the race, the hook stops Alice on `SQLITE_DONE` after fetching the
first candidate row, before locking the room. Bob must succeed on that
very room. Alice resumes, sees the occupied lease under the registry
writer and continues past it. Here the hook observes the initial read
instead of the first commit. Bob's lease, session and events must survive
unchanged. No timing delay determines the winner.

## How far the evidence transfers

| Evidence | Assumptions and limit |
| --- | --- |
| [Pure selection](selection-proof.md) and live comparison | A new session, valid lease, fixed repository membership, matching name order and readiness, available locks, successful I/O and unchanged competing leases let the SQL scan represent a static list. The comparison tests specific layouts. General equivalence of the two algorithms remains open. |
| [Ownership and progress](progress.md) | Five exact finite graphs. The largest has three workers, two rooms and three allocations. Progress requires eventual retry, child exit and acknowledged Git success. Applying it to processes would require those scheduling assumptions and a correspondence between real operations and the model's atomic steps. |
| [Rebooking history](rebooking.md) | The 14 observed steps include separate pending starts and finishes. A separate injection uses the old identity with the real domain completion function. The check establishes a possible order of these observations. |
| [Durable state and Git locks](durability.md) | Process kills around both commits, local SQLite and Linux locks, explicit retries and trusted fixtures. [Locking differs by client](handoff-crash.md#exclusion-and-differences). Power loss, arbitrary filesystems and simultaneous management of one pool remain outside the claim. |
