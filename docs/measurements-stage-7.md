# Stage 7 measurements

Generated from the [saved observations](../benchmarks/samples). See [method and interpretation](stage-7.md) for scope and workload differences.

## Native runtime

30 rounds after 3 warmups per client and pool size. Each cell shows median / p95 in milliseconds.

Linux x86_64, git version 2.53.0, Python 3.14.11, Python SQLite 3.55.0.

| Client | SHA-256 |
| --- | --- |
| git-inn 0.8.0 | `5ebf5762ac11767b3bca9c1cf3e20b9663fa7bd0892090234e784de789f0e464` |
| git-cinch 0.1.0 | `9f7ecb097148c907e2abdaf0c674ad44d99e97ba25ca1aa0e3cd5f5888938d80` |
| git-blood 0.1.0-rc.1 | `d856eb3f86417c903ade8de22c6aea4cc602e8335b5fd200bbac7fc0c0c6cc27` |

### Single client with sync disabled

| Rooms | Operation | git-inn | git-cinch | git-blood |
| ---: | --- | ---: | ---: | ---: |
| 1 | book | 39.27 / 40.81 | 43.92 / 45.90 | 38.84 / 41.03 |
| 1 | leave | 31.78 / 33.05 | 27.48 / 28.43 | 24.07 / 25.66 |
| 1 | status | 30.09 / 31.38 | 22.15 / 23.76 | 18.91 / 19.79 |
| 1 | status --fast | 7.45 / 8.03 | 4.99 / 5.30 | 4.04 / 4.35 |
| 6 | book | 39.44 / 41.00 | 44.27 / 46.08 | 38.97 / 41.36 |
| 6 | leave | 31.35 / 33.40 | 27.46 / 29.11 | 24.55 / 26.55 |
| 6 | status | 83.81 / 91.87 | 108.88 / 113.40 | 92.50 / 96.90 |
| 6 | status --fast | 7.51 / 8.61 | 5.08 / 5.40 | 4.79 / 5.06 |
| 24 | book | 39.55 / 41.86 | 43.80 / 47.84 | 39.44 / 41.19 |
| 24 | leave | 31.67 / 33.58 | 26.73 / 28.61 | 24.41 / 25.98 |
| 24 | status | 291.61 / 302.01 | 413.87 / 430.95 | 355.73 / 367.39 |
| 24 | status --fast | 7.76 / 8.37 | 5.23 / 6.21 | 6.53 / 6.91 |

### Separate one-room measurements

Fetch runs Git directly in each fixture. The pair measures elapsed time until both competing booking processes exit.

| Rooms | Operation | git-inn | git-cinch | git-blood |
| ---: | --- | ---: | ---: | ---: |
| 1 | git fetch | 11.22 / 11.83 | 11.35 / 12.20 | 11.30 / 11.75 |
| 1 | last room pair | 43.67 / 45.60 | 46.44 / 48.31 | 56.72 / 76.88 |

## Native builds and installation

Three runs per client. Cells show median [minimum, maximum]. The warm row combines one rebuild per edit. Peak RSS covers the largest process. Short Make checks and installation can include the launcher’s pre-exec memory, so RSS is shown only for builds.

| Client | Task | Elapsed ms | Peak RSS MiB | Executable bytes |
| --- | --- | ---: | ---: | ---: |
| inn | Cold | 79,397.44 [75,076.03, 80,846.04] | 11,177.9 [10,835.0, 11,280.7] | 4,913,496 [4,913,496, 4,913,496] |
| inn | Warm edit | 74,767.52 [70,872.96, 79,903.73] | 10,575.1 [10,522.7, 11,557.3] | 4,913,496 [4,913,496, 4,913,496] |
| inn | Repeat | 43.53 [41.92, 45.26] | — | 4,913,496 [4,913,496, 4,913,496] |
| inn | Install | 47.17 [45.76, 49.07] | — | 4,913,496 [4,913,496, 4,913,496] |
| cinch | Cold | 165,650.86 [149,441.38, 174,999.72] | 712.3 [711.9, 714.0] | 15,206,240 [15,206,240, 15,206,240] |
| cinch | Warm edit | 83,277.11 [78,133.77, 83,401.12] | 690.3 [689.0, 692.7] | 15,206,240 [15,206,240, 15,206,240] |
| cinch | Repeat | 12.62 [9.34, 15.08] | — | 15,206,240 [15,206,240, 15,206,240] |
| cinch | Install | 17.24 [15.11, 18.76] | — | 15,206,240 [15,206,240, 15,206,240] |
| blood | Cold | 3,964.40 [3,892.21, 4,706.24] | 759.3 [748.8, 760.8] | 3,163,640 [3,163,640, 3,163,640] |
| blood | Warm edit | 1,482.83 [1,274.79, 1,764.39] | 310.6 [214.3, 365.6] | — |
| blood | Repeat | 24.74 [23.78, 26.30] | — | 3,163,640 [3,163,640, 3,163,640] |
| blood | Install | 30.64 [29.48, 31.99] | — | 3,163,640 [3,163,640, 3,163,640] |

## Feedback after edits

Milliseconds for each reference observation and the median of three Blood runs. The tests and check commands have different scopes. Help includes a launch of the rebuilt reference client. Blood runs a focused test through its compiler. Type error and repair each use one warm typecheck per client.

| Task | Bend | Cinch | Blood |
| --- | ---: | ---: | ---: |
| Help / Check | 3,850.85 | 16,252.91 | 628.96 |
| Help / One test | 2.17 | 2.51 | 6,495.06 |
| Help / Build | 79,903.73 | 83,401.12 | 1,797.56 |
| Help / Fast suite | 149.75 | 20,620.52 | 6,906.37 |
| Domain body / Check | 121.70 | 16,944.71 | 157.38 |
| Domain body / One test | 158.87 | 20,560.60 | 6,602.71 |
| Domain body / Build | 74,767.52 | 83,277.11 | 1,200.81 |
| Domain body / Fast suite | 148.58 | 20,341.10 | 6,499.81 |
| Signature / Check | 127.98 | 17,216.25 | 193.76 |
| Signature / One test | 146.45 | 20,693.99 | 6,121.63 |
| Signature / Build | 70,872.96 | 78,133.77 | 1,496.25 |
| Signature / Fast suite | 171.18 | 20,662.37 | 6,830.49 |
| Type error | 127.75 | 8,217.32 | 99.55 |
| Repair | 136.95 | 17,296.91 | 53.53 |

## Physical lines by role

See the [verification review](verification-stage-7.md) for classification and limits.

| Category | Git Inn | Cinch Inn | Blood Inn |
| --- | ---: | ---: | ---: |
| Application | 6,498 | 7,515 | 3,634 |
| Native | 0 | 491 | 306 |
| Models | 0 | 423 | 218 |
| Proofs | 1,055 | 435 | 0 |
| Tests | 6,922 | 8,502 | 3,695 |

## Verification inventory

43 distinct checklist rows marked Tested have named domain tests.

| Source | Physical lines |
| --- | ---: |
| Blood application | 3,634 |
| Native adapters | 306 |
| Models | 218 |
| General proofs | 0 |
| Tests | 3,695 |
| Tooling | 1,575 |
| Completions | 86 |
| Total | 9,514 |

## Reproduction inputs

AMD Ryzen 9 5900X 12-Core Processor, Linux 7.3.9-1-default, Debian GNU/Linux forky/sid, glibc 2.44.

- inn at `831357f7cad778ad6e586af0617261400cd78b6c` with compiler SHA-256 `35aed5ddaea34dafe308a1d8a4e8afef00707719d8a5faff3a0fcc293507e028`.
- cinch at `ad61712c839fdf3dc886b7bfdce4e9942d33560c` with compiler SHA-256 `e8d4d22257a208ed05d75b297d924cb69ceabfcfece64c302d0a9c6819cba701`.
- blood at `4ebfc2cd4dd7ca21816e23651a607f6dbf4b16cc` with compiler SHA-256 `00ef5d447d5caaf6ee633e00cf645aeb4904c7fd9f0e381145721d99067bfc88`.
- `git version 2.53.0`
- `rustc 1.99.1 (58cf8f9c3 2026-10-13) (built from a source tarball)`
- `cargo 1.99.1 (5f94df478 2026-08-27) (built from a source tarball)`
- `v24.24.0`
- `bend 2.0.41`
- `seed 65ea4eeaa34be0b5844f7129146261ee3b74182a, dev compiler, release runtime`

In the Blood detail below, Type error and Repair include Make and the executable freshness checks described in the [edit method](blood-method.md).

## Blood --dev (3 rounds)

Median [minimum, maximum] for each measurement.

| Task | Wall ms | Peak RSS KiB | Executable bytes |
| --- | ---: | ---: | ---: |
| Cold | 3964.40 [3892.21, 4706.24] | 777556 [766820, 779092] | 3163640 [3163640, 3163640] |
| Warm | 641.89 [620.58, 701.26] | 135804 [134732, 136528] | 3163640 [3163640, 3163640] |
| Repeat | 24.74 [23.78, 26.30] | 30708 [30560, 30720] | 3163640 [3163640, 3163640] |
| Install | 30.64 [29.48, 31.99] | 24752 [24532, 25268] | 3163640 [3163640, 3163640] |
| Help / Check | 628.96 [574.86, 646.58] | 289012 [288588, 289552] | — |
| Help / One test | 6495.06 [6379.22, 7324.66] | 1113616 [1102644, 1134680] | — |
| Help / Build | 1797.56 [1764.39, 2065.46] | 376000 [374356, 377684] | — |
| Help / Fast suite | 6906.37 [6724.17, 7507.05] | 1107340 [1083432, 1127252] | — |
| Domain body / Check | 157.38 [153.07, 180.95] | 62760 [62524, 63304] | — |
| Domain body / One test | 6602.71 [5929.26, 6774.60] | 1003740 [998880, 1015692] | — |
| Domain body / Build | 1200.81 [1160.18, 1274.79] | 222192 [219460, 222404] | — |
| Domain body / Fast suite | 6499.81 [6329.29, 7525.81] | 1002256 [963068, 1030752] | — |
| Signature / Check | 193.76 [193.07, 224.14] | 69756 [68216, 70416] | — |
| Signature / One test | 6121.63 [6037.79, 6925.14] | 996008 [966752, 1012304] | — |
| Signature / Build | 1496.25 [1482.83, 1657.68] | 315792 [312264, 318084] | — |
| Signature / Fast suite | 6830.49 [6522.99, 7228.82] | 989932 [984680, 1038700] | — |
| Type error | 160.18 [156.19, 177.92] | 83376 [83248, 83680] | — |
| Repair | 1553.78 [1521.35, 1729.24] | 374832 [374468, 377772] | — |

Source digest (SHA-256) `f4903c086985385be2379b462923bf0a517047bc102b897bc1f8e1c35265929b`

- `blood 0.0.22 (#22a8a91f, store vintage #97d9c993)`
- `Debian clang version 21.1.8 (16)`
- `cc (Debian 16.2.0-9) 16.2.0`
- `GNU ld (GNU Binutils for Debian) 2.47.50.20261212`
- `GNU Make 4.4.1`
- `install (GNU coreutils) 9.12`
- `Python 3.14.11`
