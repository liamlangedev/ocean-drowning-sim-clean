import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('kaggle_push', ROOT/'scripts/kaggle_push.py')
assert SPEC and SPEC.loader
push = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(push)
RUN_SPEC = importlib.util.spec_from_file_location('kaggle_runner', ROOT/'scripts/kaggle_runner.py')
assert RUN_SPEC and RUN_SPEC.loader
runner = importlib.util.module_from_spec(RUN_SPEC)
RUN_SPEC.loader.exec_module(runner)


class KaggleQualityTests(unittest.TestCase):
    def test_prepare_is_private_and_never_submits(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)/'prepared'
            bundle = Path(temp)/'bundle'
            bundle.mkdir()
            blend = b'private-self-contained-blend'
            (bundle/'human.blend').write_bytes(blend)
            (bundle/'registry.json').write_text(json.dumps({'schema_version': 1, 'assets': [{
                'id': 'human-v4', 'source': 'local', 'license_id': 'CC0-1.0', 'path': 'human.blend',
                'sha256': hashlib.sha256(blend).hexdigest()}]}))
            real_run = push.subprocess.run
            def forbid_network(command, *args, **kwargs):
                if command and command[0] == 'kaggle':
                    raise AssertionError('Kaggle network mutation')
                return real_run(command, *args, **kwargs)
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, 'w') as zipped:
                for name in ('scripts/kaggle_runner.py', 'configs/render_v4_coastal.json'):
                    zipped.write(ROOT/name, name)
            with (patch.object(push.subprocess, 'run', side_effect=forbid_network),
                  patch.object(push.subprocess, 'check_output', side_effect=['test-commit\n', archive.getvalue()]) as git):
                push.main(['--stage', 'quality', '--slug', 'preview', '--user', 'private-user',
                           '--recipe', 'configs/render_v4_coastal.json', '--asset-bundle', str(bundle),
                           '--prepare', str(output), '--ref', 'test-ref'])
                self.assertEqual(git.call_args_list[0].args[0][-1], 'test-ref^{commit}')
                self.assertEqual(git.call_args_list[1].args[0][-1], 'test-commit')
            meta = json.loads((output/'kernel-metadata.json').read_text())
            self.assertTrue(meta['is_private'])
            self.assertTrue(meta['enable_gpu'])
            self.assertTrue(meta['enable_internet'])
            self.assertEqual(meta['dataset_sources'], [])
            self.assertIn('quality', (output/'kernel.py').read_text())

    def test_mount_preserves_recipe_and_writes_project_relative_asset(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = root/'mounted'
            bundle.mkdir()
            blend = b'private-self-contained-blend'
            (bundle/'human.blend').write_bytes(blend)
            entry = {'id': 'human-v4', 'source': 'local', 'license_id': 'CC0-1.0', 'path': 'human.blend',
                     'sha256': hashlib.sha256(blend).hexdigest()}
            (bundle/'registry.json').write_text(json.dumps({'schema_version': 1, 'assets': [entry]}))
            code = root/'code'
            (code/'configs').mkdir(parents=True)
            path = code/'configs/review.json'
            recipe = {'human_registry': 'outputs/assets/review/registry.json',
                      'human_asset_id': 'human-v4', 'quality_approved': False}
            path.write_text(json.dumps(recipe))
            before = path.read_bytes()
            job = {'recipe': 'configs/review.json', 'asset': push.verify_asset_bundle(bundle)}
            runner.mount_quality_asset(code, bundle, job)
            self.assertEqual(path.read_bytes(), before)
            registry = json.loads((code/recipe['human_registry']).read_text())
            self.assertEqual((code/registry['assets'][0]['path']).read_bytes(), blend)

    def test_quality_stage_passes_render_args_through_real_python_subprocess(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/'src/ocean_sim'
            source.mkdir(parents=True)
            (source/'__init__.py').touch()
            (source/'config.py').write_text(
                'def load(path):\n'
                '    assert path == "configs/scene_defaults.json"\n'
                '    return {}\n', encoding='utf-8')
            (source/'episode.py').write_text(
                'import os\n'
                'from pathlib import Path\n'
                'def render(config, dest, **kwargs):\n'
                '    assert os.environ["OCEAN_CYCLES_DEVICE"] == "gpu"\n'
                '    assert config == {"width": 640, "height": 360, "frames": 2}\n'
                '    assert kwargs == {"blender": "blender test", "recipe": "configs/review.json",\n'
                '                      "samples": 4, "media_profile": "water-frames", "timeout_s": 240}\n'
                '    assert Path(dest) == Path.cwd()/"quality-preview/episode"\n'
                '    Path(dest).mkdir(parents=True)\n'
                '    return {"cycles_device": "CUDA"}, None\n', encoding='utf-8')
            (root/'scripts').mkdir()
            (root/'scripts/render_quality.py').write_text(
                'import sys\n'
                'from pathlib import Path\n'
                'review, option, episode = sys.argv[1:]\n'
                'assert option == "--existing" and Path(episode).is_dir()\n'
                'assert Path(review) == Path(episode).with_name("review")\n'
                'Path(review).mkdir()\n', encoding='utf-8')
            job = {'recipe': 'configs/review.json', 'width': 640, 'frames': 2, 'samples': 4}
            with (patch.object(runner, 'CODE', root), patch.object(runner, 'OUT', root),
                  patch.object(runner, 'note'), patch.object(runner, 'mount_quality_asset')):
                runner.quality_stage('blender test', job)
            self.assertTrue((root/'quality-preview/review').is_dir())

    def test_asset_bundle_requires_registry_and_hash_verified_blend(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            blend = b'private-self-contained-blend'
            (root/'human.blend').write_bytes(blend)
            entry = {'id': 'human-v4', 'source': 'local', 'license_id': 'CC0-1.0',
                     'path': 'human.blend', 'sha256': hashlib.sha256(blend).hexdigest()}
            (root/'registry.json').write_text(json.dumps({'schema_version': 1, 'assets': [entry]}))
            result = push.verify_asset_bundle(root)
            self.assertEqual(result['asset_sha256'], entry['sha256'])
            (root/'human.blend').write_bytes(b'tampered')
            with self.assertRaises(ValueError):
                push.verify_asset_bundle(root)

    def test_recipe_must_be_project_relative_and_limits_are_bounded(self):
        self.assertEqual(push.validate_quality_options('configs/render_v4_coastal.json', 12, 8, 1280),
                         'configs/render_v4_coastal.json')
        for recipe, frames, samples, width in (('../outside.json', 12, 8, 1280),
                                               ('configs/render_v4_coastal.json', 13, 8, 1280),
                                               ('configs/render_v4_coastal.json', 12, 9, 1280),
                                               ('configs/render_v4_coastal.json', 12, 8, 1920)):
            with self.assertRaises(ValueError):
                push.validate_quality_options(recipe, frames, samples, width)


    def test_asset_bundle_rejects_external_textures(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            blend = b'blend'
            (root/'human.blend').write_bytes(blend)
            entry = {'id': 'human-v4', 'source': 'local', 'license_id': 'CC0-1.0',
                     'path': 'human.blend', 'sha256': hashlib.sha256(blend).hexdigest(),
                     'external_textures': ['texture.png']}
            (root/'registry.json').write_text(json.dumps({'schema_version': 1, 'assets': [entry]}))
            with self.assertRaises(ValueError):
                push.verify_asset_bundle(root)

    def test_remote_dataset_metadata_must_match_and_be_private(self):
        metadata = {'info': {'datasetSlug': 'seewacht-synthetic-preview-inputs',
                            'ownerUser': 'hennoknut', 'isPrivate': True}}
        with patch.object(push, '_read_kaggle_dataset_metadata', return_value=metadata) as read:
            push.verify_private_dataset('hennoknut/seewacht-synthetic-preview-inputs')
        read.assert_called_once_with('hennoknut/seewacht-synthetic-preview-inputs')

    def test_metadata_cli_reads_real_kaggle_metadata_file(self):
        with tempfile.TemporaryDirectory() as temp:
            def write_metadata(command, **kwargs):
                output = Path(command[command.index('-p') + 1])
                (output/'dataset-metadata.json').write_text(json.dumps({'info': {
                    'datasetSlug': 'seewacht-synthetic-preview-inputs',
                    'ownerUser': 'hennoknut', 'isPrivate': True}}))
            with patch.object(push.subprocess, 'run', side_effect=write_metadata) as run:
                push.verify_private_dataset('hennoknut/seewacht-synthetic-preview-inputs')
            command = run.call_args.args[0]
            self.assertEqual(command[:3], ['kaggle', 'datasets', 'metadata'])
            self.assertEqual(command[3], 'hennoknut/seewacht-synthetic-preview-inputs')
            self.assertEqual(run.call_args.kwargs['timeout'], 60)
            self.assertTrue(run.call_args.kwargs['check'])

    def test_remote_dataset_verification_fails_closed(self):
        invalid = (
            {'info': {'datasetSlug': 'seewacht-synthetic-preview-inputs', 'ownerUser': 'hennoknut', 'isPrivate': False}},
            {'info': {'datasetSlug': 'other', 'ownerUser': 'hennoknut', 'isPrivate': True}},
            {'info': {'datasetSlug': 'seewacht-synthetic-preview-inputs', 'ownerUser': 'other', 'isPrivate': True}},
            {'info': {'datasetSlug': 'seewacht-synthetic-preview-inputs', 'ownerUser': {'userName': 'hennoknut'}, 'isPrivate': True}},
            {'info': {'datasetSlug': 'seewacht-synthetic-preview-inputs', 'ownerUser': 'hennoknut'}},
            {},
        )
        for metadata in invalid:
            with self.subTest(metadata=metadata), patch.object(push, '_read_kaggle_dataset_metadata', return_value=metadata):
                with self.assertRaises(ValueError):
                    push.verify_private_dataset('hennoknut/seewacht-synthetic-preview-inputs')

    def test_metadata_cli_error_or_timeout_fails_closed(self):
        import subprocess
        for error in (subprocess.CalledProcessError(1, ['kaggle']), subprocess.TimeoutExpired(['kaggle'], 60), OSError('missing CLI')):
            with self.subTest(error=error), patch.object(push.subprocess, 'run', side_effect=error):
                with self.assertRaises(ValueError):
                    push._read_kaggle_dataset_metadata('hennoknut/seewacht-synthetic-preview-inputs')

    def test_submission_checks_metadata_before_kernel_push(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = root/'bundle'
            bundle.mkdir()
            blend = b'private-self-contained-blend'
            (bundle/'human.blend').write_bytes(blend)
            (bundle/'registry.json').write_text(json.dumps({'schema_version': 1, 'assets': [{
                'id': 'human-v4', 'source': 'local', 'license_id': 'CC0-1.0', 'path': 'human.blend',
                'sha256': hashlib.sha256(blend).hexdigest()}]}))
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, 'w') as zipped:
                for name in ('scripts/kaggle_runner.py', 'configs/render_v4_coastal.json'):
                    zipped.write(ROOT/name, name)
            calls = []
            def run(command, **kwargs):
                calls.append(command)
                if command[:3] == ['kaggle', 'datasets', 'metadata']:
                    output = Path(command[command.index('-p') + 1])
                    (output/'dataset-metadata.json').write_text(json.dumps({'info': {
                        'datasetSlug': 'seewacht-synthetic-preview-inputs',
                        'ownerUser': 'hennoknut', 'isPrivate': False}}))
            with (patch.object(push.subprocess, 'run', side_effect=run),
                  patch.object(push.subprocess, 'check_output', side_effect=['test-commit\n', archive.getvalue()])):
                with self.assertRaises(SystemExit):
                    push.main(['--stage', 'quality', '--slug', 'preview', '--user', 'private-user',
                               '--recipe', 'configs/render_v4_coastal.json', '--asset-bundle', str(bundle),
                               '--asset-dataset', 'hennoknut/seewacht-synthetic-preview-inputs'])
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][:3], ['kaggle', 'datasets', 'metadata'])

    def test_quality_job_requires_private_mounted_asset_dataset(self):
        with patch.object(push.subprocess, 'run', side_effect=AssertionError('should validate first')):
            with self.assertRaises(SystemExit):
                push.main(['--stage', 'quality', '--slug', 'preview', '--user', 'u',
                           '--recipe', 'configs/render_v4_coastal.json', '--prepare', '/tmp/nope'])


if __name__ == '__main__':
    unittest.main()
