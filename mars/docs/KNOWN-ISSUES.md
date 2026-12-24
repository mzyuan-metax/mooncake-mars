# KNOWN-ISSUES — mooncake-mars

> 现象 → 根因 → 规避 → 影响版本 → 是否上游缺陷 → 状态。
> 与「不支持项」（能力缺口，见 `mars/reports/`）分开记录。

## KI-1 托管缓冲重复注册报「overlapped memory region」（rc=-7）

- **现象**：对 `allocate_managed_buffer` 返回的地址再调 `register_memory` 返回
  rc=-7，日志 `Transfer Engine does not support overlapped memory region`。
- **根因**：托管缓冲由引擎分配器分配并**自动注册**入本地 segment；重复注册
  与已注册区域重叠 → 拒绝。属上游契约行为，非缺陷。
- **规避**：托管缓冲无需（也不应）手动注册；手动 `register_memory` 仅用于
  自有缓冲（如 ctypes/torch 张量）。
- **影响版本**：全部。**是否上游缺陷**：否。**状态**：已定性（文档化）。

## KI-2 未知元数据串触发 LOG(FATAL) 进程中止（非干净错误码）

- **现象**：`initialize(hostname, "NO_SUCH_METADATA", ...)` 时进程 abort
  （SIGABRT，rc=-6），日志 `Unable to find metadata storage plugin etcd`。
- **根因**：元数据串解析把未知串当作 `etcd://` 连接串处理；etcd 插件未编译
  （USE_ETCD=OFF）→ `LOG(FATAL)` 直接终止进程，而非返回错误码。
- **规避**：调用方须保证元数据串为 `P2PHANDSHAKE`（或已编译插件类型）；
  上层（如 vLLM/SGLang 连接器）配置校验先行。测试侧在子进程中验证该行为
  （`test_engine_api.test_error_paths`）。
- **影响版本**：全部。**是否上游缺陷**：上游错误处理风格（FATAL vs 错误码），
  对集成方表现为进程级失败。**状态**：已定性（文档化；调用方规避）。

## KI-3 批量传输对未注册源缓冲的行为非确定（隔离环境正常）

- **现象**：`batch_transfer_sync_write` 的源缓冲未 `register_memory` 时，
  一次性观测到数据未落位（rc=0 但目标区为无关内容）；随后隔离复测 18/18
  全部正常落位。
- **根因**：未完全定界。疑似与并发负载下的时序/资源竞争相关（异常发生在
  两个重型测试进程 + 编译并发期间）。上游测试模式（registered/managed 缓冲）
  为受支持契约。
- **规避**：批量传输一律使用**已注册缓冲**（托管缓冲或 `register_memory` 后
  的缓冲）——与上游 `transfer_engine_initiator_test.py` 模式一致；
  `mars/tests/` 全部批量用例已采用该模式。
- **影响版本**：全部。**是否上游缺陷**：待深挖（未定界）。
- **状态**：待深挖（探针测试 `test_batch_unregistered_source_probe` 持续记录；
  若复现且定界为引擎缺陷 → 上报上游）。

## KI-4 离线机构建 USE_HTTP=ON 不可行（无 curl 开发头文件）

- **现象**：`-DUSE_HTTP=ON` 配置/编译失败（缺 curl 头）。
- **根因**：air-gapped 真机系统级无 libcurl 开发包；上游 HTTP 元数据插件
  依赖 curl。
- **规避**：`-DUSE_HTTP=OFF`（P2PHANDSHAKE 元数据满足验证面）；Python 侧
  `http_metadata_server` 独立可用（aiohttp，不依赖 curl）。
- **影响版本**：全部（环境约束）。**是否上游缺陷**：否。**状态**：已规避。

## KI-5 GPU 内存语义（`*_on_cuda` API）未随交付 wheel 暴露（已定界）

- **现象**：交付 wheel 的 `mooncake.engine` 不暴露 `transfer_write_on_cuda` /
  `transfer_read_on_cuda` / `batch_transfer_*_on_cuda`（`#ifdef USE_CUDA` 门控；
  交付构建为主机侧 USE_CUDA off）。
- **根因**：交付路线 = 主机侧 TCP 传输引擎；GPU 内存语义经 cu-bridge CUDA
  兼容运行时为**路线决策**（AGENTS.md §2.3），非当前交付面。
- **可行性证据（2026-12-24 实测深挖）**：
  - cu-bridge 兼容运行时 `libsymbol_cu.so` 导出 291 个 `cuda*` 符号
    （cudaMalloc/cudaMemcpy(Async)/cudaStreamCreate/cudaLaunchHostFunc/
    cudaPointerGetAttributes 等全在位）——链接面可行；
  - `-DUSE_CUDA=ON` 经 cu-bridge 头文件（fa-cudir）+ libcudart→libsymbol_cu
    替身 + 构建标志适配（上游硬编码 `/usr/local/cuda/include` 与裸名链接
    `cuda cudart rt mlx5`，需 -I/-L 适配 + mlx5 存根库）可完成 CMake 配置；
  - **编译止步于设备传输组件**：上游无条件将 `p2p_device_transport.cpp`
    （+ USE_CUDA 时 `ibgda_device_transport.cpp`/`mlx5gda.cpp`）编入
    transfer_engine，其对 CUDA 驱动 API 的引用（`CUmemFabricHandle`、
    `export_handle` 等）与 cu-bridge 兼容头命名不一致（建议改名
    `hcMemFabricHandle_t`/`exportIpcHandle`）→ 编译失败。该设备传输
    （GPUDirect RDMA/P2P GPU-IPC fabric）在 Mars **架构性排除**
    （无 Mellanox/peermem、无 NVLink、cuMem VMM 不可用，AGENTS §2.2/§7），
    属「为排除组件做源码适配」范围，非当前交付面。
  - `*_on_cuda` 流式 API 本身仅需 cudaLaunchHostFunc + TCP 传输（不依赖
    设备传输），但上游构建无门控可单独剔除设备传输组件。
- **结论（初判不支持 ⏳）**：GPU 内存语义（`*_on_cuda`）当前不可交付——
  阻塞点 = USE_CUDA 构建必然携带架构性排除的设备传输组件且其与
  cu-bridge 头不兼容。后续支持方向：① 构建侧门控/裁剪设备传输组件 +
  cu-bridge 命名适配（需上游回馈或移植补丁）；② 或 SDK cu-bridge 头补齐
  CUDA 驱动 API 命名面。届时按 §5A 转支持（⬆️）。
- **状态**：已定界（深挖完成，结论=初判不支持，待深挖方向明确）。
  关联：`mars/reports/api-coverage.md` 初判不支持清单、
  `mars/tests/test_gpu_memory.py`、`mars/docs/PORT-HISTORY.md`。

## KI-6 真机无 RDMA 设备/用户态 provider 栈（环境约束）

- **现象**：拓扑发现 `No RDMA devices found / Found 0 HCAs`；内核暴露
  `irdma0/1`（Intel RDMA over Ethernet，link_layer=Ethernet，非 RoCE），
  `/etc/libibverbs.d` 缺失。
- **根因**：测试环境无可用 RDMA NIC + 用户态 provider 栈。
- **规避**：验证面走 TCP（数据一致性已验证）；RDMA 需具备可用 RDMA NIC +
  用户态栈的环境复测。
- **影响版本**：全部（环境约束）。**是否上游缺陷**：否。**状态**：已定性。

## KI-7 引擎并发测试时 rpc/segment 端口分配器跨进程冲突风险

- **现象**：多进程并行跑引擎测试时，若使用相同端口基数（如都从 21000 起），
  segment 名（host:port）跨进程重名；P2PHANDSHAKE 下元数据为进程内直连交换，
  实际连接经描述符中的真实 rpc 端口，正常情况不冲突，但重负载下曾观测到
  异常传输结果（KI-3 关联事件）。
- **规避**：`MC_TEST_PORT_BASE` 环境变量可为每个测试进程分配独立端口段；
  串行运行测试套件（`run_all.sh` 默认串行）。
- **状态**：已规避（文档化）。
