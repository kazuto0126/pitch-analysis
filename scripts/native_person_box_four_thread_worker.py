"""Run the bound person detector with four intra-op CPU threads."""

import hashlib
import importlib.util
from pathlib import Path


ADOPTED_SHA = "2a1f330d69aec8850f2a4af14d4af220086834806ba0bb65bfb50830a40ae089"


def main():
    source = Path(__file__).with_name("native_person_box_onnx_worker.py")
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ADOPTED_SHA:
            raise ValueError("The bound person-detector worker has changed")
    spec = importlib.util.spec_from_file_location("adopted_person_detector", source)
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    original_session = worker.create_session
    original_packet = worker.write_packet

    def create_session(model):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        graph = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
        worker.validate_metadata(graph.get_inputs(), graph.get_outputs())
        if graph.get_providers() != ["CPUExecutionProvider"]:
            raise ValueError("Unexpected ONNX provider")
        actual = graph.get_session_options()
        if actual.intra_op_num_threads != 4 or actual.inter_op_num_threads != 1:
            raise ValueError("Four-thread CPU settings were not applied")
        return graph

    def write_packet(stream, header, body=b""):
        if header.get("type") == "ready":
            if header.get("threads") != {"intra_op": 1, "inter_op": 1}:
                raise ValueError("The bound worker thread declaration has changed")
            header = {**header, "threads": {"intra_op": 4, "inter_op": 1}}
        return original_packet(stream, header, body)

    worker.create_session = create_session
    worker.write_packet = write_packet
    try:
        worker.main()
    finally:
        worker.create_session = original_session
        worker.write_packet = original_packet


if __name__ == "__main__":
    main()
