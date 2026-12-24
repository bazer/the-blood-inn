# Comparing the three Inn clients on Linux

[Measured tables](measurements-stage-7.md) · [Verification review](verification-stage-7.md) · [Release and rollback](release.md)

**Decision.** Prepare an experimental 0.1.0-rc.1 archive. Keep Blood in
disposable pools. The tests show that interrupted bookings can survive a
client change in specific fixtures. The [lock differences](handoff-crash.md)
still matter for real users. The candidate retains the test root and
identity checks.

## Runtime

At 24 rooms, Blood and Git Inn took almost the same time to book a room
(39.44 and 39.55 ms median). Blood returned it in 24.41 ms, compared
with 26.73 ms for Cinch and 31.67 ms for Git Inn. Full status favored
Git Inn at 291.61 ms. Blood took 355.73 ms and Cinch 413.87 ms. Cinch
had the lowest median fast status at this size, 5.23 ms.

The two-process race exposed a different cost. Both Blood requests
finished in a median 56.72 ms, compared with 43.67 ms for Git Inn and
46.44 ms for Cinch. All 90 timed races had exactly one winner. The
isolated local fetch medians stayed close to 11 ms. Differences below
one millisecond in these small samples deserve little weight.

![Median and p95 latency of the three Inn clients](runtime.svg)

The [complete tables](measurements-stage-7.md#native-runtime) include
all room counts. Times are end-to-end CLI latency. They include Git,
SQLite, process startup, policy checks and output capture. Full status
checks each clone. Fast status reports registry state with Git readiness
unchecked. Choose the full check when working-tree health matters.

## Development feedback

A fresh Blood build took a median 3.96 seconds. Git Inn took 79.40 seconds
and Cinch 165.65 seconds. The local Blood binary occupied 3,163,640 bytes.
The median peak RSS of its largest build process was 759 MiB, close to
Cinch at 712 MiB. Git Inn reached 11,178 MiB.
After a change to the
domain function body, the median check took 157 ms and a runnable
executable took 1.20 seconds. Editing the signature and its callers
raised the latter to 1.50 seconds. Repeating an unchanged build took
25 ms. An intentional type error left no launchable target. Repair and
a help edit produced a working executable in a median 1.55 seconds.

The single Blood domain test took 6.60 seconds after the body edit.
Running the package suite took 6.50 seconds. A focused test isolates a
failure, but saved little time here. The pure Bend tests can run directly
from source. After the same class of edit the selected Bend test ran in
159 ms, even though building its entire native application took 74.77
seconds. Cinch used the compiler profile pinned by its 0.1.0 release.
The later compiler and cache experiments on its development branch are
outside these measurements.

The implementations, optimizations and test scopes differ. These timings
describe the cost of the named tasks on this host. They cannot establish
a general language ranking.

## What was measured

- **Runtime.** The [runtime harness](runtime-method.md) launches the two
  published Linux binaries verified by [references.sh](../scripts/references.sh)
  and the local candidate. Each pool size gets three warmups and 30 rounds.
  Rotation gives each client ten turns in each position. The 1,080 timed
  lifecycle and inspection calls are separate from 90 local fetches and
  90 two-process races. A race ends when both requests have returned.
- **Build.** Fresh workspaces share a preinstalled toolchain and OS page
  cache. Time excludes compiler bootstrap and network transfers. Each
  source archive is verified against its SHA-256 and built three times.
  The source archives lack Git metadata, so a locally rebuilt Git Inn
  reports an unknown commit. The input commit and archive digest are
  recorded separately. Published and locally built executables have
  separate identities and sizes.
- **Scheduling.** Builds use three groups of four physical cores and their
  SMT siblings on one Ryzen 9 5900X. The [driver](../benchmarks/run-builds.sh)
  rotates every client through all three groups. These are elapsed times
  with other jobs active, including concurrent builds. The first round
  required separate restarts for missing Bend dependencies and a moved
  Cinch seed path. Only complete trials with verified outputs are retained.
  Runtime was collected separately after the compiler jobs finished.
- **Profiles.** Bend 2.0.41 uses its native `-o` path and Clang at `-O3`.
  Cinch seed 65ea4ee uses Cargo dev with debug info and incremental Rust
  compilation disabled, the release runtime, `build --deny-todo` at default
  optimization level 0 and three native C objects. Blood 0.0.22 uses
  `build inn.main --dev`, the same profile as the candidate. Tool versions,
  commits and hashes are in the [inputs](measurements-stage-7.md#reproduction-inputs).
- **Warm edits.** Each [reference trial](../benchmarks/reference.py)
  performs a cold build, an unchanged Make call, installation into a fresh
  prefix and one rebuild after a help, body or signature edit. Help must
  show the changed text. The body swaps the first two lease field checks.
  The signature adds an enable flag and updates the callers. Each case
  requires a fresh executable. The combined warm row uses one observation
  per edit per client. The [Blood detail](blood-method.md) also measures
  three builds with the executable deleted and the cache retained, and
  all three edits in every round. References install the binary with
  Make. Blood installs its binary and four completion files.
- **Checks and repair.** [Reference checks](../benchmarks/feedback.py)
  use Bend `--check-only` or Cinch `check --deny-todo` on the edited module.
  The selected test checks lease validation in a reduced copy of the
  original test entry point. The fast suites run the eight Bend or 15
  Cinch domain cases. The help test times a real launch and checks its
  text outside the timer. Blood checks the package and runs a filtered
  test or its package tests. Each client also gets a warm typecheck with
  a deliberately ill-typed lease validation, then a check after restoring
  the clean source. The separate Blood Make experiment measures recovery
  all the way to a runnable binary.
- **Memory.** Linux `wait4` reports the largest process high-water mark
  including reaped children. Concurrent process memory can be higher.
  Executable sizes exclude toolchains, notices and completions.
- **Verification.** Read the [matrix](../VERIFICATION.md) alongside the
  [mutations and counterexamples](verification-stage-7.md). Native source
  includes first-party C bindings. The reference inventory follows the
  [Cinch proof boundaries](https://github.com/bazer/the-cinch-inn/blob/v0.1.0/comparison/bench_sources.py).
  Git Inn's domain code counts as application code. Cinch's two model
  modules count separately. Tests include source code under tests and
  the Cinch comparison harness, excluding benchmark drivers and stored
  data. Counts include comments and blanks. Generated compiler code,
  dependencies, probes and external proofs are excluded. Test lines and
  proof lines provide different kinds of evidence.

## Reproduce from the saved samples

The [JSON files](../benchmarks/samples) contain timings, tool versions,
relative source paths and identities. The renderer recomputes summaries
and rejects incomplete or mixed trials. It needs Python 3.10+ and no
installed client.

```sh
python3 benchmarks/report.py
python3 benchmarks/report.py --check
make benchmark-check
```

## Collect a new run

Use the [stage 7 checkout](https://github.com/bazer/the-blood-inn/tree/41a624e5421153679a3bd1049799291732309e55)
on x86-64 Linux. The collector checks the exact 0.1.0-rc.1 source to keep
the historical baseline reproducible. In addition to the README tools,
provide current Rust and Cargo, Node.js, tar, gzip, curl and taskset.
Keep the same absolute toolchain paths for setup and measurement. Cinch
embeds its runtime source path. Use a new directory for the results.
The first two Make targets download dependencies. The measurements can
then run without external network access. Adjust the CPU groups for the
host topology before collecting elsewhere.

```sh
set -eu
make setup references build
make benchmark-tools
out=$(mktemp -d)
python3 benchmarks/metadata.py > "$out/metadata.json"
python3 benchmarks/evidence.py collect > "$out/evidence.json"
benchmarks/run-builds.sh "$out"
for name in inn cinch blood; do
  python3 benchmarks/feedback.py "$name" > "$out/$name-feedback.json"
done
taskset -c 0-3,12-15 python3 benchmarks/runtime.py collect > "$out/runtime.json"
python3 benchmarks/report.py --samples "$out" > "$out/report.md"
python3 benchmarks/chart.py < "$out/runtime.json" > "$out/runtime.svg"
```

Use the same tool versions to compare results. A different toolchain can
change both timings and binary digests. Preserve the published baseline
when experimenting with later optimizations.
