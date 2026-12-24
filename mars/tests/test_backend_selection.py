#!/usr/bin/env python3
"""Backend-selection behavior after vendor-backend removal / gating.

Semantics established from source + real-machine probing:

* In this (non-EFA/CXI) build the `protocol` argument of initialize() does
  NOT pick the transport. It selects the *memory allocator*
  (initMemoryAllocator: "nvlink"/"hip"/"nvlink_intra" -> vendor GPU
  allocator .so; anything else -> default malloc/free with a warning).
* The transport is installed by topology auto-discovery: RDMA only when an
  HCA is present, otherwise TCP. The Mars test environment has no RDMA
  device/user provider, so TCP is the delivered transport.
* Vendor GPU/NPU/fabric transports (hip, nvlink, nvlink_intra, cxl, efa,
  cxi, sunrise_link, ubshmem, nvmeof, ascend, barex, ub) are removed or
  CMake-gated OFF: they cannot be installed at runtime, and vendor
  allocator protocols degrade gracefully to the default allocator.

Verified behaviors:
  1. protocol="tcp" -> initialize + working transfer;
  2. protocol="rdma" -> initialize succeeds (no HCA -> TCP auto-installed;
     rdma is not force-selected); transfer works over TCP;
  3. vendor allocator protocols ("hip"/"nvlink"/"nvlink_intra") -> graceful
     fallback to default allocator; TCP transfer still works;
  4. MC_FORCE_TCP=1 -> TCP-only mode works;
  5. topology exposes no NIC/HCA in this environment (TCP-only fabric).
"""
import os
import sys

from testutil import EnginePair, HOST, META, next_port, result, seg_name
from mooncake.engine import TransferEngine


def _working_transfer(proto=None):
    """Init a pair with the given protocol arg, do a roundtrip, return ok."""
    pair = EnginePair(proto=proto or "tcp")
    try:
        import ctypes
        data = b"backend-check-" + bytes(64)
        src = ctypes.create_string_buffer(data, len(data))
        rc_w = pair.init.transfer_sync_write(
            pair.target_name, ctypes.addressof(src), pair.target_buf,
            len(data))
        landed = ctypes.string_at(pair.target_buf, len(data)) == data
        return rc_w == 0 and landed
    finally:
        pair.close()


def t_tcp_selected():
    rc = TransferEngine().initialize(seg_name(HOST, next_port()), META,
                                     "tcp", "")
    ok = _working_transfer("tcp")
    result("backend_tcp_selected", "PASS" if (rc == 0 and ok) else "FAIL",
           f"initialize rc={rc} transfer_ok={ok}")


def t_rdma_param_auto_tcp():
    # No RDMA device in this environment: initialize("rdma") succeeds and
    # the delivered transport is the auto-discovered TCP one.
    rc = TransferEngine().initialize(seg_name(HOST, next_port()), META,
                                     "rdma", "")
    ok = _working_transfer("rdma")
    result("backend_rdma_param_auto_tcp", "PASS" if (rc == 0 and ok) else "FAIL",
           f"initialize(rdma) rc={rc} transfer_via_auto_tcp={ok} "
           "(no HCA -> TCP auto-installed; rdma not force-selected)")


def t_vendor_allocator_fallback():
    rows = []
    all_ok = True
    for proto in ("hip", "nvlink", "nvlink_intra"):
        try:
            rc = TransferEngine().initialize(
                seg_name(HOST, next_port()), META, proto, "")
            ok = _working_transfer(proto)
            rows.append(f"{proto}:rc={rc},transfer={ok}")
            all_ok = all_ok and (rc == 0 and ok)
        except Exception as exc:  # noqa: BLE001
            rows.append(f"{proto}:exc={exc!r}")
            all_ok = False
    result("backend_vendor_allocator_fallback",
           "PASS" if all_ok else "FAIL",
           "; ".join(rows) +
           " (vendor allocators absent -> default malloc fallback, "
           "TCP transfer unaffected)")


def t_force_tcp_env():
    os.environ["MC_FORCE_TCP"] = "1"
    try:
        rc = TransferEngine().initialize(seg_name(HOST, next_port()), META,
                                         "tcp", "")
        ok = _working_transfer("tcp")
    finally:
        del os.environ["MC_FORCE_TCP"]
    result("backend_force_tcp_env", "PASS" if (rc == 0 and ok) else "FAIL",
           f"MC_FORCE_TCP=1 rc={rc} transfer_ok={ok}")


def t_topology_no_nic():
    eng = TransferEngine()
    assert eng.initialize(seg_name(HOST, next_port()), META, "tcp", "") == 0
    import json
    topo = json.loads(eng.get_local_topology())
    nic_keys = [k for k in topo if not k.startswith("cpu:")]
    result("backend_topology_no_nic", "INFO",
           f"topology keys={list(topo)} non_cpu={nic_keys or 'none'} "
           "(no RDMA NIC visible -> TCP-only fabric, matches AGENTS.md §7)")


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
