"""Provenance checks for local render assets; never downloads or guesses licenses."""

import hashlib
import json
from pathlib import Path

def artifact(root, relative):
    """Resolve beneath the repository, including when called in Blender's Python."""
    root = Path(root).resolve()
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError('artifact path must be relative')
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file() or not path.stat().st_size:
        raise ValueError(f'unsafe, missing or empty artifact: {relative}')
    return path


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def validate_asset(root, entry):
    """Validate one registry entry and return its safe, verified local path."""
    if not isinstance(entry, dict):
        raise ValueError('asset entry must be an object')
    required = {'id', 'source', 'license_id', 'path', 'sha256'}
    if set(entry) != required:
        raise ValueError('asset entry requires exactly id, source, license_id, path, sha256')
    for key in ('id', 'source', 'license_id'):
        if not isinstance(entry[key], str) or not entry[key].strip():
            raise ValueError(f'asset {key} must be non-empty')
    rel = entry['path']
    if not isinstance(rel, str) or not rel or Path(rel).is_absolute():
        raise ValueError('asset path must be relative')
    root = Path(root).resolve()
    try:
        path = artifact(root, rel)
    except (OSError, ValueError) as exc:
        raise ValueError(f'invalid asset path: {rel}') from exc
    digest = entry['sha256']
    if (not isinstance(digest, str) or len(digest) != 64 or
            any(c not in '0123456789abcdef' for c in digest)):
        raise ValueError('asset sha256 must be lowercase hexadecimal SHA-256')
    if sha256(path) != digest:
        raise ValueError(f'asset hash mismatch: {rel}')
    return path


def load_registry(root, relative='assets/registry.json'):
    """Load and validate a registry; empty registries are valid, fabricated entries are not."""
    path = artifact(Path(root), relative)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f'invalid asset registry: {path}') from exc
    if not isinstance(data, dict) or set(data) != {'schema_version', 'assets'} or data['schema_version'] != 1:
        raise ValueError('registry must have schema_version 1 and assets')
    if not isinstance(data['assets'], list):
        raise ValueError('registry assets must be a list')
    seen = set()
    for entry in data['assets']:
        validate_asset(Path(root), entry)
        if entry['id'] in seen:
            raise ValueError(f'duplicate asset id: {entry["id"]}')
        seen.add(entry['id'])
    return data
