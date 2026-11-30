"""Pinned ViViT backbone and compact, time-aware positional interpolation."""

import hashlib
from pathlib import Path

import torch
from huggingface_hub import hf_hub_download
from torch import nn
from torch.nn import functional as F
from transformers import VivitConfig, VivitForVideoClassification

MODEL_ID = "google/vivit-b-16x2-kinetics400"
REVISION = "8a7171a57f79b9aaa58bc8d977c002a0ea0f0d42"
SHA256 = "160c79526e796d6101c4d9d0fe4000e26a6098a4d8e97f4cb8935fa6deb060d0"
LICENSE = f"https://huggingface.co/{MODEL_ID}/blob/{REVISION}/README.md"
CLIP_FRAMES = 16
CLIP_SIZE = 112


def create_model(*, train_backbone: bool, frames: int = CLIP_FRAMES, size: int = CLIP_SIZE):
    if frames < 2 or frames % 2 or size < 16 or size % 16:
        raise ValueError("ViViT-Clips brauchen gerade Framezahl und durch 16 teilbare Kantenlaenge.")
    config_path = hf_hub_download(MODEL_ID, "config.json", revision=REVISION)
    checkpoint = Path(hf_hub_download(MODEL_ID, "pytorch_model.bin", revision=REVISION))
    with checkpoint.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise RuntimeError("Checkpoint-Pruefsumme stimmt nicht.")
    config = VivitConfig.from_json_file(str(config_path))
    model = VivitForVideoClassification(config)
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    model.load_state_dict(state)
    del state

    # ViViT's table contains a 3D tubelet grid, not a square 2D patch grid.
    tube_t, tube_h, tube_w = config.tubelet_size
    grid = (config.num_frames // tube_t, config.image_size // tube_h, config.image_size // tube_w)
    embedding = model.vivit.embeddings
    original = embedding.position_embeddings.detach()
    channels = original.shape[-1]
    spatial = original[:, 1:].transpose(1, 2).reshape(1, channels, *grid)
    spatial = F.interpolate(spatial, size=(frames // tube_t, size // tube_h, size // tube_w),
                            mode="trilinear", align_corners=False)
    embedding.position_embeddings = nn.Parameter(torch.cat((original[:, :1], spatial.flatten(2).transpose(1, 2)), dim=1))
    embedding.patch_embeddings.image_size = size
    embedding.patch_embeddings.num_frames = frames
    embedding.patch_embeddings.num_patches = (frames // tube_t) * (size // tube_h) * (size // tube_w)
    config.image_size, config.num_frames, config.num_labels = size, frames, 4
    model.num_labels = 4
    model.requires_grad_(False)
    model.classifier = nn.Linear(config.hidden_size, 4)
    if train_backbone:
        model.vivit.encoder.layer[-1].requires_grad_(True)
    return model
