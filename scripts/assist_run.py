"""Truth-free local multiview detection and per-camera tracking."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ocean_sim.runtime.engine import Engine, FrameResult, save_results
from ocean_sim.runtime.source import FrameSource
from ocean_sim.yolox import MODEL_SHA, THRESHOLD, PersonDetector, TiledPersonDetector


def run(source: FrameSource | str | Path, weights: str | Path, output: str | Path, *, threshold: float = THRESHOLD,
        detector=None, tile_size: int | None = None) -> list[FrameResult]:
    if not isinstance(source, FrameSource):
        source = FrameSource(source)
    detector = detector if detector is not None else PersonDetector(weights)
    if tile_size is not None:
        detector = TiledPersonDetector(detector, size=tile_size)
    results = Engine(detector, threshold=threshold).run(source)
    save_results(results, output)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--threshold", type=float, default=THRESHOLD)
    parser.add_argument("--tile-size", type=int, help="Opt-in detector crop width in pixels (256–640)")
    args = parser.parse_args()
    try:
        results = run(args.runtime, args.weights, args.output, threshold=args.threshold, tile_size=args.tile_size)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"assist run: {exc}\n")
    summary = {
        "frames": len(results),
        "source": "runtime media only; ground truth not read",
        "detector_sha256": MODEL_SHA,
        "threshold": args.threshold,
        "tile_size": args.tile_size,
        "output": str(args.output.resolve()),
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
