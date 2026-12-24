# The Blood Inn

Build a third implementation of [The Git Inn 0.8.0][inn] in [Blood][blood].
Install a single Linux x86-64 executable, `git-blood`, invoked as `git blood`.
Keep `git inn` and `git cinch` usable independently.

[Stage 4 results and decision](docs/stage-4.md) · [Stage 5 compatibility](docs/compatibility.md) · [Stage 6 storage support](docs/storage.md) · [Stage 7 comparison](docs/stage-7.md)

**First demo.** Alice and Bob race for the last room in separate processes.
The winner's client dies after the booking commits and before it replies.
The loser cannot take or release the room. Repeating the winner's request
recovers the same reservation ID without a new event or heartbeat. Only the
winner can return it. The next booking gets a fresh ID.

**Decision after the demo.** Do Blood's typed services, fault simulation
and incremental checks make this protocol easier to change and verify?
Review the evidence before spending time on the rest of the CLI.

## What stays the same

- Use Git Inn 0.8.0 (`831357f7cad778ad6e586af0617261400cd78b6c`, schema 5)
  as the behavioral reference. Use [The Cinch Inn 0.1.0][cinch] as a second
  implementation and reuse its [comparison cases][compat]. Resolve release
  tags to commits and record the actual binaries used. Document disagreements
  with minimal examples. A wrong or unsafe reference outcome needs review.
- Preserve [automation behavior][automation], including JSON, stdout, stderr,
  exit codes, history order and session lookup (`--session`, `CODEX_THREAD_ID`,
  `GIT_INN_SESSION`, in that order). Allow documented differences for the
  executable name, build identity, generated instructions and completions.
- Use the same external Git and system SQLite as the other clients. Keep the
  protocol in Blood. Limit native code to missing platform bindings. Evaluate
  Blood's own Git and SQLite libraries separately if useful later.
- Use the installed Git Inn for development bookings. Exercise experimental
  clients only in private temporary pools with separate clones, a temporary
  home, local remotes and inherited pool, session and Git settings cleared.
  Require an explicit disposable root. Give each client its own fixtures
  except in dedicated schema 5 handoff tests. Keep each live pool under
  its original manager.

## 1. Establish a reproducible build and a comparison harness

- [x] Pin a Blood toolchain and matching libraries by version and digest.
  Keep the installation local. Record host, linker, Git and SQLite versions.
  Build, check and test on a fresh Linux runner and repeat offline with the
  toolchain cached. Record pre-alpha compiler problems as minimal examples.
- [x] Build `git-blood --version --details` and `git blood help`. Probe argument
  passing, process exit and signal handling, child-held file locks, SQLite
  bindings, rollback and WAL contention. Inspect errors and cleanup paths.
- [x] Run one harness against the two reference binaries. Normalize temporary
  paths, timestamps and generated IDs while preserving identity, ordering
  and whether a heartbeat changed. Prove the harness detects a changed ID,
  an extra event and a wrong exit code. Keep secrets out of logs.
- [x] Record the cost of the first build, a warm repeat, an edit, a deliberate
  type error and its repair. Repeat these measurements as the program grows.

**Exit:** A fresh checkout can reproduce the probes and the two reference
runs. A missing platform operation has a tested binding or a documented
blocker. A failed build never runs an old binary.

## 2. Implement the reservation rules in pure Blood

- [x] Represent free rooms, pending claims and returns, claimed rooms and
  blocked operations. Model session bindings separately from room leases.
  Pass in observations and return a decision, the next state and any event.
  Keep clocks, randomness, Git, files and SQL outside these functions.
- [x] Implement ordered selection, owner and credential checks, replay,
  heartbeat, recovery and Git readiness. Only a successful authorized
  return clears a binding. Age alone never changes ownership.
- [x] Work through the [43-property checklist](VERIFICATION.md). Exercise
  the real decision functions. Save seeds, minimized failures and replay
  commands. Track public credential omission as a separate obligation.

**Exit:** Each property has a named check or a documented gap. A mutation
that drops a binding after failed completion is caught and reproducible.
Describe the exact scope of every verification claim.

## 3. Check concurrency and real histories

- [x] Rebuild [RoomRace and TwoRooms][machines] with Blood's [verify][verify].
  Start with two sessions and one room, then two rooms. Include lost replies,
  retry, stale heartbeats, surviving Git children and delayed completions.
  Check one owner per room and at most one booking per session.
- [x] Report reachable states, edges, bounds and fairness assumptions. Compare
  with Cinch's 305 and 31 states only when the abstractions match. Check
  progress under eventual owner retry, child exit and Git success. Remove
  owner retry and demonstrate a failing progress trace.
- [x] Reproduce an unauthorized return and acceptance of a delayed result
  after removing the owner or reservation ID check respectively. Save both
  counterexamples, then require the correct implementation to reject them.
- [x] Record invocation and response times, client, request and result for
  the reference binaries. Check a small completed booking history against
  an independently specified sequential model with `Spec.linearizable`.
  Represent lost responses as indeterminate. Reject a fabricated double win.
  Treat the pool as a single key when selection or session rules span rooms.
- [x] A real client exposes intermediate states between two commits. Model
  start and completion separately for traces that observe pending work.
  Check durable state and events after crashes even if a history passes.

**Exit:** Replay a valid race, a lost reply and an impossible history.
An incomplete exploration, exhausted budget or unknown verdict cannot
satisfy an exhaustive check. Keep these tests runnable before the Blood
client can write a pool.

## 4. Deliver the first working client

### 4A. Store and recover a booking

- [x] Implement `pool create` for one room with a local bare remote and
  `--sync none`, then `book`, `room`, `resume`, `leave` and `retry` with JSON.
  Create private schema 5 files and validate pool, room and marker identity.
- [x] Serialize commands for a session. Hold the room marker lock across Git.
  Commit the pending lease, binding and event together. Release the registry
  writer while Git runs. Recheck the live binding, reservation and operation
  in a second transaction before committing completion and its event.
  A Git child that outlives the client must retain its own lock.
- [x] Give Git, registry, clock and ID generation explicit service interfaces.
  Use `needs`, `fails` and `provide` to replace services in tests. Simulate a
  clock jump, Git failure, failed event write and failed commit.

### 4B. Run the demo and break it deliberately

- [x] Use a barrier to start two clients. Expect one durable winner and one
  `no_checkout` (exit 3). Stop the winner just after its second commit and
  kill it before output. Read the committed ID independently. Replay with
  the same session and task, then verify the ID, event count and heartbeat.
- [x] Check `room` leaves the heartbeat unchanged, `resume` advances it,
  a different task returns `session_conflict` and a foreign return fails.
  Verify a successful owner return and reuse by another worker.
- [x] Run all [eight interruption cases][recovery] around both commits for
  `book` and `leave`. Check the database, event order, binding and recovery
  direction. Preserve dirty files and unpublished commits. Hold a Git child
  open after client death and require `busy` until the child exits.

**Decision point:** Run the same scenarios against all three implementations.
Review unexplained differences, uncovered rules, native code, compiler
workarounds and edit-to-test latency. Resolve ownership, locking, durability
and stale-result defects before extending the client. If a toolchain issue
blocks safe writes, retain the read-only history checker as a useful result.

## 5. Complete CLI compatibility

- [x] **Pools and sync.** Add discovery, multiple repositories, registration,
  expansion, policy changes, import, `on-book` and `both`. Check exact
  fast-forwards, changed remotes, timeouts, offline recovery and a slow fetch
  alongside a booking in another room. Isolate HTTP, Git and SSH tests.
- [x] **Inspection.** Add `status`, `history`, filters, fast mode, tables,
  watch mode, `doctor` and `instructions`. Test terminal restoration,
  redirection, path handling and redaction with planted credentials.
- [x] **Maintenance and usability.** Add previews first. Require approval
  and revalidate the room, full ref, base and exact tip under lock before
  removal. Finish help, diagnostics, completions and installation tests.

**Exit:** Every [compatibility row][compat] has a passing fixture or an
explicit difference with its impact. Run the public commands through Git.

## 6. Qualify storage compatibility independently

- [x] Test schema 1–5 copies, backups, restoration, interrupted migrations
  and refusal of unknown versions. Include commands that appear read-only
  but can trigger migration.
- [x] In dedicated disposable schema 5 fixtures, test handoff in both
  directions between Blood and each reference client. Check session files,
  permissions, marker locks, surviving children, interrupted work and WAL.
- [x] Publish a support table. Keep real pools under a single manager.
  A passing handoff test covers only the tested versions and scenarios.

See the [support table and recovery procedure](docs/storage.md) and
[lock differences](docs/handoff-crash.md#exclusion-and-differences).

## 7. Compare and prepare an experimental release

- [x] Record [build and edit measurements](docs/measurements-stage-7.md#native-builds-and-installation) for the pinned clients.
- [x] Measure [runtime, local fetch and contention](docs/runtime-method.md) on independent fixtures.
- [x] Review [verification evidence and gaps](docs/verification-stage-7.md) and regenerate the [comparison](docs/stage-7.md) offline.
- [x] Check [installation, side-by-side operation and rollback](docs/release.md) for the experimental 0.1.0-rc.1 candidate.

Run on one Linux host with independent equivalent fixtures. Rotate client
order. Pin all commits, compiler profiles, flags and tool versions. Keep
the release baseline separate from later optimized development revisions.

| Question | Measurement |
| --- | --- |
| How quickly can a developer correct a mistake? | Measure diagnostics, one relevant test, a runnable build and the fast suite separately after help, domain-body and signature edits. Include repair and cache invalidation. |
| What does a build cost? | Separate installation, cold build, warm build and unchanged repeat. Record median, range, peak RSS and binary size over at least three builds. |
| How fast are the clients? | Measure native `book`, `leave`, full and fast `status` at 1, 6 and 24 rooms with `--sync none`. Use three warmups and 30 rounds. Report median and p95. Measure Git fetch and contention separately. |
| What did verification buy us? | Publish the property matrix, mutations caught, remaining blind spots, real crash results and replayable counterexamples. Count application, native, model, proof and test code separately. |

**Exit:** Reproduce the report from sanitized samples. Check installation,
side-by-side use and removal in a temporary prefix. Document supported
platforms, known gaps and rollback. Prepare the 0.1.0 candidate only after
the full suite passes and compatibility claims match the recorded evidence.

## 8. Separate finite checks, static guarantees and runtime traps

- [x] [8A. Reproduce the 0.1.0 verification run](docs/phase-codec.md)
  with and without cached verdicts. Check every phase, including free,
  against a separate wire format table. Detect collisions, a consistent
  swap and an unlisted variant.
- [x] [8B. Compile isolated prototypes](docs/probes.md) for a room with
  two possible shapes, linear operations, numeric refinements and
  contracts. Distinguish rejected programs from runtime failures and
  exercise the error exit that skips the postcondition.

## 9. Compare the specification with the domain implementation

- [x] [9A. Check the saved booking path](docs/saved-booking.md). Exercise
  the 24 helper inputs and guard the reviewed caller definition. Detect
  a shortcut that passes the helper tests.
- [x] [9B. Check the real domain functions](docs/refinement.md) against
  independent expected transitions and replies. Exercise a failed claim,
  recovery, return, rebooking and an obsolete completion. Break state
  and output separately, then check all seven two-room assignments.

## 10. Prove selection for arbitrary finite lists

- [x] [Check the induction certificate](docs/selection-proof.md) for
  skipping unavailable prefixes, selecting the first ready free room
  and exhausting the list. Include the whole decision and event.
- [x] Translate a closed subset of the compiler-reported selector and its
  helpers. Reject faulty certificates, changes to decisions and control
  flow, and unsupported loop shapes.
- [x] Exercise the real function on mixed inputs and check the list lemma
  independently in [Lean](proofs/Selection.lean).

Run `make induction` for the Blood proof or `make formal` for stages 8–10.
Lean is optional.

## 11. Connect the results to the running client

- [x] [Compare the live scan with the selector](docs/stage-11.md) on a
  stable inventory. Exercise lock contention, Git failure and a competing
  claim between reads. Detect a skipped ready room in the CLI alone.
- [x] [Expand the concurrency models](docs/progress.md) one dimension at
  a time. Check ownership, binding and fair progress. Replay three stalls.
- [x] [Capture return and rebooking](docs/rebooking.md) with separate
  observations of pending work. Check an obsolete completion, the shared
  pool key and invalid histories.
- [x] [Check durable rows, history and locks](docs/durability.md) around
  both commits of booking and return. Detect a duplicate stored event.

Run `make scan rebooking` for the live comparisons and `make test` for
all checks, including the earlier controls. General equivalence of the
SQL scan and pure selector remains open.

## 12. Decide what to maintain

- [x] [Map the 43 rules](docs/rule-evidence.md) to precise claims and
  replay commands. Keep protocol properties and counterexamples separate.
- [x] Require complete native test runs and exhaustive verdicts for graph
  and history checks. Check the report and samples offline in CI.
- [x] [Measure the cost](docs/verification-cost.md) of clean and repeat
  verification, a rule change and failure replay against 0.1.0.
- [x] [Compare the claims](docs/verification-comparison.md) with Bend
  and Cinch. [Decide what to run](docs/stage-12.md) during development,
  on every pull request and in separate experiments.

[inn]: https://github.com/bazer/the-git-inn/tree/831357f7cad778ad6e586af0617261400cd78b6c
[cinch]: https://github.com/bazer/the-cinch-inn/tree/v0.1.0
[blood]: https://github.com/anomalyco/blood
[automation]: https://github.com/bazer/the-git-inn/blob/v0.8.0/docs/automation.md
[compat]: https://github.com/bazer/the-cinch-inn/blob/v0.1.0/docs/compatibility.md
[machines]: https://github.com/bazer/the-cinch-inn/blob/v0.1.0/docs/concurrency.md
[verify]: https://github.com/anomalyco/blood/blob/dev/pkg/verify/README.md
[recovery]: https://github.com/bazer/the-cinch-inn/blob/v0.1.0/docs/recovery.md
