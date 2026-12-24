# mars/docs — 项目文档索引

> 移植项目详细文档（§6A.11）。与 `mars/reports/` 分工：reports 放覆盖率
> 摘要与总结清单，docs 放逐项明细与过程记录。

| 文件 | 内容 |
|---|---|
| `PORT-HISTORY.md` | 版本移植记录（表格化：日期/上游版本/SDK/适配改动/验证结论/分支）+ 转支持记录表 + 反哺去向 |
| `KNOWN-ISSUES.md` | 已知问题与规避（现象→根因→规避→影响→状态）：KI-1 托管缓冲重复注册、KI-2 未知元数据 FATAL、KI-3 批量未注册源非确定、KI-4 USE_HTTP 离线不可行、KI-5 GPU 内存语义深挖、KI-6 无 RDMA 设备、KI-7 端口分配器并发 |
| `PORT-DIFF.md` | 相对上游 v0.3.12 的逐文件差异清单（删除 23 项 + 修改 45 文件 + 新增） |
| `UPSTREAM-TRACK.md` | 上游 main/tag 同步追踪与分支等价证据 |
| `api-surface.md` | 函数 API 逐项明细（绑定方法签名语义、返回码契约、批量传输注册缓冲契约） |
| `test-usage.md` | `mars/tests/` 测试脚本用法、参数、结果判读 |

## 快速定位

- 支持/不支持四态清单 → `mars/reports/api-coverage.md`、`mars/reports/cli-coverage.md`
- 测试复现入口 → `mars/tests/run_all.sh`（用法见 `test-usage.md`）
- 构建/验证/运行细节 → `mars/QUICK_START.md`
- 真机环境快照 → `mars/ENV.md`
- 性能观测 → `mars/PERF.md` + `mars/benchmarks/`
