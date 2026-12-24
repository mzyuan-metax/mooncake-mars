# AGENTS.md — mooncake-mars

> 面向 AI agent 与开发者：本仓库是什么、如何编译与测试、迁移概要，以及实机关键坑。
> 本文件不含厂商源码细节与运维凭据。

## 1. 仓库概述

- **项目**：Mooncake Transfer Engine（KVCache 中心化解耦架构的数据传输库），上游
  [kvcache-ai/Mooncake](https://github.com/kvcache-ai/Mooncake)（Apache-2.0）的
  **transfer engine 组件**面向 Mars HTHPCC 平台的源码移植。内部版本线 = 上游
  `v0.3.12`（wheel 包 `mooncake-transfer-engine` 版本 0.3.12）。
- **Mars 版本**：`mooncake-transfer-engine0.3.12-hpcc3.10.2.6`。wheel 本地版本段经
  setuptools/PEP 440 规范化后实测形态：
  `mooncake_transfer_engine-0.3.12+mooncake.transfer.engine0.3.12.hpcc3.10.2.6-cp312-cp312-manylinux_2_35_x86_64.whl`
  （`pip install` + `pip show` 实测可解析、回读一致）。
- **目标栈**：Mars HTHPCC（hpcc），GPU 架构 `htcore`（htcore1000/1500 世代 Mars GPU）。
  传输引擎核心为主机侧 C++（g++ 直编），GPU 内存语义经 cu-bridge 的
  CUDA 兼容运行时路径。
- **迁移概要**：上游源码直移 + 构建系统适配（依赖前缀、选项门控），**非符号重写**。
  上游可选的第三方 GPU 厂商专用传输/分配器后端（与该厂商 SDK 绑定、Mars 平台不适用）
  已移除；Mars 移植走 CUDA 兼容运行时路径（cu-bridge）。EP/PG 组件（独立组件）排除。
  详见 §2 路线决策与 §7 已知限制。
- **分支**：`main`（基线）+ `0.3.12`（版本分支；与上游 tag `v0.3.12` 对应的
  存量分支名，不重命名不回填——§1A）。两分支树等价（同提交 `1cdcbf4`，
  §6.2 证据）。

## 2. 迁移规则与工具 + 路线决策（记录在案）

- 方法论见本地技能 `mars-hpcc-offline-build`（§7.2 厂商 wheel 取证四件套 + A-lite 路线
  决策树）与 `mars-hpcc-github`（发布规范）。本包为 **C++ 库 + Python 绑定** 移植，
  无源栈→hpcc 批量符号转换需求（上游核心以 CUDA 兼容 API 表述，经 cu-bridge 落地）。

### 2.1 厂商 wheel 取证结论（如实记录）

厂商 mooncake-transfer-engine 参考 wheel **不可得**——三查记录：
1. 指定 wheel 目录（`/home/test/pkgs/3.10.2.6/wheel/`，31 件全列表）无 mooncake*；
2. 真卡机全盘 `find`（/home /opt /data /root /tmp /var）仅命中 sglang/vllm 的
   mooncake *测试/文档* 引用，无 wheel/包；
3. 厂商运行时镜像探测（sglang-mars 与 vllm-mars 镜像内 `pip list` + `import mooncake`）
   均无 mooncake 包（import 失败）。

**替代契约蓝图**（取证替代物）：厂商栈集成代码——sglang-mars 的 mooncake kv_transfer /
hicache storage 集成（`disaggregation/` 下 mooncake 连接器，配置形态 `"protocol": "rdma"`
为上游默认）；vllm-mars 的 `examples/disaggregated/mooncake_connector`。关键定论：
**mooncake 在厂商 Mars 栈中处于休眠状态**（集成代码存在、但包未装入厂商镜像、无激活的
RDMA 传输路径）——故厂商无 mooncake 的 Mars 专有适配可参照；本移植以**上游 transfer
engine 源码 + TCP 传输语义**为契约面。

### 2.2 传输后端矩阵（勘察结论）

上游 transfer engine 的传输后端（`src/transport/`）与 Mars 适用性：

| 后端 | 上游形态 | Mars 处置 |
|---|---|---|
| TCP | 主机侧 socket | **保留并验证**（数据一致性通过） |
| RDMA (ibverbs) | verbs QP/MR | 源码参与构建；当前 Mars 环境无可用 RDMA 设备（见 §7） |
| NVMe-oF (cuFile) | NVIDIA cuFile | 排除（NVIDIA 专有） |
| NVLink / MNNVL / intra-node NVLink | NVLink fabric | 排除（无 NVLink；cuMem VMM 不可用） |
| CUDA device transport (IBGDA/P2P) | GPUDirect RDMA | 排除（需 Mellanox NIC + peermem，Mars 不具备） |
| 第三方 GPU 厂商专用后端 | 厂商 SDK 绑定 | **移除**（Mars 不适用；红线要求） |
| HIP / MUSA / MLU / Ascend / Kunpeng / Sunrise / Barex / CXI / EFA / CXL | 各厂商加速 | 排除（非 Mars 目标） |

### 2.3 路线决策（A-lite 决策树）

- **CUDA/kernel 面**：transfer engine 核心的 "CUDA" 面是 **GPU runtime API**
  （`cuda_alike.h` 适配的 cudaMalloc/cudaMemcpy/cudaIpc/cuMem* 等），**非计算 kernel**
  （上游 .cu kernel 仅在 EP/PG 组件与一个 example，均不在 TE 核心构建内）。故不存在
  SM80/90→htcore 的执行模型重写问题；GPU 内存语义经 cu-bridge CUDA 兼容路径。
- **GPU 内存高级路径 = 诚实缺口**：GPUDirect RDMA（ibgda）、cuMEM VMM 分配器
  （nvlink-allocator）、NVLink/MNNVL 均架构性不适用 Mars（无 Mellanox/peermem；兼容层
  libcudart 无 cuMemCreate/cuMemMap VMM 符号——实测 0 命中；无 NVLink）。
- **跨 GPU 信令 = 平台级约束**：设备侧跨 GPU 自旋信令不可行（平台级发现，与 deep-ep
  实证一致）；跨 GPU 协同须主机侧编排。transfer engine 的跨节点传输经主机侧网络/TCP，
  不依赖设备侧自旋信令。
- **选定路线**：主机侧 TCP 传输引擎（核心 + TCP 后端 + Python 绑定）为交付与验证面；
  RDMA/GPU 高级路径如实标注缺口。

## 3. 目录结构

- `mooncake-transfer-engine/` — 传输引擎核心（`src/` 实现 + `include/` 头；`src/transport/`
  各传输后端，Mars 保留 tcp/rdma，其余门控关闭或移除）。
- `mooncake-common/` — 公共库（asio 独立编译、配置、环境；`common.cmake` 构建选项）。
- `mooncake-integration/` — Python 绑定（`transfer_engine/transfer_engine_py.cpp` →
  `engine` pybind 模块；`store/` 门控关闭）。
- `mooncake-wheel/` — wheel 打包（`mooncake/` Python 包：TE 相关模块 + CLI；EP/PG 模块
  已排除）。
- `extern/pybind11/`、`extern/yalantinglibs/` — 第三方依赖（submodule；yalantinglibs 提供
  coro_rpc，rpc_communicator 使用）。
- `scripts/` — 上游辅助脚本（build_wheel.sh 等）。
- `docs/`、`FAST25-release/`、`image/` — 上游文档/论文/资产（已清理厂商标识文本）。

## 4. 构建指南

### 4.1 前置（SDK / torch / 工具链）

- Mars HTHPCC SDK：`/opt/hpcc`（含 cu-bridge `tools/cu-bridge`）。
- Python 3.12 环境（`~/fa-venv`，含 torch 2.13.1-hpcc）；构建工具 cmake/ninja 取自该 venv。
- 隔离验证 venv：`~/venv-mooncake`（安装本仓 wheel）。

### 4.2 依赖前缀（离线机构建，安装到 `~/mooncake-deps/usr`）

transfer_engine 无条件链接：`ibverbs`、`numa`、`glog`、`gflags`、`JsonCpp`、`asio_shared`、
`yalantinglibs`。离线真卡机系统级缺失这些库，需源码/ deb 备料后构建：

- **源码构建**（cmake，`-DCMAKE_POLICY_VERSION_MINIMUM=3.5` 适配 CMake 4.x）：
  gflags 2.2.2 → glog 0.7.1（`-DWITH_GFLAGS=ON`）→ jsoncpp 1.9.6 → yaml-cpp 0.8.0。
- **libnuma**：numactl 2.0.16 源码（autotools 无预生成 configure 且离线机无 autoconf →
  手工 `gcc -shared -fPIC libnuma.c syscall.c distance.c affinity.c sysfs.c rtnetlink.c`
  + `versions.ldscript` 版本脚本）。
- **ibverbs/libnl/libibumad**：Ubuntu 22.04 (jammy) deb 解包（`dpkg-deb -x`，免 root）：
  libibverbs1/libibverbs-dev/libibumad3 (rdma-core 39.0) + libnl-3-200/libnl-route-3-200
  (3.5.0)。合并 include/lib 到前缀，补 `libibverbs.so`→`libibverbs.so.1` 链接符号。
- **asio**：standalone asio 头（1.30.2）；yalantinglibs 亦捆绑 asio（thirdparty）。
- **pybind11 / yalantinglibs**：上游 submodule（`extern/`）。yalantinglibs 为 header-only
  INTERFACE 库，`cmake --install` 安装头 + cmake config（`find_package(yalantinglibs CONFIG)`）。

### 4.3 环境变量（cu-bridge 口径；主机侧 TCP 构建非必需，GPU 路径需要）

```bash
export CUDA_HOME=$HOME/fa-cudir
export HPCC_PATH=/opt/hpcc
export PATH=$CUDA_HOME/bin:$HPCC_PATH/htgpu_llvm/bin:$HPCC_PATH/bin:$PATH
export LD_LIBRARY_PATH=/opt/hpcc/ompi/lib:/opt/hpcc/lib64:/opt/hpcc/lib:$PREFIX/lib
export HTCC_TOOLCHAIN_PROGRAM_TIMEOUT=1200
export MAX_JOBS=16
export CMAKE_PREFIX_PATH=$PREFIX   # $PREFIX=$HOME/mooncake-deps/usr
```

### 4.4 构建步骤（命令 + 产物）

```bash
# 1) 构建依赖前缀（见 4.2；本地备料 → rsync → 离线机构建）
# 2) 配置 + 构建 transfer engine（主机侧 TCP；选项见 README「编译」节）
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DWITH_TE=ON -DWITH_STORE=OFF \
  -DWITH_EP=OFF -DUSE_TCP=ON -DUSE_HTTP=OFF -DBUILD_UNIT_TESTS=OFF \
  -DBUILD_EXAMPLES=OFF -DBUILD_BENCHMARK=OFF \
  -DPython3_EXECUTABLE=$HOME/fa-venv/bin/python -DCMAKE_PREFIX_PATH=$PREFIX
cmake --build build --parallel 16
# 产物：build/mooncake-integration/engine.cpython-312-x86_64-linux-gnu.so（pybind）
#       build/mooncake-common/libasio.so、build/mooncake-transfer-engine/src/libtransfer_engine.a
```

wheel 打包：将 `engine*.so`→`mooncake/engine.so`、`libasio.so`→`mooncake/libasio.so` 置入
`mooncake-wheel/mooncake/`，设 pyproject 版本为 mars 本地版本段，`pip wheel . --no-deps
--no-build-isolation -w dist`。

### 4.5 内存/资源提示（实机踩坑）

- 与同机其他代理并发：`MAX_JOBS=16` 上限 + 错峰；GPU 残留清理需 sudo（遇残留报主代理协调）。
- 远程离线：本地 clone/备料 → rsync；Bash 单次 <280s，长任务 nohup setsid detached + 轮询。

## 5. 已知问题与规避（实机编译总结）

1. **CMake 4.x 拒绝旧 `cmake_minimum_required`**（gflags 2.2.2 等）→ 规避：统一
   `-DCMAKE_POLICY_VERSION_MINIMUM=3.5`。
2. **裸名链接（jsoncpp/glog/numa/ibverbs）无 include 目录传播** → 规避：全局
   `-DCMAKE_CXX_FLAGS=-I$PREFIX/include` + `-DCMAKE_SHARED_LINKER_FLAGS=-L$PREFIX/lib`。
3. **numactl 源码无预生成 configure 且离线机无 autoconf** → 规避：手工 gcc 编译 libnuma
   （单文件集 + versions.ldscript）。
4. **ibverbs deb 解包后缺链接符号** → 规避：补 `libibverbs.so`→`libibverbs.so.1`。
5. **USE_HTTP 默认 ON 但离线机无 curl 头文件** → 规避：`-DUSE_HTTP=OFF`（P2PHANDSHAKE
   元数据足以验证）。
6. **上游第三方 GPU 厂商后端含红线标识且 Mars 不适用** → 规避：移除该后端（文件 +
   CMake 门控 + 运行时协议字符串），Mars 走 CUDA 兼容路径。
7. **运行时协议字符串/注释/测试数据中的厂商标识子串**（含 "Rdma" 后接 "Ca…" 这类
   Callback/Cancel 复合词的自然子串碰撞）→ 规避：系统清理 + 官方 audit 脚本门禁
   （`gpuDirectRDMA*` 属白名单自然词）。

## 6. 验证状态（真卡已完成）

- ✅ **构建**：transfer engine 核心 + TCP 后端 + `engine` pybind 模块在 Mars 真卡机构建
  通过（g++ 主机侧；USE_TCP=ON，存储/EP/奇异后端门控关闭）。
- ✅ **导入/实例化**：`from mooncake.engine import TransferEngine` + 实例化通过（隔离
  venv `~/venv-mooncake` 安装 wheel 后；依赖前缀 lib 须在 LD_LIBRARY_PATH）。
- ✅ **TCP 数据一致性（参考语义 = 传输正确性）**：双引擎（target + initiator）回环，
  元数据 P2PHANDSHAKE：
  - 随机尺寸 sync write/read 循环（200 轮，16B–4KB）字节级一致，0 mismatch；
  - 批量 sync write/read（64 buffer）字节级一致；
  - 大块传输 1 MiB / 8 MiB write+read 字节级一致（2026-12-24 复测吞吐
    1/8 MiB 写 3.8–12.8 Gbps，见 `mars/PERF.md`）。
  - 结论：`VERIFY_TCP_PASS`。
- ✅ **wheel**：`pip install --no-deps` 实测可解析，`pip show` 版本回读一致；
  2026-12-24 按 HEAD 重建重装（构建树 vs 已装 wheel 哈希比对触发重建，
  `REBUILD_WHEEL_DONE` + 导入/版本回读核验）。
- ✅ **功能测试闭环（2026-12-24，`mars/tests/run_all.sh`）**：43 项 0 失败
  （34 PASS + 9 INFO 探针；提交前复跑核验可复现）→ `FUNCTIONAL_TESTS_PASS`：
  - API 面：30 个交付绑定方法全部验证（含异步/状态/探测/句柄）；
  - 传输链路：随机/批量/大块/双向/异步完成/开关循环字节级一致；
  - 后端选择：tcp 可用；rdma 参数不强制（无 HCA→自动 TCP）；厂商分配器协议
    优雅回退；MC_FORCE_TCP 可用；
  - 包级面：BufferPool=None（store 门控）；EP/PG absent；mooncake_config 可用；
  - CLI 面：topology_dump + http_metadata_server 实测通过；其余 4 入口文档化缺口。
- **双轨验证说明**：轨 1（vs 参考）= 传输语义正确性（数据一致性）——通过（上）。轨 2
  （vs 厂商 oracle）——厂商 wheel 不可得（§2.1 三查），**替代轨如实标注**：以上游
  transfer engine 自身传输语义（write/read 往返数据一致性）为参考基准。

### 6.1 测试覆盖明细（§5A 四态）

| 类别 | 清单 | 结论 |
|---|---|---|
| 函数 API | `mars/reports/api-coverage.md` | 31/34 支持，覆盖率 91.2%；初判不支持 3 项（`*_on_cuda`，KI-5 定界）；不支持 3 项（组件排除面） |
| 命令行参数 | `mars/reports/cli-coverage.md` | 2/6 支持，覆盖率 33.3%（4 项打包/组件缺口，原因具体） |

- 复现入口：`bash mars/tests/run_all.sh`（用法 `mars/docs/test-usage.md`）；
  原始日志 `mars/reports/functional-test-*.log`。
- 算子/服务 API/Web 界面类别不涉及（传输库），不列。
- 逐项 API 契约：`mars/docs/api-surface.md`；已知问题：`mars/docs/KNOWN-ISSUES.md`。

### 6.2 分支等价证据（2026-12-24）

`git fetch` 后 `git diff --stat main origin/0.3.12` 为空——两分支指向同一提交
`1cdcbf4`，树逐字节一致 → **「树等价，0.3.12 由 main 测试覆盖」**。功能测试在
main 工作树执行，结论覆盖两分支（证据同步 `mars/docs/UPSTREAM-TRACK.md`）。

## 7. 已知限制 / 边界

- **RDMA 传输**：源码参与构建（ibverbs），但当前 Mars 测试环境无可用 RDMA 设备——
  内核暴露 `irdma0/1`（Intel RDMA over **Ethernet**，link_layer=Ethernet，非 RoCE），
  用户态 provider 栈不在位（`/etc/libibverbs.d` 缺失，topology 发现 "No RDMA devices
  found / Found 0 HCAs"）。故验证走 TCP；RDMA 需具备可用 RDMA NIC + 用户态栈的环境。
- **GPU 内存高级路径 = 诚实缺口**：GPUDirect RDMA（ibgda，需 Mellanox + peermem）、
  cuMEM VMM 分配器（兼容层 libcudart 无 cuMemCreate/cuMemMap，实测 0 符号）、
  NVLink/MNNVL（无 NVLink）均架构性不适用 Mars。GPU 张量传输如需支持，须主机侧暂存
  （设备内存 → pinned 主机缓冲 → TCP）——未来适配方向，非当前验证范围。
- **`*_on_cuda` 流式传输 API = 初判不支持（KI-5 定界）**：交付构建 USE_CUDA off
  不暴露该 4 个 API；USE_CUDA=ON 经 cu-bridge 可配置（libsymbol_cu.so 导出 291 个
  cuda* 符号；需构建标志适配 + mlx5 存根），但编译止步于设备传输组件
  （`p2p_device_transport.cpp` 的 CUmem*/export_handle 等驱动 API 与 cu-bridge 头
  命名不一致）——该组件 Mars 架构性排除且上游无门控可剔除。支持方向与证据链见
  `mars/docs/KNOWN-ISSUES.md` KI-5。
- **跨 GPU 信令 = 平台级约束**：设备侧跨 GPU 自旋信令不可行；跨 GPU 协同须主机侧编排
  （与 deep-ep 实证一致）。transfer engine 跨节点传输经主机侧网络，不依赖设备侧自旋。
- **NVMe-oF / 其他厂商后端**：NVIDIA cuFile 专有；其余厂商加速后端非 Mars 目标——排除。
- **EP/PG 组件**：独立组件（expert-parallel / process-group），不在 transfer engine 移植
  范围——已排除（含其 Python 模块）。
- **存储组件（mooncake-store）**：上游源码保留但本移植构建门控关闭（WITH_STORE=OFF），
  非验证面。
- **量化面说明**：transfer engine 为传输库，无计算量化面；上游传输按字节/块进行，
  INT8/FP16/BF16 等规格内、INT4 ✓、FP8/FP4 ✗ 非硬件支持（与平台量化口径一致，
  对本组件为不适用项，如实记录）。

## 8. 相关技能

- `mars-hpcc-offline-build`（离线真卡构建 + 厂商 wheel 取证 + A-lite 路线决策树）
- `mars-hpcc-github`（发布规范：README 十节 / AGENTS 八节 / 禁串审计 / mars 版本命名 /
  mars 目录与四态测试报告规范）
- `mars-hpcc-convert`（第三方 GPU 栈→hpcc 符号转换 CLI；本包未用到批量转换，仅参考）
- `mars-hpcc-deep-ep`（跨 GPU IPC 平台级约束实证参照）
