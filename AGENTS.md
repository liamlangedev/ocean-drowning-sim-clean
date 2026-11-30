# Agent Instructions

## Project source of truth

- `ROADMAP.md` is the operational, ordered implementation checklist and current status source.
- `PLAN.md` is the technical architecture and rationale.
- `docs/decisions.md` records decisions and unresolved choices.
- `docs/camera-triangulation.md` defines the camera setup assumptions and limitations.

## Required workflow for every agent

1. Before coding, read `ROADMAP.md`, `PLAN.md`, and the relevant decision/design docs. Inspect current repository status and existing implementation.
2. Work in the roadmap's order. Respect its gates and dependencies. Do not jump ahead to later phases unless the user explicitly changes priority; record the reason and update the roadmap/decisions.
3. Before substantial work, change the relevant task status to `[-]` and add a short progress note in the task or project status.
4. After work, run the checks that establish the task's acceptance criteria. Do not mark a task `[x]` based on code being written alone.
5. Update the task to `[x]` only after verification, and put concrete evidence in its `Nachweis` field: test command/result, artifact path, measurement, or commit hash. If incomplete, leave it unchecked. If blocked, mark `[!]` and describe the blocker.
6. Update the `Aktueller Projektstatus`, the change log in `ROADMAP.md`, and relevant decisions whenever implementation progress or scope changes. Keep `README.md` links/status accurate.
7. At the end of each implementation session, report completed roadmap IDs, evidence, remaining IDs, and blockers to the user. Never claim unverified real-world performance; this project uses synthetic data unless explicitly changed.

## Repository hygiene

- Keep generated videos, datasets, model weights/checkpoints, caches, and Colab runtime files out of Git unless the user explicitly requests them and size/licensing are checked. Store code, configs, documentation, small manifests, and reproducible instructions in the repository.
- Check licenses for model code, weights, and assets before adoption; record the source and terms.
- Do not silently loosen tests, alter dataset splits, or rewrite completed acceptance criteria to make a task appear done. Changes to acceptance criteria require a note in `docs/decisions.md` and roadmap history.
- Preserve user changes. Do not force-push or use destructive Git operations without explicit authorization.
