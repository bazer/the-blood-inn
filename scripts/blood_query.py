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
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Blood {' '.join(args)} returned invalid JSON\n{result.stdout}") from exc
    if result.returncode or report["ok"] is not True:
        failures = []
        for item in report.get("choices", []):
            observed = item.get("observation") or {}
            if item.get("refusal") or observed.get("stop") == "Failed":
                failures.append(f"{item['name']} {item.get('refusal') or observed.get('detail')}")
        detail = "\n".join(failures) or result.stdout
        raise SystemExit(f"Blood {' '.join(args)} failed\n{detail}")
    return report
