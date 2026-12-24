# Stage 8A · Checking the lease format

Start at [0.1.0](https://github.com/bazer/the-blood-inn/tree/v0.1.0)
(`500022e`). These are single elapsed times for a clean source export on
Linux x86-64, in an offline Debian container with Clang 21, Git 2.53.0
and SQLite 3.55.0. Only the downloaded archives and clients were cached.
The four commands ran in order. The last run reused compiled code.

| Command | Seconds | Result |
| --- | ---: | --- |
| `make setup references` | 1.311 | Verified Blood 0.0.22, Git Inn 0.8.0 at `831357f` and Cinch Inn 0.1.0 at `ad61712` |
| `make verify` | 8.588 | 61 tests with saved histories and 303 additional selection cases |
| `make compare` | 24.447 | Three clients, eight interruption points each, 61 tests with fresh histories |
| `BLOOD_NO_VERDICT_CACHE=1 make verify` | 5.936 | Same counts as the first verification |

The [reference pins](../scripts/references.sh) and [toolchain digests](../scripts/toolchain.sh)
identify the inputs. The [original models](models.md) use two sessions,
one or two rooms and two allocations. Selection samples cover lengths 0–100.

## Reproduce the format checks

After `make setup`, run `python3 scripts/mutations.py`. The [native tests](../src/codec_tests.blood)
also run in `make verify`. The [mutation runner](../scripts/mutations.py)
uses fresh copies of the production domain in a temporary workspace.
It checks VM test identities, failure counts and diagnostics with the
verdict cache disabled, then checks the restored code.

| Stored phase | State | Operation |
| --- | --- | --- |
| Claiming | claiming | claim |
| Claimed | claimed | empty |
| Releasing | releasing | release |
| BlockedClaim | blocked | claim |
| BlockedRelease | blocked | release |

The separate in-memory phase Free encodes as `free` and an empty operation.
The database represents it by an absent lease row. The exhaustive index
and positional checks require one entry per stored phase. We check all
six encodings, the 15 pairs of five state names and three operation
strings, and six round trips. Arbitrary invalid strings and physical
SQLite storage remain outside this finite result.

| Change to the copied implementation | Required observation |
| --- | --- |
| Encode BlockedClaim as a release | Both blocked phases collide. Encoding, decoding and round trip fail. |
| Exchange the two blocked directions | The decoder searches the encoder's output. Round trips still work, but both independent format checks fail. |
| Add Extra and handle it in the production matches | Blood reports `non_exhaustive_match` in the test inventory for Extra. |

The historical [43 test entries](../VERIFICATION.md) retain their original
classification. This adds an exhaustive check on a precisely specified
finite input set.
