import unittest
from fractions import Fraction

from scripts.preflight_g1_action_windows import event_distance, windows


class ActionWindowSamplingTests(unittest.TestCase):
    def test_short_view_never_borrows_outside_frames(self):
        self.assertEqual(windows(31, 59, 30), [])
        self.assertEqual(windows(31, 61, 30), [tuple(range(31, 62, 2))])

    def test_last_full_window_and_fractional_rate(self):
        fps = Fraction(60000, 1001)
        result = windows(43, 334, fps)
        self.assertEqual(result[0][0], 43)
        self.assertEqual(result[-1][-1], 331)
        self.assertEqual(len(result), len(set(result)))
        for w in result:
            self.assertEqual(len(set(w)), 16)
            self.assertLessEqual(43, min(w))
            self.assertLessEqual(max(w), 334)
        self.assertEqual(windows(0, 291, fps), [tuple(f - 43 for f in w) for w in result])

    def test_half_frame_tie_uses_earlier_original_frame(self):
        self.assertEqual(windows(10, 33, Fraction(45, 2))[0][:4], (10, 11, 13, 14))

    def test_distance_to_inclusive_annotation(self):
        self.assertEqual([event_distance(f, (81, 82)) for f in (80, 81, 82, 83)], [1, 0, 0, 1])
