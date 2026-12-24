# Native runtime measurements

Use one Linux host for all clients. From the repository root, build the
development profile and fetch the pinned release clients once. Run the
collection on an otherwise idle host. The last command also works offline
with just Python, the script and the saved samples.

```sh
make setup references build
python3 benchmarks/runtime.py collect > samples.json
python3 benchmarks/runtime.py report samples.json > report.md
```

The recorded run pinned the collector and all its children to logical CPUs
0–3 and 12–15 with `taskset -c 0-3,12-15` on a 12-core Ryzen host. These
are four physical cores and their SMT siblings. Keep the CPU set the same
for every client if repeating on a different host.

For a quick check, add `--sizes 1 --rounds 1 --warmups 0` to `collect`.
The report prints the selected counts. Keep quick checks separate from
the baseline. Run `python3 tests/runtime_benchmark.py` to check rotation,
aggregation and rejection of malformed samples.

## Workload

For each of 1, 6 and 24 rooms, each client gets a new private home,
seed repository with the same empty commit, local bare remote and pool
of independent clones. The harness replaces the environment, allows only
file transport and runs every child under the temporary root. Setup and
cleanup are outside the measurements.

Run three warmup rounds and discard them. In each of 30 measured rounds,
rotate the starting client through Inn, Cinch and Blood. Each client
finishes its sequence before the next starts. Run the executable directly
with explicit pool, JSON output and sync disabled. Book one room, return
it, then inspect the whole free pool with full and fast status. Reuse
the pool across rounds so caches can warm and history grows. Check
ownership, return, room identities and expected readiness in both views.

The one-room sequence ends with two additional measurements.

- Run `git fetch origin` in the clone against an unchanged local remote.
  This measures local Git overhead with no new objects or network latency.
- Release two threads at a barrier. Each launches a native booking process
  with its own session. Require overlapping invocation intervals, one claim
  and one `no_checkout` with exit 3. Measure from the first invocation to
  the last exit. Return the winner outside the timed interval. Overlap
  alone does not establish how long either process waited for a lock.

Use Python's monotonic performance counter around each subprocess call,
including process startup and output capture. Parse and validate JSON
after timing. A failed operation invalidates the run. Interpret small
differences with care because scheduling, storage and caches affect the
measurements.

## Saved data

The JSON contains tool versions, architecture, executable SHA-256 digests,
run parameters and rows in execution order. Each row starts with room count,
zero-based round and client name. Positive integer nanoseconds follow in
the order book, leave, full status, fast status and, for one room only,
fetch and pair. Child output, sessions, paths and booking IDs stay out of
the samples. The renderer checks row counts, order and shape before
computing the median and nearest-rank p95 (29th sorted observation of
30). It converts to milliseconds and rounds to two decimals for display.
