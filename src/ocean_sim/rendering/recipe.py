"""Versioned V4 render recipe, deliberately separate from Scene-v1 config."""

import hashlib
import json
import math
import random
from pathlib import Path

from ocean_sim.rendering.assets import artifact, load_registry, sha256

_KEYS = {'schema_version', 'asset_version', 'human_asset_id', 'human_registry',
         'motion_library', 'water_profile', 'label_visibility', 'quality_approved', 'budgets'}
_OPTIONAL = {'foam_enabled', 'material_profile'}
_BUDGETS = {'max_cameras', 'max_frames', 'max_samples'}
_MOTIONS = {'crawl', 'treading', 'irregular', 'floating'}


def check_budget(recipe, config, samples):
    limits = recipe['budgets']
    if (limits['max_cameras'] < 3 or config['frames'] > limits['max_frames']
            or type(samples) is not int or not 1 <= samples <= limits['max_samples']
            or config['width']*config['height'] > 1280*720 or len(config['actors']) > 4):
        raise ValueError('V4 quality preview exceeds camera, frame, sample, image or actor budget')
    if recipe['water_profile'] not in ('coastal-v4', 'coastal-v4-contact') or recipe['label_visibility'] != 'sampled-surface-v1':
        raise ValueError('Unsupported V4 water/visibility profile')


def appearance_parameters(seed, motion_class=None):
    """Return class-independent synthetic appearance parameters from a stable seed."""
    if type(seed) is not int or seed < 0:
        raise ValueError('appearance seed must be a non-negative integer')
    rng = random.Random(seed)
    return {'body_scale': tuple(round(rng.uniform(0.94, 1.06), 6) for _ in range(3)),
            'skin_tone': round(rng.uniform(0.25, 0.8), 6),
            'clothing_tone': round(rng.uniform(0.05, 0.95), 6)}


def _relative(root, value, label, *, directory=False):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError(f'{label} must be a relative path')
    base = Path(root).resolve()
    path = (base / value).resolve()
    if not path.is_relative_to(base):
        raise ValueError(f'{label} escapes the recipe root')
    try:
        if directory:
            if not path.is_dir():
                raise ValueError(f'{label} must be a directory')
            return path
        return artifact(base, value)
    except (OSError, ValueError) as exc:
        raise ValueError(f'invalid {label}: {value}') from exc


def validate_recipe(root, recipe):
    if not isinstance(recipe, dict) or not _KEYS <= set(recipe) <= _KEYS | _OPTIONAL:
        raise ValueError(f'recipe requires {sorted(_KEYS)}; optional: {sorted(_OPTIONAL)}')
    if recipe['schema_version'] != 1 or type(recipe['schema_version']) is not int:
        raise ValueError('schema_version must be 1')
    for key in ('asset_version', 'human_asset_id', 'water_profile', 'label_visibility'):
        if not isinstance(recipe[key], str) or not recipe[key].strip():
            raise ValueError(f'{key} must be non-empty')
    if type(recipe['quality_approved']) is not bool:
        raise ValueError('quality_approved must be boolean')
    if 'foam_enabled' in recipe and type(recipe['foam_enabled']) is not bool:
        raise ValueError('foam_enabled must be boolean')
    if recipe.get('material_profile', 'procedural-v1') not in ('procedural-v1', 'mpfb-uv-swimwear-v1'):
        raise ValueError('Unsupported material_profile')
    registry_path = _relative(root, recipe['human_registry'], 'human_registry')
    registry = load_registry(Path(root), str(registry_path.relative_to(Path(root).resolve())))
    matches = [item for item in registry['assets'] if item['id'] == recipe['human_asset_id']]
    if len(matches) != 1:
        raise ValueError(f'verified human asset required: {recipe["human_asset_id"]}')
    motion_dir = _relative(root, recipe['motion_library'], 'motion_library', directory=True)
    for name in _MOTIONS:
        _relative(root, f'{recipe["motion_library"]}/{name}.json', f'{name} motion profile')
    budgets = recipe['budgets']
    if not isinstance(budgets, dict) or set(budgets) != _BUDGETS:
        raise ValueError(f'budgets require exactly: {sorted(_BUDGETS)}')
    limits = {'max_cameras': (1, 3), 'max_frames': (1, 32), 'max_samples': (1, 8)}
    for key, (lo, hi) in limits.items():
        value = budgets[key]
        if type(value) is not int or not lo <= value <= hi:
            raise ValueError(f'{key} must be an integer in [{lo}, {hi}]')
    return recipe


def load_recipe(path, root=None):
    """Load JSON recipe from path and validate its registry, motions, and budgets."""
    path = Path(path).resolve()
    project_root = Path(root).resolve() if root is not None else path.parent.parent
    try:
        recipe = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f'cannot load render recipe: {path}') from exc
    return validate_recipe(project_root, recipe)


def resolve_recipe(path_or_recipe, root=None):
    """Resolve a validated recipe into paths and content provenance for adapters."""
    if isinstance(path_or_recipe, (str, Path)):
        recipe_path = Path(path_or_recipe).resolve()
        project_root = Path(root).resolve() if root is not None else recipe_path.parent.parent
        recipe = load_recipe(recipe_path, project_root)
    else:
        if root is None:
            raise ValueError('root is required when resolving an in-memory recipe')
        project_root = Path(root).resolve()
        recipe = validate_recipe(project_root, path_or_recipe)
    registry_path = _relative(project_root, recipe['human_registry'], 'human_registry')
    registry = load_registry(project_root, str(registry_path.relative_to(project_root)))
    asset = next(item for item in registry['assets'] if item['id'] == recipe['human_asset_id'])
    asset_path = _relative(project_root, asset['path'], 'asset path')
    motions = {name: _relative(project_root, f'{recipe["motion_library"]}/{name}.json', f'{name} motion profile')
               for name in sorted(_MOTIONS)}
    return {'root': project_root, 'recipe': recipe, 'asset': asset_path,
            'registry': registry_path, 'motions': motions,
            'asset_sha256': asset['sha256'], 'motion_sha256': {name: sha256(path) for name, path in motions.items()},
            'fingerprint': recipe_fingerprint(project_root, recipe)}


def recipe_fingerprint(root, recipe):
    validate_recipe(root, recipe)
    registry_path = _relative(root, recipe['human_registry'], 'human_registry')
    registry = load_registry(Path(root), str(registry_path.relative_to(Path(root).resolve())))
    asset = next(item for item in registry['assets'] if item['id'] == recipe['human_asset_id'])
    motions = {}
    for name in sorted(_MOTIONS):
        path = _relative(root, f'{recipe["motion_library"]}/{name}.json', f'{name} motion profile')
        motions[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    payload = {'recipe': recipe, 'asset_sha256': asset['sha256'], 'motion_sha256': motions}
    canonical = json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return hashlib.sha256(canonical).hexdigest()


def validate_approval(approval, expected_fingerprint):
    keys = {'schema_version', 'recipe_sha256', 'approved_by', 'approved_at'}
    if not isinstance(approval, dict) or set(approval) != keys or approval['schema_version'] != 1:
        raise ValueError('approval requires schema_version, recipe_sha256, approved_by, approved_at')
    if not isinstance(expected_fingerprint, str) or len(expected_fingerprint) != 64:
        raise ValueError('expected recipe fingerprint must be SHA-256')
    digest = approval['recipe_sha256']
    if digest != expected_fingerprint:
        raise ValueError('approval does not bind the current recipe fingerprint')
    for field in ('approved_by', 'approved_at'):
        if not isinstance(approval[field], str) or not approval[field].strip():
            raise ValueError(f'{field} must be non-empty')
    return True
