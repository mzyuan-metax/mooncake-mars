# mooncake-mars

## 概述

Mooncake Transfer Engine is the data-transfer library of Mooncake, a KVCache-centric
disaggregated architecture for large-scale LLM inference and training. It provides a
unified, high-performance point-to-point data movement layer across heterogeneous
memory and network fabrics: a C++ core with pluggable transport backends (TCP, RDMA,
NVMe-oF, NVLink and others) plus a Python binding surface used by KV-cache connectors
and disaggregated serving stacks. This repository is the source port of the Mooncake
**transfer engine** component to the Mars HTHPCC platform.

> 上游源：[kvcache-ai/Mooncake](https://github.com/kvcache-ai/Mooncake)（Apache-2.0）。
> **Mars 版本**：`mooncake-transfer-engine0.3.12-hpcc3.10.2.6` ——
> 本仓发布版本标识；其余版本线信息见 tags 与 [AGENTS.md](AGENTS.md)。

## 特性

**支持**：
- Transfer Engine 核心：segment 管理、内存注册（host/device）、批量与异步传输、
  传输状态查询、拓扑发现；元数据服务支持 P2PHANDSHAKE（免中心服务器）/ etcd / redis。
- **TCP 传输后端**：在 Mars GPU 平台完成构建与数据一致性验证（随机/批量/大块传输
  字节级一致）。
- Python 绑定面：`mooncake.engine.TransferEngine`（initialize / register_memory /
  allocate_managed_buffer / transfer_sync_write / transfer_sync_read /
  batch_transfer_* / *_on_cuda 等完整 API）。
- RDMA 传输后端：源码参与构建（基于 ibverbs）；在具备可用 RDMA 设备与用户态
  provider 栈的环境中可用（当前 Mars 测试环境未提供，见已知限制）。
- CUDA 兼容运行时路径：经 cu-bridge 提供 CUDA 风格 runtime API，用于主机侧内存与
  设备内存的基本分配/拷贝语义。

**不支持 / 已知限制**：
- GPU 内存 GPUDirect RDMA（需 Mellanox NIC + peermem 内核支持；Mars 平台不具备）。
- cuMEM VMM 分配器 / NVLink / MNNVL fabric（兼容层未提供 cuMem VMM API；无 NVLink）。
- NVMe-oF（cuFile，NVIDIA 专有）。
- 上游可选的第三方 GPU 厂商专用传输/分配器后端（与该厂商 SDK 绑定，Mars 平台不适用，
  已移除；Mars 移植走 CUDA 兼容运行时路径）。
- 设备侧跨 GPU 自旋信令（平台级不可行；跨 GPU 协同改由主机侧编排）。
- EP（expert-parallel）/ PG（process-group）组件不在本移植范围（独立组件，已排除）。

**分支与版本特性**：

| 分支 | 版本 | 特性要点 |
|---|---|---|
| `main` | 0.3.12 | transfer engine 核心 + TCP 后端 + Python 绑定；Mars HTHPCC 源码移植基线 |
| `v0.3.12` | 0.3.12 | 与上游 tag 同名的版本分支 |

## 编译

前置条件：Mars HTHPCC SDK（`/opt/hpcc`）+ cu-bridge + CMake/Ninja + Python 3.12 环境，
以及依赖前缀（gflags / glog / jsoncpp / yaml-cpp / libnuma / ibverbs / asio /
yalantinglibs / pybind11）。完整环境变量、依赖构建与实机注意事项见 [AGENTS.md](AGENTS.md)。

```bash
cmake -S . -B build \
  -DCMAKE_BUILD_TYPE=Release \
  -DWITH_TE=ON -DWITH_STORE=OFF -DWITH_EP=OFF -DWITH_P2P_STORE=OFF \
  -DWITH_STORE_RUST=OFF -DWITH_RUST_EXAMPLE=OFF \
  -DUSE_TCP=ON -DUSE_HTTP=OFF \
  -DBUILD_UNIT_TESTS=OFF -DBUILD_EXAMPLES=OFF -DBUILD_BENCHMARK=OFF \
  -DPython3_EXECUTABLE=$HOME/fa-venv/bin/python \
  -DCMAKE_PREFIX_PATH=$HOME/mooncake-deps/usr
cmake --build build --parallel 16
```

完整构建环境、依赖与实机注意事项见 [AGENTS.md](AGENTS.md)。

## 验证

```bash
python verify_tcp.py
```

测试条件：Mars GPU 平台；TCP 传输后端；元数据 P2PHANDSHAKE（免 etcd/redis）；
双引擎（target + initiator）回环传输。验证数据一致性（随机尺寸 / 批量 / 大块传输
字节级比对）。逐项测试数据见 [AGENTS.md](AGENTS.md)。

## 运行

```bash
pip install mooncake_transfer_engine-*.whl
```

- Demo 案例：`verify_tcp.py`（双引擎 TCP 写入/读回数据一致性）；`transfer_engine_bench`
  基准工具（随 wheel 提供 CLI 入口 `transfer_engine_bench`）。
- 模型：transfer engine 为传输库（非算子库），与上层 KV-cache 连接器（如 vLLM/SGLang
  disaggregated connector）配合使用；本仓验证聚焦传输语义本身。
- 算子性能：非算子库；TCP 回环传输吞吐见 AGENTS.md 验证数据。

## Release 情况

各版本以 tag 发布，预编译 wheel 见附件；见 [Releases](../../releases) 页。
许可与引用：见 [LICENSE](LICENSE-APACHE)（Apache-2.0）；若对您的研究有帮助，请引用
原始工作（Mooncake, FAST'25 —— bibtex 见上游仓库 README 与 [FAST25-release](FAST25-release)）。

## Disclaimer / 免责声明

本仓库代码基于上游开源项目适配修改，仅供研究测试使用。运行产生的任何系统异常、GPU 硬件损坏、数据丢失等风险，均由使用者自行承担，仓库维护者不承担相关责任。使用即表示同意本声明。联系邮箱：labelnet@foxmail.com。

The code in this repository is adapted from upstream open-source projects for research and testing only. Users shall bear all risks including system exceptions, GPU hardware damage, data loss, etc. The maintainers are not liable for any damages. By using this code, you agree to this disclaimer. Contact: labelnet@foxmail.com.