"""Bound one visual-model case to a private Windows process job."""

from contextlib import ExitStack
import ctypes
import json
import math
import os
from pathlib import Path
import time

from scripts import directml_full_clip_watchdog as jobs


PRESTART_MINIMUM = 1536 * jobs.MIB
RUNNING_MINIMUM = 512 * jobs.MIB


def monitor_case(command, output_dir, *, root, seconds=30, peak_mib=1024, deadline=None):
    """Run one fresh case, measuring the root worker and all descendants.

    Case time begins before creating the suspended root, and ends after its
    process tree has exited. Per-process OS high-water marks are retained;
    their conservative sum is the enforced working-set limit. A root that
    exits while children remain is a failed case, and only its job is killed.
    """
    if os.name != "nt":
        raise OSError("The visual-model guard requires Windows job objects")
    if (not command or isinstance(command, (str, bytes))
            or any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0
                   for value in (seconds, peak_mib))
            or deadline is not None and (type(deadline) not in (int, float) or not math.isfinite(deadline))):
        raise ValueError("A worker command and finite positive limits are required")
    import _winapi

    command = [os.fspath(value) for value in command]
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("The worker root must be a directory")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if (output_dir / "worker.log").exists():
        raise FileExistsError("Worker evidence already exists; rerun refused")
    with (output_dir / "monitor_claim.json").open("x", encoding="utf-8") as stream:
        json.dump({"command": command, "seconds": seconds, "peak_mib": peak_mib,
                   "shared_deadline": deadline}, stream, allow_nan=False)
        stream.write("\n")

    result = {"status": "failed", "returncode": None, "exit_code": None,
              "stop_reason": None, "wall_seconds": 0., "error": None,
              "prestart_available_mib": None, "minimum_available_mib": None,
              "peak_working_set_bytes": 0, "peak_working_set_upper_bound_bytes": 0,
              "process_peak_working_set_bytes": {}, "job_peak_commit_bytes": None}
    try:
        windows = jobs._Windows()
        available = windows.available()
    except OSError as exc:
        result.update(stop_reason="monitor_setup_error", error=f"{type(exc).__name__}: {exc}")
        return result
    result.update(prestart_available_mib=round(available / jobs.MIB, 2),
                  minimum_available_mib=round(available / jobs.MIB, 2))
    if available < PRESTART_MINIMUM:
        result.update(status="prestart_ram_insufficient", stop_reason="available_ram_below_1536_mib_before_start")
        return result
    if deadline is not None and time.monotonic() >= deadline:
        result.update(status="time_cap", stop_reason="shared_deadline_before_start")
        return result

    handles, peaks = {}, {}
    sampled_peak, minimum = 0, available
    process = thread = job = None
    assigned = False
    started = effective_deadline = None
    limit = peak_mib * jobs.MIB

    def sample():
        nonlocal sampled_peak, minimum
        minimum = min(minimum, windows.available())
        active = set(windows.pids(job))
        for pid in active - handles.keys():
            handle = (windows.open(jobs._PROCESS_QUERY_ACCESS, False, pid)
                      or windows.open(jobs._PROCESS_QUERY_LIMITED, False, pid))
            if not handle:
                raise OSError(f"Cannot account for private-job process {pid}")
            resources.callback(windows.close, handle)
            handles[pid] = handle
        current = 0
        for pid, handle in handles.items():
            info = jobs._ProcessMemory()
            info.length = ctypes.sizeof(info)
            if windows.process_memory(handle, ctypes.byref(info), info.length) and info.peak_working_set:
                peaks[pid] = max(peaks.get(pid, 0), info.peak_working_set)
                if pid in active:
                    current += info.working_set
        sampled_peak = max(sampled_peak, current)

    def stop(status, reason):
        result.update(status=status, stop_reason=reason)

    with (output_dir / "worker.log").open("xb") as log, ExitStack() as resources:
        try:
            job = windows.configure_job()
            resources.callback(windows.close, job)
            started = time.monotonic()
            effective_deadline = min(started + seconds, deadline) if deadline is not None else started + seconds
            if started >= effective_deadline:
                stop("time_cap", "shared_deadline_before_start")
            else:
                process, thread, pid, _ = jobs._start_suspended(command, root, log)
                resources.callback(windows.close, process)
                resources.callback(windows.close, thread)
                handles[pid] = process
                if not windows.job_assign(job, process):
                    raise ctypes.WinError(ctypes.get_last_error())
                assigned = True
                sample()
                if windows.resume(thread) == 0xFFFFFFFF:
                    raise ctypes.WinError(ctypes.get_last_error())
                while True:
                    sample()
                    remaining = effective_deadline - time.monotonic()
                    if sum(peaks.values()) > limit:
                        stop("memory_cap", "process_tree_working_set_limit")
                        break
                    if minimum < RUNNING_MINIMUM:
                        stop("available_ram_cap", "available_ram_below_512_mib_during_run")
                        break
                    if remaining <= 0:
                        stop("time_cap", "shared_deadline_reached" if deadline is not None and deadline < started + seconds
                             else "case_deadline_reached")
                        break
                    state = _winapi.WaitForSingleObject(process, 0)
                    if state == _winapi.WAIT_OBJECT_0:
                        if windows.active_processes(job):
                            stop("child_processes_remaining", "child_processes_remaining_after_worker_exit")
                        else:
                            sample()
                            info = jobs._JobAccounting()
                            if not windows.job_query(job, jobs._JOB_ACCOUNTING, ctypes.byref(info), ctypes.sizeof(info), None):
                                raise ctypes.WinError(ctypes.get_last_error())
                            if len(peaks) != info.total_processes:
                                raise OSError("Missing process working-set evidence")
                            if _winapi.GetExitCodeProcess(process) == 0:
                                result["status"] = "completed"
                            else:
                                stop("failed", "worker_exit_nonzero")
                        break
                    if state != _winapi.WAIT_TIMEOUT:
                        raise OSError(f"Unexpected Windows wait result {state}")
                    time.sleep(min(remaining, .025))
        except Exception as exc:
            result.update(status="failed", stop_reason="monitor_error", error=f"{type(exc).__name__}: {exc}")
        finally:
            if process is not None:
                try:
                    if assigned and windows.active_processes(job):
                        if not windows.job_terminate(job, 1):
                            raise ctypes.WinError(ctypes.get_last_error())
                    elif not assigned:
                        _winapi.TerminateProcess(process, 1)
                    cleanup_deadline = time.monotonic() + 3
                    while True:
                        if assigned:
                            sample()
                        root_exited = _winapi.WaitForSingleObject(process, 0) == _winapi.WAIT_OBJECT_0
                        if root_exited and (not assigned or not windows.active_processes(job)):
                            break
                        if time.monotonic() >= cleanup_deadline:
                            raise OSError("Private worker process tree did not exit")
                        time.sleep(.025)
                    result["returncode"] = result["exit_code"] = _winapi.GetExitCodeProcess(process)
                except Exception as exc:
                    result.update(status="failed", cleanup_error=f"{type(exc).__name__}: {exc}")
            if job is not None:
                try:
                    result["job_peak_commit_bytes"] = windows.peak_commit(job)
                except OSError as exc:
                    result.update(status="failed", error=f"Cannot read peak committed memory: {exc}")
            result["wall_seconds"] = round(time.monotonic() - started, 3) if started is not None else 0.
            if result["status"] == "completed":
                if sum(peaks.values()) > limit:
                    stop("memory_cap", "process_tree_working_set_limit")
                elif minimum < RUNNING_MINIMUM:
                    stop("available_ram_cap", "available_ram_below_512_mib_during_run")
                elif time.monotonic() > effective_deadline:
                    stop("time_cap", "case_or_shared_deadline_during_shutdown")
    result.update(minimum_available_mib=round(minimum / jobs.MIB, 2),
                  peak_working_set_bytes=max(sampled_peak, max(peaks.values(), default=0)),
                  peak_working_set_upper_bound_bytes=sum(peaks.values()),
                  process_peak_working_set_bytes={str(pid): value for pid, value in sorted(peaks.items())})
    return result
