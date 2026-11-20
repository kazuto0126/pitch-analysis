"""Frozen, MP4-only HTTP evaluation; never declares preference or MVP acceptance."""
from collections import Counter
from datetime import datetime, timezone
import http.client
import importlib.util
import json
import math
from pathlib import Path
import re
import sys
import threading
import time
from urllib.parse import quote

from .analysis.native_similarity import sufficient_groups
from .native_pose_io import BoundReader, read_json, reference, write_json
from .query.result_contract import INPUT_CONDITIONED_SCOPE, INPUT_CONDITIONED_BLOCKERS, matching_result_contract, result_contract


_PROJECT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("conditioned_legacy_readiness", _PROJECT / "scripts/run_prototype_independent_evaluation.py")
legacy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(legacy)
FREEZE = "input-conditioned-evaluation-freeze-v1"
_ID = re.compile(r"[a-f0-9]{32}\Z")


class ScopeViolation(ValueError):
    """Stop further uploads when output claims exceed the frozen scope."""


def _exact(left, right):
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(right, sort_keys=True, allow_nan=False)


def _local(root, path):
    return legacy._local(root, Path(path))


def _bound(root, ref):
    return BoundReader(root, [ref]).path(ref)


def _output(root, path):
    path = _local(root, path)
    if not path.is_relative_to(root / "analysis_results") or path == root / "analysis_results":
        raise ValueError("Use a dedicated project analysis_results output")
    return path


def validate_manifest(root, path):
    """Reuse source exclusions, additionally requiring explicit recording provenance."""
    root = Path(root).resolve(strict=True)
    manifest = read_json(_local(root, path))
    if manifest.get("input_scope") != INPUT_CONDITIONED_SCOPE:
        raise ValueError("An explicit input-conditioned manifest is required")
    report = legacy.validate_manifest(root, path)
    problems = report["issues_by_case"]
    for case in manifest["cases"]:
        if case["kind"] != "self_recorded" or case.get("input_ref") is None:
            continue
        try:
            if case.get("recording_origin") not in ("direct_recording", "provided_original_recording"):
                raise ValueError("Actual recording provenance is required")
            _bound(root, case["recording_provenance_ref"])
        except (KeyError, ValueError, TypeError, OSError):
            problems.setdefault(case["case_id"], []).append("self_recording_provenance_unconfirmed")
    counts, people = Counter(), set()
    for case in manifest["cases"]:
        if case["case_id"] not in problems:
            counts[case["kind"]] += 1
            counts[f"{case['kind']}_{case.get('throwing_side')}"] += 1
            if case["kind"] == "self_recorded":
                people.add(case["person_id"])
    composition = (counts["self_recorded"] == counts["broadcast"] == 6 and counts["error"] == 8
                   and all(counts[f"self_recorded_{side}"] == 3 and counts[f"broadcast_{side}"] >= 2 for side in legacy.SIDES)
                   and len(people) >= 2)
    report.update(status="ready" if not problems and composition else "not_ready",
                  ready_cases=20-len(problems), composition_ready=composition,
                  ready_by_kind={kind: counts[kind] for kind in ("self_recorded", "broadcast", "error")},
                  scope=INPUT_CONDITIONED_SCOPE, formal_acceptance=False)
    return report


def _implementation_refs(root):
    paths = [Path(__file__), root / "scripts/run_input_conditioned_evaluation.py",
             root / "scripts/native_person_box_four_thread_worker.py",
             root / "scripts/run_input_conditioned_case_worker.py",
             root / "scripts/directml_full_clip_watchdog.py"]
    paths += [root / "src/pitch_analysis" / name for name in (
        "query/result_contract.py", "query/cpu_detector.py", "analysis/pinned_reference_reuse.py",
        "local_app/server.py", "local_app/comparison_evidence.py", "local_app/angle_evidence.py",
        "local_app/index.html", "local_app/app.js", "local_app/style.css",
        "local_app/aligned-comparison.js", "local_app/sync-playback.js", "review_assets/native_motion_viewer.js")]
    refs = [*legacy._code_refs(root), *(reference(root, path) for path in paths)]
    return list({(ref["path"], ref["sha256"]): ref for ref in refs}.values())


def _validate_qualification(root, release_ref, qualification_ref):
    from .analysis.pinned_reference_reuse import PinnedReferenceReuse
    path = _bound(root, release_ref)
    _bound(root, qualification_ref)
    PinnedReferenceReuse(root, release_ref, read_json(path), qualification_ref["path"], qualification_ref["sha256"])


def _profile(release_ref, qualification_ref):
    return {"schema_version": "input-conditioned-execution-profile-v1",
            "result_contract": result_contract(), "detector_threads": 4,
            "qualification_ref": qualification_ref, "reference_release_ref": release_ref,
            "reference_reuse": "PinnedReferenceReuse", "per_case_server": "fresh_loopback_session",
            "timing_scope": "http_upload_to_terminal_result", "startup_timing": "reported_separately",
            "case_uploads": 1, "automatic_retry": False, "product_ranking_available": False,
            "resource_guard": {"policy":"windows_private_process_job", "per_case_deadline_seconds":600,
                               "prestart_minimum_available_mib":1024, "running_minimum_available_mib":512}}


def _provenance_refs(root, manifest):
    refs = [manifest["reference_release_ref"], manifest["development_exclusion_ref"]]
    refs += read_json(_bound(root, manifest["development_exclusion_ref"])).get("evidence_refs", [])
    for case in manifest["cases"]:
        refs.append(case["input_ref"])
        if case.get("recording_provenance_ref"):
            refs.append(case["recording_provenance_ref"])
        for key in ("original_review", "independence_review", "error_review"):
            if isinstance(case.get(key), dict) and case[key].get("receipt_ref"):
                refs.append(case[key]["receipt_ref"])
    for ref in refs:
        _bound(root, ref)
    return list({(ref["path"], ref["sha256"]): ref for ref in refs}.values())


def freeze_manifest(root, path, output, *, qualification_ref):
    root = Path(root).resolve(strict=True)
    readiness = validate_manifest(root, path)
    if readiness["status"] != "ready":
        raise ValueError(f"Only a qualified independent12+8 set can freeze: {readiness['ready_cases']}/20 ready")
    manifest = read_json(_local(root, path))
    _bound(root, qualification_ref)
    _validate_qualification(root, manifest["reference_release_ref"], qualification_ref)
    frozen = {"schema_version": FREEZE, "scope": INPUT_CONDITIONED_SCOPE, "formal_acceptance": False,
              "manifest_ref": reference(root, _local(root, path)), "implementation_refs": _implementation_refs(root),
              "provenance_refs": _provenance_refs(root, manifest),
              "execution_profile": _profile(manifest["reference_release_ref"], qualification_ref),
              "frozen_at_utc": datetime.now(timezone.utc).isoformat()}
    output = _output(root, output)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, frozen)
    return frozen


class _HttpSession:
    """One fresh normal local-app server; no browser or model injection."""
    def __init__(self, root, release_path, qualification_ref, *, detector_threads=4):
        self.root, self.release_path, self.qualification_ref = root, release_path, qualification_ref
        if type(detector_threads) is not int or detector_threads != 4:
            raise ValueError("The frozen HTTP profile requires four-thread detection")

    def __enter__(self):
        from .local_app.server import create_server
        _assert_no_active_jobs(self.root)
        started = time.perf_counter()
        self.server = create_server(self.root, self.release_path,
            qualification_path=self.qualification_ref["path"],
            qualification_sha256=self.qualification_ref["sha256"], detector_threads=4)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.startup_seconds = time.perf_counter() - started
        return self

    def _request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=60)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def upload(self, video):
        with video.open("rb") as source:
            return self._request("POST", "/api/jobs", source,
                {"Content-Type": "application/octet-stream", "Content-Length": str(video.stat().st_size),
                 "X-Filename": quote(video.name, safe="")})

    def read(self, job_id):
        status, payload = self._request("GET", "/api/jobs/" + job_id)
        if status != 200:
            raise ValueError(f"Local result request failed with HTTP{status}")
        return payload

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)


def _assert_no_active_jobs(root):
    base = root / "analysis_results/local_app/jobs"
    if not base.exists():
        return
    for folder in base.iterdir():
        if _ID.fullmatch(folder.name) and (folder / "ui_job.json").is_file():
            if read_json(folder / "ui_job.json").get("status") in ("queued","running"):
                raise ValueError("Another local analysis is active; evaluation will not change its state")


def _guarded_case(root, freeze_path, output, case, profile):
    """The unchanged W2 guard owns only this case's server and model processes."""
    path = root / "scripts/directml_full_clip_watchdog.py"
    spec = importlib.util.spec_from_file_location("conditioned_case_watchdog", path)
    watchdog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(watchdog)
    guard = profile["resource_guard"]
    if watchdog.PRESTART_MINIMUM != 1024**2 * guard["prestart_minimum_available_mib"] or watchdog.RUNNING_MINIMUM != 1024**2 * guard["running_minimum_available_mib"]:
        raise ValueError("The existing resource guard differs from the frozen policy")
    folder = output / case["case_id"]
    measured = watchdog.run_monitored(
        [sys.executable,"-B",str(root / "scripts/run_input_conditioned_case_worker.py"),
         str(freeze_path),"--root",str(root),"--output",str(output),"--case-id",case["case_id"]],
        cwd=root,log_path=folder/"case_worker.log",
        deadline=time.monotonic()+guard["per_case_deadline_seconds"])
    report = {"schema_version":"input-conditioned-case-monitor-v1", "case_id":case["case_id"],
              "input_ref":case["input_ref"], "freeze_ref":reference(root,freeze_path), "watchdog":measured}
    write_json(folder/"process_watchdog.json",report)
    return report


def _score(case, roster, release_ref, job, query, comparison, technical):
    try:
        contracts = [job] + ([comparison] if comparison is not None else [])
        if matching_result_contract(*contracts)["scope"] != INPUT_CONDITIONED_SCOPE:
            raise ValueError("Current result scope required")
        if job.get("product_ranking_available") is not False:
            raise ValueError("Ranking must remain closed")
        if comparison is not None and (not set(INPUT_CONDITIONED_BLOCKERS).issubset(comparison.get("release_blockers", []))
                or comparison.get("query_motion_completeness_confirmed") is not None):
            raise ValueError("Input conditions are not acceptance evidence")
    except (ValueError, TypeError, KeyError):
        return "scope_violation"
    if comparison is not None and (comparison.get("reference_release_ref") != release_ref
            or comparison.get("formal_reference_release") is not True or comparison.get("bank_version") != legacy.RELEASE_VERSION
            or comparison.get("query_source_video_sha256") != case["input_ref"]["sha256"]):
        return "evidence_mismatch"
    side = None if comparison is None else comparison.get("query_throwing_side")
    rows = [] if comparison is None else comparison["pitchers"]
    complete = (job.get("status") == "initial_distances_prepared" and comparison is not None
        and comparison.get("numerical_coverage_status") == "compared"
        and comparison.get("counts", {}).get("same_side_pitchers") == 3
        and comparison.get("counts", {}).get("compared_pitchers") == 3
        and side in legacy.SIDES and len(rows) == 6 and {r["pitcher_id"]:r["throwing_side"] for r in rows} == roster
        and sufficient_groups(comparison.get("global_groups", []))
        and all((r["status"] == "compared" and r["valid_reference_count"] >= 3
                 and type(r["distance"]) in (int,float) and math.isfinite(r["distance"]) and r["distance"] >= 0)
                if r["throwing_side"] == side else (r["status"] == "not_applicable" and r["distance"] is None)
                for r in rows))
    if case["kind"] != "error":
        return "complete_engineering_comparison" if complete and side == case["throwing_side"] == query.get("throwing_side") else "comparison_incomplete"
    if complete:
        return "unexpected_comparison"
    reasons = set(job.get("reason_codes", []))
    if not reasons & set(case["expected_reason_codes"]) or job.get("status") not in ("unsupported_input", "insufficient_evidence", "failed"):
        return "unexpected_outcome"
    if "probe_failed" in reasons and not any(r.get("code") == "probe_failed" and r.get("details", {}).get("returncode") not in (None,0)
                                             for r in technical.get("reasons", [])):
        return "unexpected_outcome"
    if case["case_id"] in ("E01","E02","E03","E04") and any(query.get(key) != 0 for key in ("detector_calls_attempted","pose_calls_attempted")):
        return "unexpected_outcome"
    return "expected_refusal"


def _finite_time(value):
    if type(value) not in (int,float) or not math.isfinite(value) or value < 0:
        raise ValueError("A measured nonnegative elapsed time is required")
    return value


def _result_from_transport(root, case, roster, release_ref, transport_ref, submission_ref, *, injected):
    transport = read_json(_bound(root, transport_ref))
    submission = read_json(_bound(root, submission_ref))
    base = {"case_id":case["case_id"], "kind":case["kind"], "input_ref":case["input_ref"],
            "outer_elapsed_seconds":_finite_time(transport["upload_to_result_seconds"]),
            "startup_qualification_seconds":_finite_time(transport["startup_seconds"]),
            "cold_run":False, "evidence_refs":{"transport":transport_ref,"submission":submission_ref},
            "reason_codes":[], "model_calls":None, "error":None}
    status, payload = submission["http_status"], submission["payload"]
    if status != 202:
        exact = (case["case_id"] == "E02" and Path(case["input_ref"]["path"]).suffix.lower() != ".mp4"
                 and status == transport["http_status"] == 415
                 and payload == transport["payload"] == {"error":"請選擇單球 MP4 影片。"})
        base.update(outcome="expected_refusal" if exact else "unexpected_http_outcome",
                    reason_codes=["unsupported_file_extension"] if exact else [],
                    model_calls={key:0 for key in ("detector_calls_attempted","detector_calls_completed","pose_calls_attempted","pose_calls_completed")},
                    http_status=status, refusal_stage="before_queue")
        return base
    job_id = payload.get("job_id")
    public = transport["payload"]
    if (not isinstance(job_id,str) or not _ID.fullmatch(job_id) or transport["http_status"] != 200
            or job_id in submission["preexisting_job_ids"]
            or public.get("job_id") != job_id or public.get("status") not in ("completed","failed")):
        raise ValueError("Terminal evidence must belong to the freshly submitted job")
    folder = root / "analysis_results/local_app/jobs" / job_id
    if reference(root, folder / "upload.mp4")["sha256"] != case["input_ref"]["sha256"]:
        raise ValueError("Fresh upload differs from the frozen input")
    ui_ref = reference(root, folder / "ui_job.json")
    ui = read_json(_bound(root, ui_ref))
    if (ui.get("job_id") != job_id or ui.get("status") != public["status"]
            or ui.get("from_saved_result") is not False or public.get("from_saved_result") is not False
            or ui.get("detector_threads") != 4):
        raise ValueError("Saved/foreign jobs cannot be cold-query evidence")
    pipeline = folder / "pipeline"
    job_ref = reference(root, pipeline / "job.json")
    job = read_json(_bound(root, job_ref))
    refs = {"local_job":ui_ref, "workflow":job_ref}
    query = legacy._read_stage(root, job["query_ref"], pipeline / "query/job.json")
    refs["query"] = job["query_ref"]
    prep = legacy._read_stage(root, query["preparation_ref"], pipeline / "query/preparation/job.json")
    refs["preparation"] = query["preparation_ref"]
    technical = legacy._read_stage(root, prep["technical_ref"], pipeline / "query/preparation/technical.json")
    refs["technical"] = prep["technical_ref"]
    if technical["source"]["sha256"] != case["input_ref"]["sha256"]:
        raise ValueError("Technical evidence belongs to another input")
    if not injected and (query.get("execution_mode") != "adopted_runtime" or prep.get("detector_threads") != 4):
        raise ValueError("A real cold query requires the adopted four-thread runtime")
    comparison = None
    contracts = [job, ui["result"], public["result"]]
    if job.get("distance_ref"):
        distance = legacy._read_stage(root, job["distance_ref"], pipeline / "distances/job.json")
        refs["distance"] = job["distance_ref"]
        contracts.append(distance)
        if distance.get("comparison_ref"):
            comparison = legacy._read_stage(root, distance["comparison_ref"], pipeline / "distances/comparison.json")
            refs["comparison"] = distance["comparison_ref"]
            contracts.append(comparison)
    try:
        if matching_result_contract(*contracts)["scope"] != INPUT_CONDITIONED_SCOPE:
            raise ValueError("The result stages must preserve the frozen contract")
    except (ValueError, TypeError) as exc:
        raise ScopeViolation(str(exc)) from exc
    if ui["result"]["pipeline_status"] != job["status"] or public["result"]["pipeline_status"] != job["status"]:
        raise ValueError("Displayed and saved pipeline statuses differ")
    base.update(job_id=job_id, pipeline_status=job["status"],
                outcome=_score(case,roster,release_ref,job,query,comparison,technical),
                cold_run=not injected, reason_codes=job.get("reason_codes",[]), error=job.get("error"),
                observed_throwing_side=query.get("throwing_side"),
                model_calls={key:query.get(key) for key in ("detector_calls_attempted","detector_calls_completed","pose_calls_attempted","pose_calls_completed")})
    base["evidence_refs"].update(refs)
    return base


def _restore_case(root, case, folder, roster, release_ref, *, injected):
    saved = read_json(folder/"result.json")
    if saved.get("input_ref") != case["input_ref"] or saved.get("case_id") != case["case_id"]:
        raise ValueError("Saved result differs from frozen input")
    if saved.get("transport_ref"):
        expected = _result_from_transport(root,case,roster,release_ref,
            saved["transport_ref"],saved["submission_ref"],injected=injected)
        expected.update(transport_ref=saved["transport_ref"],submission_ref=saved["submission_ref"])
        if not _exact(expected,saved):
            raise ValueError("Saved result differs from its bound evidence or score")
    elif (saved.get("outcome") not in ("runtime_or_evidence_failure","interrupted_unfinished","resource_guard_failure")
          or saved.get("cold_run") is not False):
        raise ValueError("A result without transport cannot claim comparison success")
    for ref in saved.get("evidence_refs",{}).values():
        _bound(root,ref)
    return saved


def _attach_monitor(root, row, folder, freeze_path, *, required=False):
    path = folder/"process_watchdog.json"
    if path.is_file():
        report = read_json(path)
        if (report.get("case_id") != row["case_id"] or report.get("input_ref") != row["input_ref"]
                or report.get("freeze_ref") != reference(root,freeze_path)):
            raise ValueError("Case resource evidence belongs to another frozen input")
        attached = {**row,"resource_monitor_ref":reference(root,path)}
        if (report["watchdog"]["stop_reason"] is not None or report["watchdog"]["exit_code"] != 0):
            attached.update(numerical_outcome=row["outcome"],outcome="resource_guard_failure",cold_run=False)
        return attached
    if required:
        return {**row,"numerical_outcome":row["outcome"],"outcome":"resource_guard_unknown","cold_run":False}
    return row


def run_evaluation(root, freeze_path, output, *, session_factory=None, _worker_case=None):
    """Post once per case; interruptions are failures, never automatic retries."""
    root = Path(root).resolve(strict=True)
    freeze_path, output = _local(root,freeze_path), _output(root,output)
    frozen = read_json(freeze_path)
    if (frozen.get("schema_version") != FREEZE or frozen.get("scope") != INPUT_CONDITIONED_SCOPE
            or frozen.get("formal_acceptance") is not False or frozen.get("implementation_refs") != _implementation_refs(root)):
        raise ValueError("A matching frozen input-conditioned implementation is required")
    manifest_path = _bound(root,frozen["manifest_ref"])
    if validate_manifest(root,manifest_path)["status"] != "ready":
        raise ValueError("Frozen inputs changed or are no longer ready")
    manifest, release, roster, _ = legacy._read_manifest(root,manifest_path)
    profile = frozen["execution_profile"]
    if not _exact(profile, _profile(manifest["reference_release_ref"], profile["qualification_ref"])):
        raise ValueError("The frozen execution profile has changed")
    for ref in [*frozen["provenance_refs"],profile["qualification_ref"],*frozen["implementation_refs"]]:
        _bound(root,ref)
    if frozen["provenance_refs"] != _provenance_refs(root,manifest):
        raise ValueError("Frozen provenance changed")
    _validate_qualification(root,manifest["reference_release_ref"],profile["qualification_ref"])
    if _worker_case is not None and (_worker_case not in {case["case_id"] for case in manifest["cases"]} or session_factory is not None):
        raise ValueError("Invalid internal guarded case")
    if _worker_case is not None:
        parent_marker = output/_worker_case/"started.json"
        if not parent_marker.is_file() or read_json(parent_marker).get("guarded_worker") is not True:
            raise ValueError("An internal case worker requires its parent's guarded start marker")
    if session_factory is None and _worker_case is None:
        _assert_no_active_jobs(root)
    identity = {"freeze_ref":reference(root,freeze_path),"injected_session":session_factory is not None}
    execution = output / "execution.json"
    if execution.exists():
        if not _exact(read_json(execution), identity):
            raise ValueError("Refusing to mix evaluations or execution modes")
    else:
        if output.exists() and any(output.iterdir()):
            raise ValueError("Use a fresh evaluation output")
        output.mkdir(parents=True,exist_ok=True)
        write_json(execution,identity)
    factory = session_factory or _HttpSession
    results = []
    for case in manifest["cases"]:
        if _worker_case is not None and case["case_id"] != _worker_case:
            continue
        folder = output / case["case_id"]
        folder.mkdir(exist_ok=True)
        receipt, marker = folder / "result.json", folder / "started.json"
        if receipt.exists():
            saved = _restore_case(root,case,folder,roster,manifest["reference_release_ref"],injected=identity["injected_session"])
            results.append(_attach_monitor(root,saved,folder,freeze_path,
                           required=session_factory is None and _worker_case is None))
            continue
        if not marker.exists() and session_factory is None and _worker_case is None:
            if any(folder.iterdir()):
                raise ValueError("Unrecognized files in an unstarted case")
            write_json(marker,{"input_ref":case["input_ref"],"guarded_worker":True,
                               "started_at_utc":datetime.now(timezone.utc).isoformat()})
            report = _guarded_case(root,freeze_path,output,case,profile)
            if receipt.exists():
                saved = _restore_case(root,case,folder,roster,manifest["reference_release_ref"],injected=False)
            else:
                saved = {"case_id":case["case_id"],"kind":case["kind"],"input_ref":case["input_ref"],
                         "outcome":"resource_guard_failure","cold_run":False,"outer_elapsed_seconds":None,
                         "evidence_refs":{"resource_monitor":reference(root,folder/"process_watchdog.json")},
                         "error":report["watchdog"]}
                write_json(receipt,saved)
            results.append(_attach_monitor(root,saved,folder,freeze_path,required=True))
            if report["watchdog"]["stop_reason"] is not None or report["watchdog"]["exit_code"] != 0:
                raise ValueError("The private case worker stopped; retained evidence will not be re-uploaded")
            continue
        result = {"case_id":case["case_id"],"kind":case["kind"],"input_ref":case["input_ref"],
                  "outcome":"interrupted_unfinished","cold_run":False,"outer_elapsed_seconds":None,
                  "evidence_refs":{},"error":None}
        worker_allowed = (_worker_case == case["case_id"] and marker.exists()
                          and read_json(marker).get("input_ref") == case["input_ref"]
                          and read_json(marker).get("guarded_worker") is True
                          and not (folder/"worker_entered.json").exists())
        if not marker.exists() or worker_allowed:
            if not worker_allowed and any(folder.iterdir()):
                raise ValueError("Unrecognized files in an unstarted case")
            if worker_allowed:
                write_json(folder/"worker_entered.json",{"input_ref":case["input_ref"]})
            else:
                write_json(marker,{"input_ref":case["input_ref"],"started_at_utc":datetime.now(timezone.utc).isoformat()})
            try:
                video = _bound(root,case["input_ref"])
                with factory(root,release,profile["qualification_ref"],detector_threads=4) as session:
                    job_base = root / "analysis_results/local_app/jobs"
                    preexisting = sorted(path.name for path in job_base.iterdir()) if job_base.exists() else []
                    started = time.perf_counter()
                    status, payload = session.upload(video)
                    submission = folder / "submission.json"
                    write_json(submission,{"http_status":status,"payload":payload,"preexisting_job_ids":preexisting})
                    if status == 202 and payload.get("job_id") in preexisting:
                        raise ValueError("A pre-existing job cannot be new cold-query evidence")
                    initial = payload
                    while status == 202 and payload.get("status") in ("queued","running"):
                        if not _ID.fullmatch(str(initial.get("job_id",""))):
                            raise ValueError("Invalid submission job ID")
                        time.sleep(.5)
                        payload = session.read(initial["job_id"])
                    elapsed = time.perf_counter() - started
                    terminal = folder / "terminal_response.json"
                    write_json(terminal,{"http_status":200 if status == 202 else status,"payload":payload,
                        "startup_seconds":session.startup_seconds,"upload_to_result_seconds":elapsed})
                submission_ref, terminal_ref = reference(root,submission),reference(root,terminal)
                result = _result_from_transport(root,case,roster,manifest["reference_release_ref"],
                    terminal_ref,submission_ref,injected=identity["injected_session"])
                result.update(transport_ref=terminal_ref,submission_ref=submission_ref)
                _bound(root,case["input_ref"])
            except Exception as exc:
                result.update(outcome="scope_violation" if isinstance(exc,ScopeViolation) else "runtime_or_evidence_failure",cold_run=False,
                              error={"type":type(exc).__name__,"message":str(exc)})
                for key,name in (("submission","submission.json"),("terminal","terminal_response.json")):
                    if (folder/name).is_file():
                        result["evidence_refs"][key] = reference(root,folder/name)
        write_json(receipt,result)
        results.append(result)
        if result["outcome"] == "scope_violation":
            raise ValueError("Out-of-scope product claims stop the evaluation")
    if _worker_case is not None:
        return results[0]
    by_kind = {kind:{"total":sum(row["kind"] == kind for row in results),
                    "outcomes":dict(Counter(row["outcome"] for row in results if row["kind"] == kind))}
               for kind in ("self_recorded","broadcast","error")}
    times = [row["outer_elapsed_seconds"] for row in results if row["cold_run"] and row["outcome"] == "complete_engineering_comparison"]
    summary = {"schema_version":"input-conditioned-evaluation-summary-v1",**identity,
               "scope":INPUT_CONDITIONED_SCOPE,"execution_profile":profile,"cases":results,"by_kind":by_kind,
               "outcomes":dict(Counter(row["outcome"] for row in results)),
               "slowest_complete_cold_seconds":max(times,default=None),
               "timing_scope":profile["timing_scope"],"blind_review_status":"pending",
               "overlay_subject_review_status":"pending","formal_acceptance":False,
               "product_ranking_available":False,"mvp_status":"NOT_EVALUATED"}
    target = output / "evaluation_summary.json"
    if target.exists():
        if read_json(target) != summary:
            raise ValueError("Saved summary differs from its case evidence")
    else:
        write_json(target,summary)
    return summary
