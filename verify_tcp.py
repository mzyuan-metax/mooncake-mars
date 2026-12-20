#!/usr/bin/env python3
"""Mooncake transfer-engine TCP data-consistency verification (Mars HTHPCC port).

Track-1 verification: transfer semantics correctness == byte-exact data
consistency across a TCP transfer between two engine segments (loopback).
Metadata mode P2PHANDSHAKE (no etcd/redis/http server required).
"""
import os
import sys
import random
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mooncake.engine import TransferEngine  # noqa: E402

CAP = 64 * 1024 * 1024
PROTO = os.getenv("PROTOCOL", "tcp")
META = os.getenv("MC_METADATA_SERVER", "P2PHANDSHAKE")
random.seed(int(os.getenv("SEED", "42")))

failures = []


def check(cond, msg):
    if cond:
        print(f"  [ok] {msg}")
    else:
        print(f"  [FAIL] {msg}")
        failures.append(msg)


def rand_bytes(n):
    return bytes(random.getrandbits(8) for _ in range(n))


def to_bytes(x):
    return bytes(x) if not isinstance(x, bytes) else x


print(f"== mooncake TCP verify: protocol={PROTO} metadata={META} ==")

# ---- target segment ----
target = TransferEngine()
r = target.initialize("127.0.0.1:12345", META, PROTO, "")
check(r == 0, f"target.initialize rc={r}")
target_name = f"127.0.0.1:{target.get_rpc_port()}"
target_buf = target.allocate_managed_buffer(CAP)
check(target_buf != 0, f"target.allocate_managed_buffer=0x{target_buf:x}")
print(f"  target segment: {target_name} buf=0x{target_buf:x}")

# ---- initiator segment ----
init = TransferEngine()
r = init.initialize("127.0.0.1:12347", META, PROTO, "")
check(r == 0, f"initiator.initialize rc={r}")
init_name = f"127.0.0.1:{init.get_rpc_port()}"
init_buf = init.allocate_managed_buffer(CAP)
check(init_buf != 0, f"initiator.allocate_managed_buffer=0x{init_buf:x}")
print(f"  initiator segment: {init_name} buf=0x{init_buf:x}")

# ---- discover target buffer via metadata ----
dst_addr = init.get_first_buffer_address(target_name)
check(dst_addr != 0, f"get_first_buffer_address(target)=0x{dst_addr:x}")

# ---- Test 1: random-size write/read cycles (byte-exact) ----
print("Test 1: random-size sync write/read cycles")
N = int(os.getenv("CYCLES", "50"))
mismatch = 0
for i in range(N):
    ln = random.randint(16, 4096)
    data = rand_bytes(ln)
    assert init.write_bytes_to_buffer(init_buf, data, ln) == 0
    w = init.transfer_sync_write(target_name, init_buf, dst_addr, ln)
    if w != 0:
        mismatch += 1
        continue
    assert init.write_bytes_to_buffer(init_buf, bytes(ln), ln) == 0  # clear local
    rd = init.transfer_sync_read(target_name, init_buf, dst_addr, ln)
    if rd != 0:
        mismatch += 1
        continue
    back = to_bytes(init.read_bytes_from_buffer(init_buf, ln))
    if back != data:
        mismatch += 1
check(mismatch == 0, f"{N} random cycles byte-exact (mismatches={mismatch})")

# ---- Test 2: batch write/read ----
print("Test 2: batch sync write/read")
B = 64
OFF = 8192
src_list = [init_buf + i * OFF for i in range(B)]
dst_list = [dst_addr + i * OFF for i in range(B)]
datalist = [rand_bytes(random.randint(32, 1024)) for _ in range(B)]
lenlist = [len(d) for d in datalist]
for j in range(B):
    assert init.write_bytes_to_buffer(src_list[j], datalist[j], lenlist[j]) == 0
bw = init.batch_transfer_sync_write(target_name, src_list, dst_list, lenlist)
check(bw == 0, f"batch_transfer_sync_write rc={bw}")
for j in range(B):
    assert init.write_bytes_to_buffer(src_list[j], bytes(lenlist[j]), lenlist[j]) == 0
br = init.batch_transfer_sync_read(target_name, src_list, dst_list, lenlist)
check(br == 0, f"batch_transfer_sync_read rc={br}")
bbad = sum(
    1 for j in range(B) if to_bytes(init.read_bytes_from_buffer(src_list[j], lenlist[j])) != datalist[j]
)
check(bbad == 0, f"batch byte-exact ({B} buffers, bad={bbad})")

# ---- Test 3: large transfer + throughput ----
print("Test 3: large transfer (throughput sanity)")
for sz in (1 << 20, 8 << 20):
    data = rand_bytes(sz)
    assert init.write_bytes_to_buffer(init_buf, data, sz) == 0
    t0 = time.time()
    w = init.transfer_sync_write(target_name, init_buf, dst_addr, sz)
    t1 = time.time()
    assert init.write_bytes_to_buffer(init_buf, bytes(sz), sz) == 0
    rd = init.transfer_sync_read(target_name, init_buf, dst_addr, sz)
    t2 = time.time()
    ok = (w == 0 and rd == 0
          and to_bytes(init.read_bytes_from_buffer(init_buf, sz)) == data)
    gbps = (sz * 8 / 1e9) / max(t1 - t0, 1e-9)
    check(ok, f"{sz>>20}MiB write+read byte-exact (write {gbps:.2f} Gbps, {(t2-t0)*1e3:.1f} ms)")

# ---- Summary ----
print("=" * 50)
if failures:
    print(f"VERIFY_TCP_FAIL ({len(failures)} failures)")
    for f in failures:
        print("  -", f)
    sys.exit(1)
print("VERIFY_TCP_PASS")