# mars/tests — 测试脚本用法

> 一键入口：`bash mars/tests/run_all.sh`。全部测试在 Mars 真卡机运行
> （隔离 venv + 依赖前缀库路径 + 离线守护自动注入）。

## 环境注入（env_common.sh 自动完成）

| 变量 | 默认 | 说明 |
|---|---|---|
| `MOONCAKE_VENV` | `$HOME/venv-mooncake` | 验证 venv（装有 mooncake-transfer-engine wheel） |
| `MC_DEPS_PREFIX` | `$HOME/mooncake-deps/usr/lib` | 依赖前缀库目录（glog/jsoncpp/ibverbs/numa…，注入 LD_LIBRARY_PATH） |
| `HPCC_PATH` | `/opt/hpcc` | Mars HTHPCC 运行时路径 |
| `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE` | `1` | air-gapped 离线守护 |
| `MC_LOG_LEVEL` | `ERROR` | 引擎日志级别（调试时调低） |
| `MC_TEST_PORT_BASE` | `21000` | rpc/segment 端口段基数（多进程并行时各自错开，KI-7） |
| `MC_TEST_ROUNDS` | `200` | 回环随机轮数 |
| `MC_TEST_FILE_TIMEOUT` | `600` | 单测试文件硬超时（秒） |

## 运行方式

```bash
# 全量（六类顺序执行）
bash mars/tests/run_all.sh

# 指定类别
bash mars/tests/run_all.sh api loopback
# 类别：api=引擎 API 面 | loopback=传输链路 | backend=后端选择
#       pkg=包级面 | cli=CLI 面 | gpu=GPU 内存语义探针
```

输出：每测试一行 `RESULT|<名称>|<PASS|FAIL|SKIP|INFO>|<详情>`；
结尾 SUMMARY（total/pass/fail/skip/info）+ `FUNCTIONAL_TESTS_PASS`（0 失败时）。
完整日志落 `mars/reports/functional-test-<时间戳>.log`。

## 测试文件与判读

| 文件 | 覆盖 | 判读要点 |
|---|---|---|
| `test_engine_api.py` | 30 个绑定方法 + opcode/notify + 错误路径 | 同步/批量/异步全路径字节级一致；`api_batch_unregistered_source` 为行为探针（INFO，非门禁） |
| `test_transfer_loopback.py` | 传输链路结构化验证 | 随机 200 轮/批量 64/1+8 MiB/双向/异步完成/开关循环 |
| `test_backend_selection.py` | 后端选择行为 | tcp 可用；rdma 参数不强制；厂商分配器协议回退；MC_FORCE_TCP；拓扑无 NIC（INFO） |
| `test_buffer_pool.py` | 包级面 | BufferPool=None（store 门控）；EP/PG absent；store 模块 ImportError |
| `test_cli.py` | 6 个 CLI 入口 | topology_dump/http_metadata_server 实测；其余文档化缺口（INFO） |
| `test_gpu_memory.py` | GPU 内存语义探针 | `*_on_cuda` 在位性、libsymbol_cu 符号面、GPU 可见性（均 INFO 记录） |
| `testutil.py` | 共享工具 | EnginePair（双引擎回环）、端口分配器、状态轮询 |

## 结果判读约定

- **PASS/FAIL**：门禁项（失败即 `FUNCTIONAL_TESTS_PASS` 不出现）；
- **INFO**：行为记录/文档化缺口确认（不计门禁）；
- 批量传输用例一律采用**注册缓冲模式**（上游测试同款）——未注册源缓冲
  非受支持契约（KI-3）。

## 依赖

- venv 内 `mooncake-transfer-engine` wheel（与仓库 HEAD 对应；重建口径见
  `mars/QUICK_START.md`）；
- Python 运行依赖（aiohttp/requests/msgpack，离线 wheelhouse 安装，见
  `mars/scripts/install_deps.sh`）——仅 CLI/包级测试需要，核心传输测试
  不依赖；
- 无需 GPU（主机侧 TCP 路径）；GPU 探针仅记录设备可见性。
