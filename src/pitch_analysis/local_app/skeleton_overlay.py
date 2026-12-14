"""Display-only ghost skeleton: the template's pose drawn over the user's own video.

For each aligned pair, the template frame is moved so its hip centre sits on the
query hip centre and scaled by the ratio of torso lengths (hip centre to
shoulder centre) -- the same position/size normalisation the comparison uses.
Nothing here enters distances; camera angles still differ between clips.
"""

import math

from .angle_evidence import _coordinates, _frames_by_index, _torso

JOINTS = ("LEFT_SHOULDER", "RIGHT_SHOULDER", "LEFT_ELBOW", "RIGHT_ELBOW", "LEFT_WRIST", "RIGHT_WRIST",
          "LEFT_HIP", "RIGHT_HIP", "LEFT_KNEE", "RIGHT_KNEE", "LEFT_ANKLE", "RIGHT_ANKLE")
BONES = (("LEFT_SHOULDER", "RIGHT_SHOULDER"), ("LEFT_SHOULDER", "LEFT_ELBOW"), ("LEFT_ELBOW", "LEFT_WRIST"),
         ("RIGHT_SHOULDER", "RIGHT_ELBOW"), ("RIGHT_ELBOW", "RIGHT_WRIST"), ("LEFT_SHOULDER", "LEFT_HIP"),
         ("RIGHT_SHOULDER", "RIGHT_HIP"), ("LEFT_HIP", "RIGHT_HIP"), ("LEFT_HIP", "LEFT_KNEE"),
         ("LEFT_KNEE", "LEFT_ANKLE"), ("RIGHT_HIP", "RIGHT_KNEE"), ("RIGHT_KNEE", "RIGHT_ANKLE"))


def _points(frame):
    found = {}
    for name in JOINTS:
        coordinates, _ = _coordinates(frame, [name])
        if coordinates is not None:
            found[name] = coordinates[0]
    return found


def _ghost(query_frame, reference_frame):
    query_torso, _ = _torso(query_frame)
    reference_torso, _ = _torso(reference_frame)
    if query_torso is None or reference_torso is None:
        return None
    (qhx, qhy), (qsx, qsy) = query_torso
    (rhx, rhy), (rsx, rsy) = reference_torso
    scale = math.hypot(qsx - qhx, qsy - qhy) / math.hypot(rsx - rhx, rsy - rhy)
    return {name: [round(qhx + (x - rhx) * scale, 1), round(qhy + (y - rhy) * scale, 1)]
            for name, (x, y) in _points(reference_frame).items()}


def build_skeleton_overlay(query_frames, reference_frames, frame_pairs):
    query, reference = _frames_by_index(query_frames), _frames_by_index(reference_frames)
    pairs = []
    for q, r in frame_pairs:
        query_frame, reference_frame = query.get(q), reference.get(r)
        pairs.append({
            "query_frame": q, "reference_frame": r,
            "query": {name: [round(x, 1), round(y, 1)] for name, (x, y) in _points(query_frame).items()},
            "template": _ghost(query_frame, reference_frame) if query_frame and reference_frame else None,
        })
    return {"schema_version": "skeleton-overlay-v1", "used_in_distance": False,
            "coordinate_space": "query_image_pixels_xy", "bones": [list(bone) for bone in BONES], "pairs": pairs}
