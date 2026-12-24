# Blood build and edit measurements

Use Linux with the tools in the [build instructions](../README.md#build).
Run from the source root. The collector needs the provisioned compiler and
verification package. An exported tree works without Git metadata.

```sh
make setup
python3 benchmarks/test_blood.py
python3 benchmarks/blood.py collect > samples.json
python3 benchmarks/blood.py report samples.json > report.md
```

The default is three rounds. Use `collect --rounds 1` for a smoke test.
For a rotated comparison, run `collect --round N` once per round with
distinct positive numbers. Pass all files together to `report`. The
renderer checks source digest, profile, tool versions and round numbers.
The digest covers top-level files in `src`, the Makefile, workspace
manifest and installer. The [setup script](../scripts/toolchain.sh) pins
the compiler and verification archives with SHA-256.

## Build and installation

Each round starts with a new temporary workspace, HOME and XDG cache.
Only PATH comes from the caller. The compiler installation and OS caches
are shared. The build runs `blood build inn.main --dev -o bin/git-blood`
with the same profile as the distributed executable. Warm retains the
compiler cache and deletes the output. Repeat keeps both. Installation
runs `scripts/install.sh install PREFIX` into an empty temporary prefix
and includes completions. Executable sizes exclude completions.

## Edit loop

Before taking a snapshot, add a focused help assertion in the disposable
copy and run check, the suite and build. Restore this snapshot to the
same path before **each** cell. Each task therefore measures the first
command after the edit.

- Help changes the description of the version option and its assertion.
- Domain body changes the wrong-branch diagnostic in `preflight` and
  updates the two assertions in `domain_wrong_branch`.
- Signature passes the new diagnostic as a required argument to
  `preflight` and updates its production and test callers.

Check runs `blood check inn`. One test runs `blood test inn --dev -k`
with `bench_help` or `domain_wrong_branch` and requires exactly one test
executed and passed. Build removes the old output, compiles and checks
the resulting executable. Fast suite runs `blood test inn --dev` with
normal verdict caching. It includes the package tests and excludes
external integration fixtures. Each executable check launches help and
inspects the presence or absence of the domain marker in the binary.

A final independent trial inserts a Boolean assigned to a `u64` in main.
Require `make build` to fail with the expected type diagnostic and leave
no launchable target. Repair removes the error and applies the help edit.
The next `make build` must succeed and the changed text must appear at
runtime.

Wall time spans process creation to exit using a monotonic clock.
Linux `wait4` reports peak RSS in KiB for the largest individual process
in the waited job, including reaped descendants. Setup, copying, source
edits, output inspection and help launches are outside the timed region.
