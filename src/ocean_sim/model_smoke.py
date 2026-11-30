"""Measure one genuine optimizer step through a pinned pretrained video backbone."""

import argparse
import json
import time
from pathlib import Path

import torch
from torch.nn import functional as F
from transformers import __version__ as transformers_version

from .video_model import CLIP_FRAMES, CLIP_SIZE, LICENSE, MODEL_ID, REVISION, SHA256, create_model


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--output", type=Path, default=Path("outputs/model-smoke.json"))
    args = parser.parse_args()
    device = ("cuda" if torch.cuda.is_available() else "cpu") if args.device == "auto" else args.device
    if device == "cuda" and not torch.cuda.is_available():
        parser.error("CUDA angefordert, aber nicht verfuegbar")
    torch.set_num_threads(4)
    torch.manual_seed(1234)
    started = time.perf_counter()
    model = create_model(train_backbone=True).to(device).train()
    trainable = [(name, p) for name, p in model.named_parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW((p for _, p in trainable), lr=1e-4)
    name, parameter = next((n, p) for n, p in trainable if n.startswith("vivit."))
    before = parameter.detach().clone()
    shape = (1, CLIP_FRAMES, 3, CLIP_SIZE, CLIP_SIZE)
    clip = torch.rand(shape, device=device) * 2 - 1
    if device == "cuda":
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
    step = time.perf_counter()
    logits = model(pixel_values=clip).logits
    loss = F.cross_entropy(logits, torch.tensor([2], device=device))
    loss.backward()
    if not torch.isfinite(loss) or parameter.grad is None or not torch.isfinite(parameter.grad).all():
        raise RuntimeError("Trainingsschritt ohne endlichen Loss/Gradienten")
    optimizer.step()
    if device == "cuda":
        torch.cuda.synchronize()
    if torch.equal(before, parameter):
        raise RuntimeError("Der vortrainierte Backbone wurde nicht aktualisiert")
    report = {
        "model_id": MODEL_ID, "revision": REVISION, "checkpoint_sha256": SHA256,
        "license": {"name": "MIT (model card)", "source": LICENSE}, "input_shape_btc_hw": shape,
        "device": device, "gpu": torch.cuda.get_device_name() if device == "cuda" else None,
        "peak_vram_mib": round(torch.cuda.max_memory_allocated() / 1024**2, 2) if device == "cuda" else None,
        "runtime_seconds": round(time.perf_counter() - started, 3),
        "optimizer_step_seconds": round(time.perf_counter() - step, 3),
        "torch": torch.__version__, "transformers": transformers_version,
        "loss": loss.item(), "trainable_parameters": sum(p.numel() for _, p in trainable),
        "updated_backbone_parameter": name, "scope": "Smoke mit Zufallsinput, kein Fine-Tuning auf Projektdaten",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    args.output.write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
