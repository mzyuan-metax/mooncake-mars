# mooncake-mars

## 1. Overview

Mooncake Transfer Engine is the data-transfer library of Mooncake, a KVCache-centric
disaggregated architecture for large-scale LLM inference and training. It provides a
unified, high-performance point-to-point data movement layer: a C++ core with
pluggable transport backends (TCP, RDMA, and others upstream) plus a Python binding
surface used by KV-cache connectors and disaggregated serving stacks. This repository
is the source port of the Mooncake **transfer engine** component to the Mars HTHPCC
platform: upstream source moved as-is with removal-style adaptation (vendor-specific
transport backends removed, EP/PG components excluded), built host-side with g++,
with the GPU memory semantics routed through the cu-bridge CUDA-compatible runtime.

> Upstream: [kvcache-ai/Mooncake](https://github.com/kvcache-ai/Mooncake) (Apache-2.0).
> Port methodology, version identifiers, and build/verification details: [AGENTS.md](AGENTS.md).

### Versions

| Branch | Upstream version | Highlights |
|---|---|---|
| `main` | 0.3.12 | Transfer engine core + TCP backend + Python bindings; Mars HTHPCC source-port baseline (Mars adaptation and performance iterations land here) |
| `0.3.12` | 0.3.12 | Version branch matching the upstream tag (tree-equivalent to `main`; covered by `main` testing) |

## 2. Features

**Supported**:
- Transfer Engine core: segment management, memory registration (host memory),
  synchronous / batch / asynchronous transfers, transfer status queries, topology
  discovery; metadata service via P2PHANDSHAKE (no central server).
- **TCP transport backend**: built and data-consistency verified on the Mars GPU
  platform (random / batch / large-block transfers byte-exact; loopback throughput
  observed in `mars/PERF.md`).
- Python binding surface: `mooncake.engine.TransferEngine` — initialize /
  register_memory / allocate_managed_buffer / transfer_sync_write /
  transfer_sync_read / batch_transfer_* / transfer_submit_write /
  transfer_check_status / send_probe and the full delivered API (see
  `mars/reports/api-coverage.md`).
- RDMA transport backend: source participates in the build (ibverbs); usable in
  environments with a working RDMA device and user-space provider stack (not
  present in the current Mars test environment — see known limitations).
- CUDA-compatible runtime path: CUDA-style runtime API surface provided through
  cu-bridge for host-side and basic device-memory allocation/copy semantics
  (the `*_on_cuda` stream-anchored transfer APIs are not exposed in the delivered
  host-side build — see `mars/docs/KNOWN-ISSUES.md` KI-5).
- CLI: `transfer_engine_topology_dump` (topology export) and
  `mooncake_http_metadata_server` (standalone Python HTTP metadata service).

**Not supported / known limitations**:
- GPU memory GPUDirect RDMA (requires Mellanox NIC + peermem kernel support; not
  available on the Mars platform).
- cuMEM VMM allocator / NVLink / MNNVL fabric (no cuMem VMM API in the compatible
  layer; no NVLink).
- NVMe-oF (cuFile, vendor-proprietary).
- Upstream optional third-party GPU vendor-specific transport/allocator backends
  (bound to that vendor's SDK, not applicable to the Mars platform; removed — the
  Mars port uses the CUDA-compatible runtime path).
- `*_on_cuda` stream-anchored transfer APIs (USE_CUDA-gated; a USE_CUDA build on
  Mars is blocked by the architecturally-excluded device-transport component —
  KI-5 deep-dive, tracked as "initially not supported").
- Device-side cross-GPU spin signaling (platform-level infeasible; cross-GPU
  coordination goes through host-side orchestration).
- EP (expert-parallel) / PG (process-group) components (independent components,
  out of scope; excluded, including their Python modules).
- mooncake-store component (source retained, build-gated OFF; `BufferPool`
  re-export resolves to None).
- etcd / redis / HTTP metadata backends (build-gated OFF in the offline build;
  P2PHANDSHAKE is the delivered metadata mode).
- `mooncake_master` / `mooncake_client` / `transfer_engine_bench` /
  `mc_store_rest_server` console scripts (upstream C++ binaries not packaged in
  this wheel / store component excluded — see `mars/reports/cli-coverage.md`).

## 3. Functionality

Core capabilities: point-to-point KV-cache/data movement between engine segments
(host memory, TCP transport), batch and asynchronous transfer with status
polling, memory registration for user buffers, topology discovery, and probe/
notify reachability helpers — the data-plane layer consumed by disaggregated
serving stacks (e.g. KV-cache connectors).

Test coverage (delivered categories only; full ledgers in `mars/reports/`,
reproducible via `mars/tests/run_all.sh`):

- **Function API**: 31/34 items supported — coverage **91.2%**; all 30 delivered
  `TransferEngine` methods verified byte-exact over TCP loopback (random 200
  rounds / batch-64 / 1+8 MiB / bidirectional / async completion / open-close
  cycles); 3 items not supported (store / EP-PG component exclusions); 3 items
  initially-not-supported (`*_on_cuda` GPU memory semantics, deep-dived and
  scoped, not counted in the denominator).
- **CLI**: 2/6 entry points supported — coverage **33.3%**
  (`transfer_engine_topology_dump`, `mooncake_http_metadata_server` verified;
  the remaining 4 are documented packaging/component-exclusion gaps).

Operator / service-API / Web-UI categories do not apply (transfer library, no
GPU compute kernels, no service protocol surface, no web UI).

## 4. Prompt

A compact, copy-paste prompt (full version with constraints: `mars/PROMPT.md`):

```text
Build, test, and maintain mooncake-mars (Mooncake Transfer Engine → Mars HTHPCC).
Host-side C++ build (g++) with CMake: -DWITH_TE=ON -DUSE_TCP=ON -DWITH_STORE=OFF
-DWITH_EP=OFF -DUSE_HTTP=OFF plus an offline dependency prefix; assemble the
wheel (engine.so + libasio.so into mooncake/) and install with pip --no-deps.
Verify with `bash mars/tests/run_all.sh` (expects FUNCTIONAL_TESTS_PASS; TCP
loopback byte-exact transfers, P2PHANDSHAKE metadata). Respect port red lines:
no vendor identifiers, no GPU model numbers in published text, no SDK version
numbers in README, zero CI, no ops credentials.
```

## 5. Build

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DWITH_TE=ON -DWITH_STORE=OFF -DWITH_EP=OFF -DWITH_P2P_STORE=OFF \
  -DWITH_STORE_RUST=OFF -DWITH_RUST_EXAMPLE=OFF -DWITH_STORE_GO=OFF \
  -DUSE_TCP=ON -DUSE_HTTP=OFF \
  -DBUILD_UNIT_TESTS=OFF -DBUILD_EXAMPLES=OFF -DBUILD_BENCHMARK=OFF \
  -DPython3_EXECUTABLE=$HOME/fa-venv/bin/python \
  -DCMAKE_PREFIX_PATH=$HOME/mooncake-deps/usr \
  -DCMAKE_CXX_FLAGS=-I$HOME/mooncake-deps/usr/include \
  -DCMAKE_SHARED_LINKER_FLAGS=-L$HOME/mooncake-deps/usr/lib \
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5
cmake --build build --parallel 16
```

Full build environment, dependency prefix construction, and real-machine notes:
[mars/QUICK_START.md](mars/QUICK_START.md) and [AGENTS.md](AGENTS.md) §4.

## 6. Verify

```bash
bash mars/tests/run_all.sh          # full suite (api/loopback/backend/pkg/cli/gpu)
python verify_tcp.py                # minimal TCP data-consistency smoke
```

Test conditions: Mars GPU platform; TCP transport; P2PHANDSHAKE metadata;
loopback two-engine transfers. Detailed conditions, per-item data, and
reproduction steps: [AGENTS.md](AGENTS.md) §6 and `mars/reports/`.

## 7. Run (Demo)

```bash
pip install mooncake_transfer_engine-*.whl
python verify_tcp.py   # two-engine TCP write/read-back consistency demo
```

```python
from mooncake.engine import TransferEngine
target = TransferEngine()
target.initialize("127.0.0.1:12345", "P2PHANDSHAKE", "tcp", "")
buf = target.allocate_managed_buffer(64 * 1024 * 1024)
# peer segment: transfer_sync_write / transfer_sync_read (see mars/docs/api-surface.md)
```

Detailed run instructions and package-name notes: `mars/QUICK_START.md`.

## 8. Requirements

- **Hardware**: Mars GPU platform (driver installed); no RDMA device required
  (TCP transport path); no special GPU feature required for the delivered surface.
- **Software**: HTHPCC SDK ≥ 3.10 (cu-bridge toolchain present for the GPU
  memory-semantics route); Ubuntu 22.04-class Linux; Python ≥ 3.10 (3.12 used).
- **Key dependencies** (exact versions in [mars/DEPS.md](mars/DEPS.md) /
  [mars/requirements.txt](mars/requirements.txt); install via
  [mars/scripts/install_deps.sh](mars/scripts/install_deps.sh)):

| Component | Version |
|---|---|
| gflags / glog | 2.2.2 / 0.7.1 |
| jsoncpp / yaml-cpp | 1.9.6 / 0.8.0 |
| libnuma (numactl source build) | 2.0.16 |
| ibverbs / libnl (deb-extracted) | rdma-core 39.0 / 3.5.0 |
| asio (standalone headers) | 1.30.2 |
| yalantinglibs / pybind11 | upstream submodules |
| aiohttp / requests / msgpack (Python runtime) | 3.14.5 / 2.34.2 / 1.2.4 |

## 9. Release status

Each version is published as a tag with a prebuilt wheel attached; see the
[Releases](../../releases) page. License and citation: see
[LICENSE](LICENSE-APACHE) (Apache-2.0); if this work helps your research, please
cite the original work (Mooncake, FAST'25 — bibtex in the upstream repository
README and [FAST25-release](FAST25-release)).

## Disclaimer / 免责声明

本仓库代码基于上游开源项目适配修改，仅供研究测试使用。运行产生的任何系统异常、GPU 硬件损坏、数据丢失等风险，均由使用者自行承担，仓库维护者不承担相关责任。使用即表示同意本声明。联系邮箱：labelnet@foxmail.com。

The code in this repository is adapted from upstream open-source projects for research and testing only. Users shall bear all risks including system exceptions, GPU hardware damage, data loss, etc. The maintainers are not liable for any damages. By using this code, you agree to this disclaimer. Contact: labelnet@foxmail.com.
