# Stage 12 · Evidence for the 43 domain rules

This map targets [1d390a2c2d0a947545eab1d1087b3adb3c2308aa](https://github.com/bazer/the-blood-inn/tree/1d390a2c2d0a947545eab1d1087b3adb3c2308aa)
with Blood and verify **0.0.22**. Follow the [build instructions](../README.md#build)
on Linux and run `make setup` from that revision's root. Set
`export BLOOD_NO_VERDICT_CACHE=1` for fresh verdicts. The checker scripts,
models and certificates below are pinned by the same revision.

Read each result against its claim and bounds. **Tested** includes fixture
matrices with fixed strings or times. **Exhaustive finite** covers a whole
declared input vocabulary. **Model-checked** covers the reachable graph
specified below. **Proved** requires a checked general argument under the
listed assumptions. A violated claim is **Failed**. Missing cases, skipped
checks, sampling in place of exhaustion, bounded or unknown verdicts leave
the corresponding obligation **Open**.

All rows have a [direct test](../src/domain_tests.blood) named
`domain_<rule>` against the [pure functions](../src/domain.blood).
A rejection preserves the input room and emits no event. A held room is
in one of five nonfree phases. The eight actions include both readiness
values for resume and both directions and outcomes for finish. Commands
are resume, leave and retry. Direct fixtures normally start at 1, update
at 2 and act at 7. The caller supplies the key, qualified room lookup,
repository match, IDs, clock and Git observations. It must serialize
overlapping attempts on the same lease and direction.

## Rules in [checklist](../VERIFICATION.md) order

| Rule | Claim and subject | Result | Replay | Bounds and remaining gap |
| --- | --- | --- | --- | --- |
| `no_takeover` | On any held room, `start_claim` rejects with Reserved before testing validity or readiness. | Proved | head, direct | Symbolic old and new leases and times, including stale heartbeats. No claim about registry exclusion. |
| `rejection_preserves_state` | Rejected starts and actions preserve the room and omit the event. | Tested | direct, head, desk | Six reasons in direct tests. General result for start rejections only. The graph omits invalid leases and some direct actions. |
| `wrong_owner` | Changing only the owner makes `act` reject with NotOwner. | Tested | direct, desk | Five held phases × eight actions with Bob replacing Alice. Graph probes release only. |
| `wrong_token` | A changed token gives NotOwner even if the owner matches. | Tested | direct, desk | Five phases × eight actions × two owner choices. Graph changes only the token on release. |
| `heartbeat_only_refreshes_time` | Authenticated heartbeat changes only updated time and emits HeartbeatRecorded. | Tested | direct, desk | Five held fixtures. Command dispatch in the graph refreshes only Claimed at time 5. |
| `start_claim` | Free, ready and valid gives Claiming, incoming lease, both times set to now, Ok and ClaimStarted. | Proved | head, direct | General pure decision. Readiness and validity give no guarantee of successful Git or storage. |
| `unready_cannot_start` | On a free room with valid lease, false readiness gives NotReady. | Proved | head, direct | Supplied Boolean. The checker assumes the caller measured readiness correctly for live use. |
| `claim_succeeds` | Matching successful claim finish gives Claimed, preserves lease and start, updates time and emits ClaimFinished. | Model-checked | desk, direct | Reachable Claiming snapshots, including retry, finish at 3. Git success supplied. |
| `begin_release` | Authenticated `act` release enters Releasing and emits ReleaseStarted from every held phase. | Tested | direct, desk | Five fixtures. Graph dispatches ordinary leave from Claimed and recovery from pending or blocked return. |
| `release_succeeds` | Matching successful return finish resets the room and emits Released. | Model-checked | desk, direct | Reachable Releasing snapshots only. No disk effects in the graph. |
| `failure_retains_lease` | A matching failed finish keeps lease and start, blocks in its direction and emits ClaimFailed or ReleaseFailed. | Model-checked | desk, direct | Both pending directions, fixed finish time. Failure is an accepted step. |
| `resume_after_crash` | Matching ready retry from Claiming preserves the lease and emits ClaimResumed in Claiming. | Model-checked | desk, direct | Graph starts retry from pending state at time 2. Unready rejection tested directly. No crash simulated in this graph. |
| `resume_after_failure` | Matching ready retry from BlockedClaim returns to Claiming on the same lease with ClaimResumed. | Model-checked | desk, direct | Graph uses ready retry. Direct fixture also checks NotReady. |
| `wrong_task` | Changing only the task makes resume reject with CannotResume. | Tested | direct, desk | Five phases × both readiness values. Graph uses ready only. |
| `lease_lifetime` | Only authorized successful finish of a pending return removes a held lease. Other actions retain lease and start. | Tested | direct, desk | Five phases × eight actions × matching or changed ID. Graph checks reachable dispatches and selected mismatches only. |
| `auto_skips_unavailable` | Prefixing occupied or free unready candidates leaves the entire selection unchanged. | Proved | list, direct, scan | Any finite unavailable prefix and finite suffix, valid lease. An invalid lease can stop at an unready free head. |
| `auto_exhausted` | An all-unavailable list gives NoCheckout. | Proved | list, direct, scan | Any finite length including zero, valid lease. Live exhaustion also depends on locks and probes. |
| `auto_stops_at_first_ready` | The first ready free candidate supplies its name and the full successful start decision regardless of suffix. | Proved | list, direct, scan | Any finite ordered list, valid lease. SQL ordering and stability are separate assumptions. |
| `phase_roundtrip` | Decode after encode returns the phase and the codec agrees with the independent format table. | Exhaustive finite | codec | Six phases and all 15 state/operation pairs. Other strings and physical rows excluded. Free means an absent lease row. |
| `free_rejects_actions` | On a free room every `act` action gives NotOwner. | Tested | direct | Eight actions, one incoming lease and time. Claim uses a separate function. |
| `invalid_lease_rejected` | On a free room any blank ID, owner, token or task gives InvalidLease before readiness. | Proved | head, direct | All nonzero blank masks. Blank means empty after Blood trim. No independent validation of trim or credential quality. |
| `wrong_completion_rejected` | Opposite-direction finish on a pending operation gives UnexpectedResult. | Model-checked | desk, direct | Both pending phases and outcomes with matching binding. |
| `blocked_needs_retry` | Finish on a blocked room gives UnexpectedResult until retry. | Model-checked | desk, direct | Both blocked phases × both directions × both outcomes. No guarantee that retry occurs. |
| `duplicate_completion_rejected` | Another finish in Claimed gives UnexpectedResult. | Model-checked | desk, direct | Both directions and outcomes. Does not distinguish overlapping attempts while still pending. |
| `no_second_search` | `repeat_booking` never returns Search. | Exhaustive finite | caller | All 24 inputs, including allowed with Free. No registry lookup. |
| `saved_stops_booking` | With a saved binding, `booking` agrees with the repeat decision on the tested requests. | Tested | direct, caller, desk | 40 held cases plus stale Free and absent controls. Excluding Search for every normal saved return additionally depends on reviewed caller flow. |
| `identical_booking` | `repeat_booking(true, true, Claimed)` returns Reuse. | Tested | direct, caller | One exact tuple with conflict and recovery controls. The 24-case assertion only excludes Search. |
| `foreign_session` | With a valid saved snapshot, a different session gets Denied from every command plan. | Tested | direct, desk | Five phases × three commands for Bob. Graph changes session in booking queries only. |
| `stale_reservation` | Replacing only the live ID denies all command plans and repeat booking. | Tested | direct, desk | Five phases, one replacement. Graph probes changed lease through completion instead. |
| `binding_lifetime` | `complete` retains the binding except on accepted release success. | Model-checked | desk, direct | Reachable held snapshots, four finishes and selected stale results. No SQLite transaction. |
| `completion` | With matching binding and verified lease, `complete` gives the same decision as `act` finish. | Tested | direct, desk | Direct equality on 20 phase/direction/outcome tuples. Graph independently checks completion replies and successors without comparing both functions side by side. |
| `reuse_claimed` | A matching saved request through `booking` returns Reuse in Claimed. | Model-checked | desk, direct, rooms | Two allocations, fixed task and matching repository. Eight existing bindings in separate two-room fixtures. |
| `foreign_completion` | A first-generation success during the second claim is rejected with NotOwner, preserving current lease and binding. | Model-checked | desk, direct, rooms, history | Same or fresh token, including retry. Both directions and outcomes with changed ID or session tested directly. Room-only replacement tested separately. |
| `wrong_pool` | Changing pool alone fails `same_key` and denies each command. | Tested | direct | Two pool strings, one name and a Claimed fixture. |
| `different_name` | A name mismatch fails `same_key` regardless of pool match. | Tested | direct | Alice versus Bob with equal and distinct pool strings. |
| `wrong_session_name` | Distinct names fail `verified` and deny saved booking. | Tested | direct | Claimed fixture, two pool comparisons. Session resolution outside the helper. |
| `local_problem` | Preflight and sync preserve the local diagnostic over tracking and branch issues. | Tested | direct | Dirty checkout, changed remote and topic branch together. |
| `tracking_problem` | With no local issue, tracking failure wins over wrong branch in both checks. | Tested | direct | Changed remote on topic, also with a mismatched expected revision. |
| `wrong_branch` | With both issues clear, a branch mismatch gives wrong_branch in both checks. | Tested | direct | Main and topic with otherwise clean snapshot. |
| `wrong_revision` | Eligible preflight and mismatched HEAD give sync_incomplete. | Tested | direct | One changed HEAD and a clean control. Base and tip match. |
| `wrong_base` | Mismatched base gives sync_incomplete after eligible preflight. | Tested | direct | Both HEAD equality values with matching tip. |
| `wrong_tip` | Mismatched tracking tip gives sync_incomplete after eligible preflight. | Tested | direct | Four HEAD/base equality combinations, two revision strings. |
| `incomplete` | With matching revisions, an incomplete ahead or behind count gives sync_incomplete. | Tested | direct | Each count separately empty, 1 or ?, other count zero. No general parser or probe guarantee. |

## Replay index

The head and list keys run the same certificate. The first checks local
decisions, the second also uses induction. For the graph, require
`assert_proved` and the exact counts below. No fairness is needed for
these safety checks. Trust Blood's compiler, verify library, runtime,
value equality and cloning, normal termination and sufficient resources.
Python drivers and adapters are part of the trusted test setup.

| Key | Checker and command | Assumptions and translation | Evidence |
| --- | --- | --- | --- |
| direct | Blood native tests, `make verify` | Direct calls with constructed values. Selection seeds 0–100 generate lengths 0–100. Git snapshots are supplied strings. | [Fixtures](../src/domain_tests.blood), [ranges](domain.md), [selection controls](../src/selection_tests.blood) |
| head | Blood certificate, `make induction` | Trust the restricted translation of compiler-reported start and reject definitions. Six phases × two readiness values × 16 independent trim masks. Previous and incoming leases and times can only be copied. Equality of symbolic decisions survives arbitrary substitution. | [Translator](../scripts/selection_proof.py), [check_head and expected](../proofs/selector.blood), [assumptions](selection-proof.md#trusted-assumptions) |
| list | Blood certificate, `make induction` | Assume head semantics, valid lease, fixed time, stable inputs and ordered iteration. Each continue advances to the proper tail with no accumulator. Check empty exit and all head clauses, then induct on remaining length. | [Certificate](../proofs/certificate.blood), [induction rule](selection-proof.md#the-induction-rule), [checker](../proofs/selector.blood) |
| codec | Blood tests and VM mutations, `make verify` and `python3 scripts/mutations.py` | Compare actual functions with a separate table of five stored phases plus Free, five state names and three operations. | [Codec tests](../src/codec_tests.blood), [format controls](phase-codec.md) |
| caller | Blood test and Python definition check, `python3 scripts/booking_check.py` | Two Booleans × six phases. Trust compiler-reported definitions, ordinary pattern matching and reviewed flow from Some to the helper. Definition equality requires human review on change. | [Checker](../scripts/booking_check.py), [argument](saved-booking.md) |
| desk | Blood verify, `.tools/blood/blood test inn -k desk_` | One room, one allocating session, at most two allocations, reused or fresh token, 20 request kinds and fixed times 0, 1, 2, 3, 5. Independent table and state conformance each have 17 states and 287 edges. Snapshot refinement checks projected state and replies on 25 states and 427 edges. | [Adapter and assertions](../src/refinement_tests.blood), [counts and exclusions](refinement.md) |
| rooms | Blood native tests, `.tools/blood/blood test inn -k two_room_decisions` | Seven consistent assignments, two ready rooms, Alice and Bob, at most one room each. Eight replays and six searches from fixed layouts. | [Two-room fixtures](../src/two_room_tests.blood), [limits](refinement.md#two-rooms-and-limits) |
| scan | Process comparison, `make scan` | Compare names or exhaustion and corresponding effects in 27 stable three-candidate layouts and a one-room control. Locks available and observations fixed for static comparison. | [Driver](../tests/scan.blood), [harness](../tests/scan.py), [schedules](stage-11.md) |
| history | Process capture and Blood history check, `make rebooking` | Fourteen observed steps in one room, two normalized IDs. A separate injected old success calls the pure function with a shared synthetic token. | [Capture](../tests/rebooking.py), [checker](../src/rebooking_tests.blood), [translation](rebooking.md) |

## Counterexamples and limits

These witnesses concern deliberate changes to copies of the implementation.
They show which conclusions would survive a weaker check.

- **Codec.** Swapping both blocked directions keeps round trips green.
  The independent encoding and decoding tables detect the swap.
- **Saved booking.** An early Search for `special-saved-task` after matching
  a saved binding passes all 24 helper cases. The caller comparison fails.
- **Completion.** Run `python3 scripts/mutations.py` for the
  [refinement controls](refinement.md#what-breaks). Removing the comparison
  between saved and expected bindings passes the one-room checks. A claim
  can then finish with the other room's binding when only the name differs.
  Reporting denial for a task conflict also preserves state but fails reply
  comparison. A fresh-token-only fault escapes shortest-path replay and
  fails snapshot refinement.
- **Selection.** Skipping repo-0 in the CLI leaves both pure regression
  tests green. With that single ready room the changed scan reports
  no_checkout and writes no events. The original selects it.

Outside the symbolic decisions and list theorem, general results over
arbitrary strings, timestamps, inventories and histories remain open.
Neither the finite graph nor individual live schedules establish general
SQL equivalence, Git probe fidelity, lock behavior or durable execution
under arbitrary interleavings. The [compiler probes](probes.md) concern
separate programs and add no application theorem to these rows.
