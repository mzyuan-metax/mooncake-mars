# PORT-HISTORY — 版本移植记录

> 表格化逐版本记录。转支持记录表见文末（§5A 机制）。

## 版本移植记录

| 日期 | 上游版本/基线 | SDK 版本 | 适配改动 | 性能优化项 | 真卡验证结论 | 对应分支/tag |
|---|---|---|---|---|---|---|
| 2026-12-20 | kvcache-ai/Mooncake v0.3.12 | 3.10.2.6 | 上游源码直移 + 移除式适配：厂商 GPU 专用传输后端移除（5 处文件 + 45 文件伴随条件清理）、EP/PG 组件排除、治理/CI/厂商资产清理；构建系统选项门控（WITH_TE/USE_TCP/USE_HTTP 等）+ 离线依赖前缀（gflags/glog/jsoncpp/yaml-cpp/libnuma/ibverbs/asio/yalantinglibs） | 无（首版交付） | 构建通过（g++ 主机侧）；TCP 回环数据一致性通过（随机/批量/大块字节级一致，VERIFY_TCP_PASS）；wheel 安装回读一致 | main + 0.3.12 |
| 2026-12-24 | 同上（基线不变） | 3.10.2.6 | 功能测试闭环：`mars/tests/` 结构化测试套件（API 面 31 项 + CLI 面 6 入口 + 包级探针）；wheel 按 HEAD 重建重装（venv↔HEAD 对应核验）；Python 运行依赖离线补装（aiohttp/requests/msgpack 闭包）；四态覆盖清单 + mars/ 目录规范落地 | TCP 回环吞吐观测入 `mars/PERF.md`（1/8 MiB 写 3.8–12.8 Gbps） | 功能测试 43 项 0 失败（34 PASS + 9 INFO 探针；提交前复跑核验可复现）；GPU 内存语义 USE_CUDA 构建深挖已定界（KI-5，初判不支持） | main + 0.3.12 |

## 转支持记录（§5A 机制）

| 项名 | 初判日期/版本 | 转支持日期/版本 | 根因 | 适配方案 | 验证结果 | 提交 |
|---|---|---|---|---|---|---|
| （暂无） | — | — | — | — | — | — |

> 候选：`*_on_cuda` GPU 流式传输 API（初判 2026-12-24，KI-5 深挖已定界：
> 阻塞点=USE_CUDA 构建必携带架构性排除的设备传输组件；若构建侧门控/裁剪 +
> cu-bridge 命名适配落地且 GPU 回环实测通过，则在此登记转支持）。

## 反哺去向（§0.10 追溯）

| 日期 | 类别 | 目标技能 | 经验摘要 |
|---|---|---|---|
| 2026-12-24 | ① 项目技能 | `mars-hpcc-mooncake` | 功能测试闭环口径（API/CLI 四态清单、批量传输注册缓冲契约、元数据后端门控面、USE_CUDA/cu-bridge 深挖路径）→ 项目技能更新稿 `skill-update-SKILL.md` |
| 2026-12-24 | ② 平台技能 | `mars-hpcc-offline-build` | cu-bridge CUDA 兼容运行时主机侧链接面：libcudart→libsymbol_cu 替身 + 291 个 cuda* 符号导出 + 上游硬编码 /usr/local/cuda 的构建标志适配法 + 「可配置≠可构建」（driver API 命名面止步点）——**已写入技能**（资产库 `ae4dc6f`，脱敏门禁通过，CHANGELOG 已登记） |
| 2026-12-24 | ③ 项目规范技能 | `mars-hpcc-github` | （仅记录，不改动总规范）四态清单在「组件门控排除」类缺口上的口径实践：排除项记「不支持（原因具体）」而非「初判不支持」 |
