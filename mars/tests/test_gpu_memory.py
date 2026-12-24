#!/usr/bin/env python3
"""GPU memory semantics probe (cu-bridge CUDA-compatible runtime route).

The transfer engine's GPU-facing surface is the runtime-API layer
(cuda_alike.h: cudaMalloc/cudaMemcpy/cudaIpc/...) — not compute kernels.
The stream-anchored transfer APIs (*_on_cuda) are compiled only under
USE_CUDA. The delivered Mars wheel is a host-side build (USE_CUDA off), so
this probe records:
  1. whether *_on_cuda APIs are exposed by the installed engine;
  2. whether the cu-bridge CUDA-compatible runtime is linkable in principle
     (libsymbol_cu.so exports the cuda* runtime symbols);
  3. GPU visibility (device count) via the hc runtime, for the record.

If a USE_CUDA build is produced later, extend this file with a GPU loopback
transfer test (device buffers on both segments over the TCP transport).
"""
import ctypes
import ctypes.util
import os
import sys

from testutil import result


def t_on_cuda_api_presence():
    from mooncake.engine import TransferEngine
    methods = sorted(m for m in dir(TransferEngine) if "on_cuda" in m)
    if methods:
        result("gpu_on_cuda_presence", "PASS",
               f"USE_CUDA build: {methods}")
    else:
        result("gpu_on_cuda_presence", "INFO",
               "host-side build (USE_CUDA off): *_on_cuda not exposed; "
               "GPU memory semantics route not in delivered artifact")


def t_cubridge_runtime_linkable():
    # The cu-bridge compatibility runtime exports cuda* symbols in
    # libsymbol_cu.so (per-platform SDK layout). Record presence.
    candidates = [
        "/opt/hpcc/lib64/libsymbol_cu.so",
        ctypes.util.find_library("symbol_cu") or "",
    ]
    found = None
    for c in candidates:
        if c and os.path.exists(c):
            found = c
            break
    if not found:
        result("gpu_cubridge_linkable", "INFO",
               "libsymbol_cu.so not found at known paths")
        return
    try:
        lib = ctypes.CDLL(found)
        syms = ["cudaMalloc", "cudaFree", "cudaMemcpy", "cudaMemcpyAsync",
                "cudaStreamCreate", "cudaLaunchHostFunc",
                "cudaPointerGetAttributes", "cudaMemset"]
        missing = [s for s in syms if not hasattr(lib, s)]
        ok = not missing
        result("gpu_cubridge_linkable", "PASS" if ok else "INFO",
               f"{found} missing={missing or 'none'}")
    except OSError as exc:
        result("gpu_cubridge_linkable", "INFO", f"dlopen failed: {exc}")


def t_gpu_visibility():
    # Record device visibility through the hc runtime (informational; the
    # TCP host-side path does not require a GPU).
    try:
        lib = ctypes.CDLL("libhcruntime.so")
    except OSError:
        try:
            lib = ctypes.CDLL("/opt/hpcc/lib64/libhcruntime.so")
        except OSError as exc:
            result("gpu_visibility", "INFO", f"hc runtime not loadable: {exc}")
            return
    try:
        n = ctypes.c_int(-1)
        rc = lib.hcGetDeviceCount(ctypes.byref(n))
        result("gpu_visibility", "INFO",
               f"hcGetDeviceCount rc={rc} count={n.value}")
    except Exception as exc:  # noqa: BLE001
        result("gpu_visibility", "INFO", f"probe failed: {exc!r}")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("t_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
        except Exception as exc:  # noqa: BLE001
            result(getattr(t, "__name__", "?"), "FAIL", f"exception: {exc!r}")
            failed += 1
    sys.exit(1 if failed else 0)
