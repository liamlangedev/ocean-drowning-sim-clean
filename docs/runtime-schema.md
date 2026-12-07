# Runtime input contract v1

The inference runtime reads only a self-contained media package: synchronized camera images, timestamps, calibration, and hashes. Simulator actor IDs, scenario labels, exact world positions, reference boxes, and physical state are forbidden in `runtime.json`.

## Manifest

`runtime.json` has exactly these top-level keys:

- `schema_version`: `1`
- `run_id`: non-empty string
- `source`: `synthetic`, `video`, or `camera`
- `fps`: positive finite number
- `timestamps_s`: non-empty, non-negative, strictly increasing list
- `cameras`: exactly `C-L`, `C-M`, and `C-R`

Each camera contains `calibration`, `frames`, and `sha256`. Calibration uses the stored image coordinate system and currently permits only zero lens distortion. Every frame is relative to the runtime root and its SHA-256 is checked before decoding.

## Boundary rule

Ground truth belongs in a separate evaluator input after inference artifacts exist. To test the boundary, run from a runtime directory with its labels removed, then change the withheld labels and verify inference output is unchanged. A ground-truth-assisted crop or feature is an explicitly named oracle experiment, never the default application path.

## Optional small-person detector experiment

`scripts/assist_run.py ... --tile-size 256` runs the same pinned YOLOX model on overlapping square camera-image crops, maps detections back to the original pixels, and removes duplicates by overlap. Crop positions depend only on the image dimensions. Valid sizes are 256–640 px; more than 16 crops per camera image are rejected before inference. The default is still one full-frame inference, and the tracker and fusion settings are unchanged. Tiling costs additional inference time and may create more false detections; the result JSON must be evaluated against separately held references before choosing settings for other clips.

## Failure behavior

Invalid manifests, missing media, changed hashes, undecodable frames, invalid calibration, and unsupported distortion fail before inference with a path-specific error. A failed source is a technical error; it must not become a person-loss or drowning hint.
