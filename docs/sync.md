# Synchronization in a disposable pool

| Policy | New booking or claim retry | Return or release retry |
| --- | --- | --- |
| `none` | Check local readiness | Switch a clean topic to the base |
| `on-book` | Fetch and fast-forward | Check tracking locally and switch to the base |
| `both` | Fetch and fast-forward | Switch to the base, fetch and fast-forward |

Replaying a successful booking leaves its timestamp and Git state alone.
On a successful synchronized claim, `pulled_at` records the completion
time. If a transfer fails, keep the same session, restore the remote
or transport, and run `retry`. A failed return can already have switched
branches. Save work on a topic branch before leaving.

## What gets updated

The [Git service](../src/git.blood) checks the working tree and Git
operation markers. For either tracked policy, the [synchronizer](../src/sync.blood)
checks the effective fetch URL against the saved digest and verifies
the full base and upstream refs, mapping and commit distance. A local
base with unpublished commits blocks synchronization. A return checks
these conditions before leaving a topic.

A fetch requests only the configured base into its remote-tracking ref.
Git may update that ref even when the booking remains blocked. The
client checks the resulting commit and passes its object ID to
`git merge --ff-only --no-overwrite-ignore`. It rechecks the branch,
cleanliness, HEAD, base and tracking tip before reporting success.
There is no reset, automatic stash or fallback to a cached tip on error.

A pending reservation holds the room and session while Git runs. The
registry writer is available to other rooms. The client rechecks the
configuration, binding and operation before each mutation and again
at completion. These checks assume cooperative callers and trusted
repositories. They cannot serialize arbitrary external Git commands,
configuration edits, hooks or filesystem changes.

## Transport boundaries

Local commands have a 15-second deadline. Explicit
remote probes have 5 seconds and clone and fetch have 120 seconds. GNU `timeout` sends TERM to the process
group and escalates after one second. A mutating Git process and its
supervisor inherit the room marker lock.

Only the chosen transport can run, subject to the caller's
`GIT_ALLOW_PROTOCOL`. Use local paths, absolute `file:///` URLs, or
simple ASCII HTTP(S), Git and SSH addresses. SCP-style SSH is also
accepted. The network URL parser rejects percent escapes, query strings,
fragments and HTTP credentials. Git uses a fresh environment, without
inherited Git configuration, prompts or raw child diagnostics.
HTTP redirects are disabled. HTTPS permits a private CA via an absolute
`GIT_SSL_CAINFO`. SSH uses a supplied `SSH_AUTH_SOCK` and strict host
keys in `$BLOOD_INN_TEST_ROOT/.ssh/known_hosts`. It ignores host SSH
configuration and private key files. Use a disposable agent and keys.

## Reproduce

Run from the checkout root after toolchain setup. The environment
variable enables the two-minute test of the actual fetch deadline.

```sh
make build
TEST_FETCH_DEADLINE=1 python3 -m unittest discover -s tests -p 'sync*.py' -v
```

[Local tests](../tests/sync.py) exercise missing and rewound refs,
preservation of local work, offline retries, unrelated fetch mappings,
a changed tracking ref after merge, and a second booking during a
paused fetch. A deliberate SQL update during fetch checks that a stale
policy stops the merge. Only disposable databases are modified.

[Loopback tests](../tests/sync_transport.py) use ephemeral ports, bare
repositories, Git's upload-pack service and read-only HTTP file serving.
The TLS case requires OpenSSL. The SSH case requires a non-root account,
OpenSSH tools and `/usr/sbin/sshd`. The test gives that daemon a new key,
a single ephemeral authorized public key and a forced upload-pack command.
Missing prerequisites cause explicit skips. These tests cover local
transfers and failures, not Internet hosting or production credentials.
