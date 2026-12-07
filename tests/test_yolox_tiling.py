from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from PIL import Image

from ocean_sim.yolox import TiledPersonDetector
from scripts import assist_run


class TiledPersonDetectorTests(unittest.TestCase):
    def test_assist_cli_accepts_explicit_tile_size(self):
        args = ['assist_run', 'runtime', '--weights', 'model', '--output', 'run.json', '--tile-size', '256']
        with patch.object(sys, 'argv', args), patch.object(assist_run, 'run', return_value=[]) as run:
            assist_run.main()
        run.assert_called_once_with(Path('runtime'), Path('model'), Path('run.json'), threshold=.1, tile_size=256)

    def test_offsets_overlap_matches_and_propagates_threshold(self):
        image = Image.new('RGB', (448, 160))
        calls = []

        def detect(tile, threshold):
            calls.append((tile.size, threshold))
            return ([[218, 48, 242, 84, .7]] if len(calls) == 1
                    else [[26, 48, 50, 84, .8]])

        result = TiledPersonDetector(detect, size=256)(image, .1)
        self.assertEqual(calls, [((256, 160), .1), ((256, 160), .1)])
        self.assertEqual(result, [[218, 48, 242, 84, .8]])

    def test_avoids_redundant_call_when_image_fits_one_tile(self):
        image = Image.new('RGB', (200, 100))
        calls = []

        def detect(tile, threshold):
            calls.append(tile)
            return []

        self.assertEqual(TiledPersonDetector(detect, size=256)(image, .1), [])
        self.assertEqual(calls, [image])

    def test_non_pillow_input_fails_with_a_clear_message(self):
        detector = TiledPersonDetector(lambda *_: self.fail('unexpected detector call'), size=256)
        with self.assertRaisesRegex(TypeError, 'PIL image'):
            detector(object(), .1)

    def test_over_budget_fails_before_detector_calls(self):
        image = Image.new('RGB', (2048, 2048))
        with self.assertRaisesRegex(ValueError, 'tile budget'):
            TiledPersonDetector(lambda *_: self.fail('unexpected detector call'), size=256)(image, .1)
