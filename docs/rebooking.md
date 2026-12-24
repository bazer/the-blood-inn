# Recovery across two bookings

After `make setup build`, run `python3 tests/rebooking.py`. The script
uses a private temporary home, a local Git remote and a one-room Blood
fixture. It compiles the existing SQLite pause hook, then checks the
fresh observations in a temporary copy of the Blood workspace with
verdict caching disabled. The six [original race histories](models.md#observed-histories)
still use their original checker.

The [capture](../tests/rebooking.py) has 14 steps. Alice books, returns
and books again with the same task and session. On **each** operation
the hook stops the client immediately after its first registry commit.
The harness kills it before any reply, reads the committed lease, observes
`room` returning `session_pending` and checks that Bob gets `no_checkout`.
Alice finishes with `retry` and replays each successful booking.

Each start interval runs from invocation through confirmed death. The
subsequent lease read identifies the committed start. The pending error
does not identify the phase or ID, so that observation includes a lease
read. The finish interval covers the whole retry, including its internal
restart of pending work. The harness checks the reply against the lease
or, for a free room, the absence of a lease and the released event's ID.
These reads occur without concurrent writers. Distinct reservation IDs
map to distinct integers. Times are monotonic nanoseconds.

The [sequential specification](../src/rebooking_tests.blood) checks this
trace first. A separate copy injects a **synthetic** rejection of the
first claim's delayed result while the second claim is pending. The
current finish and replay must still work. No old Git process survives
in this experiment. Six modified prefixes must produce a linearizability
violation, including acceptance of the old result, a changed replay ID,
a second winning start for Bob, reuse of the returned ID and two pending
observations without their starts. An inconclusive search fails the test.

A synthetic two-room test shares key zero across rooms. Different
sessions can start in different rooms, a single session cannot take
both, and exhaustion requires both rooms to be occupied. The model
assumes ready rooms and remembers only the preceding generation per
room. These finite checks establish possible orders for the stated
observations. They do not prove general crash safety or event uniqueness.
