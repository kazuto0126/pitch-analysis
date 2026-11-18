"""Bound the CPU trial to one Windows job, including any Python venv launcher."""

import ctypes
import math
import os
import time
from contextlib import ExitStack
from pathlib import Path

from scripts import directml_full_clip_watchdog as jobs


def monitor(command: list[str], output_dir: Path, seconds=180, peak_mib=512) -> dict:
    """Run one complete worker and bound its aggregate process working set.

    Each process exposes an OS high-water mark, while the simultaneous working
    sets are sampled every 25 ms. The sum of high-water marks is a conservative
    tree upper bound when a venv launcher and its interpreter have different
    peak times. Report the observed peak separately from the limit check.
    """
    if os.name != "nt":
        raise OSError("The trial resource guard requires Windows job objects")
    if not command or not all(math.isfinite(v) and v > 0 for v in (seconds, peak_mib)):
        raise ValueError("The worker command and positive finite limits are required")
    import _winapi

    root = Path(__file__).resolve().parents[1]
    windows = jobs._Windows()
    handles, peaks = {}, {}
    limit = peak_mib * jobs.MIB
    sampled_peak = 0
    status, error, exitcode = "failed", None, None
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    log_path = output_dir / "worker.log"
    started = time.monotonic()

    def receipt():
        elapsed = time.monotonic() - started
        final_status = status
        if status == "completed":
            if sum(peaks.values()) > limit:
                final_status = "memory_cap"
            elif elapsed > seconds:
                final_status = "time_cap"
        return {
            "status": final_status,
            "returncode": exitcode,
            "wall_seconds": round(elapsed, 3),
            "peak_working_set_bytes": max(sampled_peak, max(peaks.values(), default=0)),
            "peak_working_set_upper_bound_bytes": sum(peaks.values()),
            "process_peak_working_set_bytes": {str(pid): size for pid, size in peaks.items()},
            "error": error,
        }

    with log_path.open("xb") as log, ExitStack() as resources:
        try:
            job = windows.configure_job()
            resources.callback(windows.close, job)
            process, thread, pid, _ = jobs._start_suspended(list(map(os.fspath, command)), root, log)
        except OSError as exc:
            error = str(exc)
            return receipt()
        resources.callback(windows.close, process)
        resources.callback(windows.close, thread)
        handles[pid] = process
        assigned = False

        def sample():
            nonlocal sampled_peak
            active = set(windows.pids(job))
            for child in active - handles.keys():
                handle = windows.open(jobs._PROCESS_QUERY_ACCESS, False, child)
                if handle:
                    resources.callback(windows.close, handle)
                    handles[child] = handle
            current = 0
            for child, handle in handles.items():
                info = jobs._ProcessMemory()
                info.length = ctypes.sizeof(info)
                if windows.process_memory(handle, ctypes.byref(info), info.length) and info.peak_working_set:
                    peaks[child] = max(peaks.get(child, 0), info.peak_working_set)
                    if child in active:
                        current += info.working_set
            sampled_peak = max(sampled_peak, current)

        try:
            if not windows.job_assign(job, process):
                raise ctypes.WinError(ctypes.get_last_error())
            assigned = True
            if windows.resume(thread) == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
            while True:
                sample()
                remaining = seconds - (time.monotonic() - started)
                if sum(peaks.values()) > limit:
                    status = "memory_cap"
                    break
                if remaining <= 0:
                    status = "time_cap"
                    break
                if not windows.active_processes(job):
                    sample()
                    info = jobs._JobAccounting()
                    if not windows.job_query(job, jobs._JOB_ACCOUNTING, ctypes.byref(info), ctypes.sizeof(info), None):
                        raise ctypes.WinError(ctypes.get_last_error())
                    if len(peaks) != info.total_processes:
                        error = "Missing working-set readings for one or more processes in the job"
                    elif sum(peaks.values()) > limit:
                        status = "memory_cap"
                    else:
                        exitcode = _winapi.GetExitCodeProcess(process)
                        status = "completed" if exitcode == 0 else "failed"
                    break
                time.sleep(min(remaining, 0.025))
        except OSError as exc:
            error = str(exc)
        finally:
            # An unassigned, suspended process is outside the job and must be
            # terminated by its own handle. Job termination covers descendants.
            try:
                if assigned and windows.active_processes(job):
                    if not windows.job_terminate(job, 1):
                        raise ctypes.WinError(ctypes.get_last_error())
                elif not assigned:
                    _winapi.TerminateProcess(process, 1)
                if _winapi.WaitForSingleObject(process, 3000) != _winapi.WAIT_OBJECT_0:
                    raise OSError("Trial worker did not exit")
                if assigned:
                    sample()
                exitcode = _winapi.GetExitCodeProcess(process)
            except OSError as exc:
                status = "failed"
                error = f"{error}; cleanup: {exc}" if error else str(exc)
    return receipt()
