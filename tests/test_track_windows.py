import unittest

from PIL import Image

from ocean_sim.runtime.windows import TrackWindowBuffer


class TrackWindowTests(unittest.TestCase):
    def test_requires_full_consecutive_window_same_camera_and_track(self):
        buffer = TrackWindowBuffer(window_size=2)
        image = Image.new("RGB", (20, 20), (0, 0, 0))
        first = buffer.push(camera="C-M", track_id=4, frame=0, timestamp_s=0.0, image=image,
                            box=[2, 2, 8, 8], image_size=[20, 20])
        self.assertIsNone(first)
        ready = buffer.push(camera="C-M", track_id=4, frame=1, timestamp_s=0.125, image=image,
                            box=[3, 3, 9, 9], image_size=[20, 20])
        self.assertEqual(len(ready.frames), 2)
        self.assertEqual(ready.camera, "C-M")

    def test_gap_starts_new_window_instead_of_repeating_old_frames(self):
        buffer = TrackWindowBuffer(window_size=2)
        image = Image.new("RGB", (20, 20), (0, 0, 0))
        buffer.push(camera="C-M", track_id=4, frame=0, timestamp_s=0.0, image=image,
                    box=[2, 2, 8, 8], image_size=[20, 20])
        result = buffer.push(camera="C-M", track_id=4, frame=2, timestamp_s=0.25, image=image,
                             box=[3, 3, 9, 9], image_size=[20, 20])
        self.assertIsNone(result)

    def test_identity_change_does_not_mix_crops(self):
        buffer = TrackWindowBuffer(window_size=2)
        image = Image.new("RGB", (20, 20), (0, 0, 0))
        buffer.push(camera="C-L", track_id=4, frame=0, timestamp_s=0, image=image,
                    box=[2, 2, 8, 8], image_size=[20, 20])
        result = buffer.push(camera="C-L", track_id=9, frame=1, timestamp_s=.125, image=image,
                             box=[3, 3, 9, 9], image_size=[20, 20])
        self.assertIsNone(result)

    def test_crop_is_clamped_and_rgb(self):
        buffer = TrackWindowBuffer(window_size=1, padding=1.0)
        image = Image.new("RGB", (20, 20), (5, 10, 15))
        result = buffer.push(camera="C-R", track_id=2, frame=0, timestamp_s=0, image=image,
                             box=[0, 0, 5, 5], image_size=[20, 20])
        self.assertEqual(result.frames[0].mode, "RGB")
        self.assertEqual(result.frames[0].getpixel((0, 0)), (5, 10, 15))


if __name__ == "__main__":
    unittest.main()
