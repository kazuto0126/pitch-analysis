"""Run the frozen G1 image-based boundary experiment once."""

from __future__ import annotations

import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from pitch_analysis.native_pose_io import read_json, reference, sha256, write_json
from scripts.run_g1_ball_flight_trial import (
    ROOT, PHASE, VISUAL, LEFT, anchors, bound, fixed_json, source_from_query, view_frames,
)


OUT = ROOT / "analysis_results/g1_boundary_appearance_trial_20261117_01"
PLAN = ROOT / "docs/g1_boundary_appearance_plan_20261115.md"
FOLDS = (('ohtani', 'yamamoto'), ('yamamoto', 'ohtani'), ('right', 'left'))
RIGHT = {'yamamoto': ('pitch_002', 'pitch_004'),
         'ohtani': tuple(f'supplement_{index:03}' for index in range(1, 6))}
LEFT_GT = {'R04': 'f172fc329aed43197335f6fafb442b9b7caad736d044a1899c88006ce5023155',
           'R10': '0f23b57c47b09e417f74392a192a013ddb5574cc3bb2c640197dc76d43b592b5'}


def annotated_range(label):
    if label['status'] != 'annotated':
        raise ValueError('Both manual endpoint intervals must be present')
    span = label.get('frame_range')
    if span is not None:
        return [span['start_frame'], span['end_frame']]
    return [label['frame_index'], label['frame_index']]


def assemble_cases():
    phase = fixed_json(PHASE, '887ba02aeaac4f3217f1b8c78f21c8ae60b78d0a83966370f442a700a6fc6ee2')
    visual = fixed_json(VISUAL, '224854a47a20f5f20280cd1ba23af2d85b77e76d71efec6e2b3b47c602838586')
    clips = {clip['pitch_id']: clip for clip in phase['clips']}
    cuts = {row['pitch_id']: row for row in phase['event_derived_crops']}
    archived = {row['id']: row for row in visual['views']}
    cases = {}
    for group, names in RIGHT.items():
        for name in names:
            clip = clips[name]
            cases[name] = dict(group=group, side='RIGHT', fps=clip['fps_fraction'], frame_count=clip['frame_count'],
                               video=clip['source_video_ref'], pose=clip['native_keypoints_ref'],
                               ground_truth=clip['ground_truth_ref'],
                               views={'complete': [0, clip['frame_count'] - 1],
                                      'head_cut': cuts[name]['missing_preparation'],
                                      'tail_cut': cuts[name]['missing_follow_through']})
    for name, details in LEFT.items():
        query = source_from_query(ROOT / details['query'])
        views = {label: [archived[view]['first'], archived[view]['last']]
                 for label, view in zip(('complete', 'head_cut', 'tail_cut'), details['views'], strict=True)}
        if archived[name]['review_video_ref']['sha256'] != query['video']['sha256']:
            raise ValueError(f'{name} no longer matches the reviewed original')
        cases[name] = dict(**query, group='left', side='LEFT', fps=details['fps'], views=views,
                           ground_truth={'path': f'annotations/completeness_reviews/HSU_20261112/{name}/ground_truth.json',
                                         'sha256': LEFT_GT[name]})
    original_count = sum(c['frame_count'] for c in cases.values())
    logical_count = sum(hi - lo + 1 for c in cases.values() for lo, hi in c['views'].values())
    if (len(cases), original_count, logical_count) != (9, 2263, 5155):
        raise ValueError('Case list differs from the frozen development cohort')
    for name, case in cases.items():
        gt = read_json(bound(case['ground_truth']))
        labels = gt['labels']['events']
        if (gt['source_video']['sha256'] != case['video']['sha256']
                or gt['source_video']['total_frames'] != case['frame_count']
                or list(case['views']['complete']) != [0, case['frame_count'] - 1]):
            raise ValueError(f'Frame binding differs for {name}')
        case['events'] = {key: annotated_range(labels[event]) for key, event in
                          [('start', 'preparation_start'), ('end', 'follow_through_end')]}
        if any(not 0 <= lo <= hi < case['frame_count'] for lo, hi in case['views'].values()):
            raise ValueError(f'Invalid clip span for {name}')
    return cases


def freeze():
    if OUT.exists():
        raise FileExistsError(OUT)
    cases = assemble_cases()
    for case in cases.values():
        bound(case['video'])
        if len(anchors(bound(case['pose']), case['video']['sha256'])) != case['frame_count']:
            raise ValueError('Saved pose frame count changed')
    scripts = ['run_g1_boundary_appearance_trial.py', 'g1_boundary_appearance.py',
               'g1_boundary_appearance_score.py', 'run_g1_ball_flight_trial.py',
               'g1_ball_flight_watchdog.py', 'directml_full_clip_watchdog.py']
    with TemporaryDirectory(dir=OUT.parent, prefix='.boundary_appearance_') as temp:
        stage = Path(temp)
        write_json(stage / 'cases.json', cases)
        shutil.copyfile(PLAN, stage / 'plan.md')
        bind_output = lambda name: {'path': (OUT / name).relative_to(ROOT).as_posix(), 'sha256': sha256(stage / name)}
        claim = {'cases': bind_output('cases.json'), 'plan': bind_output('plan.md'),
                 'scripts': [reference(ROOT, ROOT / 'scripts' / name) for name in scripts],
                 'max_seconds': 120, 'max_working_set_mib': 384}
        write_json(stage / 'claim.json', claim)
        stage.rename(OUT)
    return {'claim_sha256': sha256(OUT / 'claim.json')}


def classify(cases):
    import cv2
    import numpy as np
    from scripts.g1_boundary_appearance import crop_descriptor, fit_boundary_heads, predict_view, window_features

    cv2.setNumThreads(1)
    descriptors, seen = {}, 0
    for name, case in cases.items():
        video = bound(case['video'])
        pose = anchors(bound(case['pose']), case['video']['sha256'])
        matrix = np.full((case['frame_count'], 2772), np.nan, dtype=np.float32)
        for index, (gray, box, _) in enumerate(view_frames(cv2, video, pose, case['views']['complete'])):
            row = crop_descriptor(gray, box)
            if row is not None:
                matrix[index] = row
            seen += 1
        descriptors[name] = matrix
        print(json.dumps({'source': name, 'decoded_frames': len(matrix),
                          'valid_descriptors': int(np.isfinite(matrix[:, 0]).sum())}), flush=True)
    if seen != 2263:
        raise ValueError('Decoded frame count differs from the plan')
    predictions, fold_notes = {}, []
    for train_group, held_out in FOLDS:
        names = [name for name, case in cases.items()
                 if case['group'] == train_group or (train_group == 'right' and case['side'] == 'RIGHT')]
        training = []
        for name in names:
            case = cases[name]
            fps = Fraction(case['fps'])
            matrix, indices = window_features(descriptors[name], fps)
            keep = indices % max(1, int(fps / 10)) == 0
            for lo, hi in case['events'].values():
                keep |= (indices >= lo) & (indices <= hi)
            training.append({'matrix': matrix[keep], 'indices': indices[keep], 'fps': fps,
                             'preparation': tuple(case['events']['start']), 'recovery': tuple(case['events']['end'])})
            del matrix
        heads = fit_boundary_heads(training)
        del training
        testing = [name for name, case in cases.items() if case['group'] == held_out]
        assert not set(names) & set(testing)
        fold_notes.append({'training_sources': names, 'test_sources': testing,
                           'heads_available': {name: head is not None for name, head in heads.items()}})
        for name in testing:
            predictions[name] = {}
            for label, (lo, hi) in cases[name]['views'].items():
                started = monotonic()
                matrix, indices = window_features(descriptors[name][lo:hi + 1], Fraction(cases[name]['fps']))
                predicted = predict_view(heads, matrix, indices)
                predictions[name][label] = {'start': predicted['preparation'], 'end': predicted['recovery'],
                                            'reason_codes': predicted['reason_codes'], 'valid_windows': len(indices),
                                            'invalid_or_edge_windows': hi - lo + 1 - len(indices),
                                            'seconds': round(monotonic() - started, 5)}
                del matrix
    return {'decoded_frames': seen, 'folds': fold_notes, 'predictions': predictions}


def scan(claim_sha):
    from scripts.g1_boundary_appearance_score import evaluate

    claim = fixed_json(OUT / 'claim.json', claim_sha)
    cases = read_json(bound(claim['cases']))
    result = classify(cases)
    result['evaluation'] = evaluate(cases, result['predictions'])
    write_json(OUT / 'predictions.json', result)


def run(claim_sha):
    from scripts.g1_ball_flight_watchdog import run_ball_trial

    claim = fixed_json(OUT / 'claim.json', claim_sha)
    for ref in [claim['cases'], claim['plan'], *claim['scripts']]:
        bound(ref)
    if (OUT / 'run.log').exists():
        raise ValueError('The frozen video trial has already been attempted')
    command = [sys.executable, '-B', '-m', 'scripts.run_g1_boundary_appearance_trial', 'scan', claim_sha]
    limits = dict(max_seconds=claim['max_seconds'], max_working_set_mib=claim['max_working_set_mib'])
    with patch.dict(os.environ, dict.fromkeys(('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'), '1')):
        watch = run_ball_trial(command, cwd=ROOT, log_path=OUT / 'run.log', **limits)
    result = {'status': 'stopped', 'claim_sha256': claim_sha, 'timing_and_memory': watch, 'new_model_calls': 0}
    if watch['exit_code'] == 0 and watch['stop_reason'] is None:
        prediction_path = OUT / 'predictions.json'
        payload = read_json(prediction_path)
        result.update(status='development_supported' if payload['evaluation']['passed'] else 'no_adoption',
                      decoded_frames=payload['decoded_frames'], evaluation=payload['evaluation'],
                      prediction_ref=reference(ROOT, prediction_path))
    write_json(OUT / 'result.json', result)
    return {key: value for key, value in result.items() if key != 'evaluation'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('freeze')
    commands.add_parser('run').add_argument('claim_sha256')
    commands.add_parser('scan', help=argparse.SUPPRESS).add_argument('claim_sha256')
    args = parser.parse_args()
    if args.command == 'scan':
        scan(args.claim_sha256)
    else:
        print(json.dumps(freeze() if args.command == 'freeze' else run(args.claim_sha256), indent=2))


if __name__ == '__main__':
    main()
