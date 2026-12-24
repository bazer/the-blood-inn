# Stage 12 · What carries over to the running client?

All three projects give a general argument for skipping an unavailable
prefix in a **fixed list**. None establishes that an ordered search across
changing SQL rows, locks and Git observations implements that list function.
The most useful distinction for a delayed result is which identity the
decision checks and what the conclusion preserves.

## Sources and replay

Paths and line numbers below are relative to these exact trees. This review
verified both source archives against the SHA-256 pins in
[benchmarks/setup.sh](../benchmarks/setup.sh#L7-L22) and inspected the code.
Stage 12 reran [Blood and the optional Lean lemma](verification-cost.md).
For Bend and Cinch this is a source comparison. Their proof terms
describe the statements submitted to each checker. This review relies
on upstream acceptance records. Run commands from each prepared tree.

| Tree | Checker and replay |
| --- | --- |
| [Blood Inn, pre-stage-12](https://github.com/bazer/the-blood-inn/tree/1d390a2c2d0a947545eab1d1087b3adb3c2308aa) | Blood 0.0.22 and matching verify library. `make formal`, then `make scan rebooking compare` with reference clients installed. |
| [Git Inn v0.8.0, Bend](https://github.com/bazer/the-git-inn/tree/831357f7cad778ad6e586af0617261400cd78b6c) | Bend 2.0.41 with BendTT built using Lean 4.34.0 (`scripts/ci-tools.sh:20-44`). `make verify` requests three kernel verdicts (`Makefile:21-27`). The benchmark compiler alone lacks this kernel. |
| [Cinch Inn v0.1.0](https://github.com/bazer/the-cinch-inn/tree/ad61712c839fdf3dc886b7bfdce4e9942d33560c) | Cinch seed `65ea4eeaa34be0b5844f7129146261ee3b74182a` (`scripts/toolchain.sh:5-7`). `make verify` includes domain builds with `--deny-todo` and machine checks (`Makefile:100-116`). See the upstream acceptance record in `docs/proofs.md:8-18`. |

## Which room wins?

For a valid lease, removing any finite prefix of occupied or free unready
rooms preserves the entire selection. An empty suffix gives `NoCheckout`.
A free ready head wins for every tail, with its name, the pending claim
and the start event. Each implementation uses its own validity predicate.

- **Bend** defines the prefix and conclusions in [`proofs/LAWS.bend:161-191`](https://github.com/bazer/the-git-inn/blob/831357f7cad778ad6e586af0617261400cd78b6c/proofs/LAWS.bend#L161-L191).
  The recursive proof uses the domain's `P.auto` (`proofs/PROOF.bend:1-5,196-216`).
  The service uses `P.claim` and `P.skip` one lock at a time
  (`src/application/service.bend:28-33,196-203,226`).
- **Cinch** inducts over `Skipped` with validity fixed to true, then rewrites
  the actual `select-room` call ([`src/domain/reservation.cinch:378-400`](https://github.com/bazer/the-cinch-inn/blob/ad61712c839fdf3dc886b7bfdce4e9942d33560c/src/domain/reservation.cinch#L378-L400)).
  The transaction invokes it on **one candidate** (`src/booking/transaction.cinch:76`).
- **Blood** checks the loop in `src/domain.blood:177-187` at fixed time via
  a restricted translation. Trust includes compiler-reported definitions,
  the translator, certificate checker, induction rule and execution semantics.
  [Lean 4.12.0](selection-proof.md#independent-checks-and-faults) assumes the local equations.
  The separate scan (`src/booking.blood:79-110`) has [27 stable layouts and
  scheduled interference cases](stage-11.md#stable-inventory).

## Can a saved request search again?

Bend states directly that `searches(book(...Some...))` is false and derives
reuse for a verified claimed snapshot with the same repository and task
([`proofs/SESSION_PROOF.bend:13-45,141-156`](https://github.com/bazer/the-git-inn/blob/831357f7cad778ad6e586af0617261400cd78b6c/proofs/SESSION_PROOF.bend#L13-L156), caller `src/application/sessions.bend:80`).
Cinch combines the saved-to-repeat equality with a case split excluding
search. Its reuse lemma requires verification, identity and claimed state
([`src/domain/session.cinch:214-244`](https://github.com/bazer/the-cinch-inn/blob/ad61712c839fdf3dc886b7bfdce4e9942d33560c/src/domain/session.cinch#L214-L244), caller `src/booking/transaction.cinch:84`).

Blood exhausts two booleans and six phases and [checks the caller's
definition](saved-booking.md) against reviewed source. Every normal
return with a saved binding excludes search (`src/domain.blood:128-139`,
caller `src/booking.blood:62`). This argument alone leaves reuse correctness
open. All three depend on finding the right saved slot in the first place.

## Can an old result finish a new booking?

- **Bend** credentials contain owner and token. The session snapshot also
  compares reservation ID (`src/domain/pool.bend:4-8`, `src/domain/session.bend:24-33`).
  `foreign_completion` assumes a session-key mismatch and concludes that
  `after` retains the binding ([`proofs/SESSION_PROOF.bend:127-140,158-173`](https://github.com/bazer/the-git-inn/blob/831357f7cad778ad6e586af0617261400cd78b6c/proofs/SESSION_PROOF.bend#L127-L173)).
  A returning worker can have the **same key**. For a nonempty ID, inspect
  the separate snapshot check before applying the action
  (`src/storage/sessions.bend:82-89,124-134`, `src/application/service.bend:84-99`).
- **Cinch** rejects any held action given a false ID comparison, even with
  matching owner and token ([`src/domain/reservation.cinch:480-490`](https://github.com/bazer/the-cinch-inn/blob/ad61712c839fdf3dc886b7bfdce4e9942d33560c/src/domain/reservation.cinch#L480-L490)).
  A changed binding or failed authorization routes `complete` to a committed
  rejection (`src/domain/session.cinch:247-263`, caller `src/booking/transaction.cinch:177`).
  Mapping fields to comparison results remains a premise (`docs/proofs.md:100-109`).
- **Blood** compares saved and expected bindings and verifies the live room
  (`src/domain.blood:157-165`, caller `src/booking.blood:41`). The [two-allocation
  check](refinement.md#what-the-comparison-covers) varies saved and live IDs separately and
  reuses a token to isolate the ID. The [14-step capture](rebooking.md)
  adds the old success **synthetically** in a copy. It checks unchanged
  room and binding, no event and `NotOwner`. No old process delivers that result.

## What does successful synchronization require?

The common decisions prioritize local issues, tracking issues and branch
mismatch, then check HEAD, base, tip and divergence. The exact scope of
`incomplete` differs.

- Bend's mismatch laws concern `verify`, while `incomplete` propagates an
  already constructed failure past an eligible check ([`proofs/SYNC_PROOF.bend:6-91,111-187`](https://github.com/bazer/the-git-inn/blob/831357f7cad778ad6e586af0617261400cd78b6c/proofs/SYNC_PROOF.bend#L6-L187)).
  The zero comparisons occur in `src/domain/readiness.bend:119-123`.
  The Git adapter calls `G.verify` in `src/git/sync.bend:50`.
- Cinch's `incomplete` takes a false synchronization flag for every
  HEAD/base/tip combination ([`src/domain/readiness.cinch:72-138`](https://github.com/bazer/the-cinch-inn/blob/ad61712c839fdf3dc886b7bfdce4e9942d33560c/src/domain/readiness.cinch#L72-L138),
  `src/platform/sync.cinch:61`).
- Blood exercises concrete strings and mismatch combinations
  (`src/domain_tests.blood:405-452`) against `src/domain.blood:201-216`,
  called by `src/sync.blood:70-79`. General coverage of arbitrary strings
  remains open. All three need accurate Git observations.

## Does a round trip establish storage compatibility?

Bend splits on five held phases (`proofs/LAWS.bend:193-195`,
[`proofs/PROOF.bend:218-229`](https://github.com/bazer/the-git-inn/blob/831357f7cad778ad6e586af0617261400cd78b6c/proofs/PROOF.bend#L218-L229)). Cinch reports exhausting the same five
values and testing schema spellings separately ([`docs/proofs.md:52-59`](https://github.com/bazer/the-cinch-inn/blob/ad61712c839fdf3dc886b7bfdce4e9942d33560c/docs/proofs.md?plain=1#L52-L59)).
Blood checks [six values and 15 wire pairs](phase-codec.md#reproduce-the-format-checks),
including in-memory Free, represented by an absent lease row. Swapping
both blocked directions consistently passes round trips and fails the
independent format check. Physical persistence needs separate evidence.

## Interleavings and process evidence

Bend generates single-room operation histories with three seeds and 64
trials per seed ([`tests/properties.bend:10-34,150-152,209-212,239-241`](https://github.com/bazer/the-git-inn/blob/831357f7cad778ad6e586af0617261400cd78b6c/tests/properties.bend#L10-L241)).
These samples give no exhaustive scheduling or fairness result.

Cinch's machines call domain functions. RoomRace checks claim, return and
reply progress under weak fairness for exit, retry and replay and strong
fairness for success. TwoRooms assumes successful Git and checks safety
only ([`docs/concurrency.md:10-65`](https://github.com/bazer/the-cinch-inn/blob/ad61712c839fdf3dc886b7bfdce4e9942d33560c/docs/concurrency.md?plain=1#L10-L65)). Blood's [abstract graphs](models.md#progress-and-counterexamples)
check that infinitely often all rooms simultaneously are free or
acknowledged as claimed. Retry and exit are weakly fair. Acknowledged
success is strongly fair. The [largest run](progress.md#exhaustive-finite-results) limits three workers to
two rooms and three allocations. State counts cannot order these claims.

For the same process experiment, the [stage 7 record](verification-stage-7.md#real-crashes)
at Blood `57801d9` reports eight kills per client around two commits each
for booking and return, lost-reply replay and exclusion by a surviving Git
child. This historical run covers those schedules and local fixtures.
It leaves arbitrary process schedules, power loss and storage durability
outside the proof boundary.
