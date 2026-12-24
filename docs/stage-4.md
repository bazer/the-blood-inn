# Stage 4 review

**Decision.** Continue with pool management in a separate stage. The
one-room experiment can detect lost bookings, duplicated history and
several classes of recovery bugs. Keep the explicit disposable root and
isolated databases until the storage review. The current evidence supports
experiments on local Linux filesystems only.

## Results

A clean source snapshot of `3c6bdbc` passed `make setup references test`
offline using the four cached archives and binaries. The same test suite
runs on a fresh Linux runner in [CI](../.github/workflows/linux.yml).

- **61 native tests** with six captured histories. All [43 properties](../VERIFICATION.md)
  have named tests. Three list tests also ran 101 seeds each. Bounded and
  generated cases leave general proofs open.
- **Two [finite models](models.md)** reached 125 and 1,005 states. The checks
  require full exploration and conditional progress. Removing retry
  fairness, the owner guard or the ID guard produced the expected failures.
- **Three [native clients](recovery.md)** agreed on the normalized booking
  lifecycle, including session precedence, exit codes and heartbeat changes.
  Each passed both races and all eight interruption points, plus preservation
  of unpublished and dirty work and the surviving Git lock test.
- **Nine [process tests](../tests/safety.py)** cover SQL rollback, WAL contention,
  Git in progress, detached HEAD, same-session races, late child locks,
  unfamiliar roots, stale credentials and replacement during a Git operation.
  Stage 4 used a trigger to reject event writes and a test-only interposer
  to fail a commit. Since [Stage 6](storage.md) rejects unexpected triggers,
  the interposer now injects both failures. The tests read the durable
  state independently after exit.

During review, a clean index during a merge could pass preflight, a failed
claim retry could report an empty pool and a child could acquire its lock
while a client waited for SQLite. The client now inspects Git operation
markers, retains the cause of a blocked retry and probes the file lock
after acquiring the marker writer. The extra descriptor stays open until
SQLite closes so the process retains its POSIX locks.

## Development cycle

Run `make measure` to print the [raw samples and summary](measurements.json).
Three rounds on a shared Ryzen 9 5900X Linux x86-64 host used a rootless
Debian forky container, Clang 21.1.8, SQLite 3.55.0, Git 2.53.0 and Blood
0.0.22 in the dev profile. Other jobs could run concurrently. Times below
are milliseconds, including launching the compiler.

| Operation in order | Median | Range |
| --- | ---: | ---: |
| Fresh project build | 3,031 | 2,923–3,301 |
| Unchanged build | 528 | 519–578 |
| Change help text and rebuild | 1,212 | 1,160–1,377 |
| Reject a deliberate type error during build | 88 | 88–111 |
| Repair and rebuild | 540 | 511–600 |
| Restore original text and check workspace | 1,940 | 1,934–1,960 |
| Run package tests without generated captures | 6,578 | 6,516–7,151 |

Each round uses a new workspace, home and cache directory. The downloaded
compiler, standard-library store and OS caches are shared. Each build
must recreate its output. The script checks the changed string in the
executable and verifies the compiler reports the intended type error.
Repair returns to previously compiled text. These figures exclude tool
installation, process tests and a full release build. A comparison with
the complete Bend and Cinch applications needs equivalent workloads.

## What remains uncertain

The [native adapter](../src/platform.c) occupies 130 lines. It provides
SQLite and Linux primitives while the transaction protocol stays in Blood.
Typed layers made it possible to swap the clock, randomness, Git and
registry in the [service tests](../src/services_tests.blood). The process
tests still need Linux signals and SQLite interposition. Blood is pre-alpha.
The local toolchain and library are pinned together and builds use a
separate output path to prevent stale launches.

A model covers two generations and a fixed set of sessions. The history
checker covers one room and a single task per client. The CLI has no
migration, multi-room selection, fetch, public history or terminal UI yet.
The two references have different default file permissions and session
table creation times. Neither observation establishes storage compatibility.
Do not hand a live booking between these clients.
