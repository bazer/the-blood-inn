# Inspecting a disposable pool

Run these commands after the README example creates a pool. Keep the
same private home and `BLOOD_INN_TEST_ROOT`. No session is needed for
ordinary inspection. **Back up older fixtures offline first.** Status,
history, instructions and ordinary doctor checks can all
[upgrade the registry](storage.md#when-the-version-changes).

```sh
git blood --pool "$demo/pool" status --fast
git blood --pool "$demo/pool" status repo-0 --details
git blood --pool "$demo/pool" history --owner alice --limit 10
git blood --pool "$demo/pool" history --include-heartbeats --details --json
git blood --pool "$demo/pool" doctor --sandbox --session alice
git blood --pool "$demo/pool" instructions --repo server
```

## Availability and history

`status` checks the marker, work tree, branch and local tracking refs
before reading each room's lease. It does not fetch. An occupied room
can show a Git issue while retaining its booking. Use `--stale-minutes N`
to mark an old heartbeat, by default after 60 minutes. A stale booking
still belongs to its owner. A named room or `--details` includes local
changes. A full listing can span concurrent bookings and returns.

`--fast` uses one SQLite read transaction and skips checkout checks. An
unoccupied room is `unreserved` with Git readiness `unchecked`, even if
the clone is gone. Always use `book` to acquire a room.

Both views accept a room name and `--repo NAME`. History sorts by
descending sequence, skips operation starts, retries and heartbeats,
and shows up to 30 matches by default. Use `--details` for intermediate
steps, `--include-heartbeats` for refreshes, and `--limit 0` for all
matches. For the next page, pass the previous page's last sequence to
`--before`. Keep all the digits. Imported events use `legacy-SEQUENCE`
as the public event ID. Tokens and original import documents stay private.
Owner, task, file names and paths are public data.

## Display and watch

Use `--json` for automation or `--table` to force a table. By default
redirection selects JSON and a terminal selects a table. A width cap
(`--width 40` through `4096`) or `--color auto|always|never` requests a
table unless JSON is explicit. Auto color respects `NO_COLOR` and
`TERM=dumb`. Wide tables use system zoneinfo for the configured time
zone. JSON times remain UTC.

Connect stdin and stdout to a terminal for `--watch`. The default
refresh period is three seconds. Set `--interval` from 0.1 to 3600
seconds with up to three decimals. History can browse all matching
events by default. Use arrows, Page Up, Page Down, Home and End to
navigate. Enter opens a frozen snapshot, Esc returns, `d` toggles
intermediate events and `l` resumes live updates. Quit with `q` or
interrupt with Ctrl+C (exit 130). A history refresh counts matches and
loads only the visible page. No read transaction spans the input wait.

## Diagnostics

`doctor` checks registry integrity, foreign keys and room health. A
report with issues is written to stdout with exit 4. `--sandbox` checks
session availability, executables, registry and marker writers and
local Git access. Writer probes roll back immediately. Only an explicit
`--sandbox --probe-remote` runs `ls-remote`, after local checks and
identity validation, skipping rooms with sync disabled.

`instructions` prints a Markdown guide with shell-quoted commands.
Choose `--repo NAME` when more than one repository is registered.

## Evidence and limits

Run `make references build` and `python3 tests/views.py`. The comparison
uses three independent local fixtures. It checks redirected JSON,
selected tables, filters, health and private fields. Blood-specific
tests cover short and long history pages, timestamps across a DST
change, a changed remote, missing directories, shell quoting, busy
writers and watch cleanup on a pseudoterminal.

Exact terminal rendering can vary. Blood uses libc cell widths with
combining and joined emoji handling, without complete grapheme
segmentation. Watch layout and key hints differ from Git Inn. Sandbox
classifies inaccessible files as unavailable and can report discovery
failure when the private registry cannot open. It does not distinguish
all permission failures from missing files. Forced termination with
SIGKILL cannot run terminal cleanup.
