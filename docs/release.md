# The Blood Inn 0.1.0

This experimental release is for trusted disposable pools on local
Linux x86-64 filesystems. It requires a Haswell, Zen or newer processor,
Git, system SQLite with JSON and WAL support, util-linux flock,
GNU coreutils, Bash, tzdata and a compatible glibc. The build uses Blood
0.0.22 with the dev profile tested by the project. Build from source on
the target machine if the packaged program needs newer system libraries.
A binary archive includes the runtime notices, installer and Bash, Zsh
and Fish completions. No Blood compiler is needed to run it.

**Keep every real pool under one manager.** Use the installed Git Inn for
development bookings. Set `BLOOD_INN_TEST_ROOT` to a new private directory
and create separate test pools immediately under it. Leave
`BLOOD_INN_HANDOFF` unset. A command as simple as `status` can upgrade
an older registry to schema 5. Take a complete offline backup before
experimenting with an older fixture.

## Build and check

From a clean source checkout, use the build prerequisites in README.md.
The test command includes creation and verification of the release archive.

```sh
make setup references
TEST_FETCH_DEADLINE=1 make test
(cd dist && sha256sum --strict -c SHA256SUMS)
```

`make package` builds and stages a local archive. `make test-release`
also checks installation, removal, reinstallation, checksum failure and a
booking in each of three independent pools. The staged files stay in
`dist/`. These targets create no tag and publish nothing.

## Try the archive

Download the Linux x86-64 archive and `SHA256SUMS` from the
[0.1.0 release](https://github.com/bazer/the-blood-inn/releases/tag/v0.1.0)
to the same directory. Run these commands there. The digest checks file
integrity. The release is unsigned.

```sh
set -eu
sha256sum --strict -c SHA256SUMS
name=git-blood-v0.1.0-linux-x86_64
work=$(mktemp -d)
tar -xzf "$name.tar.gz" -C "$work"
prefix="$work/prefix"
"$work/$name/scripts/install.sh" install "$prefix"
PATH="$prefix/bin:$PATH" git blood --version --details
PATH="$prefix/bin:$PATH" git blood help
```

The installer places `git-blood` in `bin` and the four completion files
under `share/git-blood/completions`. Choose a fresh prefix. Installation
can replace existing files at those paths. Git aliases and both other
clients are left alone. Enable completions explicitly if needed.

## Removal and rollback

Use the same extracted directory and prefix. Confirm this is still the
version you installed. The uninstaller removes those five paths.

```sh
cmp "$work/$name/bin/git-blood" "$prefix/bin/git-blood"
"$work/$name/scripts/install.sh" uninstall "$prefix"
```

To return to an earlier executable, remove the release prefix from
PATH or reinstall the saved earlier build. Stop all workers and surviving
Git children before restoring data. Keep changed files aside, restore the
entire matching snapshot to the original absolute paths, including
external clones, markers and WAL files, and use the original client.
Changing the executable cannot reverse an upgrade. Never recreate lock
files, credentials or identity gates by hand.

## Limits

Hooks and local repositories must be trusted. Personal credentials,
interactive authentication and custom SSH configurations can prevent
synchronization. Power loss, network filesystems and arbitrary concurrent
operations across managers are outside the tested cases. The reference
clients differ on session locks and marker flocks. See the repository's
`docs/storage.md`, `docs/handoff-crash.md` and `docs/compatibility.md`
for the support tables and specific exceptions.
