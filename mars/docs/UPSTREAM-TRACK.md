# UPSTREAM-TRACK — 上游同步追踪

> 记录官方上游 main / tag 的新版本追踪决策。服务 main 跟官方 main 的长期
> 迭代与版本分支的 tag 移植决策。

| 日期 | 上游 commit/tag | 本次同步/取舍 | 对拍结论 | 对应分支 |
|---|---|---|---|---|
| 2026-12-20 | tag `v0.3.12` | 首次移植基线：上游 v0.3.12 全树直移 + 移除式适配（厂商后端/EP/PG/治理清理，见 PORT-DIFF） | 移植树 vs 上游 v0.3.12 全树 diff 核验：差异全部为移除式适配（删除 23 项 + 45 文件厂商后端条件清理），保留代码零语义改写 | main + 0.3.12 |
| 2026-12-24 | tag `v0.3.12`（复核） | 无新版本同步；分支等价核验：`git diff --stat main origin/0.3.12` 为空（同一提交 1cdcbf4，树逐字节一致）→ 「树等价，0.3.12 由 main 测试覆盖」 | 功能测试在 main 工作树执行，结论覆盖两分支 | main + 0.3.12 |

## 待追踪事项

- 上游 main 后续版本（> v0.3.12）：按 §1A，新版本移植需用户指明目标 tag；
  同步时注意本仓移除面（厂商后端/EP/PG）在新版本中的路径变化。
- 上游 transfer engine API 面变化（新增 pybind 方法/协议）：同步后刷新
  `mars/reports/api-coverage.md` 与 `mars/tests/test_engine_api.py`。
