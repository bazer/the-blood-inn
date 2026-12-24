# Stage 12 · Cost of verification

Generated from the [six trials](../benchmarks/samples/verification-cost.json).
See the [protocol and decision](stage-12.md#measurement-protocol) for the
edit, timing boundaries, RSS definition and replay instructions.

Each cell gives the median (minimum–maximum) across three runs.

| Same operation | 0.1.0 seconds | 0.1.0 peak MiB | Stage 11 seconds | Stage 11 peak MiB |
| --- | ---: | ---: | ---: | ---: |
| Clean verify | 10.285 (9.891–10.457) | 1385.8 (1372.1–1426.9) | 10.617 (10.364–10.794) | 1402.5 (1344.8–1425.4) |
| Repeat verify | 2.865 (2.740–2.867) | 1062.7 (1049.2–1062.8) | 2.998 (2.992–3.173) | 1068.2 (1064.1–1072.3) |
| Verify coordinated edit | 7.450 (7.190–7.663) | 1383.8 (1370.5–1389.8) | 7.905 (7.796–7.925) | 1378.5 (1349.2–1425.9) |
| Detect stale test | 5.411 (5.399–5.449) | 1128.8 (1112.6–1142.3) | 5.498 (5.335–5.664) | 1156.6 (1105.9–1157.9) |
| Replay same failure | 0.878 (0.825–0.891) | 261.5 (260.6–261.7) | 0.875 (0.867–0.891) | 266.7 (261.2–269.5) |

| Additional stage 11 work | Seconds | Peak MiB |
| --- | ---: | ---: |
| Induction on coordinated edit | 8.577 (8.478–8.709) | 414.7 (413.9–426.0) |
| Detect stale graph reply | 1.305 (1.282–1.306) | 363.8 (362.2–366.4) |
| Detect stale symbolic rule | 0.980 (0.970–1.011) | 418.8 (417.5–419.4) |
| Restored formal suite | 86.826 (82.966–88.582) | 1381.2 (1356.9–1385.6) |
| Scan and rebooking | 22.250 (21.124–22.820) | 1291.8 (1260.7–1312.4) |
| Independent Lean lemma | 0.126 (0.119–0.128) | 168.3 (167.3–169.3) |

## Physical source lines

| Category | 0.1.0 | Stage 11 | Net change |
| --- | ---: | ---: | ---: |
| Blood application | 3,634 | 3,634 | +0 |
| Native adapters | 306 | 306 | +0 |
| Models | 218 | 641 | +423 |
| General proofs | 0 | 57 | +57 |
| Tests | 3,699 | 4,644 | +945 |
| Tooling | 1,578 | 2,238 | +660 |
| Completions | 86 | 86 | +0 |
| Total | 9,521 | 11,606 | +2,085 |

## Inputs

- [500022e](https://github.com/bazer/the-blood-inn/tree/500022e4cd26d7701d167013eab1a975916c42f1) needed 2 files for this edit. `src/domain.blood`, `src/domain_tests.blood`.
- [1d390a2](https://github.com/bazer/the-blood-inn/tree/1d390a2c2d0a947545eab1d1087b3adb3c2308aa) needed 4 files for this edit. `src/domain.blood`, `src/domain_tests.blood`, `src/refinement_tests.blood`, `proofs/selector.blood`.

Linux 7.3.9-1-default x86_64, AMD Ryzen 9 5900X 12-Core Processor.

- blood `blood 0.0.22 (#22a8a91f, store vintage #97d9c993)`
- cc `cc (Debian 16.2.0-9) 16.2.0`
- clang `Debian clang version 21.1.8 (16)`
- git `git version 2.53.0`
- python `3.14.11`
- lean `Lean (version 4.12.0, x86_64-unknown-linux-gnu, commit dc2533473114, Release)`
