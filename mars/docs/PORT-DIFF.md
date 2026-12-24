# PORT-DIFF — 相对上游 kvcache-ai/Mooncake v0.3.12 的差异清单

> 对上游 tag `v0.3.12` 的逐文件差异（`diff -rq` 全树比对，排除 `.git`/`extern`
> 子模块/`mars/`）。移植方式 = **上游源码直移 + 移除式适配**：删除厂商专用
> 后端与不适用组件，保留代码零语义改写（无符号重写）。
>
> 差异总量：**删除 23 项**（目录/文件），**修改 45 个文件**（全部为厂商后端
> 移除及其条件编译/字符串伴随清理），**新增 1 个文件**（verify_tcp.py，
> 移植验证脚本；后由 `mars/tests/` 测试套件取代其职责，保留作最小冒烟）。

## 1. 删除：第三方 GPU 厂商专用传输后端（红线要求 + Mars 不适用）

> 下表中「厂商后端」指上游与该厂商 GPU SDK 绑定的专用传输后端（目录/文件/
> 宏/协议串均以该厂商命名；按红线不在本文复现其标识字面量，以
> `include/transport/<厂商>_transport/`、`USE_<厂商>` 等通配指代——上游
> v0.3.12 树内可逐一核点对应）。

| 上游路径（通配指代） | 说明 |
|---|---|
| `mooncake-transfer-engine/include/transport/<厂商>_transport/` | 厂商 GPU 专用传输后端头文件 |
| `mooncake-transfer-engine/src/transport/<厂商>_transport/` | 同上（实现） |
| `mooncake-transfer-engine/include/gpu_vendor/<厂商>.h` | 厂商 GPU 运行时适配头 |
| `mooncake-transfer-engine/include/transport/device/<厂商>/` | 厂商 GPU 设备传输（IBGDA 族）头 |
| `mooncake-transfer-engine/src/transport/device/ibgda_device_transport_<厂商>_stub.cpp` | 厂商 GPU IBGDA 存根 |

**伴随修改（45 个修改文件的全部性质）**：上述后端在以下位置的引用被移除——

- `src/multi_transport.cpp`：`USE_<厂商>` include、`proto == "<厂商>"` 安装分支、
  多协议优先级表中的厂商条目；
- `include/cuda_alike.h`：`USE_<厂商>` 分支（gpu_vendor 头选择）与 GPU_PREFIX
  条件；
- `src/transfer_engine_impl.cpp`：`USE_<厂商>` 自动传输安装分支
  （`MC_<厂商>_HOST_TRANSPORT` 等环境变量）；
- `src/transport/tcp_transport/tcp_transport.cpp`：`USE_<厂商>` 的
  `copyTcpCudaMemory` 设备内存暂存拷贝块；
- `src/transfer_metadata.cpp`：协议校验/组合校验中的厂商协议字符串
  （`"hip" || "<厂商>"` → `"hip"`，错误文案同步）；
- `src/memory_location.cpp`、`src/topology.cpp`、`src/transfer_engine.cpp`、
  `include/transfer_engine.h`、`include/transfer_engine_impl.h`、
  `include/transport/device/*.cuh`、`src/transport/device/p2p_device_transport.cpp`、
  `src/transport/efa_transport/efa_context.cpp`、
  `src/transport/rdma_transport/rdma_context.cpp`、`tent/**`、
  `mooncake-store/**/accelerator_*`：`USE_<厂商>` 条件编译分支移除（含移除后
  行连接符整理）；
- `mooncake-wheel/mooncake/mooncake_config.py`：协议白名单中的厂商条目与
  文档行；
- CMake：`CMakeLists.txt`、`mooncake-common/common.cmake`、
  `mooncake-transfer-engine/CMakeLists.txt`、`src/CMakeLists.txt`、
  `src/transport/CMakeLists.txt`、`src/transport/device/CMakeLists.txt`、
  `include/CMakeLists.txt`、`nvlink-allocator/{CMakeLists.txt,build.sh}`：
  `USE_<厂商>` 选项/门控/链接移除；
- example/tests（`transfer_engine_bench*.cpp`、`transfer_engine_validator.cpp`、
  `rdma_transport_test*.cpp`、`tcp_transport_test.cpp` 等）：厂商引用清理；
- `docs/source/getting_started/build.md`、`docs/source/zh_archive/build.md`：
  构建文档中的厂商后端段落移除。

## 2. 删除：EP/PG 组件（独立组件，不在 transfer engine 移植范围）

| 上游路径 | 说明 |
|---|---|
| `mooncake-ep/` | expert-parallel 组件（C++/CUDA 扩展） |
| `mooncake-pg/` | process-group 组件 |
| `mooncake-wheel/mooncake/ep.py`、`pg.py` | EP/PG Python 模块 |
| `mooncake-wheel/mooncake/mooncake_ep_buffer.py`、`mooncake_elastic_buffer.py` | EP 缓冲/弹性缓冲模块 |
| `mooncake-wheel/mooncake/mooncake_ssd_register.py`、`mooncake_ssd_unregister.py` | SSD 注册模块（EP 关联） |
| `mooncake-wheel/mooncake/spdk_tgt_create.py` | SPDK 目标创建（存储关联） |
| `mooncake-wheel/tests/test_mooncake_ep.py`、`test_regmr_overhead.py` | EP 相关测试 |

## 3. 删除：治理/CI/资产文件（零 CI + 红线）

| 上游路径 | 说明 |
|---|---|
| `.pre-commit-config.yaml` | CI 钩子配置（零 CI 规范） |
| `CLAUDE.md`、`CODE_OF_CONDUCT.md`、`CONTRIBUTING.md`、`MAINTAINERS.md` | 上游治理文件（移植仓不需要） |
| `monitoring/` | 上游监控部署资产 |
| `image/hardwares/<厂商>_logo.png` | 厂商 logo 图像资产（红线） |

## 4. 修改：移植文档（非上游代码）

| 文件 | 说明 |
|---|---|
| `README.md` | 替换为 Mars HTHPCC 移植 README（上游 README 备份于 `mars/README.orig.md`，已脱敏） |
| `AGENTS.md` | 替换为移植仓 AGENTS（约束/构建/验证/已知限制） |

## 5. 新增（移植侧）

| 路径 | 说明 |
|---|---|
| `verify_tcp.py` | TCP 数据一致性最小冒烟脚本（双引擎回环；`mars/tests/run_all.sh` 为完整测试入口） |
| `mars/` | 移植项目目录（本目录树：测试/报告/文档/脚本） |

## 6. 未触碰（保留上游原样）

- `extern/pybind11`、`extern/yalantinglibs`（子模块，原样）；
- `mooncake-store/`、`mooncake-p2p-store/`、`mooncake-rl/` 等组件源码
  （构建门控关闭，不在交付面；其中 accelerator 相关文件的差异仅为
  `USE_<厂商>` 条件移除，属第 1 节伴随修改）；
- `mooncake-transfer-engine/tests/`（上游 C++ 测试，BUILD_UNIT_TESTS=OFF
  不构建；其中厂商后端相关差异同上）。

## 7. 构建系统适配（交付构建选项，非源码改动）

交付构建（主机侧 TCP）：`-DWITH_TE=ON -DWITH_STORE=OFF -DWITH_EP=OFF
-DUSE_TCP=ON -DUSE_HTTP=OFF -DBUILD_UNIT_TESTS=OFF -DBUILD_EXAMPLES=OFF
-DBUILD_BENCHMARK=OFF` + 依赖前缀（gflags/glog/jsoncpp/yaml-cpp/libnuma/
ibverbs/asio/yalantinglibs/pybind11）。细节见 `mars/QUICK_START.md` 与
AGENTS.md §4。
