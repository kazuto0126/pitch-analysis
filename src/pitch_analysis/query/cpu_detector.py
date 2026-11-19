"""Optional four-thread detector runtime using the existing binary protocol."""

from copy import deepcopy
from pathlib import Path
import subprocess
import threading

from ..native_person_box_transport import DetectorTransportError, IsolatedDetectorTransport, _validate_metadata
from ..native_pose_io import BoundReader, reference, write_json


class FourThreadDetectorTransport(IsolatedDetectorTransport):
    def __enter__(self):
        if self._started or self._closed:
            raise DetectorTransportError("Transport cannot be restarted")
        self._started = True
        try:
            self._stderr = (self.output_dir / "worker_stderr.log").open("xb")
            self._process = subprocess.Popen(
                [str(self.python_executable), "-I", "-u", str(self.worker_script),
                 "--model", str(self.model_path), "--expected-model-sha256", self.expected_model_sha256,
                 "--max-calls", str(self.max_calls), "--output-dir", str(self.output_dir)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._stderr,
                bufsize=0, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            threading.Thread(target=self._read_messages, daemon=True).start()
            header, body = self._receive()
            if body or header.get("threads") != {"intra_op": 4, "inter_op": 1}:
                raise DetectorTransportError("Expected the four-thread CPU handshake")
            # The thread declaration is checked above. Reuse the adopted
            # validator for the remaining model, runtime and protocol fields.
            _validate_metadata({**header, "threads": {"intra_op": 1, "inter_op": 1}},
                               self.expected_model_sha256)
            self.metadata = header
            write_json(self.output_dir / "worker_metadata.json", header)
            return self
        except BaseException:
            self.close()
            raise


def configure_runtime(root, base_runtime, base_paths, runtime_path, output):
    """Bind the original runtime plus the optional worker and its transport."""
    worker_path = root / "scripts/native_person_box_four_thread_worker.py"
    adopted_path = root / "scripts/native_person_box_onnx_worker.py"
    if base_paths["detector_worker_ref"] != adopted_path:
        raise ValueError("Four-thread mode requires the adopted detector worker")
    original_ref = base_runtime["detector_worker_ref"]
    if original_ref["sha256"] != "2a1f330d69aec8850f2a4af14d4af220086834806ba0bb65bfb50830a40ae089":
        raise ValueError("The adopted detector worker has changed")
    runtime = deepcopy(base_runtime)
    worker_ref = reference(root, worker_path)
    runtime["detector_worker_ref"] = worker_ref
    runtime["source_refs"].extend([worker_ref, reference(root, Path(__file__)), reference(root, runtime_path)])
    runtime["detector_threads"] = {"intra_op": 4, "inter_op": 1}
    target = output / "detector_runtime.json"
    write_json(target, runtime)
    paths = {**base_paths, "detector_worker_ref": BoundReader(root, [worker_ref]).path(worker_ref)}
    return runtime, paths, target
