# DEPS — C++ 构建依赖清单（单一事实源）

> transfer_engine 无条件链接的主机侧依赖（离线真卡机构建到依赖前缀
> `~/mooncake-deps/usr`）。Python 运行依赖见 `requirements.txt`。
> 构建步骤与环境变量见 `QUICK_START.md` / AGENTS.md §4。

| 依赖 | 版本 | 来源/构建方式 |
|---|---|---|
| gflags | 2.2.2 | 源码 cmake（`-DCMAKE_POLICY_VERSION_MINIMUM=3.5` 适配 CMake 4.x） |
| glog | 0.7.1 | 源码 cmake（`-DWITH_GFLAGS=ON`，依赖 gflags） |
| jsoncpp | 1.9.6 | 源码 cmake |
| yaml-cpp | 0.8.0 | 源码 cmake |
| libnuma | numactl 2.0.16 | 源码手工 gcc（离线机无 autoconf：单文件集 + versions.ldscript） |
| ibverbs / libibumad | rdma-core 39.0 | Ubuntu jammy deb 解包（dpkg-deb -x，免 root）；补 `libibverbs.so`→`.so.1` 链接符号 |
| libnl-3 / libnl-route-3 | 3.5.0 | Ubuntu jammy deb 解包 |
| asio | standalone 1.30.2（头） | 头文件；yalantinglibs 亦捆绑（thirdparty） |
| yalantinglibs | 上游子模块 | header-only INTERFACE；`cmake --install` 装头 + cmake config |
| pybind11 | 上游子模块 | Python 绑定（engine pybind 模块） |

## 构建期工具

| 工具 | 来源 |
|---|---|
| cmake / ninja | 构建 venv（Python 3.12） |
| g++ | 系统（主机侧直编；交付面无设备代码） |
| cu-bridge（cucc/nvcc 包装） | `/opt/hpcc/tools/cu-bridge` + `~/fa-cudir`（GPU 路径实验用，交付构建非必需） |

## 门控关闭的依赖面（不构建）

- curl（USE_HTTP=OFF：离线机无 curl 开发头文件）；
- etcd/redis 客户端库（USE_ETCD/USE_REDIS=OFF）；
- CUDA 驱动 API 开发面（交付构建 USE_CUDA=OFF；GPU 内存语义深挖见
  KNOWN-ISSUES KI-5）；
- Mellanox mlx5/peermem、NVLink fabric、cuFile（架构性排除）。
