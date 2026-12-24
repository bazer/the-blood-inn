# Stage 8B · What Blood checks

After `make setup`, run `python3 scripts/probes.py` offline from the
repository root. Set `BLOOD` to select another compiler. These results
use Blood 0.0.22 on Linux x86-64. The [runner](../scripts/probes.py)
pairs each example with its shared definitions in a fresh temporary
workspace, runs `blood check probe`, and builds accepted programs with
`blood build probe.main --dev -o demo`. It checks exit codes and diagnostic
fragments, ignoring varying backtrace addresses. No pool or database is used.

## Room shape and ownership

The [production Room](../src/domain.blood) stores a phase, a lease and
timestamps together. Its free constructor supplies empty lease fields
and zero times. The type also admits a free phase alongside a populated
lease. The [prototype](../probes/room.blood) puts the lease and a non-free
phase exclusively in `Held`. It omits timestamps and reduces a lease to an
ID. Neither the CLI nor the stored lease format changes.

| Example | Check exit | Observation |
| --- | ---: | --- |
| [Complete one operation and abort another](../probes/valid.blood) | 0 | The executable also exits 0 after checking the claimed ID and free result. |
| [Attach a lease to Free](../probes/free.blood) | 1 | `unsupported_type` because Free has no fields |
| [Complete twice](../probes/double.blood) | 1 | `use_after_move` for pending |
| [Drop without consuming](../probes/drop.blood) | 1 | `linear_not_consumed` for pending |

Both consumers destructure a moved linear value. That discipline applies
to a particular value in one process. Two values could carry the same ID.
A crash can prevent completion, and a restarted client still needs durable
ownership and stale-completion checks.

## Refinements and runtime contracts

[Count](../probes/refinement.blood) is a u64 with `where self <= 1000`.
It includes zero. [A literal 1001](../probes/literal.blood) fails checking
with `contract_violation_static` (exit 1). [Returning an unconstrained
u64 as Count](../probes/unchecked.blood) fails with `type_mismatch`
(exit 1). A guard establishes the bound on the returning branch.

The [runtime example](../probes/count.blood) reads the number from its
arguments. Each of the first six modes prints 1000 and exits 0 at the
boundary. The same compiled executable gives these results for 1001.

| Mode | Exit | Observation |
| --- | ---: | --- |
| raw | 0 | Prints 1001. Plain u64 carries no application bound. |
| guarded | 0 | The guard selects the fallback 0. |
| check | 0 | `Count.check` returns None and the caller prints 0. |
| construct | 101 | `Count(n)` traps with `assertion_failed`. |
| requires | 101 | `requires_violation` on entry to bounded |
| ensures | 101 | `ensures_violation` on normal return from result |
| fail | 3 | The caller catches Invalid and prints `rejected 1001` on stderr. |

The last two calls use the same function. The postcondition includes
`n <= 1000`, false in both calls. The error exit bypasses the normal
return check. A caller that needs a bound on the error payload must
check it separately.

Blood's [compiler verifier](https://github.com/anomalyco/blood/blob/v0.0.22/compiler/prove/README.md)
checks intermediate representation invariants, ownership and numeric
certificates. These probes observe [language contracts](https://github.com/anomalyco/blood/blob/v0.0.22/skills/blood/references/language.md)
on specific paths. A successful build alone establishes neither the
absence of runtime traps nor the reservation protocol's correctness.
