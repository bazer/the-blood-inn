# Stage 9A · Can a saved booking search again?

Run from the repository root with Blood 0.0.22. Set `BLOOD` to override
the default executable at `.tools/blood/blood`.

```sh
make setup
python3 scripts/booking_check.py
```

**Helper result.** [The direct test](../src/domain_tests.blood) calls
`repeat_booking` for both values of each boolean and all six phases.
All 24 calls returned a decision other than `Search`. The four `Free`
cases include both values of `allowed`, even though `verified` rejects
a free room. The checker verifies the enum, helper and test definitions
and requires a fresh pass of the named test with verdict caching disabled.

**Caller result.** In [the checked definition](../src/domain.blood),
`let .Some(binding) = saved else { return .Search }` takes the early
return only for `None`. With any `Some`, the sole remaining expression
returns the result of `repeat_booking`. Its arguments are the boolean
from `verified`, a boolean combining repository and task agreement,
and the room phase. Whatever the pool, session and task strings, those
values fall within the 24 checked inputs. Thus every normal return with
a saved binding excludes `Search`. To conclude that a decision is always
produced, assume argument evaluation and the helper terminate normally.
This says nothing about whether the registry found the correct binding
or whether the other decisions are correct.

**How the link is checked.** [The checker](../scripts/booking_check.py)
typechecks the package and asks Blood's `show --json` for the four named
items. It checks their source paths and compares complete definitions
against reviewed text. A different caller, even an equivalent rewrite,
requires review. The checker never strips comments or searches for a
helper call inside a string. The argument relies on Blood reporting the
actual compiled definitions, ordinary pattern matching and call semantics,
pure deterministic evaluation, and unchanged sources during the run.

**Negative control.** Each run copies the workspace sources and dependencies
to a temporary directory and inserts the following line immediately after
the successful binding match.

```blood
if task == "special-saved-task" { return .Search }
```

The changed package must typecheck and pass the same 24 helper inputs.
The checker requires Blood to report exactly the planted change and the
caller comparison to reject it. A compilation failure fails the experiment.
