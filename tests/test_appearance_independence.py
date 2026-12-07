import unittest

from ocean_sim.config import LABELS


class AppearanceIndependenceTests(unittest.TestCase):
    def test_appearance_parameters_do_not_depend_on_motion_class(self):
        """Appearance seed is class-agnostic; rendering samples it outside the class path."""
        from ocean_sim.rendering.recipe import appearance_parameters
        seed = 914
        outputs = [appearance_parameters(seed, label) for label in LABELS]
        self.assertTrue(all(value == outputs[0] for value in outputs))
        self.assertEqual(appearance_parameters(seed, LABELS[0]), outputs[0])
        self.assertNotEqual(appearance_parameters(seed + 1, LABELS[0]), outputs[0])


if __name__ == '__main__':
    unittest.main()
