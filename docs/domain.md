# Reservation rules

[Domain code](../src/domain.blood) and [tests](../src/domain_tests.blood)
follow [Git Inn 0.8.0](https://github.com/bazer/the-git-inn/tree/831357f7cad778ad6e586af0617261400cd78b6c/src/domain).
On a rejection the returned room is unchanged and the event is `None`.
A failed Git action accepted for the current pending operation is an applied
transition. It leaves the lease blocked in the original direction.

The caller supplies times, unique IDs, tokens, observations and a validated
session key. It loads a saved binding separately from the live room, checks
the qualified room name and repository, and supplies repository equality to
`booking`. Only a confirmed missing binding permits search. Candidates must
already be filtered and ordered. The command layer calls `plan` before
dispatching operations on a held room. For instance, the underlying
`Release` action can start a return in any held phase, but `Leave` requires
a claimed room. Completion compares the saved binding with the one from
operation start and checks the live lease and pending direction. As in the
reference, preventing overlapping attempts on the same lease and direction
requires the caller to hold a lock across Git.

## Evidence

All 43 rules below are **tested** with Blood 0.0.22. Each name identifies
the matching `domain_<name>` test in the linked test file. The additional
`domain_command_dispatch` test checks the authorized command table. The
tested Git blobs are `964cca9964e10b0794e778c03fa633d887299c03` (domain)
and `4985154dbba1324ef1c9d5ddd6c288b1c46c26c5` (tests).

```sh
blood test -k domain_
blood test -k domain_ --engine vm
blood test -k domain_auto --seeds 0:101
```

The first two runs cover 44 tests each, including seeds 0 through 7 for
selection. The third runs 303 native cases. Replay a particular list with
`blood test -k domain_auto --seed 100`. These are finite samples.
[Stage 10](selection-proof.md) gives a separate induction argument over
all finite lists for the pure selector. Real probe fidelity, storage
atomicity and public credential omission remain separate obligations.
A projection test alone cannot rule out token leaks in CLI output,
history, tables or diagnostics.

### Reservation (24)

The five held phases include both blocked directions. Fixtures use start
time 1, update time 2 and action time 7 unless stated otherwise. The eight
actions are heartbeat, release, resume for both readiness values and finish
for both directions and outcomes.

| Tests | Inputs and checks |
| --- | --- |
| `no_takeover`, `rejection_preserves_state` | Reused and distinct IDs, each held phase, both readiness values and time 999999 for the foreign request. All six rejection reasons preserve the room and omit the event. |
| `wrong_owner`, `wrong_token`, `free_rejects_actions` | All actions, five held phases with the owner, token or both changed, and a free room. |
| `heartbeat_only_refreshes_time`, `begin_release` | Each held phase, including blocked operations. Compare the whole decision. |
| `start_claim`, `unready_cannot_start`, `invalid_lease_rejected` | A valid lease and one empty or whitespace-only field among ID, owner, token and task, each with both readiness values. |
| `claim_succeeds`, `release_succeeds`, `failure_retains_lease` | Both pending directions, success and failure. Compare the resulting phase, lease, timestamps and event. |
| `resume_after_crash`, `resume_after_failure`, `wrong_task` | Pending and blocked claims, both readiness values. Mismatched task across all held phases. |
| `lease_lifetime` | Five phases × eight actions × matching or changed ID. Only a matching successful pending release frees a room. |
| `auto_skips_unavailable`, `auto_exhausted`, `auto_stops_at_first_ready` | Seed n generates n candidates for n from 0 to 100. Cycle through occupied rooms and unready free rooms before a winner or exhaustion. Alternate readiness in the suffix after a winner. Include invalid lease stop. |
| `phase_roundtrip` | All held phases and free, explicit blocked encodings and two invalid pairs. |
| `wrong_completion_rejected`, `blocked_needs_retry`, `duplicate_completion_rejected` | Opposite direction on pending operations and either direction after blocking or claiming, both outcomes. |

### Sessions (12)

| Tests | Inputs and checks |
| --- | --- |
| `no_second_search`, `saved_stops_booking` | Five held phases, both authorization values, task and repository matches independently. Also stale free and absent slot. |
| `identical_booking`, `reuse_claimed` | Matching verified claimed request through both entry points. Contrast a conflict and interrupted release. |
| `foreign_session`, `stale_reservation` | All three commands on each held phase with a changed session or live ID. |
| `binding_lifetime`, `completion` | Five held phases × two directions × two outcomes with the same binding. Check slot lifetime independently and compare decision with the room transition. |
| `foreign_completion` | Both pending directions and outcomes. Change only the reservation ID, reusing a synthetic token, in the live lease or in both live lease and current slot. Separately change the saved session alone. |
| `wrong_pool`, `different_name`, `wrong_session_name` | Same name across pools and distinct names in equal and different pools. |

### Git observations (7)

| Tests | Inputs and checks |
| --- | --- |
| `local_problem`, `tracking_problem`, `wrong_branch` | Dirty checkout, changed remote and wrong branch. Clear higher priority problems in turn and check the returned code. |
| `wrong_revision`, `wrong_base`, `wrong_tip` | Eligible preflight, change HEAD alone, base with both HEAD values, then tip with all four HEAD/base combinations. |
| `incomplete` | Each count separately missing, positive or unknown while all revisions match. |

## Reproducing two counterexamples

Run in a disposable copy with the toolchain configured. Each modified
test exited 1. The original source passes both. A single failed claim
completion from `Claiming` at time 7 reproduces the lost binding. The
room is `BlockedClaim` and still has the lease, but the mutant clears the
slot. The second mutant makes blocked claim and blocked release share
the same storage encoding, so at least one fails to round-trip.

```sh
(
  set -eu
  original=$(mktemp)
  cp src/domain.blood "$original"
  trap 'cp "$original" src/domain.blood && rm "$original"' EXIT
  sed 's/decision.event == Event.Released/decision.event == Event.Released || decision.event == Event.ClaimFailed/' "$original" > src/domain.blood
  blood test -k domain_binding_lifetime && exit 1 || test "$?" = 1
  sed 's/\.Claiming | \.BlockedClaim => "claim"/.Claiming => "claim"/; s/\.Releasing | \.BlockedRelease => "release"/.Releasing | .BlockedRelease | .BlockedClaim => "release"/' "$original" > src/domain.blood
  blood test -k domain_phase_roundtrip && exit 1 || test "$?" = 1
)
blood test -k domain_
```

Inspect the failing assertion names to distinguish detection from a
compiler or environment failure.
