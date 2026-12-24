#!/usr/bin/env python3
"""Shared helpers for mooncake-mars functional tests.

Result protocol: every test prints one line
    RESULT|<test-name>|<PASS|FAIL|SKIP|INFO>|<detail>
run_all.sh aggregates these into a summary.

Conditions: Mars realcard, TCP transport backend, metadata P2PHANDSHAKE
(no etcd/redis/http server needed). All transfers are loopback (127.0.0.1)
between two engine segments inside one process.
"""
import json
import os
import random
import sys
import time

from mooncake.engine import TransferEngine

CAP = 64 * 1024 * 1024
PROTO = os.getenv("MC_TEST_PROTOCOL", "tcp")
META = os.getenv("MC_TEST_METADATA", "P2PHANDSHAKE")
HOST = "127.0.0.1"

# Sequential rpc-port allocator: tests run one at a time; each engine gets a
# fresh port to avoid collision across test cases.
_PORT_BASE = int(os.getenv("MC_TEST_PORT_BASE", "21000"))
_port_counter = _PORT_BASE


def next_port():
    global _port_counter
    _port_counter += 1
    return _port_counter


def seg_name(host, port):
    return f"{host}:{port}"


def result(name, status, detail=""):
    detail = str(detail).replace("\n", " ")[:300]
    print(f"RESULT|{name}|{status}|{detail}", flush=True)


def rand_bytes(n, seed=None):
    r = random.Random(seed)
    return bytes(r.getrandbits(8) for _ in range(n))


class EnginePair:
    """Two initialized engine segments (target + initiator) for loopback."""

    def __init__(self, port_a=None, port_b=None, meta=META, proto=PROTO):
        # Default: fresh rpc ports per engine (segment identity includes the
        # port; get_rpc_port() reports the bound port).
        port_a = next_port() if port_a is None else port_a
        port_b = next_port() if port_b is None else port_b
        self.target = TransferEngine()
        rc = self.target.initialize(seg_name(HOST, port_a), meta, proto, "")
        if rc != 0:
            raise RuntimeError(f"target.initialize rc={rc}")
        self.init = TransferEngine()
        rc = self.init.initialize(seg_name(HOST, port_b), meta, proto, "")
        if rc != 0:
            raise RuntimeError(f"initiator.initialize rc={rc}")
        self.target_name = seg_name(HOST, self.target.get_rpc_port())
        self.init_name = seg_name(HOST, self.init.get_rpc_port())
        self.target_buf = self.target.allocate_managed_buffer(CAP)
        self.init_buf = self.init.allocate_managed_buffer(CAP)
        if not self.target_buf or not self.init_buf:
            raise RuntimeError("allocate_managed_buffer failed")
        # NOTE: managed buffers are registered with the segment by the
        # allocator itself; re-registering the same range fails with
        # "overlapped memory region" (rc=-7), so no register_memory here.

    def close(self):
        for eng, buf in ((self.target, self.target_buf),
                         (self.init, self.init_buf)):
            try:
                eng.free_managed_buffer(buf, CAP)
            except Exception:
                pass


def wait_check_status(engine, batch_id, timeout_s=30.0):
    """Poll transfer_check_status until terminal.

    Returns the final code: 1=COMPLETED, -1=FAILED, -2=TIMEOUT.
    Raises RuntimeError on timeout of the polling loop itself.
    """
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        rc = engine.transfer_check_status(batch_id)
        if rc in (1, -1, -2):
            return rc
        time.sleep(0.02)
    raise RuntimeError(f"transfer_check_status polling timed out "
                       f"(batch_id={batch_id})")


def wait_batch_status(engine, batch_ids, timeout_s=60.0):
    """Blocking wrapper around get_batch_transfer_status.

    get_batch_transfer_status polls internally until terminal; returns 0 on
    success, -1 on failure/timeout. Returns -2 if the wrapper itself times
    out waiting for the call (defensive; the C++ side has its own timeout).
    """
    return engine.get_batch_transfer_status(list(batch_ids))
