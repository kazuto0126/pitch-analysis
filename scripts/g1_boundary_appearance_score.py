"""Score the frozen G1 appearance trial without reading video or model features."""

from fractions import Fraction


TOLERANCE_SECONDS = Fraction(3, 20)
SIDES = ("RIGHT", "LEFT")
VIEWS = ("complete", "head_cut", "tail_cut")
ENDPOINTS = ("start", "end")
EXPECTED_BY_SIDE = {"RIGHT": 7, "LEFT": 2}
RETAINED_MINIMUM = {"RIGHT": 5, "LEFT": 2}
RETAINED_ENDPOINTS = {"head_cut": "end", "tail_cut": "start"}


def _interval(values):
    first, last = values
    if type(first) is not int or type(last) is not int or not 0 <= first <= last:
        raise ValueError("Expected a nonnegative inclusive frame interval")
    return first, last


def _score_endpoint(local, view, event, fps):
    first, last = view
    low, high = event
    present = first <= low <= high <= last
    if local is None:
        return {"local_frame": None, "source_frame": None, "event_in_view": present,
                "matched": False, "signed_error_frames": None, "signed_error_seconds": None,
                "status": "missed" if present else "event_absent"}
    if type(local) is not int or not 0 <= local <= last - first:
        raise ValueError("A prediction must be a view-local frame or None")

    original = first + local
    delta = original - min(max(original, low), high)
    seconds = Fraction(delta, 1) / fps
    matched = present and abs(seconds) <= TOLERANCE_SECONDS
    status = "matched" if matched else ("mislocalized" if present else "predicted_absent_event")
    return {"local_frame": local, "source_frame": original, "event_in_view": present,
            "matched": matched, "signed_error_frames": delta, "signed_error_seconds": float(seconds),
            "status": status}


def evaluate(cases, predictions):
    """Evaluate view-local endpoint predictions against held-out source-frame labels.

    The returned gates cover classification and localization only. Resource caps
    are measured by the runner and must also pass before the trial can pass.
    """
    if set(cases) != set(predictions):
        raise ValueError("Expected predictions for every fixed source")

    complete = {side: {"matched": 0, "total": 0} for side in SIDES}
    retained = {view: {side: {"matched": 0, "total": 0} for side in SIDES} for view in RETAINED_ENDPOINTS}
    false_complete = {"count": 0, "total": 0}
    views = []

    for source, case in cases.items():
        side = case["side"]
        fps = Fraction(case["fps"])
        if side not in SIDES or fps <= 0:
            raise ValueError("Expected LEFT or RIGHT and a positive native frame rate")
        if set(case["views"]) != set(VIEWS) or set(predictions[source]) != set(VIEWS):
            raise ValueError("Expected complete, head-cut and tail-cut views for each source")
        events = {event: _interval(case["events"][event]) for event in ENDPOINTS}
        full_first, full_last = _interval(case["views"]["complete"])
        if not full_first <= events["start"][0] <= events["start"][1] < events["end"][0] <= events["end"][1] <= full_last:
            raise ValueError("Both ordered event intervals must be present in the complete view")

        for view in VIEWS:
            interval = _interval(case["views"][view])
            if not full_first <= interval[0] <= interval[1] <= full_last:
                raise ValueError("A view must be contained within its complete source interval")
            prediction = predictions[source][view]
            endpoints = {name: _score_endpoint(prediction[name], interval, events[name], fps) for name in ENDPOINTS}
            start, end = (endpoints[name]["local_frame"] for name in ENDPOINTS)
            accepted = start is not None and end is not None and start < end
            row = {"source": source, "side": side, "view": view, "source_interval": list(interval),
                   "endpoints": endpoints, "accepted_complete": accepted}
            if view == "complete":
                matched = accepted and all(endpoint["matched"] for endpoint in endpoints.values())
                bucket = complete[side]
                row["complete_correct"] = matched
            else:
                keep = RETAINED_ENDPOINTS[view]
                remove = "start" if keep == "end" else "end"
                removed_start, removed_end = events[remove]
                removed_overlaps = interval[0] <= removed_end and removed_start <= interval[1]
                if not endpoints[keep]["event_in_view"] or removed_overlaps:
                    raise ValueError("A cut view must retain the target endpoint and omit the other endpoint")
                false_complete["count"] += int(accepted)
                false_complete["total"] += 1
                matched = endpoints[keep]["matched"] and not accepted
                bucket = retained[view][side]
                row.update(retained_endpoint=keep, retained_correct=matched, false_complete=accepted)
            bucket["total"] += 1
            bucket["matched"] += int(matched)
            views.append(row)

    gates = {f"complete_{side.lower()}": complete[side]["matched"] == complete[side]["total"] == EXPECTED_BY_SIDE[side]
             for side in SIDES}
    for view, counts in retained.items():
        for side, bucket in counts.items():
            gates[f"{view}_{side.lower()}"] = (bucket["total"] == EXPECTED_BY_SIDE[side]
                                              and bucket["matched"] >= RETAINED_MINIMUM[side])
    gates["no_false_complete"] = false_complete == {"count": 0, "total": 18}
    return {"passed": all(gates.values()), "gates": gates, "complete": complete,
            "retained": retained, "false_complete": false_complete, "views": views}
