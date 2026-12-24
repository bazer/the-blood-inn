# Stage 10 · Which room wins?

**Result.** For a valid lease and a fixed time, the pure
[`select_room`](../src/domain.blood#L177-L187) returns the first free,
ready candidate in input order. It returns `NoCheckout` if there is none.
The argument covers arbitrary finite lengths and the **entire** return
value. The selected name is the candidate's name. The next room is
`Claiming`, with the incoming lease and both timestamps set to the input
time. The event is `ClaimStarted` and the reason is `Ok`.

**Classification.** A checked general theorem about this pure implementation
under the [trusted assumptions](#trusted-assumptions) below. Blood checks
a certificate against a restricted translation of the actual definitions.
A separate Lean proof checks the list argument assuming the local equations.
The running [`claim_available`](../src/booking.blood#L79-L110) queries
SQLite, acquires locks and probes Git between reads. It does not call
`select_room`. [Stage 11](stage-11.md) tests their agreement and gives a
one-room counterexample for a changed CLI. General equivalence remains open.

## Reproduce

Run from the repository root with Blood 0.0.22. The domain file at
[134a052](https://github.com/bazer/the-blood-inn/blob/134a05270f6f76b73605cf29034a2fe452afec3d/src/domain.blood)
has Git blob `964cca9964e10b0794e778c03fa633d887299c03`. Each run checks
the current source, including subsequent edits.

```sh
make setup
make induction
.tools/blood/blood test inn -k selection_
```

`make induction` needs Python 3 and the pinned Blood toolchain. It runs the
checker in a temporary Blood workspace with the VM and verdict caching
disabled. It requires the exact test names, execution counts and verdicts.
`make formal` runs it alongside the domain tests and earlier experiments.
The ordinary CLI build has no proof dependencies.

## The induction rule

Fix the lease and time and write `S(xs)` for the whole selection. A valid
lease has nonempty ID, owner, token and task after Blood's `trim()`.
A candidate is unavailable when occupied or free and unready. Let `U`
be any finite list of unavailable candidates and `R` any finite suffix.

```text
S(U ++ R) = S(R)
```

The [certificate](../proofs/certificate.blood) supplies the empty result
and one rule per head class. The [checker](../proofs/selector.blood)
checks the empty exit and requires exactly one applicable clause at every
nonempty input. It also checks the decision before the loop dispatches
on its reason. Rejections preserve the old room and emit `None`.

| Head, in priority order | Decision reason | Required evidence |
| --- | --- | --- |
| Occupied, even with an invalid lease | `Reserved` | `InductOnTail` |
| Free with an invalid lease | `InvalidLease` | Return `Stopped(InvalidLease)` |
| Free, valid lease, unready | `NotReady` | `InductOnTail` |
| Free, valid lease, ready | `Ok` | Return the name and complete decision above |

The invariant at a loop boundary is that the consumed prefix contains
only unavailable candidates and the remaining scan has the same result
as the original call. Initially the prefix is empty and the input is
unchanged. For an unavailable head `c`, the checker requires a `Tail`
step. Its only source is a `continue` in the ordered loop without an
accumulator. Thus `S(c :: xs) = S(xs)`. The remaining length decreases
from `1 + length(xs)` to `length(xs)`. Both return rules end the scan
without inspecting the suffix. Exhausting the loop must give
`S([]) = NoCheckout`.

Induct on `U`. The empty prefix gives `S(R) = S(R)`. For `c :: us`,
the one-head equation reduces `S((c :: us) ++ R)` to `S(us ++ R)`.
The induction hypothesis on the shorter prefix gives `S(R)`.
Take `R = []` for exhaustion, or `R = winner :: rest` for the first
ready room regardless of `rest`. An invalid lease can stop at an unready
free room, which is why the prefix law requires validity.

## From Blood to the checked equations

1. The [translator](../scripts/selection_proof.py) typechecks `inn` and
   requests eleven complete definitions with `blood --json show`. It
   checks names, paths, eight data declarations and a closed grammar for
   `select_room`, `start_claim` and `reject`. The grammar fixes the loop,
   arguments and data flow. Slots admit only listed expressions. Unknown
   forms, including some harmless formatting changes, require review.
2. The translator splits the loop into its empty exit and one iteration.
   It preserves the guard expressions, decision constructors, match order
   and return payloads. It translates `continue` to `Tail`. The head step
   has no suffix argument, mutable state or way to restart at the same head.
3. The only observations are six phases, two readiness values and four
   independent Boolean results of `field.trim() == ""`. The checker covers
   all `6 × 2 × 16 = 192` combinations. The other inputs are free symbols
   for the name, incoming and previous lease, current time and two old
   timestamps. Only copying and constructing values are allowed on these
   paths. Equal symbolic terms stay equal under every substitution,
   including repeated names, equal leases and coincident times.

This finite partition establishes the local equations. Structural
induction supplies the quantification over list length.

## Trusted assumptions

- Blood reports the compiled items and resolves the calls and built-ins
  as shown. Sources stay fixed during a check. The translator, the small
  Blood checker and its induction rule are trusted. Their soundness is
  open to review in the linked source.
- Iteration visits each element once in order until return. A continue
  advances one position. Inputs stay fixed. Guards, match and return
  follow ordinary deterministic value semantics. Evaluation and allocation
  succeed and the list fits the execution environment.
- Cloning preserves values. String equality compares content, derived
  equality compares tags and all fields, and trimming is pure and total.
  The definition of validity uses the same trim operation throughout.
- The toolchain and VM implement these semantics. This work supplies no
  compiler correctness proof or guarantee about resource exhaustion.

## Independent checks and faults

The [optional Lean proof](../proofs/Selection.lean) treats candidates and
payloads as arbitrary types. Its hypotheses are the empty, skip and take
equations for a fixed valid lease and time. Lean checks prefix removal,
first eligible selection and exhaustion. It has no connection to the
source translator. Reproduce with Lean 4.12.0 and no extra packages.

```sh
lean proofs/Selection.lean
```

The [native tests](../src/selection_tests.blood) call the real function on
972 heads (six phases, two readiness values and three strings for each of
four fields), alone and with a distinct ready suffix. They also check
exhaustion after 1,024 mixed unavailable candidates and the full result
when two ready candidates follow them. These tests are finite controls.

`make induction` checks [five incorrect certificates](../proofs/certificate_tests.blood)
and edits the compiler-reported definitions in a disposable package.
Each source edit must typecheck. The run ends by restoring and rechecking
the original translation.

| Change | Required result |
| --- | --- |
| False empty result, missing or duplicate clause | `BadBase`, `MissingCase`, `DuplicateCase` respectively |
| Omit tail induction or apply it to a winner | `BadRule` |
| Skip a winner or stop at an unavailable head | `BadStep` |
| Return an error on exhaustion | `BadBase` |
| Ignore the owner, change an event, reuse the old lease or time, emit an event on rejection | `BadDecision` |
| Swap two independent blank checks | Accepted |
| Iterate over a slice or take a shortcut above 100 inputs | Unsupported selector |

The [source inventory](../benchmarks/evidence.py) counts the Blood
certificate and the independent Lean lemma as proof lines. The checker
and translator count as tooling. The [stage 7 samples](verification-stage-7.md)
retain their original zero proof lines.
