import unittest

from ocean_sim.rendering.contact import hand_contact


class HandContactTests(unittest.TestCase):
    def test_fast_hand_at_local_surface_creates_contact(self):
        center, strength = hand_contact((1, 2, .23), (.9, 2, .31), .22, .125)
        self.assertEqual(center, (1, 2, .22))
        self.assertGreater(strength, .2)
        self.assertLessEqual(strength, 1)

    def test_same_motion_far_above_or_below_water_has_no_contact(self):
        for z in (-.4, .6):
            self.assertIsNone(hand_contact((1, 2, z), (.9, 2, z+.08), .22, .125))

    def test_stationary_hand_does_not_make_foam(self):
        self.assertIsNone(hand_contact((1, 2, .22), (1, 2, .22), .22, .125))

    def test_no_previous_observation_does_not_make_foam(self):
        self.assertIsNone(hand_contact((1, 2, .22), None, .22, .125))
