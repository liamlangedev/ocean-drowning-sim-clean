"""Export validated synthetic camera images into a truth-free runtime package."""

import argparse
from pathlib import Path

from ocean_sim.runtime.exporter import export_runtime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path, help="validated water-frames episode")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = export_runtime(args.episode, args.output)
    print(f"{args.output}: {len(manifest['timestamps_s'])} synchronized frames × 3 cameras; truth excluded")


if __name__ == "__main__":
    main()
