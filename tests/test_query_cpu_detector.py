"""Four-thread transport handshake tests with synthetic workers, no model calls."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

from pitch_analysis.native_person_box_transport import DetectorTransportError, INPUT_SHAPE
from pitch_analysis.query.cpu_detector import FourThreadDetectorTransport
from test_native_person_box_transport import FAKE_WORKER


class FourThreadDetectorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.model = self.folder / "synthetic.onnx"
        self.model.write_bytes(b"not an executable model")

    def transport(self, *, threads=4, mode="normal"):
        worker = self.folder / "synthetic_worker.py"
        code = FAKE_WORKER.replace("__MODE__", repr(mode))
        code = code.replace("'intra_op':1", f"'intra_op':{threads}")
        worker.write_text(code, encoding="utf-8")
        return FourThreadDetectorTransport(sys.executable, worker, self.model,
            expected_model_sha256=hashlib.sha256(self.model.read_bytes()).hexdigest(),
            max_calls=1, output_dir=self.folder / "output", timeout_seconds=5)

    def test_true_four_thread_handshake_is_preserved_and_protocol_still_roundtrips(self):
        with self.transport() as transport:
            self.assertEqual(transport.metadata["threads"], {"intra_op": 4, "inter_op": 1})
            saved = json.loads((transport.output_dir / "worker_metadata.json").read_text())
            self.assertEqual(saved, transport.metadata)
            self.assertEqual(transport.calls_attempted, 0)
            dets, labels = transport.run(np.zeros(INPUT_SHAPE, dtype=np.float32))
            self.assertEqual((dets.shape, labels.shape), ((1, 1, 5), (1, 1)))
            self.assertEqual(transport.calls_completed, 1)
            with self.assertRaisesRegex(DetectorTransportError, "limit"):
                transport.run(np.zeros(INPUT_SHAPE, dtype=np.float32))
        self.assertIsNotNone(transport._process.poll())

    def test_single_thread_handshake_is_rejected_before_any_request(self):
        transport = self.transport(threads=1)
        with self.assertRaisesRegex(DetectorTransportError, "four-thread"):
            with transport:
                self.fail("An incorrect execution setting must not be used")
        self.assertEqual(transport.calls_attempted, 0)
        self.assertFalse((transport.output_dir / "worker_metadata.json").exists())
        self.assertIsNotNone(transport._process.poll())

    def test_four_threads_do_not_bypass_other_graph_checks(self):
        transport = self.transport(mode="bad_metadata")
        with self.assertRaisesRegex(DetectorTransportError, "output metadata"):
            with transport:
                self.fail("An incompatible graph must not be used")
        self.assertEqual(transport.calls_attempted, 0)
        self.assertIsNotNone(transport._process.poll())


if __name__ == "__main__":
    unittest.main()
