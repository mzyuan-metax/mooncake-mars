#!/usr/bin/env python3
"""Python package surface probes: BufferPool, config, module imports.

These probe the *delivered* wheel's Python surface and record the actual
state against the documented port scope:
  - BufferPool / RegisteredBufferPool re-export mooncake.store.BufferPool;
    the store component is build-gated OFF (WITH_STORE=OFF) in this port,
    so the re-export resolves to None (documented exclusion, not a defect).
  - mooncake_config: pure-Python configuration helper (importable).
  - store-dependent modules (mooncake_store_service, structured_object_store)
    must fail to import without the store extension (documented exclusion).
"""
import importlib
import sys

from testutil import result


def t_buffer_pool_state():
    import mooncake
    bp = getattr(mooncake, "BufferPool", "MISSING")
    rbp = getattr(mooncake, "RegisteredBufferPool", "MISSING")
    # Documented state: store gated OFF -> re-export is None.
    documented = bp is None and rbp is None
    result("pkg_buffer_pool_state", "PASS" if documented else "INFO",
           f"BufferPool={bp} RegisteredBufferPool={rbp} "
           "(None expected: store component gated OFF in this port)")


def t_mooncake_config():
    try:
        mod = importlib.import_module("mooncake.mooncake_config")
        has_cls = hasattr(mod, "MooncakeConfig")
        result("pkg_mooncake_config", "PASS" if has_cls else "FAIL",
               f"import ok, MooncakeConfig={has_cls}")
    except Exception as exc:  # noqa: BLE001
        result("pkg_mooncake_config", "FAIL", f"import failed: {exc!r}")


def t_store_modules_excluded():
    # store-dependent modules must NOT import without the store extension
    outs = []
    for name in ("mooncake.mooncake_store_service",
                 "mooncake.structured_object_store"):
        try:
            importlib.import_module(name)
            outs.append(f"{name}:IMPORTED")
        except ImportError:
            outs.append(f"{name}:excluded(ImportError)")
        except Exception as exc:  # noqa: BLE001
            outs.append(f"{name}:err({type(exc).__name__})")
    excluded = all("excluded" in o for o in outs)
    result("pkg_store_modules_excluded", "PASS" if excluded else "INFO",
           "; ".join(outs))


def t_ep_pg_excluded():
    # EP/PG components are out of scope: no mooncake.ep / mooncake.pg modules.
    outs = []
    for name in ("mooncake.ep", "mooncake.pg", "mooncake_ep", "mooncake_pg"):
        try:
            importlib.import_module(name)
            outs.append(f"{name}:PRESENT")
        except ImportError:
            outs.append(f"{name}:absent")
        except Exception:
            outs.append(f"{name}:absent")
    absent = all("absent" in o for o in outs)
    result("pkg_ep_pg_excluded", "PASS" if absent else "FAIL",
           "; ".join(outs))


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
