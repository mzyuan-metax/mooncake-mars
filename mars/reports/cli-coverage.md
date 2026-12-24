# 命令行参数覆盖清单（四态）— wheel 内置 CLI 入口

> 类别：命令行参数（wheel `[project.scripts]` 声明的 6 个入口）。
> 验证环境：Mars 真卡机，隔离 venv `venv-mooncake`。
> 测试代码：`mars/tests/test_cli.py`（一键：`mars/tests/run_all.sh cli`）。
>
> **覆盖率 =（支持 + 转支持）/（支持 + 转支持 + 不支持）= 2/6 ≈ 33.3%**
> （不支持 4 项原因具体：3 项为上游 C++ 二进制未随 wheel 打包、1 项为 store 组件排除）

## 支持清单（✅ 真机实测验证通过）

| # | 入口 | 说明 | 验证方式/结果 |
|---|---|---|---|
| 1 | `transfer_engine_topology_dump` | 拓扑导出（纯 Python + 引擎） | `python -m mooncake.transfer_engine_topology_dump` rc=0，输出可解析 JSON 拓扑（含 `--device-name` 过滤参数） |
| 2 | `mooncake_http_metadata_server` | HTTP 元数据服务（纯 Python/aiohttp） | 服务端冒烟：启动监听 → PUT/GET/DELETE `/metadata?key=...` 全 200，GET 体字节级一致（`--host/--port/--log-level` 参数）。注：引擎侧 HTTP 元数据插件构建门控关闭（USE_HTTP=OFF），引擎↔服务器 e2e 不适用 |

## 不支持清单（❌ 已确认能力缺口，原因具体）

| # | 入口 | 不支持原因 |
|---|---|---|
| 1 | `mooncake_master` | 包装脚本在位，但上游 C++ master 服务二进制未随本 wheel 打包（独立构建目标；Mars 主机侧交付未构建该目标；P2PHANDSHAKE 元数据模式下亦不需要中心 master） |
| 2 | `mooncake_client` | 同上：上游 C++ client 二进制未打包 |
| 3 | `transfer_engine_bench` | 同上：上游 C++ 基准二进制未打包（BUILD_BENCHMARK=OFF；性能观测改由 `mars/tests/` 回环传输承担，见 `mars/PERF.md`） |
| 4 | `mc_store_rest_server` | 依赖 `mooncake.store`（组件构建门控关闭，WITH_STORE=OFF）→ 启动即 ImportError（实测确认） |

## 备注

- 3 个「包装脚本在位、二进制缺失」的入口，其 console-script 包装层
  （`mooncake/cli.py`、`cli_client.py`、`cli_bench.py`）本身可导入，失败发生在
  子进程二进制执行层（rc=1）——属打包面缺口而非包装层缺陷。
- 上游 `mooncake-wheel/tests/test_cli.py` 等测试面向完整上游 wheel（含 store/EP
  组件与 C++ 二进制），在本移植交付面不适用；本清单以实际交付面为准。
