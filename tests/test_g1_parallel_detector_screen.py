"""Exercise the screen's scheduling, exact outputs, and prestart stop without a model."""

from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
from time import sleep
import unittest
from unittest.mock import Mock, patch

import numpy as np

from scripts import run_g1_parallel_detector_screen as screen


def synthetic_samples():
    samples = []
    for i in range(12):
        data = np.array([i], dtype="<f4")
        shapes = [[1, 1, 5], [1, 1]]
        payload = np.full(shapes[0], i, dtype="<f4").tobytes() + np.array([[i]], dtype="<i8").tobytes()
        samples.append(screen.Sample(i * 3, data, sha256(data).hexdigest(), payload, shapes, ["float32", "int64"]))
    return samples


def scores(ready_seconds, startup=1.0, shutdown=1.0, mismatch=False):
    return {"calls": 12, "request_seconds": ready_seconds,
            "startup_seconds": startup, "shutdown_seconds": shutdown,
            "rows": [{"frame_index": s.frame_index, "exact_output": not mismatch} for s in synthetic_samples()]}


class ParallelDetectorScreenTests(unittest.TestCase):
    def test_interleaved_pair_barrier_has_overlap_and_stable_original_order(self):
        samples = synthetic_samples()
        done_by_lane = [0, 0]
        lock = Lock()
        barrier = Barrier(2, timeout=5)

        @contextmanager
        def factory(directory, budget):
            lane = int(directory.name.split("_")[-1])
            directory.mkdir(parents=True)
            worker = Mock()
            worker.calls_attempted = worker.calls_completed = 0
            with (directory / "worker_calls.jsonl").open("w", encoding="utf-8") as journal, \
                 (directory / "worker_outputs.bin").open("wb") as raw:
                def run(tensor):
                    n = worker.calls_attempted
                    with lock:
                        self.assertEqual(done_by_lane, [n, n], "next pair began before prior pair was complete")
                    worker.calls_attempted += 1
                    self.assertLessEqual(worker.calls_attempted, budget)
                    barrier.wait()
                    if lane == 1:
                        sleep(0.015)
                    number = int(tensor[0])
                    sample = samples[number]
                    arrays = [np.full(sample.shapes[0], number, dtype="<f4"), np.array([[number]], dtype="<i8")]
                    base = {"attempt_index": n + 1, "input_sha256": sample.tensor_sha256}
                    journal.write(json.dumps({**base, "event": "started"}) + "\n")
                    offset = raw.tell()
                    raw.write(sample.raw_bytes)
                    journal.write(json.dumps({**base, "event": "completed", "output_shapes": sample.shapes,
                                              "dtypes": sample.dtypes, "output_sha256": sha256(sample.raw_bytes).hexdigest(),
                                              "output_offset_bytes": offset, "output_length_bytes": len(sample.raw_bytes)}) + "\n")
                    worker.calls_completed += 1
                    with lock:
                        done_by_lane[lane] += 1
                    return arrays

                worker.run.side_effect = run
                yield worker

        with TemporaryDirectory() as temporary:
            result = screen.profile(samples, 2, Path(temporary), factory)
        self.assertEqual(done_by_lane, [6, 6])
        self.assertEqual(result["calls"], 12)
        self.assertEqual([row["frame_index"] for row in result["rows"]], [sample.frame_index for sample in samples])
        self.assertEqual([row["lane"] for row in result["rows"]], [0, 1] * 6)
        self.assertEqual([row["attempt_index"] for row in result["rows"]], [i for i in range(1, 7) for _ in range(2)])
        self.assertTrue(all(row["exact_output"] for row in result["rows"]))

    def test_gate_requires_both_timing_checks_and_exact_outputs(self):
        serial = scores(10.0)
        self.assertEqual(screen.evaluate(serial, scores(5.0))["status"], "eligible_for_isolated_whole_clip")
        slow_per_frame = screen.evaluate(serial, scores(7.0))
        self.assertFalse(slow_per_frame["request_saving_gate_passed"])
        slow_lifecycle = screen.evaluate(serial, scores(6.7, startup=3.0))
        self.assertGreater(slow_lifecycle["mean_request_savings_seconds_per_frame"], 0.272)
        self.assertLess(slow_lifecycle["projected_367_frame_savings_seconds"], 99.422)
        self.assertEqual(slow_lifecycle["status"], "no_adoption")
        self.assertEqual(screen.evaluate(serial, scores(5.0, mismatch=True))["status"], "no_adoption")

    def test_under_floor_does_not_create_claim_or_start_watchdog(self):
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "unconsumed"
            with (patch.object(screen, "OUT", output),
                  patch.object(screen, "_claim_inputs", return_value=({},)),
                  patch.object(screen, "_Windows") as windows,
                  patch.object(screen, "run_monitored") as watchdog):
                windows.return_value.available.return_value = screen.PRESTART_MINIMUM - 1
                result = screen.run()
            self.assertFalse(output.exists())
        self.assertEqual(result["status"], "deferred")
        self.assertEqual(result["detector_calls"], 0)
        self.assertFalse(result["claim_created"])
        watchdog.assert_not_called()
