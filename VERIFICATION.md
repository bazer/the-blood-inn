# The Blood Inn verification checklist

The [implementation plan](PLAN.md) tracks delivery. This checklist tracks
the 43 properties in the [Cinch inventory][inventory]. Each row now has a named
Blood 0.0.22 test. See the [evidence and replay commands](docs/domain.md)
for the tested revisions, input ranges and remaining proof gaps.

For each result, link the test or proof and record its revision, inputs,
assumptions and replay command. Use the following evidence labels.

- **Proved** requires a checked general proof and explicit assumptions.
- **Exhaustive finite** covers a declared finite set of input values.
- **Model-checked** requires exhausting the declared finite state space.
  Record bounds, state and edge counts, and any fairness assumptions.
- **Tested** covers example, generated, differential and process tests.
  Save failing seeds and reduced traces. Include the actual inputs checked.
- **Open** covers missing evidence and inconclusive runs. Record a failure
  separately as **failed** until a regression test passes.

Runtime contracts check individual calls. A sampled run, a capped search or
an unknown verdict cannot establish a general theorem. The generated
tests with up to 100 unavailable rooms and the separate induction
argument below provide different evidence.

## Current evidence

Use the [stage 12 map](docs/rule-evidence.md) for the claim, result,
assumptions, bounds and replay of each rule. Seven rows have general
arguments under the selector translation assumptions, two have exhaustive
finite checks, eleven have finite model checks and 23 have test evidence.
The [protocol report](docs/stage-12.md) tracks observed processes and
abstract progress separately. The original Tested columns below record
the presence of the direct tests used in the stage 7 inventory.

## Further evidence from stages 8–11

The table below keeps the original 43 named tests as a baseline. The
following results have different scopes. Run `make formal` for the pure
checks and `make test` to include process observations.

| Subject | Evidence | Limit |
| --- | --- | --- |
| [Phase format](docs/phase-codec.md) | All six phase inputs and 15 decoder pairs | Fixed vocabulary |
| [Compiler probes](docs/probes.md) | Type errors, guarded conversions and runtime traps | Small separate programs |
| [Repeat booking](docs/saved-booking.md) | All 24 helper inputs and a compiler-reported definition check | The caller argument depends on the reviewed control flow |
| [One-room decisions](docs/refinement.md) | Model-checked against the domain using exact exploration and snapshot refinement | Two allocations and a finite set of identities, times and actions |
| [Two ready rooms](docs/refinement.md#two-rooms-and-limits) | Tested all seven consistent assignments of Alice and Bob | Fixed inventory and a single booking or return per example |
| [Ordered selection](docs/selection-proof.md) | **Proved** for the pure selector under the documented translation and iteration assumptions | Valid lease, fixed time, arbitrary finite input. The CLI scans SQLite separately |
| [Live room selection](docs/stage-11.md) | Tested agreement on all 27 stable layouts and the single-room control. Detected a CLI-only fault. | Three candidates in one repository. Separate schedules for contention, Git failure and a competing booking. |
| [Ownership and progress](docs/progress.md) | Model-checked five exhausted graphs. Replayed a stall for each omitted fairness condition. | Up to two rooms, three workers and three allocations. Progress requires the stated fairness assumptions. |
| [Recovery history](docs/rebooking.md) | Tested linearizability of 14 observed steps and a separate injected delayed result. Rejected six altered traces. | Two generations in one room, plus a synthetic two-room check with one pool key |
| [Durable effects](docs/durability.md) | Tested rows and events around both commits, lock inheritance and duplicate detection | Process death on local Linux fixtures with explicit retry |

The pure selection theorem covers `auto_skips_unavailable`, `auto_exhausted`
and `auto_stops_at_first_ready`. Run `make induction` to check the
certificate and its link to the current Blood source. The optional
[Lean lemma](proofs/Selection.lean) assumes the three local equations.

## Reservation rules (24)

Use the [Bend reservation laws][laws] as the specification. Compare the
entire decision, state and event. Generate fresh and reused identities.

| Property | Check to implement | Blood evidence |
| --- | --- | --- |
| `no_takeover` | Try a second claim in every held phase, including an old heartbeat. Require Reserved. | Tested |
| `rejection_preserves_state` | For each rejection reason, compare the state before and after the rejection. | Tested |
| `wrong_owner` | Change only the owner and try every action, including completion. | Tested |
| `wrong_token` | Vary owner equality while keeping the token wrong. Require rejection throughout. | Tested |
| `heartbeat_only_refreshes_time` | Apply an authenticated heartbeat in each phase. Check the timestamp, unchanged lease and heartbeat event. | Tested |
| `start_claim` | Claim a ready free room with a valid lease. Check the pending phase, start time and event. | Tested |
| `unready_cannot_start` | Toggle readiness off for the same valid claim. Require NotReady. | Tested |
| `claim_succeeds` | Finish the pending claim with success. Check claimed state, time and event. | Tested |
| `begin_release` | Start an authenticated return from each held phase. Check the pending direction and event. | Tested |
| `release_succeeds` | Complete a pending return with success. Require free state and a release event. | Tested |
| `failure_retains_lease` | Fail each pending operation. Preserve identity and block in the same direction. | Tested |
| `resume_after_crash` | Retry a pending claim with a matching owner, task and ready room. Check the resume event. | Tested |
| `resume_after_failure` | Retry a blocked claim under the same conditions. Require a pending claim on the original lease. | Tested |
| `wrong_task` | Change the task of an authorized resume across phases and readiness values. Require CannotResume. | Tested |
| `lease_lifetime` | Cross phase, action, authorization and outcome. Only successful authorized completion of a pending return may remove the lease. | Tested |
| `auto_skips_unavailable` | Prepend generated sequences of occupied and unready candidates to a search. Require the same selection for a valid lease. | Tested |
| `auto_exhausted` | Supply only unavailable candidates, including the empty list. Require NoCheckout for a valid lease. | Tested |
| `auto_stops_at_first_ready` | Vary the suffix after a ready free head. Check the selected name, lease and start event. | Tested |
| `phase_roundtrip` | Run the actual encoder and decoder on all five phases. Mutate the blocked direction to demonstrate detection. | Tested |
| `free_rejects_actions` | Try every action on a free room. Claim is a separate operation. | Tested |
| `invalid_lease_rejected` | Invalidate one required lease field at a time. Reject on a free room for either readiness value. | Tested |
| `wrong_completion_rejected` | Finish each pending operation in the opposite direction with either outcome. | Tested |
| `blocked_needs_retry` | Submit completion to a blocked operation before retry. Require rejection for both directions. | Tested |
| `duplicate_completion_rejected` | Submit another completion after reaching claimed. Require rejection. | Tested |

## Session rules (12)

Use the [Bend session proofs][sessions]. Store the session slot and live
lease independently so a test can detect disagreement between them.

| Property | Check to implement | Blood evidence |
| --- | --- | --- |
| `no_second_search` | Enumerate repeat decisions for all permission, request-match and phase inputs. Exclude Search. | Tested |
| `saved_stops_booking` | Give the booking entry point a saved snapshot, including mismatches. Compare its result with the repeat decision. | Tested |
| `identical_booking` | Give the repeat decision a verified matching request in claimed phase. Require Reuse. | Tested |
| `foreign_session` | Supply a different session key with a valid snapshot. Deny every command. | Tested |
| `stale_reservation` | Replace the live lease beneath the saved binding. Deny every command with failed verification. | Tested |
| `binding_lifetime` | Check the binding after accepted and rejected completions. A held reservation must keep its binding. | Tested |
| `completion` | With unchanged binding and verified live state, compare the committed result with the domain finish decision. | Tested |
| `reuse_claimed` | Replay the saved booking through the full booking entry point with matching task and repository. Require Reuse. | Tested |
| `foreign_completion` | Replace the binding between start and finish. Reject the old result without changing the new lease. | Tested |
| `wrong_pool` | Keep the worker name and change the pool. Require the key check to fail. | Tested |
| `different_name` | Check the name comparison with each possible pool comparison result. A mismatch must dominate. | Tested |
| `wrong_session_name` | Check the full session key with distinct names in equal and different pools. | Tested |

## Git readiness rules (7)

Use the [Bend Git proofs][sync]. Exercise the decision functions on supplied
snapshots first. Test independently that real Git probes supply those values.

| Property | Check to implement | Blood evidence |
| --- | --- | --- |
| `local_problem` | Combine a local issue, wrong branch and tracking failure. Preserve the local issue. | Tested |
| `tracking_problem` | Clear the local issue and introduce a tracking problem. Check the returned reason. | Tested |
| `wrong_branch` | Start with a clean snapshot and change only the checked-out branch. Fail preflight. | Tested |
| `wrong_revision` | Start with eligible preflight and change HEAD from the expected revision. Reject completion. | Tested |
| `wrong_base` | Change the base while varying HEAD equality. Reject synchronization. | Tested |
| `wrong_tip` | Change the tracking tip while varying HEAD and base equality. Reject synchronization. | Tested |
| `incomplete` | With eligible preflight, make the ahead/behind check incomplete. Reject synchronization. | Tested |

## Additional checks outside the 43

- Inspect public query projections and test actual output for leaked
  credentials in JSON, tables, history, diagnostics and error messages.
- Reuse a synthetic token in two successive reservations to isolate the ID
  check. Deliver a delayed completion from the older reservation.
- Keep independent reports for finite models, captured histories and real
  process crashes. A legal history alone cannot establish SQLite durability
  or correct lock inheritance.

[inventory]: https://github.com/bazer/the-cinch-inn/blob/v0.1.0/docs/proofs.md
[laws]: https://github.com/bazer/the-git-inn/blob/v0.8.0/proofs/LAWS.bend
[sessions]: https://github.com/bazer/the-git-inn/blob/v0.8.0/proofs/SESSION_PROOF.bend
[sync]: https://github.com/bazer/the-git-inn/blob/v0.8.0/proofs/SYNC_PROOF.bend
