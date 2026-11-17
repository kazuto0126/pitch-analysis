from fractions import Fraction
import unittest

from scripts.g1_shoe_motion_sequence import predict_endpoints


QUIET = (0.15, 0.15)
LEAD_MOVING = (0.30, None)
REAR_MOVING = (None, 0.30)


def _bursts(*intervals):
    return [{"start_frame": start, "end_frame": end} for start, end in intervals]


def _episode(speeds, *, start, end):
    speeds[start - 3:start] = [QUIET] * 3
    speeds[start:start + 2] = [LEAD_MOVING] * 2
    speeds[end - 2:end] = [REAR_MOVING] * 2
    speeds[end:end + 3] = [QUIET] * 3


class ShoeSequenceTests(unittest.TestCase):
    def setUp(self):
        self.fps = Fraction(30)
        self.speeds = [(None, None)] * 135
        _episode(self.speeds, start=10, end=21)

    def predict(self, speeds, bursts, side="RIGHT"):
        return predict_endpoints(speeds, bursts, fps=self.fps, throwing_side=side)

    def assert_endpoints(self, predicted, start, end):
        self.assertEqual((predicted["start"], predicted["end"]), (start, end))

    def test_both_sides_and_exact_velocity_limits(self):
        self.assert_endpoints(self.predict(self.speeds, _bursts((15, 20))), 10, 21)
        mirrored = [(right, left) for left, right in self.speeds]
        self.assert_endpoints(self.predict(mirrored, _bursts((15, 20)), "LEFT"), 10, 21)

    def test_takes_last_setup_and_first_recovery(self):
        _episode(self.speeds, start=17, end=31)
        self.speeds[34:36] = [REAR_MOVING] * 2
        self.speeds[36:39] = [QUIET] * 3
        self.assert_endpoints(self.predict(self.speeds, _bursts((24, 30))), 17, 31)

    def test_missing_or_inconclusive_speed_breaks_motion_run(self):
        for broken in ((None, 0), (0.21, 0), (float("inf"), 0)):
            with self.subTest(broken=broken):
                self.speeds[11] = broken
                result = self.predict(self.speeds, _bursts((15, 20)))
                self.assert_endpoints(result, None, 21)
                self.assertEqual(result["reason_codes"], ["missing_start_transition"])

    def test_cuts_exclude_crossing_pair_and_incomplete_recovery(self):
        head = self.predict(self.speeds[7:], _bursts((8, 13)))
        self.assert_endpoints(head, None, 14)
        tail = self.predict(self.speeds[:23], _bursts((15, 20)))
        self.assert_endpoints(tail, 10, None)

    def test_prefix_and_recovery_searches_stay_within_fixed_ranges(self):
        self.fps = Fraction(29)
        earlier = [(None, None)] * 160
        _episode(earlier, start=62, end=138)
        # Burst starts at 118. Its first allowed pair ends at 61, so the
        # three quiet pairs at 59, 60 and 61 include out-of-window frames.
        self.assert_endpoints(self.predict(earlier, _bursts((118, 124))), None, 138)

        later = [(None, None)] * 70
        _episode(later, start=10, end=61)
        self.assert_endpoints(self.predict(later, _bursts((15, 20))), 10, 61)
        later[59:64] = [(None, None)] * 5
        _episode(later, start=10, end=62)
        self.assert_endpoints(self.predict(later, _bursts((15, 20))), 10, None)

    def test_additional_arm_activity_needs_its_own_shoe_transitions(self):
        predicted = self.predict(self.speeds, _bursts((15, 20), (32, 35)))
        self.assert_endpoints(predicted, 10, 21)
        self.assertIsNone(predicted["bursts"][1]["end"])

    def test_multiple_complete_candidates_are_ambiguous(self):
        _episode(self.speeds, start=87, end=103)
        predicted = self.predict(self.speeds, _bursts((15, 20), (93, 102)))
        self.assert_endpoints(predicted, None, None)
        self.assertEqual(predicted["reason_codes"], ["multiple_complete_activity_candidates"])

    def test_two_partial_bursts_cannot_synthesize_a_complete_candidate(self):
        self.speeds[19:24] = [(None, None)] * 5
        self.speeds[103:105] = [REAR_MOVING] * 2
        self.speeds[105:108] = [QUIET] * 3
        predicted = self.predict(self.speeds, _bursts((15, 20), (100, 104)))
        self.assert_endpoints(predicted, None, None)
        self.assertEqual(predicted["bursts"][0]["start"], 10)
        self.assertEqual(predicted["bursts"][1]["end"], 105)
        self.assertEqual(predicted["reason_codes"], ["endpoint_evidence_from_different_activities"])

    def test_missing_side_and_activity_return_unknown(self):
        no_side = self.predict(self.speeds, _bursts((15, 20)), None)
        self.assert_endpoints(no_side, None, None)
        self.assertEqual(no_side["reason_codes"], ["throwing_side_unavailable"])
        no_burst = self.predict(self.speeds, [])
        self.assert_endpoints(no_burst, None, None)
        self.assertEqual(no_burst["reason_codes"], ["no_distinct_arm_activity"])
