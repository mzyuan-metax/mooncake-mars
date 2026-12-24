# 函数 API 覆盖清单（四态）— mooncake.engine Python 绑定

> 类别：函数 API（Python 绑定面 `mooncake.engine` + 包级导出）。
> 验证环境：Mars 真卡机，隔离 venv `venv-mooncake`（wheel 与仓库 HEAD 对应），
> TCP 传输后端 + P2PHANDSHAKE 元数据，回环双引擎。
> 测试代码：`mars/tests/test_engine_api.py`、`mars/tests/test_transfer_loopback.py`、
> `mars/tests/test_buffer_pool.py`、`mars/tests/test_gpu_memory.py`（一键：`mars/tests/run_all.sh`）。
> 实测日志：`mars/reports/functional-test-*.log`。
>
> **覆盖率 =（支持 + 转支持）/（支持 + 转支持 + 不支持）= 31/34 ≈ 91.2%**
> （初判不支持 3 项不计入分母，见下；GPU 内存语义 4 项为初判不支持，深挖已定界 KI-5）

## 支持清单（✅ 真机实测验证通过）

TransferEngine 方法（30 个绑定方法中 26 个验证通过）：

| # | API | 说明 | 验证方式/结果 |
|---|---|---|---|
| 1 | `initialize` | 引擎初始化（hostname:port + 元数据 + 协议参数） | rc=0；tcp/P2PHANDSHAKE 实测 |
| 2 | `initialize_ext` | 扩展初始化（显式 metadata_type） | rc=0（metadata_type=P2PHANDSHAKE） |
| 3 | `get_rpc_port` | RPC 端口回读 | >0，双引擎回读一致 |
| 4 | `get_local_topology` | 本地拓扑（JSON） | 解析成功，keys=cpu:0/cpu:1 |
| 5 | `allocate_managed_buffer` | 托管缓冲分配（自动注册入 segment） | 返回非零地址，写读回环一致 |
| 6 | `free_managed_buffer` | 托管缓冲释放 | rc=0 |
| 7 | `get_first_buffer_address` | segment 首缓冲地址（本端/对端） | 双端回读非零，批量传输定位基准 |
| 8 | `register_memory` | 内存注册 | rc=0（ctypes 缓冲；托管缓冲已自动注册，重复注册 rc=-7「overlapped」属契约行为） |
| 9 | `unregister_memory` | 内存反注册 | rc=0 |
| 10 | `batch_register_memory` | 批量注册 | rc=0（4 缓冲） |
| 11 | `batch_unregister_memory` | 批量反注册 | rc=0 |
| 12 | `write_bytes_to_buffer` | 本地缓冲写（pybind char* ← bytes） | rc=0，读回一致 |
| 13 | `read_bytes_from_buffer` | 本地缓冲读 | 字节级一致 |
| 14 | `transfer_sync_write` | 同步写（单缓冲） | 16B/256B/4KB/1MiB/8MiB 字节级一致 |
| 15 | `transfer_sync_read` | 同步读（单缓冲） | 字节级一致 |
| 16 | `batch_transfer_sync_write` | 批量同步写 | 8/64 缓冲字节级一致（注册缓冲模式，上游测试同款） |
| 17 | `batch_transfer_sync_read` | 批量同步读 | 字节级一致 |
| 18 | `transfer_sync` | 带 opcode 同步传输 | Write/Read 双 opcode 验证 |
| 19 | `batch_transfer_sync` | 带 opcode 批量同步 | Write opcode 验证，读回一致 |
| 20 | `batch_transfer_async_write` | 异步批量写 | 提交 + 状态轮询完成，数据落位一致 |
| 21 | `batch_transfer_async_read` | 异步批量读 | 提交 + 状态完成，读回一致 |
| 22 | `batch_transfer_async` | 异步批量（带 opcode） | Write opcode 验证 |
| 23 | `get_batch_transfer_status` | 批量状态查询（阻塞至终态） | rc=0 成功 / 终态语义实测 |
| 24 | `transfer_submit_write` | 单任务提交（batch_id 句柄） | batch_id 非零，后续状态查询成功 |
| 25 | `transfer_check_status` | 单任务状态（1 完成/-1 失败/-2 超时/0 进行中） | 终态=1 实测 |
| 26 | `send_probe` | 对端可达性探测（JSON-RPC） | rc=0 |
| 27 | `get_notifies` | 通知队列查询 | 返回 list（空队列） |
| 28 | `get_engine` / `get_engine_ptr` | 内层引擎对象/指针句柄 | 对象非空、指针非零 |
| 29 | `warmup_efa_segment` | EFA 段预热（非 EFA 构建 no-op） | rc=0，不崩溃（文档化 no-op） |
| 30 | `TransferOpcode`（Read/Write） | opcode 枚举 | 双值实测可用 |
| 31 | `TransferNotify` | 通知对象（name/msg） | 构造与属性实测（见 api_transfer_notify_obj） |

传输链路结构化验证（`test_transfer_loopback.py`）：
- 随机尺寸同步写读 200 轮（16B–4KB）字节级一致，0 mismatch；
- 批量 64 缓冲写+读回字节级一致；
- 大块 1 MiB / 8 MiB 写+读字节级一致（吞吐观测见 `mars/PERF.md`）；
- 双向并发传输字节级一致；
- 异步提交 + 状态完成语义（完成后数据有效）；
- 引擎开关循环 20 次稳定。

## 不支持清单（❌ 已确认能力缺口，原因具体）

| # | 项 | 不支持原因 |
|---|---|---|
| 1 | `BufferPool` / `RegisteredBufferPool`（包级导出） | 重导出自 `mooncake.store.BufferPool`；store 组件构建门控关闭（WITH_STORE=OFF，EP/PG/存储不在本移植范围）→ 导出为 None（实测确认） |
| 2 | `mooncake.store` 全部 API（MooncakeDistributedStore 等） | 同上：store 组件排除（`mooncake_store_service`/`structured_object_store` 导入即 ImportError，实测确认） |
| 3 | EP/PG Python 模块（ep/pg/elastic_buffer/ssd_register 等） | 组件排除（上游目录与 wheel 模块已移除；实测 mooncake.ep/pg 等 absent） |

## 初判不支持（⏳ 待深挖，不计入分母）

| # | 项 | 初判依据 | 深挖结论（2026-12-24 实测） | 后续方向 |
|---|---|---|---|---|
| 1 | `transfer_write_on_cuda` | 交付构建未暴露（USE_CUDA 门控，dir() 无此方法） | USE_CUDA=ON 经 cu-bridge 可完成配置（libsymbol_cu.so 导出 291 个 cuda* 符号；标志适配 + mlx5 存根），但编译止步于设备传输组件：`p2p_device_transport.cpp` 的 `CUmemFabricHandle`/`export_handle` 等驱动 API 引用与 cu-bridge 头命名不一致；该组件（GPUDirect/P2P GPU-IPC）Mars 架构性排除，上游构建无门控可剔除（KI-5） | ① 构建侧门控/裁剪设备传输 + cu-bridge 命名适配；② SDK cu-bridge 头补齐驱动 API 命名面。达成后按 §5A 转支持（⬆️） |
| 2 | `transfer_read_on_cuda` | 同上 | 同上（合并记录） | 同上 |
| 3 | `batch_transfer_write_on_cuda` / `batch_transfer_read_on_cuda` | 同上（2 项合并记录） | 同上（合并记录） | 同上 |

> 状态说明：`*_on_cuda` 流式 API 本身仅需 cudaLaunchHostFunc + TCP 传输
> （不依赖设备传输），阻塞点在构建携带的排除组件。深挖已完成定界，
> 保持「初判不支持」直至上述方向落地实证。

## 元数据后端面（API 关联能力）

| 项 | 状态 | 说明 |
|---|---|---|
| P2PHANDSHAKE | ✅ 支持 | 全部实测所用；免中心服务器 |
| etcd | ❌ 不支持 | 构建门控 USE_ETCD=OFF（离线机无 etcd 服务端/客户端库）；传入未知元数据串触发 etcd 插件查找 → LOG(FATAL) 进程中止（KNOWN-ISSUES KI-2） |
| redis | ❌ 不支持 | 构建门控 USE_REDIS=OFF（离线机无 redis 服务端） |
| HTTP | ❌ 不支持（引擎侧） | 构建门控 USE_HTTP=OFF（离线机无 curl 开发头文件）；Python 侧 `http_metadata_server` 独立可用（见 CLI 清单），但引擎↔服务器 e2e 不适用 |
