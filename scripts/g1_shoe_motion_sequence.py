"""Locate shoe-motion transitions around the existing arm-activity candidates."""

from fractions import Fraction
import math


QUIET_SPEED = 0.15
MOVING_SPEED = 0.30
QUIET_SECONDS = Fraction(1, 10)
MOVING_SECONDS = Fraction(1, 15)
PREFIX_SECONDS = Fraction(2)
RECOVERY_SECONDS = Fraction(3, 2)


def predict_endpoints(speeds, bursts, *, fps: Fraction, throwing_side: str | None) -> dict:
    """Find view-local endpoints using pair speeds indexed by the later frame.

    Each pair stores left and right image speeds in torso lengths per second.
    Missing speeds are None, and frame zero has no preceding pair in this view.
    """
    if fps <= 0:
        raise ValueError("Expected a positive fractional frame rate")
    result = {"start": None, "end": None, "reason_codes": [], "bursts": []}
    if throwing_side not in ("LEFT", "RIGHT"):
        result["reason_codes"].append("throwing_side_unavailable")
        return result
    if not bursts:
        result["reason_codes"].append("no_distinct_arm_activity")
        return result

    # Regardless of the supplied frame-zero row, no pair may cross the view edge.
    pairs = [(None, None), *speeds[1:]]
    quiet = [all(speed is not None and 0 <= speed <= QUIET_SPEED for speed in pair) for pair in pairs]
    back = ("LEFT", "RIGHT").index(throwing_side)
    lead = 1 - back
    lead_moving = [_is_moving(pair[lead]) for pair in pairs]
    back_moving = [_is_moving(pair[back]) for pair in pairs]
    quiet_pairs = math.ceil(fps * QUIET_SECONDS)
    moving_pairs = math.ceil(fps * MOVING_SECONDS)
    prefix_frames = math.floor(fps * PREFIX_SECONDS)
    recovery_frames = math.floor(fps * RECOVERY_SECONDS)

    for burst in bursts:
        first, last = burst["start_frame"], burst["end_frame"]
        if type(first) is not int or type(last) is not int or not 0 <= first <= last < len(speeds):
            raise ValueError("The arm activity interval must stay inside the view")
        prefix_first_frame = max(0, first - prefix_frames)
        # An index references the end of a pair, so the first valid pair ends one
        # frame after the search boundary. Neither transition can use a split pair.
        starts = range(first - moving_pairs, prefix_first_frame + quiet_pairs, -1)
        start = next(
            (index for index in starts
             if all(quiet[index - quiet_pairs:index])
             and all(lead_moving[index:index + moving_pairs])),
            None,
        )
        recovery_first_end = max(last + 1, first + 1 + moving_pairs)
        recovery_last_frame = min(len(speeds) - 1, last + recovery_frames)
        ends = range(recovery_first_end, recovery_last_frame - quiet_pairs + 2)
        end = next(
            (index for index in ends
             if all(back_moving[index - moving_pairs:index])
             and all(quiet[index:index + quiet_pairs])),
            None,
        )
        result["bursts"].append({"start_frame": first, "end_frame": last, "start": start, "end": end})

    complete = [
        burst for burst in result["bursts"]
        if burst["start"] is not None and burst["end"] is not None and burst["start"] < burst["end"]
    ]
    if len(complete) == 1:
        result.update(start=complete[0]["start"], end=complete[0]["end"])
        return result
    if len(complete) > 1:
        result["reason_codes"].append("multiple_complete_activity_candidates")
        return result

    candidates = {
        endpoint: {burst[endpoint] for burst in result["bursts"] if burst[endpoint] is not None}
        for endpoint in ("start", "end")
    }
    unique = {endpoint: next(iter(values)) for endpoint, values in candidates.items() if len(values) == 1}
    if len(unique) == 2:
        # Both candidates remain inspectable above. Returning a pair here would
        # let the completeness scorer join evidence from two different bursts.
        result["reason_codes"].append("endpoint_evidence_from_different_activities")
        return result
    result.update(unique)
    for endpoint, values in candidates.items():
        if not values:
            result["reason_codes"].append(f"missing_{endpoint}_transition")
        if len(values) > 1:
            result["reason_codes"].append(f"ambiguous_{endpoint}_transition")
    return result


def _is_moving(speed):
    return speed is not None and math.isfinite(speed) and speed >= MOVING_SPEED
