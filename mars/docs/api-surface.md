# 函数 API 逐项明细 — mooncake.engine 绑定面

> `mooncake-integration/transfer_engine/transfer_engine_py.cpp` pybind 绑定的
> 完整 API 面与返回码契约。四态状态见 `mars/reports/api-coverage.md`。

## TransferEngine 方法契约

| 方法 | 签名要点 | 返回 | 备注 |
|---|---|---|---|
| `initialize(local_hostname, metadata_server, protocol, device_name)` | host:port + 元数据串 + 协议 + 设备过滤 | int：0 成功 | `protocol` 参数选择**内存分配器**（非传输后端）：`nvlink`/`hip`/`nvlink_intra` → 厂商分配器 .so；其余 → 默认 malloc/free（WARNING）。传输后端由拓扑自动发现安装（有 HCA→RDMA，否则→TCP）。`xgmi` 协议显式拒绝（-1） |
| `initialize_ext(..., metadata_type)` | 显式元数据类型 | int | 同上；metadata_type ∈ P2PHANDSHAKE/etcd/redis/http（后三者需对应插件编译） |
| `get_rpc_port()` | — | int | 实际绑定端口（与 hostname:port 入参可不同） |
| `get_local_topology(device_name=None)` | 设备名过滤 | str（JSON） | keys 形如 `cpu:0`/`cpu:1`；有 NIC 时含网卡条目 |
| `allocate_managed_buffer(length)` | 字节数 | uintptr_t 地址 | 托管缓冲**自动注册**入 segment（再 register 报 -7 overlapped，KI-1） |
| `free_managed_buffer(addr, length)` | 地址 + 原长度 | int | — |
| `get_first_buffer_address(segment_name)` | 本端或对端 segment 名 | uintptr_t | 批量传输定位基准（上游测试模式） |
| `register_memory(addr, capacity, location=wildcard)` | location 默认 wildcard | int | 自有缓冲注册；托管缓冲勿重复注册 |
| `unregister_memory(addr)` / `batch_unregister_memory(addrs)` | — | int | — |
| `batch_register_memory(addrs, capacities, location)` | — | int | — |
| `write_bytes_to_buffer(addr, data, length)` | pybind char* ← bytes/str | int | 本地缓冲写 |
| `read_bytes_from_buffer(addr, length)` | — | bytes | 本地缓冲读 |
| `transfer_sync_write(target, buffer, peer_addr, length, transport_hint="")` | — | int：0 成功 | 单缓冲同步写 |
| `transfer_sync_read(...)` | 同上 | int | 单缓冲同步读（从对端 peer_addr 读入本地 buffer） |
| `batch_transfer_sync_write/read(target, buffers, peer_addrs, lengths, hint)` | 列表 | int | **源缓冲须已注册**（受支持契约=托管/注册缓冲，KI-3） |
| `transfer_sync(target, buffer, peer_addr, length, opcode, notify=None, hint)` | opcode=TransferOpcode.Read/Write | int | 带通知对象（C++ 侧） |
| `batch_transfer_sync(..., opcode, notify, hint)` | — | int | — |
| `batch_transfer_async_write/read(...)` / `batch_transfer_async(..., opcode)` | — | batch_id（0=失败哨兵） | 提交后须 `get_batch_transfer_status` 收终态 |
| `get_batch_transfer_status(batch_ids)` | 列表 | int：0 成功 / -1 失败或超时 | **阻塞**至终态（内部轮询 + 超时表） |
| `transfer_submit_write(target, buffer, peer_addr, length, hint)` | — | batch_id（0=失败） | 单任务提交句柄 |
| `transfer_check_status(batch_id)` | — | int：1 完成 / -1 失败 / -2 超时 / 0 进行中 | 非阻塞单次查询 |
| `send_probe(peer_server_name)` | — | int：0 成功 | JSON-RPC 可达性探测（SGLang 失败会话黑名单恢复用） |
| `get_notifies()` | — | list[TransferNotify] | 通知队列 |
| `get_engine()` / `get_engine_ptr()` | — | 内层引擎对象 / int 指针 | 实验性句柄 |
| `warmup_efa_segment(segment_name)` | — | int | 非 EFA 构建 no-op（rc=0） |
| `transfer_write_on_cuda` 等 4 个 | stream_ptr 参数 | — | **USE_CUDA 门控**；交付构建未暴露（KI-5 深挖中） |

## 枚举/类

- `TransferOpcode.Read` / `TransferOpcode.Write`；
- `TransferNotify(name, msg)`（name/msg 可读写属性）。

## 包级导出（mooncake/__init__.py）

- `BufferPool` / `RegisteredBufferPool`：重导出自 `mooncake.store`——store
  组件门控关闭 → 解析为 None（实测；不支持清单 #1）。

## 元数据后端

| 后端 | 构建门控 | 交付状态 |
|---|---|---|
| P2PHANDSHAKE | 内建 | ✅ 交付验证面 |
| etcd | USE_ETCD（默认 OFF） | ❌ 未编译；未知元数据串 → LOG(FATAL)（KI-2） |
| redis | USE_REDIS（默认 OFF） | ❌ 未编译 |
| http | USE_HTTP（默认 ON，本仓 OFF：无 curl 头，KI-4） | ❌ 引擎侧未编译；Python `http_metadata_server` 独立可用 |
