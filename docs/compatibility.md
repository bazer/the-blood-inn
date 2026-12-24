# Stage 5 compatibility

The target is the [Git Inn 0.8.0 CLI](https://github.com/bazer/the-git-inn/tree/v0.8.0).
The second reference is [Cinch Inn 0.1.0](https://github.com/bazer/the-cinch-inn/blob/v0.1.0/docs/compatibility.md).
[Reference setup](../scripts/references.sh) pins both commit IDs and
binary digests. Each client gets a separate private home, source and
pool. The fixtures invoke the public commands through Git and use
direct child processes for specific crash boundaries.

**Keep using disposable pools.** CLI agreement does not qualify a
database for handoff. Until the separate storage review, Blood requires
`BLOOD_INN_TEST_ROOT` and a Blood-created gate. It rejects unfamiliar
registries and old SQLite schemas. Use the original manager for live
rooms, including the development pool.

## Coverage by command

The links identify executable evidence for the corresponding
[reference rows](https://github.com/bazer/the-cinch-inn/blob/v0.1.0/docs/compatibility.md).
A match on these cases does not establish parity for every error path.

| Command | Evidence and limits |
| --- | --- |
| Global selection | [Pool fixtures](../tests/pools.py) compare explicit, environment, nested and external lookup and multiple repositories. Blood needs its private sidecar for external discovery. |
| `help`, `help commands` | [Installation tests](../tests/maintenance.py) check topic names, direct help and suggestions. Examples use Blood and its disposable root. |
| `--version` | [Installation](../tests/maintenance.py) exercises `--details` through Git. The binary reports its own name, compiler and schema. |
| `pool create` | [Pool fixtures](../tests/pools.py) exercise multiple repositories, a custom branch and remote, clone failure and human output. [Transport tests](../tests/sync_transport.py) use loopback. A failed clone can leave an empty Blood registry. |
| `book` | [Races and lost replies](../tests/compare.py), [concurrent multi-room selection](../tests/pools.py) and [slow fetch](../tests/sync.py). Markers serialize Git work per room. |
| `room` | [Safety tests](../tests/safety.py) cover path output, unchanged heartbeat and stale credentials. [Multi-room tests](../tests/pools.py) check branch and base. The client omits optional hosting links. |
| `resume` | [Session precedence and heartbeat](../tests/compare.py) and [terminal summaries](../tests/pools.py). |
| `leave` | [Crash boundaries](../tests/compare.py), [dirty and detached work](../tests/safety.py) and [offline return](../tests/sync.py). |
| `retry` | [Interrupted claims and returns](../tests/compare.py), [surviving Git children](recovery.md), [offline recovery and changed policy](../tests/sync.py). |
| `pool` | [Ordered multi-repository inventory](../tests/pools.py) including repeated creation and external paths. |
| `pool register` | [Registration](../tests/pools.py) checks duplicate paths, linked worktrees, competing pools and directory replacement during interruption. Only independent clones in the disposable workspace are accepted. |
| `pool expand to` | [Growth tests](../tests/pools.py) cover target totals, changed sources, unavailable rooms and interrupted publication. A receipt can outlive a failed publication. Preserve it for recovery. |
| `pool set-sync` | [Policy tests](../tests/pools.py) cover preview, active reservations and source changes. [In-flight check](../tests/sync.py) rejects a changed policy before merging. |
| `pool import` | [Python v1 fixtures](../tests/pools.py) compare preview, apply, replay, public IDs and source events. Refusals include active reservations, malformed data and duplicate keys. [Input limits](pools.md#import-a-python-v1-export) restrict larger or incomplete exports. |
| `status` | [Inspection](../tests/views.py) covers fast and full views, tables, changes, stale owners, room selection and private fields. |
| `history` | [Inspection](../tests/views.py) checks filters, paging, heartbeats, legacy ID redaction and terminal restoration. [Watch layout and glyph widths](views.md#evidence-and-limits) can differ. |
| `doctor` | [Health and sandbox](../tests/views.py) cover writer contention, missing rooms and probes. Some permission failures appear as unavailable paths. |
| `maintenance` | [Independent previews](../tests/maintenance.py) compare rooms and local candidates. SQLite can checkpoint an existing WAL when the connection closes. |
| `maintenance remove` | [Interactive and scripted tests](../tests/maintenance.py) cover changed tips, approval, cancellation, a prepared transaction and a concurrent registry change. [Conservative exclusions](maintenance.md#safety-and-scope) can omit rooms or branches. |
| `instructions` | [Quoting and repository selection](../tests/views.py) check generated Markdown and shell arguments. Examples refer to `git blood`. |

## Automation and operational limits

Use `--json` and check the exit code and both output streams. Redirected
results default to JSON. `room --path` and `instructions` return text.
Diagnostics omit raw Git errors. Text, suggestions, optional details and
some refusal codes differ from the references. For example, an invalid
private gate gives `invalid_pool` with exit 3. Health and maintenance
reports can exit 4 with useful output on stdout. A terminal interrupt in
watch mode exits 130. Only a successful return frees a booking.

Use trusted repositories and cooperative workers. A local Git hook,
uncoordinated filesystem change or direct SQL edit can invalidate a
check. Keep interrupted staging files until you have identified them.
The [network policy](sync.md#transport-boundaries) limits accepted URL
forms, credentials and redirects. A host that needs interactive login,
a custom SSH configuration or an HTTP credential helper can fail here.

## Reproduction

```sh
make setup references
make test
TEST_FETCH_DEADLINE=1 python3 -m unittest discover -s tests -p 'sync*.py' -v
```

A clean export of `36c4cd9` used the four cached inputs in a rootless
Debian forky container with external networking disabled. The suite
checks 61 Blood tests on saved and fresh histories, three property
tests with 101 seeds each, nine safety cases, ten pool cases, five
inspection cases, the three-client crash comparison and the maintenance
and installation scenarios. The ordinary container run omits the
two-minute deadline and SSH. The separate host run enables both tests
and covers all 15 sync and loopback cases.

## Development cycle

[Three fresh workspaces](measurements-stage-5.json) measured the dev
profile with Blood 0.0.22, Clang 21.1.8, SQLite 3.55.0 and Git 2.53.0.
The compiler and OS caches were shared. Other jobs could run concurrently.
Run `make measure` to repeat. These are development timings, in
milliseconds, separate from the release benchmarks planned for Stage 7.

| Operation | Median | Range |
| --- | ---: | ---: |
| Fresh build | 3,614 | 3,528–3,956 |
| Unchanged build | 714 | 702–799 |
| Rebuild after a usage text edit | 1,571 | 1,407–1,641 |
| Reject a deliberate type error | 119 | 115–165 |
| Repair and rebuild | 741 | 697–768 |
| Check the restored workspace | 2,420 | 2,099–2,545 |
| Package tests without generated captures | 7,129 | 6,940–7,247 |
