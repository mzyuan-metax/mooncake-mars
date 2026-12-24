# benchmarks — 原始基准数据

> 性能原始数据存档（§6A.15：脚本 + 原始结果，保证可复现可复核）。

## 2026-12-24 回环传输吞吐观测（真机实测）

来源：`mars/tests/test_transfer_loopback.py` 之 `loop_large_blocks` 用例
（`bash mars/tests/run_all.sh loopback`），2026-12-24 air-gapped 真卡机、
无并发负载窗口、MC_LOG_LEVEL=ERROR。

```
loop_large_blocks PASS: 1MiB write=3.8Gbps read=12.1Gbps; 8MiB write=12.8Gbps read=12.8Gbps
loop_random_rounds PASS: rounds=200 sizes=16..4096 mismatches=0
loop_batch_64 PASS: nb=64 write_rc=0 read_rc=0 readback=True
loop_bidirectional PASS: rc1=0 rc2=0 target_got=True initiator_got=True
loop_async_completion PASS: data_ok=True
loop_submit_check PASS: final=1 data_ok=True
loop_open_close_cycles PASS: cycles=20 failures=0
```

完整原始日志：`mars/reports/functional-test-20261224-*.log`（仓库内留存
当次运行日志副本于 reports/）。

## 说明

- 回环（127.0.0.1）含完整 TCP 协议栈与元数据握手开销，数值为量级观测，
  非网卡线速；
- 1 MiB 写首测含连接建立开销（偏低），8 MiB 稳态 12.8 Gbps；
- 小消息（≤4KB）以一致性为准，不做吞吐结论。
