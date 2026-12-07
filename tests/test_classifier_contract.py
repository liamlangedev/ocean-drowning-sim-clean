import math
import unittest

from ocean_sim.runtime.classifiers import average_image_scores, ordered_probabilities


class ClassifierContractTests(unittest.TestCase):
    def test_orders_by_label_not_export_position(self):
        actual = ordered_probabilities([
            {"className": "safe", "probability": 0.8},
            {"className": "observe", "probability": 0.2},
        ], ["observe", "safe"])
        self.assertEqual(actual, [0.2, 0.8])

    def test_rejects_nan(self):
        with self.assertRaises(ValueError):
            ordered_probabilities([
                {"className": "safe", "probability": math.nan},
                {"className": "observe", "probability": 0.2},
            ], ["safe", "observe"])

    def test_rejects_duplicate_label(self):
        with self.assertRaises(ValueError):
            ordered_probabilities([
                {"className": "safe", "probability": 0.5},
                {"className": "safe", "probability": 0.5},
            ], ["safe", "observe"])

    def test_averages_only_valid_observed_predictions(self):
        actual = average_image_scores([
            [{"className": "safe", "probability": 0.8}, {"className": "observe", "probability": 0.2}],
            [{"className": "safe", "probability": 0.4}, {"className": "observe", "probability": 0.6}],
        ], ["safe", "observe"])
        self.assertAlmostEqual(actual[0], 0.6)
        self.assertAlmostEqual(actual[1], 0.4)


if __name__ == "__main__":
    unittest.main()
