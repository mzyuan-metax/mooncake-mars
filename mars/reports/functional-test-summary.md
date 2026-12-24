# 功能测试总结（四态汇总）— mooncake-mars

> 测试日期：2026-12-24 ｜ 环境：Mars 真卡机（air-gapped），venv-mooncake
> （wheel 与 HEAD 对应，2026-12-24 重建重装核验）｜ TCP 后端 + P2PHANDSHAKE。
> 一键复现：`bash mars/tests/run_all.sh`（用法：`mars/docs/test-usage.md`）。
> 原始日志：`mars/reports/functional-test-20261224-102457.log`（提交前复跑核验，
> 与当日首跑结果一致——可复现）。

## 涉及类别与覆盖率结论

| 类别 | 清单 | 结论 |
|---|---|---|
| 函数 API | `mars/reports/api-coverage.md` | **31/34 支持，覆盖率 91.2%**；另初判不支持 3 项（GPU 内存语义 `*_on_cuda`，深挖已定界，不计分母）；不支持 3 项（store/EP-PG 组件排除面） |
| 命令行参数 | `mars/reports/cli-coverage.md` | **2/6 支持，覆盖率 33.3%**；不支持 4 项（3 项上游 C++ 二进制未打包 + 1 项 store 组件排除） |

> 算子 / 服务 API / Web 界面类别不涉及（传输库，无 GPU 计算 kernel；无对外
> 服务协议；无 Web UI）——按 §5A「有什么测什么」不列。
> HTTP 元数据服务器作为 Python 模块面并入 CLI 清单（服务端冒烟通过）。

## 实测结果（2026-12-24 运行）

```
total=43  pass=34  fail=0  skip=0  info=9   → FUNCTIONAL_TESTS_PASS
```

- **API 面**：30 个交付绑定方法全部验证（初始化/拓扑/缓冲/注册/同步/批量/
  异步/状态/探测/句柄）；传输链路结构化验证（随机 200 轮、批量 64、
  1/8 MiB 大块、双向并发、异步完成语义、开关循环 20 次）字节级一致。
- **后端选择面**：tcp 可选可用；rdma 参数不强制（无 HCA → 自动 TCP）；
  厂商分配器协议（hip/nvlink/nvlink_intra）优雅回退默认分配器；
  MC_FORCE_TCP 模式可用；拓扑无 NIC（TCP-only fabric）。
- **包级面**：BufferPool=None（store 门控，文档化）；EP/PG 模块 absent；
  mooncake_config 可用；store 依赖模块 ImportError（排除确认）。
- **CLI 面**：topology_dump 与 http_metadata_server 实测通过；
  master/client/bench 二进制未打包、store_rest_server 组件排除（文档化）。
- **GPU 内存语义**：交付构建未暴露 `*_on_cuda`；cu-bridge 链接面可行
  （291 符号）但 USE_CUDA 构建止步于排除组件的编译不兼容（KI-5，
  初判不支持定界）。

## 已知限制（摘要，详见 mars/docs/KNOWN-ISSUES.md）

1. 托管缓冲自动注册，重复注册 rc=-7（契约行为）；
2. 未知元数据串 → LOG(FATAL) 进程中止（调用方须配置校验）；
3. 批量传输未注册源缓冲行为非确定（隔离复测正常；受支持契约=注册缓冲）；
4. USE_HTTP/etcd/redis 未编译（离线环境约束）；
5. GPU 内存语义 `*_on_cuda` 初判不支持（KI-5 深挖定界）；
6. 无 RDMA 设备（环境约束，验证面=TCP）；
7. 并发测试需独立端口段（MC_TEST_PORT_BASE）。
