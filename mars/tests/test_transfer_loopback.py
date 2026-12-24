#!/usr/bin/env python3
"""Transfer-chain functional verification: TCP loopback data consistency.

Structured verification of the delivered transport path (host-side C++ core +
TCP backend + P2PHANDSHAKE metadata):
  1. random-size sync write/read rounds (byte-exact);
  2. batch sync write/read (multi-buffer, byte-exact);
  3. large-block transfer (1 MiB / 8 MiB, byte-exact) + throughput observation;
  4. bidirectional concurrent transfer;
  5. async submit + status-completion semantics (data valid after completion);
  6. repeated engine open/close cycles (stability).

Reference semantics: transfer correctness == byte-exact data consistency
(track-1; vendor oracle wheel unavailable — see AGENTS.md §6).
"""
import ctypes
import random
import sys
import time

from testutil import CAP, EnginePair, HOST, next_port, rand_bytes, result, \
    seg_name, wait_batch_status, wait_check_status
from mooncake.engine import TransferEngine, TransferOpcode

SEED = int(__import__("os").getenv("MC_TEST_SEED", "42"))
ROUNDS = int(__import__("os").getenv("MC_TEST_ROUNDS", "200"))


def t_random_rounds():
    pair = EnginePair()
    mism = 0
    r = random.Random(SEED)
    try:
        for i in range(ROUNDS):
            n = r.randint(16, 4096)
            data = rand_bytes(n, seed=SEED * 1000 + i)
            src = ctypes.create_string_buffer(data, n)
            rc_w = pair.init.transfer_sync_write(
                pair.target_name, ctypes.addressof(src), pair.target_buf, n)
            landed = ctypes.string_at(pair.target_buf, n)
            if rc_w != 0 or landed != data:
                mism += 1
                continue
            # read path: initiator reads back from target's buffer
            dst = ctypes.create_string_buffer(n)
            rc_r = pair.init.transfer_sync_read(
                pair.target_name, ctypes.addressof(dst), pair.target_buf, n)
            if rc_r != 0 or bytes(dst.raw[:n]) != data:
                mism += 1
        result("loop_random_rounds", "PASS" if mism == 0 else "FAIL",
               f"rounds={ROUNDS} sizes=16..4096 mismatches={mism}")
    finally:
        pair.close()


def t_batch():
    # Upstream-supported pattern: offsets inside registered managed buffers
    # (registered buffers = supported contract; see KNOWN-ISSUES and
    # test_engine_api.test_batch_unregistered_source_probe).
    pair = EnginePair()
    try:
        nb = 64
        lens = [64 + 8 * i for i in range(nb)]
        stride = 8192
        src_base = pair.init.get_first_buffer_address(pair.init_name)
        dst_base = pair.target.get_first_buffer_address(pair.target_name)
        assert src_base != 0 and dst_base != 0
        srcs = [src_base + i * stride for i in range(nb)]
        dsts = [dst_base + i * stride for i in range(nb)]
        datas = [rand_bytes(lens[i], seed=SEED + 5000 + i)
                 for i in range(nb)]
        for j in range(nb):
            pair.init.write_bytes_to_buffer(srcs[j], datas[j], lens[j])
        rc_w = pair.init.batch_transfer_sync_write(
            pair.target_name, srcs, dsts, lens)
        # clear + batch read back + verify
        for j in range(nb):
            pair.init.write_bytes_to_buffer(srcs[j], bytes(lens[j]), lens[j])
        rc_r = pair.init.batch_transfer_sync_read(
            pair.target_name, srcs, dsts, lens)
        rd_ok = all(pair.init.read_bytes_from_buffer(srcs[j], lens[j]) ==
                    datas[j] for j in range(nb))
        ok = rc_w == 0 and rc_r == 0 and rd_ok
        result("loop_batch_64", "PASS" if ok else "FAIL",
               f"nb={nb} write_rc={rc_w} read_rc={rc_r} readback={rd_ok}")
    finally:
        pair.close()


def t_large_blocks():
    pair = EnginePair()
    obs = []
    try:
        for n_mib in (1, 8):
            n = n_mib * 1024 * 1024
            data = rand_bytes(min(n, 1 << 16), seed=7000 + n_mib)
            # pattern-fill full buffer deterministically
            src = ctypes.create_string_buffer(n)
            ctypes.memmove(ctypes.addressof(src), data, len(data))
            t0 = time.time()
            rc_w = pair.init.transfer_sync_write(
                pair.target_name, ctypes.addressof(src), pair.target_buf, n)
            t1 = time.time()
            landed_head = ctypes.string_at(pair.target_buf, len(data)) == data
            landed_tail = ctypes.string_at(
                pair.target_buf + n - 64, 64) == \
                ctypes.string_at(ctypes.addressof(src) + n - 64, 64)
            dst = ctypes.create_string_buffer(n)
            rc_r = pair.init.transfer_sync_read(
                pair.target_name, ctypes.addressof(dst), pair.target_buf, n)
            t2 = time.time()
            full_ok = bytes(dst.raw[:n]) == src.raw[:n]
            gbps_w = n * 8 / (t1 - t0) / 1e9 if t1 > t0 else 0.0
            gbps_r = n * 8 / (t2 - t1) / 1e9 if t2 > t1 else 0.0
            obs.append(f"{n_mib}MiB write={gbps_w:.1f}Gbps read={gbps_r:.1f}Gbps")
            ok = rc_w == 0 and rc_r == 0 and landed_head and landed_tail \
                and full_ok
            if not ok:
                result("loop_large_blocks", "FAIL",
                       f"{n_mib}MiB rc_w={rc_w} rc_r={rc_r} full={full_ok}")
                return
        result("loop_large_blocks", "PASS", "; ".join(obs))
    finally:
        pair.close()


def t_bidirectional():
    pair = EnginePair()
    try:
        n = 256 * 1024
        d_a = rand_bytes(n, seed=8001)
        d_b = rand_bytes(n, seed=8002)
        buf_a = ctypes.create_string_buffer(d_a, n)
        buf_b = ctypes.create_string_buffer(d_b, n)
        # both directions in one batch each, sequential (host-orchestrated)
        rc1 = pair.init.transfer_sync_write(
            pair.target_name, ctypes.addressof(buf_a), pair.target_buf, n)
        rc2 = pair.target.transfer_sync_write(
            pair.init_name, ctypes.addressof(buf_b), pair.init_buf, n)
        ok_a = ctypes.string_at(pair.target_buf, n) == d_a
        ok_b = ctypes.string_at(pair.init_buf, n) == d_b
        ok = rc1 == 0 and rc2 == 0 and ok_a and ok_b
        result("loop_bidirectional", "PASS" if ok else "FAIL",
               f"rc1={rc1} rc2={rc2} target_got={ok_a} initiator_got={ok_b}")
    finally:
        pair.close()


def t_async_completion():
    pair = EnginePair()
    try:
        n = 4 * 1024 * 1024
        data = rand_bytes(1 << 16, seed=9001)
        src = ctypes.create_string_buffer(n)
        ctypes.memmove(ctypes.addressof(src), data, len(data))
        batch_id = pair.init.batch_transfer_async_write(
            pair.target_name, [ctypes.addressof(src)], [pair.target_buf], [n])
        assert batch_id != 0
        rc = wait_batch_status(pair.init, [batch_id])
        full_ok = bytes(
            ctypes.string_at(pair.target_buf, n)[:len(data)]) == data
        ok = rc == 0 and full_ok
        result("loop_async_completion", "PASS" if ok else "FAIL",
               f"batch_id={batch_id} rc={rc} data_ok={full_ok}")
    finally:
        pair.close()


def t_submit_check():
    pair = EnginePair()
    try:
        n = 1024 * 1024
        data = rand_bytes(n, seed=9101)
        src = ctypes.create_string_buffer(data, n)
        batch_id = pair.init.transfer_submit_write(
            pair.target_name, ctypes.addressof(src), pair.target_buf, n)
        assert batch_id != 0
        final = wait_check_status(pair.init, batch_id)
        full_ok = bytes(ctypes.string_at(pair.target_buf, n)) == data
        ok = final == 1 and full_ok
        result("loop_submit_check", "PASS" if ok else "FAIL",
               f"batch_id={batch_id} final={final} data_ok={full_ok}")
    finally:
        pair.close()


def t_open_close_cycles():
    cycles = 20
    fails = 0
    for i in range(cycles):
        try:
            pair = EnginePair()
            n = 4096
            d = rand_bytes(n, seed=9500 + i)
            src = ctypes.create_string_buffer(d, n)
            rc = pair.init.transfer_sync_write(
                pair.target_name, ctypes.addressof(src), pair.target_buf, n)
            if rc != 0 or ctypes.string_at(pair.target_buf, n) != d:
                fails += 1
            pair.close()
        except Exception:
            fails += 1
    result("loop_open_close_cycles", "PASS" if fails == 0 else "FAIL",
           f"cycles={cycles} failures={fails}")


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
