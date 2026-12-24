# Interrupted schema 5 handoffs

Run `make setup references build` and `python3 tests/handoff_crash.py` on
Linux. The [test](../tests/handoff_crash.py) checks the pinned executables
in [recovery.md](recovery.md). It exercises Blood → Git Inn 0.8.0,
Git Inn → Blood, Blood → Cinch 0.1.0 and Cinch → Blood. Every case starts
with its own private home, local bare remote and one-room pool created by
the first executable under umask 077 with sync disabled.

The first client receives SIGKILL before or after either registry commit
of `book` or `leave`. The second executable performs the recovery in the
same pool with the original session. All 32 cases use the
[commit boundary checks](recovery.md#killing-the-client), including exact
event order, intact bindings and lost-reply replay. A separate interrupted
dirty return checks that the second client refuses to discard changes,
then retries after the worker commits them.

## Exclusion and differences

A post-checkout hook holds Git open during a return. While Git runs the
registry writer is available and the room marker writer is held. The
second client must report `busy` on retry. After killing the first client
the test verifies that both session and marker SQLite writers are available,
but an exclusive `flock` on the marker is still denied. Retry must still
report `busy` without changing the pending return or heartbeat. Once Git
exits, retry must free the room and preserve the unpublished topic commit.

The following probes use fresh fixtures and hold each lock in isolation.
The columns identify the client receiving the command.

| Lock held by the test | Blood | Git Inn 0.8.0 | Cinch 0.1.0 |
| --- | --- | --- | --- |
| Session database writer during a new `book` | busy | busy | busy |
| Session database writer during `leave` | busy | free | busy |
| Marker database writer during `leave` | busy | busy | busy |
| Exclusive marker flock during `leave` on main | busy | free | free |
| Exclusive marker flock during `leave` on topic | busy | release_blocked | release_blocked |

Git Inn also leaves the session writer available during the live checkout
hook. With an isolated marker flock, both references can finish a return on
main. On topic they record `switch_failed` and require retry after unlock.
Blood refuses before recording a return in both cases. Treat these
differences as limits on lock compatibility. Keep real pools under a
single manager. These tests cover local process death and explicit retry,
with no claims about arbitrary concurrent operations or power loss.
