"""Enforce wall-time and process working-set limits for the offline ball trial."""

from __future__ import annotations

import ctypes
import math
import os
from pathlib import Path
import time

if __package__:
    from . import directml_full_clip_watchdog as windows_jobs
else:
    import directml_full_clip_watchdog as windows_jobs


POLL_SECONDS = 0.025


def run_ball_trial(command, *, cwd, log_path, max_seconds=120, max_working_set_mib=384):
    """Watch the Python worker and any launcher descendants in a private job."""
    if os.name != "nt":
        raise OSError("The ball trial watchdog requires Windows job objects")
    if not (math.isfinite(max_seconds) and max_seconds > 0
            and math.isfinite(max_working_set_mib) and max_working_set_mib > 0):
        raise ValueError("Trial limits must be positive and finite")
    import _winapi

    command = [os.fspath(arg) for arg in command]
    if not command:
        raise ValueError("A ball trial command is required")
    cwd = Path(cwd).resolve(strict=True)
    max_working_set_bytes = max_working_set_mib * windows_jobs.MIB
    windows = windows_jobs._Windows()
    result = {"exit_code": None, "stop_reason": None}
    handles, peaks = {}, {}
    started = time.monotonic()
    deadline = started + max_seconds
    process = thread = job = None
    assigned = False

    def sample():
        for pid in windows.pids(job):
            if pid not in handles:
                handle = windows.open(windows_jobs._PROCESS_QUERY_ACCESS, False, pid)
                if handle:
                    handles[pid] = handle
        # Retain handles after exit to collect the OS high-water marks, including
        # transient allocations between samples on processes already observed.
        for pid, handle in handles.items():
            info = windows_jobs._ProcessMemory()
            info.length = ctypes.sizeof(info)
            if windows.process_memory(handle, ctypes.byref(info), info.length) and info.peak_working_set:
                peaks[pid] = max(peaks.get(pid, 0), info.peak_working_set)

    try:
        with Path(log_path).open("xb") as log:
            job = windows.configure_job()
            process, thread, pid, _ = windows_jobs._start_suspended(command, cwd, log)
            handles[pid] = process
            if not windows.job_assign(job, process):
                raise ctypes.WinError(ctypes.get_last_error())
            assigned = True
            if windows.resume(thread) == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
        while True:
            sample()
            if max(peaks.values(), default=0) > max_working_set_bytes:
                result["stop_reason"] = "working_set_limit_exceeded"
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                result["stop_reason"] = "time_limit_exceeded"
                break
            if not windows.active_processes(job):
                sample()
                accounting = windows_jobs._JobAccounting()
                if not windows.job_query(job, windows_jobs._JOB_ACCOUNTING, ctypes.byref(accounting),
                                         ctypes.sizeof(accounting), None):
                    raise ctypes.WinError(ctypes.get_last_error())
                if len(peaks) != accounting.total_processes:
                    result["stop_reason"] = "working_set_measurement_incomplete"
                elif max(peaks.values(), default=0) > max_working_set_bytes:
                    result["stop_reason"] = "working_set_limit_exceeded"
                break
            time.sleep(min(remaining, POLL_SECONDS))
    except OSError as error:
        result.update(stop_reason="watchdog_os_error", error=str(error))
    finally:
        elapsed = time.monotonic() - started
        try:
            if process is not None:
                if result["stop_reason"] is not None:
                    # Kill only the private job, or the exact unassigned process
                    # if its initial assignment failed while suspended.
                    if assigned:
                        if not windows.job_terminate(job, 1):
                            raise ctypes.WinError(ctypes.get_last_error())
                    else:
                        _winapi.TerminateProcess(process, 1)
                if _winapi.WaitForSingleObject(process, 3000) != _winapi.WAIT_OBJECT_0:
                    raise OSError("The trial launcher did not exit")
                if assigned:
                    sample()
                    if result["stop_reason"] is None and max(peaks.values(), default=0) > max_working_set_bytes:
                        result["stop_reason"] = "working_set_limit_exceeded"
                result["exit_code"] = _winapi.GetExitCodeProcess(process)
        except OSError as error:
            result["cleanup_error"] = str(error)
            if result["stop_reason"] is None:
                result["stop_reason"] = "watchdog_os_error"
        finally:
            if job is not None:
                windows.close(job)
            if thread is not None:
                windows.close(thread)
            for handle in handles.values():
                windows.close(handle)

    peak = max(peaks.values(), default=0)
    result.update(elapsed_seconds=round(elapsed, 3), peak_working_set_bytes=peak,
                  peak_working_set_mib=round(peak / windows_jobs.MIB, 2),
                  process_peak_working_set_bytes={str(pid): value for pid, value in peaks.items()})
    return result
