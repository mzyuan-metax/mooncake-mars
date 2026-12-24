#!/usr/bin/env python3
"""CLI surface coverage: entry points shipped by the wheel.

The wheel declares six console scripts. Actual state in the delivered Mars
artifact:
  - transfer_engine_topology_dump : pure Python + engine -> functional;
  - mooncake_http_metadata_server : pure Python (aiohttp) metadata service;
    engine-side HTTP metadata plugin is build-gated OFF (USE_HTTP=OFF, no
    curl headers on the offline machine), so engine<->server e2e is out of
    scope; server-side smoke only;
  - mooncake_master / mooncake_client / transfer_engine_bench : thin wrappers
    around upstream C++ binaries that are NOT packaged in this wheel
    (separate build targets, not built for the Mars host-side delivery);
  - mc_store_rest_server : requires mooncake.store (component gated OFF).
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time

from testutil import result

PY = sys.executable
VENV_BIN = os.path.dirname(PY)


def _run(args, timeout=30):
    try:
        p = subprocess.run(args, capture_output=True, text=True,
                           timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return -99, "", "timeout"


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def t_topology_dump():
    rc, out, err = _run([PY, "-m", "mooncake.transfer_engine_topology_dump"])
    ok = rc == 0 and "Local topology" in out
    topo_ok = False
    if ok:
        try:
            body = out.split("Local topology:", 1)[1]
            json.loads(body)
            topo_ok = True
        except Exception:
            topo_ok = False
    result("cli_topology_dump", "PASS" if (ok and topo_ok) else "FAIL",
           f"rc={rc} json_topo={topo_ok} stderr_head={err[:120]!r}")


def t_cli_wrappers_binaries():
    # Wrappers exist as console scripts; underlying binaries not packaged.
    rows = []
    for name in ("mooncake_master", "mooncake_client", "transfer_engine_bench"):
        wrapper = os.path.join(VENV_BIN, name)
        exists = os.path.exists(wrapper)
        if exists:
            rc, out, err = _run([wrapper, "--help"], timeout=15)
            rows.append(f"{name}:wrapper={'y' if exists else 'n'},"
                        f"run_rc={rc}")
        else:
            rows.append(f"{name}:wrapper=missing")
    # Expected: wrappers present but binary missing -> non-zero rc / error.
    documented_gap = all("run_rc=" in r and "rc=0" not in r.split("run_rc=")[1]
                         for r in rows if "run_rc=" in r)
    result("cli_wrappers_binaries", "INFO" if documented_gap else "FAIL",
           "; ".join(rows) +
           " (upstream C++ binaries not packaged in Mars wheel)")


def t_http_metadata_server():
    # Server-side smoke: start, PUT/GET/DELETE metadata via HTTP.
    try:
        import aiohttp  # noqa: F401
    except ImportError:
        result("cli_http_metadata_server", "INFO",
               "aiohttp not installed in venv -> server module unusable")
        return
    port = _free_port()
    proc = subprocess.Popen(
        [PY, "-m", "mooncake.http_metadata_server",
         "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        # wait for listener
        up = False
        for _ in range(50):
            try:
                s = socket.create_connection(("127.0.0.1", port), timeout=1)
                s.close()
                up = True
                break
            except OSError:
                time.sleep(0.2)
        if not up:
            result("cli_http_metadata_server", "FAIL", "server did not start")
            return
        import requests
        base = f"http://127.0.0.1:{port}"
        r_put = requests.put(f"{base}/metadata?key=test-key",
                             data=b"test-value", timeout=5)
        r_get = requests.get(f"{base}/metadata?key=test-key", timeout=5)
        r_del = requests.delete(f"{base}/metadata?key=test-key",
                                timeout=5)
        ok = (r_put.status_code == 200 and r_get.status_code == 200
              and r_get.content == b"test-value" and r_del.status_code == 200)
        result("cli_http_metadata_server", "PASS" if ok else "FAIL",
               f"put={r_put.status_code} get={r_get.status_code} "
               f"body_match={r_get.content == b'test-value'} "
               f"del={r_del.status_code} "
               "(server-side only; engine HTTP plugin gated OFF)")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def t_store_rest_server():
    # Requires mooncake.store (gated OFF) -> documented exclusion.
    rc, out, err = _run([os.path.join(VENV_BIN, "mc_store_rest_server"),
                         "--help"], timeout=15)
    excluded = rc != 0 and ("mooncake.store" in err
                            or "No module named" in err
                            or "ImportError" in err)
    result("cli_store_rest_server", "INFO" if excluded else "FAIL",
           f"rc={rc} stderr_head={err[:160]!r} "
           "(store component gated OFF -> expected exclusion)")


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
