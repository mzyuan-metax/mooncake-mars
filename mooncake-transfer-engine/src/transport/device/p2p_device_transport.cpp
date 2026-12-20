// Copyright 2024 KVCache.AI
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

// P2P device transport — unified NVLink (CUDA) + MTLink (MUSA) implementation.
//
// Uses cuda_alike.h so all cuda* APIs map to musa* when USE_MUSA is defined.
// No #ifdef USE_MUSA / MOONCAKE_EP_USE_MUSA in this file.

#include "transport/device/device_transport.h"

#include <glog/logging.h>
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>

#include "cuda_alike.h"

namespace mooncake {
namespace device {

namespace {

#if defined(USE_CUDA)
bool supportFabricMem() {
    const char* nvlink_ipc = std::getenv("MC_USE_NVLINK_IPC");
    if (nvlink_ipc == nullptr || std::strcmp(nvlink_ipc, "0") != 0)
        return false;

    int num_devices = 0;
    cudaError_t err = cudaGetDeviceCount(&num_devices);
    if (err != cudaSuccess || num_devices == 0) return false;

    for (int device_id = 0; device_id < num_devices; ++device_id) {
        CUdevice cu_device;
        if (cuDeviceGet(&cu_device, device_id) != CUDA_SUCCESS) return false;
        int supported = 0;
        if (cuDeviceGetAttribute(
                &supported, CU_DEVICE_ATTRIBUTE_HANDLE_TYPE_FABRIC_SUPPORTED,
                cu_device) != CUDA_SUCCESS ||
            !supported)
            return false;
    }
    return true;
}

std::vector<int32_t> serializeFabricHandle(const CUmemFabricHandle& handle,
                                           size_t bytes) {
    constexpr size_t kPayloadBytes =
        sizeof(CUmemFabricHandle) + sizeof(uint64_t);
    constexpr size_t kNumInt32s =
        (kPayloadBytes + sizeof(int32_t) - 1) / sizeof(int32_t);
    std::vector<int32_t> result(kNumInt32s, 0);
    auto* payload = reinterpret_cast<uint8_t*>(result.data());
    uint64_t encoded_size = static_cast<uint64_t>(bytes);
    memcpy(payload, &handle, sizeof(CUmemFabricHandle));
    memcpy(payload + sizeof(CUmemFabricHandle), &encoded_size,
           sizeof(encoded_size));
    return result;
}

bool deserializeFabricHandle(const std::vector<int32_t>& encoded,
                             CUmemFabricHandle* handle, size_t* bytes) {
    constexpr size_t kPayloadBytes =
        sizeof(CUmemFabricHandle) + sizeof(uint64_t);
    constexpr size_t kNumInt32s =
        (kPayloadBytes + sizeof(int32_t) - 1) / sizeof(int32_t);
    if (encoded.size() < kNumInt32s) return false;
    const auto* payload = reinterpret_cast<const uint8_t*>(encoded.data());
    uint64_t encoded_size = 0;
    memcpy(handle, payload, sizeof(CUmemFabricHandle));
    memcpy(&encoded_size, payload + sizeof(CUmemFabricHandle),
           sizeof(encoded_size));
    *bytes = static_cast<size_t>(encoded_size);
    return *bytes != 0;
}

struct FabricAllocation {
    CUdeviceptr ptr = 0;
    size_t size = 0;
    CUmemGenericAllocationHandle handle{};
};
#else
bool supportFabricMem() { return false; }
#endif

}  // namespace


class P2pDeviceTransportImpl : public P2pTransport {
   public:
    explicit P2pDeviceTransportImpl(int num_ranks)
        : num_ranks_(num_ranks), use_fabric_mem_(supportFabricMem()) {
        cudaMalloc(&available_table_, num_ranks_ * sizeof(int32_t));
        cudaMemset(available_table_, 0, num_ranks_ * sizeof(int32_t));
        cudaMallocHost(&peer_ptrs_host_, num_ranks_ * sizeof(void*));
        cudaMalloc(&peer_ptrs_dev_, num_ranks_ * sizeof(void*));
        for (int i = 0; i < num_ranks_; ++i) peer_ptrs_host_[i] = nullptr;
        cudaMemset(peer_ptrs_dev_, 0, num_ranks_ * sizeof(void*));
#if defined(USE_CUDA)
        fabric_peer_mappings_.resize(num_ranks_);
#endif
    }

    ~P2pDeviceTransportImpl() override {
#if defined(USE_CUDA)
        cleanupFabricPeerMappings();
        cleanupFabricAllocations();
#endif
        if (available_table_) cudaFree(available_table_);
        if (peer_ptrs_dev_) cudaFree(peer_ptrs_dev_);
        if (peer_ptrs_host_) {
            for (int i = 0; i < num_ranks_ && !use_fabric_mem_; ++i) {
                if (peer_ptrs_host_[i] && peer_ptrs_host_[i] != local_ptr_) {
                    cudaIpcCloseMemHandle(peer_ptrs_host_[i]);
                }
            }
            cudaFreeHost(peer_ptrs_host_);
        }
    }

    void* allocateBuffer(size_t bytes) override {
        void* ptr = nullptr;
#if defined(USE_CUDA)
        if (use_fabric_mem_) {
            int device_id = 0;
            if (cudaGetDevice(&device_id) != cudaSuccess) {
                LOG(ERROR)
                    << "[EP P2P] cudaGetDevice failed before fabric alloc";
                return nullptr;
            }

            CUdevice cu_dev;
            CUresult res = cuDeviceGet(&cu_dev, device_id);
            if (res != CUDA_SUCCESS) {
                LOG(ERROR) << "[EP P2P] cuDeviceGet failed: " << res;
                return nullptr;
            }

            CUmemAllocationProp prop = {};
            prop.type = CU_MEM_ALLOCATION_TYPE_PINNED;
            prop.location.type = CU_MEM_LOCATION_TYPE_DEVICE;
            prop.location.id = cu_dev;
            prop.requestedHandleTypes = CU_MEM_HANDLE_TYPE_FABRIC;

            int rdma_capable = 0;
            cuDeviceGetAttribute(
                &rdma_capable,
                CU_DEVICE_ATTRIBUTE_GPU_DIRECT_RDMA_WITH_CUDA_VMM_SUPPORTED,
                cu_dev);
            if (rdma_capable) prop.allocFlags.gpuDirectRDMACapable = 1;

            size_t granularity = 0;
            res = cuMemGetAllocationGranularity(
                &granularity, &prop, CU_MEM_ALLOC_GRANULARITY_MINIMUM);
            if (res != CUDA_SUCCESS) {
                LOG(ERROR) << "[EP P2P] cuMemGetAllocationGranularity failed: "
                           << res;
                return nullptr;
            }

            size_t fabric_alloc_size = std::max(
                granularity, (bytes + granularity - 1) & ~(granularity - 1));
            CUmemGenericAllocationHandle fabric_mem_handle{};
            res = cuMemCreate(&fabric_mem_handle, fabric_alloc_size, &prop, 0);
            if (res != CUDA_SUCCESS) {
                LOG(ERROR) << "[EP P2P] cuMemCreate(FABRIC) failed: " << res;
                return nullptr;
            }

            CUdeviceptr reserved = 0;
            res = cuMemAddressReserve(&reserved, fabric_alloc_size, granularity,
                                      0, 0);
            if (res != CUDA_SUCCESS) {
                cuMemRelease(fabric_mem_handle);
                LOG(ERROR) << "[EP P2P] cuMemAddressReserve failed: " << res;
                return nullptr;
            }

            res =
                cuMemMap(reserved, fabric_alloc_size, 0, fabric_mem_handle, 0);
            if (res != CUDA_SUCCESS) {
                cuMemAddressFree(reserved, fabric_alloc_size);
                cuMemRelease(fabric_mem_handle);
                LOG(ERROR) << "[EP P2P] cuMemMap failed: " << res;
                return nullptr;
            }

            int device_count = 0;
            cudaGetDeviceCount(&device_count);
            std::vector<CUmemAccessDesc> access(device_count);
            for (int i = 0; i < device_count; ++i) {
                access[i].location.type = CU_MEM_LOCATION_TYPE_DEVICE;
                access[i].location.id = i;
                access[i].flags = CU_MEM_ACCESS_FLAGS_PROT_READWRITE;
            }
            res = cuMemSetAccess(reserved, fabric_alloc_size, access.data(),
                                 device_count);
            if (res != CUDA_SUCCESS) {
                cuMemUnmap(reserved, fabric_alloc_size);
                cuMemAddressFree(reserved, fabric_alloc_size);
                cuMemRelease(fabric_mem_handle);
                LOG(ERROR) << "[EP P2P] cuMemSetAccess failed: " << res;
                return nullptr;
            }

            ptr = reinterpret_cast<void*>(reserved);
            fabric_allocations_.emplace(
                ptr, FabricAllocation{reserved, fabric_alloc_size,
                                      fabric_mem_handle});
            LOG(INFO) << "[EP P2P] allocated fabric buffer bytes=" << bytes
                      << " mapped_bytes=" << fabric_alloc_size;
            return ptr;
        }
#endif
        cudaError_t err = cudaMalloc(&ptr, bytes);
        if (err != cudaSuccess) {
            LOG(ERROR) << "[EP P2P] device allocation(" << bytes
                       << ") failed: " << cudaGetErrorString(err);
            return nullptr;
        }
        return ptr;
    }

    void freeBuffer(void* ptr) override {
#if defined(USE_CUDA)
        if (ptr == nullptr) return;
        if (use_fabric_mem_) {
            auto it = fabric_allocations_.find(ptr);
            if (it == fabric_allocations_.end()) {
                LOG(ERROR) << "[EP P2P] unknown fabric buffer=" << ptr;
                return;
            }
            if (ptr == local_ptr_) {
                cleanupFabricPeerMappings();
                local_ptr_ = nullptr;
            }
            FabricAllocation allocation = it->second;
            fabric_allocations_.erase(it);
            cuMemUnmap(allocation.ptr, allocation.size);
            cuMemAddressFree(allocation.ptr, allocation.size);
            cuMemRelease(allocation.handle);
            return;
        }
#endif
        cudaFree(ptr);
    }

    std::vector<int32_t> exportIpcHandle(void* ptr) override {
#if defined(USE_CUDA)
        if (use_fabric_mem_) {
            auto it = fabric_allocations_.find(ptr);
            if (it == fabric_allocations_.end()) {
                LOG(ERROR) << "[EP P2P] unknown fabric buffer=" << ptr;
                return {};
            }
            CUmemFabricHandle export_handle;
            CUresult res =
                cuMemExportToShareableHandle(&export_handle, it->second.handle,
                                             CU_MEM_HANDLE_TYPE_FABRIC, 0);
            if (res != CUDA_SUCCESS) {
                LOG(ERROR)
                    << "[EP P2P] cuMemExportToShareableHandle(FABRIC) failed: "
                    << res;
                return {};
            }
            return serializeFabricHandle(export_handle, it->second.size);
        }
#endif
        cudaIpcMemHandle_t handle;
        cudaError_t err = cudaIpcGetMemHandle(&handle, ptr);
        if (err != cudaSuccess) {
            LOG(ERROR) << "[EP P2P] IPC handle export failed: "
                       << cudaGetErrorString(err);
            return {};
        }
        constexpr size_t kHandleBytes = sizeof(cudaIpcMemHandle_t);
        constexpr size_t kNumInt32s =
            (kHandleBytes + sizeof(int32_t) - 1) / sizeof(int32_t);
        std::vector<int32_t> result(kNumInt32s);
        memcpy(result.data(), &handle, kHandleBytes);
        return result;
    }

    void importPeerHandles(
        void* local_ptr, int rank, int num_ranks,
        const std::vector<std::vector<int32_t>>& remote_handles,
        const std::vector<int>& active_ranks_mask) override {
        local_ptr_ = local_ptr;
        int device_id = 0;
        cudaGetDevice(&device_id);
        int device_count = 0;
        cudaGetDeviceCount(&device_count);
        CHECK_GT(device_count, 0) << "No CUDA/MUSA devices found";

        std::vector<int32_t> available(num_ranks_, 0);
        available[rank] = 1;
        peer_ptrs_host_[rank] = local_ptr;

#if defined(USE_CUDA)
        if (use_fabric_mem_) {
            cleanupFabricPeerMappings();
            all_peers_accessible_ = true;
            std::vector<CUmemAccessDesc> access(device_count);
            for (int i = 0; i < device_count; ++i) {
                access[i].location.type = CU_MEM_LOCATION_TYPE_DEVICE;
                access[i].location.id = i;
                access[i].flags = CU_MEM_ACCESS_FLAGS_PROT_READWRITE;
            }
            for (int dst = 0; dst < num_ranks_; ++dst) {
                if (active_ranks_mask[dst] == 0) continue;
                if (dst == rank) continue;
                if (dst >= static_cast<int>(remote_handles.size())) {
                    all_peers_accessible_ = false;
                    break;
                }
                CUmemFabricHandle export_handle;
                size_t mapped_size = 0;
                if (!deserializeFabricHandle(remote_handles[dst],
                                             &export_handle, &mapped_size)) {
                    all_peers_accessible_ = false;
                    break;
                }

                CUmemGenericAllocationHandle handle;
                CUresult res = cuMemImportFromShareableHandle(
                    &handle, &export_handle, CU_MEM_HANDLE_TYPE_FABRIC);
                if (res != CUDA_SUCCESS) {
                    LOG(ERROR)
                        << "[EP P2P] cuMemImportFromShareableHandle(FABRIC) "
                           "failed for rank "
                        << dst << ": " << res;
                    all_peers_accessible_ = false;
                    break;
                }

                CUdeviceptr peer_reserved = 0;
                res = cuMemAddressReserve(&peer_reserved, mapped_size, 0, 0, 0);
                if (res != CUDA_SUCCESS) {
                    cuMemRelease(handle);
                    LOG(ERROR)
                        << "[EP P2P] cuMemAddressReserve peer fabric mapping "
                           "failed for rank "
                        << dst << ": " << res;
                    all_peers_accessible_ = false;
                    break;
                }
                res = cuMemMap(peer_reserved, mapped_size, 0, handle, 0);
                if (res != CUDA_SUCCESS) {
                    cuMemAddressFree(peer_reserved, mapped_size);
                    cuMemRelease(handle);
                    LOG(ERROR) << "[EP P2P] cuMemMap peer fabric mapping "
                                  "failed for rank "
                               << dst << ": " << res;
                    all_peers_accessible_ = false;
                    break;
                }

                res = cuMemSetAccess(peer_reserved, mapped_size, access.data(),
                                     device_count);
                if (res != CUDA_SUCCESS) {
                    cuMemUnmap(peer_reserved, mapped_size);
                    cuMemAddressFree(peer_reserved, mapped_size);
                    cuMemRelease(handle);
                    LOG(ERROR) << "[EP P2P] cuMemSetAccess peer fabric mapping "
                                  "failed for rank "
                               << dst << ": " << res;
                    all_peers_accessible_ = false;
                    break;
                }

                void* peer_ptr = reinterpret_cast<void*>(peer_reserved);
                fabric_peer_mappings_[dst] = {peer_ptr, mapped_size, handle};
                available[dst] = 1;
                peer_ptrs_host_[dst] = peer_ptr;
            }
            cudaMemcpy(available_table_, available.data(),
                       num_ranks_ * sizeof(int32_t), cudaMemcpyHostToDevice);
            cudaMemcpy(peer_ptrs_dev_, peer_ptrs_host_,
                       num_ranks_ * sizeof(void*), cudaMemcpyHostToDevice);
            return;
        }
#endif

        int node_id = rank / device_count;
        int group_start = node_id * device_count;
        int group_end = std::min(group_start + device_count, num_ranks_);

        for (int dst = group_start; dst < group_end; ++dst) {
            if (active_ranks_mask[dst] == 0) continue;
            if (dst == rank) continue;

            int dst_device = dst % device_count;
            int can_access = 0;
            cudaDeviceCanAccessPeer(&can_access, device_id, dst_device);
            LOG(INFO) << "[EP P2P] rank " << rank << " (device " << device_id
                      << ") -> rank " << dst << " (device " << dst_device
                      << "): canAccessPeer=" << can_access;
            if (!can_access) continue;


            cudaError_t err = cudaDeviceEnablePeerAccess(dst_device, 0);
            if (err != cudaSuccess &&
                err != cudaErrorPeerAccessAlreadyEnabled) {
                LOG(WARNING) << "[EP P2P] rank " << rank
                             << " failed to enable peer access to device "
                             << dst_device << ": " << cudaGetErrorString(err);
                continue;
            }
            if (err == cudaErrorPeerAccessAlreadyEnabled) cudaGetLastError();

            if (dst >= static_cast<int>(remote_handles.size())) continue;
            const auto& h = remote_handles[dst];
            if (h.empty()) continue;

            constexpr size_t kHandleBytes = sizeof(cudaIpcMemHandle_t);
            constexpr size_t kNumInt32s =
                (kHandleBytes + sizeof(int32_t) - 1) / sizeof(int32_t);
            if (h.size() < kNumInt32s) continue;

            cudaIpcMemHandle_t handle;
            memcpy(&handle, h.data(), kHandleBytes);

            void* peer_ptr = nullptr;
            err = cudaIpcOpenMemHandle(&peer_ptr, handle,
                                       cudaIpcMemLazyEnablePeerAccess);
            if (err != cudaSuccess) {
                LOG(WARNING) << "[EP P2P] rank " << rank
                             << " failed to open IPC handle for rank " << dst
                             << ": " << cudaGetErrorString(err);
                continue;
            }
            LOG(INFO) << "[EP P2P] rank " << rank
                      << " opened IPC handle for rank " << dst
                      << ": peer_ptr=" << peer_ptr;
            available[dst] = 1;
            peer_ptrs_host_[dst] = peer_ptr;
        }

        // Determine if all active ranks have P2P
        all_peers_accessible_ = true;
        for (int i = 0; i < num_ranks_; ++i) {
            if (active_ranks_mask[i] == 0) continue;
            if (!available[i] || !peer_ptrs_host_[i]) {
                all_peers_accessible_ = false;
                break;
            }
        }
        // Multi-node: P2P only within a node
        if (all_peers_accessible_ && num_ranks_ > 1) {
            int first_node = 0 / device_count;
            int last_node = (num_ranks_ - 1) / device_count;
            if (first_node != last_node) all_peers_accessible_ = false;
        }

        cudaMemcpy(available_table_, available.data(),
                   num_ranks_ * sizeof(int32_t), cudaMemcpyHostToDevice);
        cudaMemcpy(peer_ptrs_dev_, peer_ptrs_host_, num_ranks_ * sizeof(void*),
                   cudaMemcpyHostToDevice);
    }

    int32_t* availableTablePtr() override { return available_table_; }
    void** peerPtrsTablePtr() override { return peer_ptrs_dev_; }
    bool allPeersAccessible() const override { return all_peers_accessible_; }

    bool verifyPeerAccess() override {
        if (!all_peers_accessible_) return false;

        int device_id = 0;
        cudaGetDevice(&device_id);

        bool all_ok = true;
        for (int i = 0; i < num_ranks_; ++i) {
            if (i == device_id) continue;
            if (!peer_ptrs_host_[i] || peer_ptrs_host_[i] == local_ptr_)
                continue;

            // Test: write a pattern to the peer buffer via cudaMemcpy, then
            // read it back.  This verifies the IPC mapping is writable.
            constexpr int kTestBytes = 256;
            std::vector<uint8_t> pattern(kTestBytes);
            for (int j = 0; j < kTestBytes; ++j)
                pattern[j] = (uint8_t)(j ^ 0xA5);

            cudaError_t err = cudaMemcpy(peer_ptrs_host_[i], pattern.data(),
                                         kTestBytes, cudaMemcpyHostToDevice);
            if (err != cudaSuccess) {
                LOG(WARNING) << "[EP P2P] verifyPeerAccess: rank " << device_id
                             << " cannot write to peer " << i
                             << " mapped buffer: " << cudaGetErrorString(err);
                all_ok = false;
                continue;
            }

            // Read back and verify
            std::vector<uint8_t> readback(kTestBytes, 0);
            err = cudaMemcpy(readback.data(), peer_ptrs_host_[i], kTestBytes,
                             cudaMemcpyDeviceToHost);
            if (err != cudaSuccess) {
                LOG(WARNING) << "[EP P2P] verifyPeerAccess: rank " << device_id
                             << " cannot read back from peer " << i
                             << " mapped buffer: " << cudaGetErrorString(err);
                all_ok = false;
                continue;
            }

            bool match =
                (memcmp(readback.data(), pattern.data(), kTestBytes) == 0);
            if (!match) {
                LOG(WARNING) << "[EP P2P] verifyPeerAccess: rank " << device_id
                             << " readback mismatch from peer " << i;
                all_ok = false;
            } else {
                LOG(INFO) << "[EP P2P] verifyPeerAccess: rank " << device_id
                          << " peer " << i << " OK (memcpy write/read)";
            }
        }

        if (!all_ok) {
            all_peers_accessible_ = false;
            // Update device table to reflect failure
            std::vector<int32_t> avail_h(num_ranks_, 0);
            cudaMemcpy(avail_h.data(), available_table_,
                       num_ranks_ * sizeof(int32_t), cudaMemcpyDeviceToHost);
            for (int i = 0; i < num_ranks_; ++i) {
                if (i == device_id) continue;
                if (!peer_ptrs_host_[i] || peer_ptrs_host_[i] == local_ptr_)
                    continue;
                // Leave self as available; only clear failed peers
            }
            // Re-upload with all peers marked unavailable except self
            std::vector<int32_t> cleared(num_ranks_, 0);
            cleared[device_id] = 1;
            cudaMemcpy(available_table_, cleared.data(),
                       num_ranks_ * sizeof(int32_t), cudaMemcpyHostToDevice);
        }

        return all_ok;
    }

   private:
#if defined(USE_CUDA)
    struct FabricPeerMapping {
        void* ptr = nullptr;
        size_t size = 0;
        CUmemGenericAllocationHandle handle{};
    };

    void cleanupFabricPeerMappings() {
        if (!use_fabric_mem_) return;
        for (int i = 0; i < static_cast<int>(fabric_peer_mappings_.size());
             ++i) {
            auto& mapping = fabric_peer_mappings_[i];
            if (mapping.ptr == nullptr) continue;
            cuMemUnmap(reinterpret_cast<CUdeviceptr>(mapping.ptr),
                       mapping.size);
            cuMemAddressFree(reinterpret_cast<CUdeviceptr>(mapping.ptr),
                             mapping.size);
            cuMemRelease(mapping.handle);
            mapping = {};
            if (peer_ptrs_host_ && peer_ptrs_host_[i] != local_ptr_) {
                peer_ptrs_host_[i] = nullptr;
            }
        }
    }

    void cleanupFabricAllocations() {
        for (const auto& entry : fabric_allocations_) {
            const auto& allocation = entry.second;
            cuMemUnmap(allocation.ptr, allocation.size);
            cuMemAddressFree(allocation.ptr, allocation.size);
            cuMemRelease(allocation.handle);
        }
        fabric_allocations_.clear();
    }
#endif

    int num_ranks_;
    bool use_fabric_mem_ = false;
    void* local_ptr_ = nullptr;
    int32_t* available_table_ = nullptr;
    void** peer_ptrs_host_ = nullptr;
    void** peer_ptrs_dev_ = nullptr;
    bool all_peers_accessible_ = false;
#if defined(USE_CUDA)
    std::vector<FabricPeerMapping> fabric_peer_mappings_;
    std::unordered_map<void*, FabricAllocation> fabric_allocations_;
#endif
};

std::unique_ptr<P2pTransport> createP2pDeviceTransport(int num_ranks) {
    return std::make_unique<P2pDeviceTransportImpl>(num_ranks);
}

}  // namespace device
}  // namespace mooncake
