"""Process sampling, port allocation, and timing helpers for runtime smoke tests."""
import ctypes as C
import socket, time


def wait_for(fn, timeout, message):
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(0.02)
    raise RuntimeError(message)


def sample_process(process):
    class Counters(C.Structure):
        _fields_ = [("cb", W.DWORD), ("faults", W.DWORD)] + [
            (field, C.c_size_t) for field in ("peak", "working", "quota_peak_paged",
                                              "quota_paged", "quota_peak_nonpaged",
                                              "quota_nonpaged", "pagefile", "peak_pagefile")
        ]
    proc_times = C.WinDLL("kernel32", use_last_error=True).GetProcessTimes
    proc_times.argtypes = [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4
    process_memory = C.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    process_memory.argtypes = [W.HANDLE, C.POINTER(Counters), W.DWORD]
    handle = int(process._handle)
    created, exited, kernel, user = (W.FILETIME() for _ in range(4))
    mem = Counters()
    mem.cb = C.sizeof(mem)
    if not proc_times(handle, C.byref(created), C.byref(exited), C.byref(kernel), C.byref(user)):
        raise C.WinError(C.get_last_error())
    if not process_memory(handle, C.byref(mem), mem.cb):
        raise C.WinError(C.get_last_error())

    def ms(t):
        return ((t.dwHighDateTime << 32) + t.dwLowDateTime) / 10000

    return ms(kernel) + ms(user), mem.working, mem.peak


def unused_port(after=35000):
    for port in range(after, 49000):
        with closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as udp, \
             closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as tcp:
            try:
                udp.bind(("127.0.0.1", port))
                tcp.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("No local ports available for the isolated process.")


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=8)




def percentiles(samples):
    values = sorted(samples)
    return {"median_ms": round(statistics.median(values), 1),
            "p95_ms": round(values[(95 * len(values) + 99) // 100 - 1], 1),
            "max_ms": round(values[-1], 1)}


