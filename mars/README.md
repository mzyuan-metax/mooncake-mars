# mars/ — 移植项目目录

> 本目录承载 mooncake-mars 移植新增的全部项目文件（源码保持上游原始结构，
> 不重组）。维护依赖本地技能：`mars-hpcc-github`（目录/测试/发布规范）、
> `mars-hpcc-offline-build`（离线真机构建）、`mars-hpcc-mooncake`（项目
> 专属约定）——技能不随仓推送，仅列名。
>
> 与根目录分工：根 `README.md` = 仓库主入口（十节）；根 `AGENTS.md` = 约束/
> 构建/验证/已知限制的标准载体；本目录 = 可复现测试代码 + 覆盖率清单 +
> 过程文档 + 依赖/脚本。

## 子目录与文件职责

| 路径 | 职责 |
|---|---|
| `README.md` | 本文件（目录总说明） |
| `QUICK_START.md` | 详细编译/验证/运行步骤（根 README 三节只留代码块） |
| `ENV.md` | 真机环境快照（SDK/工具链/venv/依赖前缀/环境变量/资源纪律） |
| `PERF.md` + `benchmarks/` | 性能观测台账 + 原始数据（回环传输吞吐，真机实测） |
| `PROMPT.md` | 完整移植/维护提示词（README「提示词」节入口） |
| `docs/` | 项目文档：PORT-HISTORY / KNOWN-ISSUES / PORT-DIFF / UPSTREAM-TRACK / api-surface / test-usage / 索引 |
| `reports/` | 测试报告与四态覆盖清单：api-coverage / cli-coverage / functional-test-summary / 原始测试日志 |
| `tests/` | 可复现测试代码（一键 `run_all.sh`；六类覆盖 + 共享工具） |
| `scripts/` | `install_deps.sh`（离线感知依赖安装）等 |
| `requirements.txt` | Python 运行依赖（精确版本，单一事实源） |
| `DEPS.md` | C++ 依赖前缀清单（构建期依赖，单一事实源） |
| `README.orig.md` | 上游 README 备份（v0.3.12，已按红线脱敏，见 PORT-DIFF） |

## 四态覆盖清单入口（§5A）

- 函数 API：`reports/api-coverage.md`（31/34 支持，91.2%；初判不支持 3 项
  为 GPU 内存语义 `*_on_cuda`，深挖已定界）；
- 命令行参数：`reports/cli-coverage.md`（2/6 支持，33.3%）；
- 算子/服务 API/Web 界面：不涉及（传输库），不列。
