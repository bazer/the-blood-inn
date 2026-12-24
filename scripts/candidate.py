#!/usr/bin/env python3
"""Stage a deterministic Linux candidate archive from an already built executable."""
import gzip
import hashlib
import io
from pathlib import Path
import platform
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
VERSION = "0.1.0-rc.1"
NAME = f"git-blood-v{VERSION}-linux-x86_64"
ARCHIVE = f"{NAME}.tar.gz"
COMPLETIONS = ("candidates.bash", "git-blood.bash", "git-blood.zsh", "git-blood.fish")
LEGAL = ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt")


def files():
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise ValueError("The candidate targets Linux x86-64")
    manifest = (ROOT / "src/package.blood").read_text()
    binary = ROOT / "bin/git-blood"
    version = subprocess.check_output([binary, "--version", "--details"], text=True).strip()
    if (version != f"git-blood {VERSION} (Blood 0.0.22, Linux x86-64, schema 5)"
            or re.findall(r'version: "([^"]+)"', manifest) != [VERSION]
            or not binary.read_bytes().startswith(b"\x7fELF")):
        raise ValueError("Unexpected client, version, compiler or schema")
    members = {"bin/git-blood": binary, "scripts/install.sh": ROOT / "scripts/install.sh",
               "NOTICES.md": ROOT / "NOTICES.md", "INSTALL.md": ROOT / "docs/release.md"}
    members.update({f"completions/{name}": ROOT / "completions" / name for name in COMPLETIONS})
    members.update({f"notices/blood/{name}": ROOT / ".tools/blood" / name for name in LEGAL})
    return members


def package(dest):
    members = files()
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as directory:
        archive = Path(directory) / ARCHIVE
        with archive.open("wb") as stream, gzip.GzipFile(
                filename="", mode="wb", fileobj=stream, mtime=0) as compressed, tarfile.open(
                mode="w", fileobj=compressed, format=tarfile.USTAR_FORMAT) as tar:
            for name, path in sorted(members.items()):
                data = path.read_bytes()
                entry = tarfile.TarInfo(f"{NAME}/{name}")
                entry.size = len(data)
                entry.mode = 0o755 if name in ("bin/git-blood", "scripts/install.sh") else 0o644
                tar.addfile(entry, io.BytesIO(data))
        checksum = Path(directory) / "SHA256SUMS"
        checksum.write_text(f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {ARCHIVE}\n")
        archive.replace(dest / ARCHIVE)
        checksum.replace(dest / "SHA256SUMS")


if __name__ == "__main__":
    package(DIST)
    print(f"Created dist/{ARCHIVE} and dist/SHA256SUMS")
