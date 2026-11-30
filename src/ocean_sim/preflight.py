"""Record environment facts without assuming an accelerator or a Colab quota."""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

GIB = 1024**3


def probe(args: list[str]) -> tuple[list[str], str | None]:
    if not shutil.which(args[0]):
        return [], f"{args[0]} nicht gefunden"
    try:
        output = subprocess.run(args, check=True, capture_output=True, text=True, timeout=15)
        return output.stdout.strip().splitlines(), None
    except subprocess.CalledProcessError as exc:
        return [], (exc.stderr or exc.stdout or f"Exit-Code {exc.returncode}").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [], str(exc)


def memory_gib() -> float | None:
    try:
        with Path("/proc/meminfo").open() as info:
            for line in info:
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / 1024**2, 2)
    except OSError:
        pass
    return None


def collect(workdir: Path, blender: str = "blender") -> dict:
    version = platform.python_version()
    colab = any(key in os.environ for key in ("COLAB_RELEASE_TAG", "COLAB_BACKEND_VERSION"))
    rows, gpu_error = probe(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
    gpus = []
    for row in rows:
        name, _, memory = row.rpartition(",")
        if name and memory.strip().isdigit():
            gpus.append({"name": name.strip(), "vram_mib": int(memory)})
    blender_lines, blender_error = probe([blender, "--version"])
    warnings = []
    if not gpus:
        warnings.append("Keine NVIDIA-GPU mit messbarem VRAM; CPU-Pfad verwenden. " + (gpu_error or ""))
    if not blender_lines:
        warnings.append("Blender nicht verfuegbar oder nicht ausfuehrbar. " + (blender_error or ""))
    if not ((3, 11) <= sys.version_info[:2] <= (3, 13)):
        warnings.append("Unterstuetzt wird Python 3.11–3.13.")
    if not colab:
        warnings.append("Lokale Runtime; dieser Lauf ist keine Colab-Abnahme.")
    return {
        "manifest_version": 1,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "python": version,
        "platform": platform.platform(),
        "ram_gib": memory_gib(),
        "storage": {"path": str(workdir.resolve()), "free_gib": round(shutil.disk_usage(workdir).free / GIB, 2)},
        "nvidia_gpus": gpus,
        "blender": {
            "path": shutil.which(blender),
            "version": blender_lines[0] if blender_lines else None,
            "probe_error": blender_error,
        },
        "session": {
            "runtime": "google-colab" if colab else "local",
            "max_duration_minutes": None,
            "idle_timeout_minutes": None,
            "ephemeral_workspace": colab,
            "guidance": (
                "Colab veroeffentlicht keine garantierte Restlaufzeit oder Idle-Grenze. "
                "Artefakte regelmaessig ausserhalb der Runtime sichern."
                if colab else "Kein Colab-Laufzeitlimit gemessen."
            ),
        },
        "warnings": warnings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/environment.json"))
    parser.add_argument("--blender", default="blender")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(collect(args.output.parent, args.blender), ensure_ascii=False, indent=2) + "\n"
    args.output.write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
