# ENV — 真机环境快照（Mars 真卡机）

> 环境事实记录（无内网 IP/凭据）。约束与踩坑见 AGENTS.md。
> 快照日期：2026-12-24。

## 硬件 / 系统

| 项 | 值 |
|---|---|
| GPU | 2× Mars GPU（测试用 GPU1，经 `/home/test/.gpu-test.lock` flock 排队） |
| 系统 | Ubuntu 22.04（jammy），16 核 |
| 网络 | air-gapped（离线；HF_HUB_OFFLINE 等守护）；RDMA：内核 irdma0/1（Ethernet，非 RoCE），用户态 provider 栈不在位 → 无可用 RDMA 设备 |

## SDK / 工具链

| 项 | 值 |
|---|---|
| Mars HTHPCC SDK | `/opt/hpcc`（3.10.2.6 世代） |
| cu-bridge | `/opt/hpcc/tools/cu-bridge`；兼容头目录 `~/fa-cudir`（include：cuda.h/cuda_runtime.h/bridge/...） |
| CUDA 兼容运行时符号库 | `/opt/hpcc/lib64/libsymbol_cu.so`（291 个 cuda* 符号）；`~/fa-cudir/lib64/libcudart.so` → `/opt/hpcc/lib64/libhcruntime.so` |
| nvcc 包装 | `~/fa-cudir/bin/nvcc` → cucc（`/opt/hpcc/tools/cu-bridge/bin/cucc`） |
| 编译器 | g++（主机侧直编）；htcc（htgpu_llvm，设备路径本组件不用） |
| GPU 管理 | `ht-smi` |

## Python 环境

| 环境 | 路径 | 用途 |
|---|---|---|
| 构建 venv | `~/fa-venv`（Python 3.12.11，torch 2.13.1-hpcc） | cmake/ninja/pybind11 + 构建期 torch（本组件构建不依赖 torch） |
| 验证 venv | `~/venv-mooncake`（Python 3.12.11） | 安装本仓 wheel + 运行 `mars/tests/` |

### venv-mooncake 已装（2026-12-24 状态）

- `mooncake-transfer-engine`（本仓 wheel，mars 本地版本段，pip show 回读一致）；
- Python 运行依赖（离线 wheelhouse 闭包安装）：aiohttp 3.14.5 / requests
  2.34.2 / msgpack 1.2.4（+ urllib3/certifi/idna/charset_normalizer/
  multidict/yarl/propcache/frozenlist/aiosignal/attrs/aiohappyeyeballs/
  typing_extensions）。

## 依赖前缀（`~/mooncake-deps/usr`）

gflags 2.2.2 / glog 0.7.1 / jsoncpp 1.9.6 / yaml-cpp 0.8.0 / libnuma
（numactl 2.0.16 手工 gcc）/ ibverbs+libnl+libibumad（jammy deb 解包，
rdma-core 39.0 / libnl 3.5.0）/ asio 头（standalone 1.30.2）/
yalantinglibs（上游子模块，header-only + cmake config）。

## 环境变量集合（测试/运行口径）

```bash
export PREFIX=$HOME/mooncake-deps/usr
export LD_LIBRARY_PATH=$PREFIX/lib:/opt/hpcc/ompi/lib:/opt/hpcc/lib64:/opt/hpcc/lib
export HPCC_PATH=/opt/hpcc
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
# 构建期另需：CUDA_HOME=$HOME/fa-cudir、CMAKE_PREFIX_PATH=$PREFIX、MAX_JOBS
```

## wheelhouse / 离线物料

- Python 依赖闭包 wheelhouse：真机多工作线 wheelhouse 目录（`*/closure/`，
  含 aiohttp/requests/msgpack 全家）；
- 依赖前缀物料：本地备料 → rsync → 真机构建（脚本留档真机工作目录）。

## 测试资源纪律

- GPU：测试用 GPU1；`flock -w 7200 /home/test/.gpu-test.lock` 排队；测前
  `ht-smi` 查空闲、测毕复核释放；GPU0 外部负载勿动；禁 `pkill -f`。
- 编译/测试限核：`taskset -c 0-7 nice -n 10`；长任务 nohup+detached+轮询。
- 本测试面（主机侧 TCP）不占 GPU；GPU 探针仅记录设备可见性。
