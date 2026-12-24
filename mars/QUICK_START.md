# QUICK_START — 编译 / 验证 / 运行详细步骤

> 根目录 README 的「编译/验证/运行」三节只留代码块；本文件收录完整步骤、
> 环境、注意事项与排错。环境快照见 `ENV.md`。

## 1. 编译（Mars 真卡机，air-gapped）

### 1.1 前置

- Mars HTHPCC SDK：`/opt/hpcc`（含 cu-bridge `tools/cu-bridge`）；
- Python 3.12 环境（构建用，含 cmake/ninja/pybind11 可用）；
- 依赖前缀 `~/mooncake-deps/usr`（离线机构建，见 AGENTS.md §4.2）：
  gflags 2.2.2 / glog 0.7.1 / jsoncpp 1.9.6 / yaml-cpp 0.8.0 /
  libnuma（手工 gcc）/ ibverbs+libnl（jammy deb 解包）/ asio 头 /
  yalantinglibs（上游子模块安装）。

### 1.2 环境变量

```bash
export PREFIX=$HOME/mooncake-deps/usr
export CUDA_HOME=$HOME/fa-cudir          # cu-bridge 目录（GPU 路径需要）
export HPCC_PATH=/opt/hpcc
export PATH=$HOME/fa-venv/bin:$CUDA_HOME/bin:$HPCC_PATH/htgpu_llvm/bin:$HPCC_PATH/bin:$PATH
export LD_LIBRARY_PATH=/opt/hpcc/ompi/lib:/opt/hpcc/lib64:/opt/hpcc/lib:$PREFIX/lib
export CMAKE_PREFIX_PATH=$PREFIX
export MAX_JOBS=16
```

### 1.3 配置 + 构建（主机侧 TCP 交付面）

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DWITH_TE=ON -DWITH_STORE=OFF -DWITH_EP=OFF -DWITH_P2P_STORE=OFF \
  -DWITH_STORE_RUST=OFF -DWITH_RUST_EXAMPLE=OFF -DWITH_STORE_GO=OFF \
  -DUSE_TCP=ON -DUSE_HTTP=OFF \
  -DBUILD_UNIT_TESTS=OFF -DBUILD_EXAMPLES=OFF -DBUILD_BENCHMARK=OFF \
  -DPython3_EXECUTABLE=$HOME/fa-venv/bin/python \
  -DCMAKE_PREFIX_PATH=$PREFIX \
  -DCMAKE_CXX_FLAGS=-I$PREFIX/include -DCMAKE_C_FLAGS=-I$PREFIX/include \
  -DCMAKE_SHARED_LINKER_FLAGS=-L$PREFIX/lib \
  -DCMAKE_MODULE_LINKER_FLAGS=-L$PREFIX/lib \
  -DCMAKE_EXE_LINKER_FLAGS=-L$PREFIX/lib \
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5
cmake --build build --parallel 16
# 产物：build/mooncake-integration/engine.cpython-312-x86_64-linux-gnu.so
#       build/mooncake-common/libasio.so
#       build/mooncake-transfer-engine/src/libtransfer_engine.a
```

注意事项（实机踩坑，详见 AGENTS.md §5）：
- CMake 4.x 需 `-DCMAKE_POLICY_VERSION_MINIMUM=3.5`（旧依赖 cmake_minimum_required）；
- 裸名链接库（jsoncpp/glog/numa/ibverbs）无 include 传播 → 全局 `-I$PREFIX/include`
  + `-L$PREFIX/lib`；
- `USE_HTTP=OFF`：离线机无 curl 开发头文件；
- 编译限核：`taskset -c 0-7 nice -n 10`（共享机纪律）。

### 1.4 wheel 打包 + 安装

```bash
# 组装：engine*.so → mooncake/engine.so；libasio.so → mooncake/libasio.so
# pyproject 版本设 mars 本地版本段（PEP 440，见 AGENTS.md §1）：
#   0.3.12+mooncake-transfer-engine0.3.12-hpcc<SDK>
pip wheel mooncake-wheel --no-deps --no-build-isolation -w mooncake-wheel/dist
pip install --no-deps --force-reinstall mooncake-wheel/dist/mooncake_transfer_engine-*.whl
# 回读核验：pip show mooncake-transfer-engine
```

### 1.5 Python 运行依赖（离线）

```bash
pip install --no-index --find-links <wheelhouse>/closure aiohttp requests msgpack
# 或：bash mars/scripts/install_deps.sh
```

## 2. 验证（功能测试）

```bash
# 一键全量（六类：api/loopback/backend/pkg/cli/gpu）
bash mars/tests/run_all.sh

# 指定类别
bash mars/tests/run_all.sh api loopback

# 最小冒烟（仓库根）
python verify_tcp.py    # 需 LD_LIBRARY_PATH 含依赖前缀 lib
```

- 判定：结尾 `FUNCTIONAL_TESTS_PASS`（0 失败）；日志落 `mars/reports/`。
- 条件：无需 GPU（主机侧 TCP）；venv + 依赖前缀由 `env_common.sh` 自动注入。
- 逐项清单：`mars/reports/api-coverage.md`、`mars/reports/cli-coverage.md`。

## 3. 运行（使用）

```python
from mooncake.engine import TransferEngine

# target 段（被读/写方）
target = TransferEngine()
target.initialize("127.0.0.1:12345", "P2PHANDSHAKE", "tcp", "")
target_name = f"127.0.0.1:{target.get_rpc_port()}"
target_buf = target.allocate_managed_buffer(64 * 1024 * 1024)

# initiator 段（发起方）
init = TransferEngine()
init.initialize("127.0.0.1:12347", "P2PHANDSHAKE", "tcp", "")
init_buf = init.allocate_managed_buffer(64 * 1024 * 1024)

# 写：本地 src → 对端 target_buf（字节数）
init.transfer_sync_write(target_name, src_addr, target_buf, length)
# 读：对端 target_buf → 本地 dst
init.transfer_sync_read(target_name, dst_addr, target_buf, length)
```

- 元数据：`P2PHANDSHAKE`（免中心服务器；交付构建唯一可用后端）。
- 批量/异步/状态 API 契约见 `mars/docs/api-surface.md`。
- Demo：仓库根 `verify_tcp.py`（双引擎 TCP 写入/读回一致性）。

## 4. 排错

| 现象 | 处置 |
|---|---|
| `import mooncake.engine` 报 libglog/libjsoncpp/libibverbs not found | `export LD_LIBRARY_PATH=$HOME/mooncake-deps/usr/lib:...` |
| register_memory rc=-7「overlapped memory region」 | 托管缓冲已自动注册，勿重复注册（KI-1） |
| initialize 未知元数据串进程 abort | 元数据串须为 P2PHANDSHAKE（KI-2） |
| 批量传输数据未落位 | 源缓冲须已注册（注册缓冲模式，KI-3） |
| 队列创建挂起/超时 | GPU 卡被占用时避免同卡测试；本测试面无需 GPU |
