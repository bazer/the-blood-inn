"""Run an uncached JSON query against the configured Blood toolchain."""

import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BLOOD = shutil.which(os.environ.get("BLOOD", str(ROOT / ".tools/blood/blood")))


def blood(root, *args):
    result = subprocess.run(
        [str(Path(BLOOD).absolute()), "--json", *args], cwd=root,
        env={**os.environ, "BLOOD_NO_VERDICT_CACHE": "1"}, text=True, stdout=subprocess.PIPE,
    )
    if result.returncode:
        raise SystemExit(f"Blood {' '.join(args)} failed\n{result.stdout}")
    report = json.loads(result.stdout)
    if report["ok"] is not True:
        raise SystemExit(result.stdout)
    return report
