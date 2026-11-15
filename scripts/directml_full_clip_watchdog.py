"""Run a bounded trial arm in a Windows job, including Python launcher children."""

from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import math
import os
from pathlib import Path
import shutil
import subprocess
import time


MIB = 1024**2
PRESTART_MINIMUM = 1024 * MIB
RUNNING_MINIMUM = 512 * MIB
_JOB_PROCESS_IDS = 3
_JOB_ACCOUNTING = 1
_JOB_EXTENDED_LIMITS = 9
_KILL_ON_JOB_CLOSE = 0x2000
_CREATE_SUSPENDED = 0x0004
_MORE_DATA = 234
_SYNCHRONIZE = 0x100000
_PROCESS_QUERY_ACCESS = _SYNCHRONIZE | 0x1410
_PROCESS_QUERY_LIMITED = _SYNCHRONIZE | 0x1000
_PROCESS_COMMAND_LINE_INFO = 60


class _MemoryStatus(c.Structure):
    _fields_ = [("length", w.DWORD), ("load", w.DWORD)] + [(name, c.c_uint64) for name in (
        "total_physical", "available_physical", "total_page_file", "available_page_file",
        "total_virtual", "available_virtual", "available_extended_virtual",
    )]


class _BasicLimits(c.Structure):
    _fields_ = [("process_user_limit", c.c_longlong), ("job_user_limit", c.c_longlong),
                ("flags", w.DWORD), ("minimum_working_set", c.c_size_t),
                ("maximum_working_set", c.c_size_t), ("active_process_limit", w.DWORD),
                ("affinity", c.c_size_t), ("priority_class", w.DWORD), ("scheduling_class", w.DWORD)]


class _JobLimits(c.Structure):
    _fields_ = [("basic", _BasicLimits), ("io_counters", c.c_uint64 * 6)] + [
        (name, c.c_size_t) for name in ("process_commit_limit", "job_commit_limit", "peak_process_commit", "peak_job_commit")
    ]


class _JobAccounting(c.Structure):
    _fields_ = [(name, c.c_longlong) for name in ("user_time", "kernel_time", "period_user_time", "period_kernel_time")] + [
        (name, w.DWORD) for name in ("page_faults", "total_processes", "active_processes", "terminated_processes")
    ]


class _ProcessMemory(c.Structure):
    _fields_ = [("length", w.DWORD), ("page_faults", w.DWORD)] + [(name, c.c_size_t) for name in (
        "peak_working_set", "working_set", "peak_paged", "paged", "peak_nonpaged", "nonpaged",
        "page_file", "peak_page_file",
    )]


class _UnicodeString(c.Structure):
    _fields_ = [("length", c.c_ushort), ("max_length", c.c_ushort), ("buffer", c.c_void_p)]


class _Windows:
    def __init__(self):
        kernel = c.WinDLL("kernel32", use_last_error=True)
        ntdll = c.WinDLL("ntdll")

        def bind(library, name, result, *parameters):
            function = getattr(library, name)
            function.restype, function.argtypes = result, parameters
            return function

        self.memory_status = bind(kernel, "GlobalMemoryStatusEx", w.BOOL, c.POINTER(_MemoryStatus))
        self.job_open = bind(kernel, "CreateJobObjectW", w.HANDLE, c.c_void_p, w.LPCWSTR)
        self.job_set = bind(kernel, "SetInformationJobObject", w.BOOL, w.HANDLE, c.c_int, c.c_void_p, w.DWORD)
        self.job_query = bind(kernel, "QueryInformationJobObject", w.BOOL, w.HANDLE, c.c_int,
                              c.c_void_p, w.DWORD, c.POINTER(w.DWORD))
        self.job_assign = bind(kernel, "AssignProcessToJobObject", w.BOOL, w.HANDLE, w.HANDLE)
        self.job_terminate = bind(kernel, "TerminateJobObject", w.BOOL, w.HANDLE, w.UINT)
        self.resume = bind(kernel, "ResumeThread", w.DWORD, w.HANDLE)
        self.open = bind(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
        self.close = bind(kernel, "CloseHandle", w.BOOL, w.HANDLE)
        self.image = bind(kernel, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD,
                          w.LPWSTR, c.POINTER(w.DWORD))
        self.process_memory = bind(kernel, "K32GetProcessMemoryInfo", w.BOOL, w.HANDLE,
                                   c.POINTER(_ProcessMemory), w.DWORD)
        self.process_info = bind(ntdll, "NtQueryInformationProcess", w.LONG, w.HANDLE, w.ULONG,
                                 c.c_void_p, w.ULONG, c.POINTER(w.ULONG))

    def available(self):
        status = _MemoryStatus()
        status.length = c.sizeof(status)
        if not self.memory_status(c.byref(status)):
            raise c.WinError(c.get_last_error())
        return status.available_physical

    def configure_job(self):
        job = self.job_open(None, None)
        if not job:
            raise c.WinError(c.get_last_error())
        limits = _JobLimits()
        limits.basic.flags = _KILL_ON_JOB_CLOSE
        if not self.job_set(job, _JOB_EXTENDED_LIMITS, c.byref(limits), c.sizeof(limits)):
            error = c.WinError(c.get_last_error())
            self.close(job)
            raise error
        return job

    def pids(self, job):
        slots = 16
        while True:
            head_size = 2 * c.sizeof(w.DWORD)
            data = c.create_string_buffer(head_size + slots * c.sizeof(c.c_size_t))
            if self.job_query(job, _JOB_PROCESS_IDS, data, c.sizeof(data), None):
                length = w.DWORD.from_buffer(data, c.sizeof(w.DWORD)).value
                return list((c.c_size_t * length).from_buffer(data, head_size))
            error = c.get_last_error()
            if error != _MORE_DATA:
                raise c.WinError(error)
            slots = max(slots * 2, w.DWORD.from_buffer(data).value)

    def command_line(self, handle):
        length = w.ULONG()
        self.process_info(handle, _PROCESS_COMMAND_LINE_INFO, None, 0, c.byref(length))
        if not c.sizeof(_UnicodeString) <= length.value <= 2**18:
            return ""
        data = c.create_string_buffer(length.value)
        if self.process_info(handle, _PROCESS_COMMAND_LINE_INFO, data, c.sizeof(data), c.byref(length)) != 0:
            return ""
        value = _UnicodeString.from_buffer(data)
        address = c.addressof(data)
        if not value.buffer or value.buffer < address or value.buffer + value.length > address + c.sizeof(data):
            return ""
        return c.wstring_at(value.buffer, value.length // c.sizeof(c.c_wchar))

    def describe(self, handle, pid, is_root):
        path = c.create_unicode_buffer(32768)
        length = w.DWORD(len(path))
        image = path.value if self.image(handle, 0, path, c.byref(length)) else None
        command = self.command_line(handle).casefold()
        role = "arm" if is_root or "run_directml_full_clip.py" in command else "other"
        if any(name in command for name in ("native_person_box_onnx_worker.py", "directml_full_clip_worker.py")):
            role = "detector_worker"
        if "native_pose_onnx_worker.py" in command:
            role = "pose_worker"
        executable = Path(image) if image else None
        launcher = bool(executable and executable.parent.name.casefold() == "scripts"
                        and (executable.parent.parent / "pyvenv.cfg").is_file())
        return {"pid": pid, "image": image, "role": role, "is_venv_launcher": launcher,
                "peak_working_set_bytes": None}

    def peak_commit(self, job):
        limits = _JobLimits()
        if not self.job_query(job, _JOB_EXTENDED_LIMITS, c.byref(limits), c.sizeof(limits), None):
            raise c.WinError(c.get_last_error())
        return limits.peak_job_commit

    def active_processes(self, job):
        accounting = _JobAccounting()
        if not self.job_query(job, _JOB_ACCOUNTING, c.byref(accounting), c.sizeof(accounting), None):
            raise c.WinError(c.get_last_error())
        return accounting.active_processes


def _start_suspended(command, cwd, log):
    import _winapi
    import msvcrt

    executable = Path(command[0])
    if not executable.is_absolute():
        candidate = cwd / executable
        executable = candidate if candidate.is_file() else Path(shutil.which(command[0]) or candidate)
    executable = executable.resolve(strict=True)
    with open(os.devnull, "rb") as null:
        input_handle = msvcrt.get_osfhandle(null.fileno())
        output_handle = msvcrt.get_osfhandle(log.fileno())
        inherited = [input_handle, output_handle]
        startup = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESTDHANDLES,
                                         hStdInput=input_handle, hStdOutput=output_handle, hStdError=output_handle,
                                         lpAttributeList={"handle_list": inherited})
        for handle in inherited:
            os.set_handle_inheritable(handle, True)
        try:
            return _winapi.CreateProcess(str(executable), subprocess.list2cmdline([str(executable), *command[1:]]),
                                         None, None, True, _CREATE_SUSPENDED | _winapi.CREATE_NO_WINDOW,
                                         None, str(cwd), startup)
        finally:
            for handle in inherited:
                os.set_handle_inheritable(handle, False)


def run_monitored(command, *, cwd, log_path, deadline):
    """Run one arm against a shared monotonic deadline and retain process measurements."""
    if os.name != "nt":
        raise OSError("This trial watchdog requires Windows job objects")
    import _winapi

    if not math.isfinite(deadline):
        raise ValueError("A finite monotonic deadline is required")
    command = [os.fspath(arg) for arg in command]
    if not command:
        raise ValueError("An arm command is required")
    cwd = Path(cwd).resolve(strict=True)
    log_path = Path(log_path)
    windows = _Windows()
    started = time.monotonic()
    available = windows.available()
    minimum = available
    result = {"exit_code": None, "stop_reason": None, "prestart_available_mib": round(available / MIB, 2),
              "minimum_available_mib": None, "elapsed_seconds": None, "processes": [],
              "job_peak_commit_bytes": None}
    job = process = launch_thread = None
    root_pid = None
    assigned = False
    handles, observations = {}, {}

    def sample_processes():
        active = windows.pids(job)
        for pid in active:
            if pid not in handles:
                handle = windows.open(_PROCESS_QUERY_ACCESS, False, pid) or windows.open(_PROCESS_QUERY_LIMITED, False, pid)
                if handle:
                    handles[pid] = handle
                    observations[pid] = windows.describe(handle, pid, pid == root_pid)
            elif observations[pid]["image"] is None:
                observations[pid].update(windows.describe(handles[pid], pid, pid == root_pid))
        # Keep a handle for each sampled process so its OS high-water mark can
        # still be queried when it exits between two samples.
        for pid, handle in handles.items():
            info = _ProcessMemory()
            info.length = c.sizeof(info)
            if windows.process_memory(handle, c.byref(info), info.length) and info.peak_working_set:
                row = observations[pid]
                row["peak_working_set_bytes"] = max(row["peak_working_set_bytes"] or 0, info.peak_working_set)
        return active

    def wait_for_tree_exit(stop_at):
        while True:
            sample_processes()
            active = windows.active_processes(job)
            live = [handle for handle in handles.values()
                    if _winapi.WaitForSingleObject(handle, 0) == _winapi.WAIT_TIMEOUT]
            if not active and not live:
                return True
            remaining_ms = math.ceil((stop_at - time.monotonic()) * 1000)
            if remaining_ms <= 0:
                return False
            if live:
                _winapi.WaitForSingleObject(live[0], min(remaining_ms, 50))
            else:
                time.sleep(min(remaining_ms, 50) / 1000)

    try:
        if available < PRESTART_MINIMUM:
            result["stop_reason"] = "available_ram_below_1024_mib_before_start"
        elif started >= deadline:
            result["stop_reason"] = "shared_deadline_before_start"
        else:
            job = windows.configure_job()
            with log_path.open("xb") as log:
                process, launch_thread, root_pid, _ = _start_suspended(command, cwd, log)
                if not windows.job_assign(job, process):
                    raise c.WinError(c.get_last_error())
                assigned = True
                if windows.resume(launch_thread) == 0xFFFFFFFF:
                    raise c.WinError(c.get_last_error())
            while True:
                available = windows.available()
                minimum = min(minimum, available)
                sample_processes()
                if available < RUNNING_MINIMUM:
                    result["stop_reason"] = "available_ram_below_512_mib_during_run"
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    result["stop_reason"] = "shared_deadline_reached"
                    break
                state = _winapi.WaitForSingleObject(process, min(1000, math.ceil(remaining * 1000)))
                if state == _winapi.WAIT_OBJECT_0:
                    available = windows.available()
                    minimum = min(minimum, available)
                    if not wait_for_tree_exit(min(deadline, time.monotonic() + 2)):
                        result["stop_reason"] = "child_processes_remaining_after_arm_exit"
                    elif available < RUNNING_MINIMUM:
                        result["stop_reason"] = "available_ram_below_512_mib_during_run"
                    break
                if state != _winapi.WAIT_TIMEOUT:
                    raise OSError(f"Unexpected Windows wait result: {state}")
    except OSError as error:
        result["stop_reason"] = "watchdog_os_error"
        result["error"] = str(error)
    finally:
        try:
            if process is not None:
                if result["stop_reason"] is not None:
                    # Never signal programs outside the private job. Terminating the
                    # exact suspended process also covers a failed initial assignment.
                    killed_job = assigned and windows.job_terminate(job, 1)
                    if not killed_job and _winapi.WaitForSingleObject(process, 0) == _winapi.WAIT_TIMEOUT:
                        try:
                            _winapi.TerminateProcess(process, 1)
                        except OSError:
                            if _winapi.WaitForSingleObject(process, 0) == _winapi.WAIT_TIMEOUT:
                                raise
                    stop_at = time.monotonic() + 8
                    if assigned and not wait_for_tree_exit(stop_at):
                        raise OSError("Private trial process tree did not terminate")
                    remaining_ms = max(0, math.ceil((stop_at - time.monotonic()) * 1000))
                    if _winapi.WaitForSingleObject(process, remaining_ms) != _winapi.WAIT_OBJECT_0:
                        raise OSError("Trial launcher did not terminate")
                sample_processes()
                result["job_peak_commit_bytes"] = windows.peak_commit(job)
                result["exit_code"] = _winapi.GetExitCodeProcess(process)
        except OSError as error:
            if result["stop_reason"] is None:
                result["stop_reason"] = "watchdog_os_error"
            result["cleanup_error"] = str(error)
        finally:
            if process is not None:
                windows.close(launch_thread)
                windows.close(process)
            for handle in handles.values():
                windows.close(handle)
            if job is not None:
                windows.close(job)
    result["processes"] = sorted(observations.values(), key=lambda item: item["pid"])
    result["minimum_available_mib"] = round(minimum / MIB, 2)
    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return result
