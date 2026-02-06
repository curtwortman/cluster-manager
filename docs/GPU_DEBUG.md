# AMD Instinct GPU Debugging Guide

## Overview

This guide details the diagnostic checks and validation steps used in `playbooks/debug/gpu_debug.yaml`. It focuses on diagnosing **AMD Instinct GPUs** (MI300X, MI250) in a ROCm Linux environment, ensuring the accelerators are healthy, performant, and correctly integrated into the cluster.

Key validation areas include:

- **Hardware & Topology Check**: Verifies GPU enumeration, PCIe/XGMI link status, and P2P affinity.
- **Software & Firmware Stack**: Validates ROCm driver status, firmware version consistency, and kernel module parameters.
- **Power, Thermal & Health**: Monitors power draw, clock stability, temperature hotspots, and ECC error counters.
- **Performance & Stress Testing**: Executes compute stress tests (RVS), memory bandwidth benchmarks, and interconnect scaling validation.

---

## Usage - Running GPU Diagnostics

```bash
# Run standard GPU health checks
ansible-playbook playbooks/debug/gpu_debug.yaml

# Run specific validation tags
ansible-playbook playbooks/debug/gpu_debug.yaml --tags "basic"
ansible-playbook playbooks/debug/gpu_debug.yaml --tags "stress"

# Run on a specific node group
ansible-playbook playbooks/debug/gpu_debug.yaml -l gpu_nodes
```

---

## Insights & Best Practices

Debugging AMD Instinct GPUs requires a systematic approach, isolating variables from the physical layer up to the application layer.

### Methodology

The diagnostic process is divided into five distinct phases to verify functionality from the bottom up. **Do not skip phases.** Debugging a performance issue (Phase 5) on a node with firmware mismatches (Phase 1) is inefficient and often misleading.

### Key Insights & Best Practices by Phase

**Phase 1**: Basic Health & Initialization

- **Insight:** A missing GPU in `lspci` is rarely a software issue; check physical seating and power first.
- **Best Practice:** Always check `dmesg` for "PSP" or "security" errors if the driver fails to load; secure boot violations often manifest here.

**Phase 2**: Thermal & Power Health

- **Insight:** High idle power (>100W) often indicates a "zombie" process or an SMU firmware state that requires a cold reset.
- **Best Practice:** Use `amd-smi monitor` to log thermal trends during workload ramp-up; instantaneous snapshots often miss throttling events.

**Phase 3**: Memory Subsystem (HBM & ECC)

- **Insight:** HBM memory errors are often temperature-sensitive.
- **Best Practice:** Regularly audit "Pending" bad pages. These are pages the GPU has identified as failing but can only be mapped out (retired) after a reboot.

**Phase 4**: Fabric & Interconnects (PCIe & XGMI)

- **Insight:** Application performance drops in multi-GPU training are frequently caused by a single degraded XGMI link forcing traffic over slower PCIe paths.
- **Best Practice:** Validate PCIe link status _under load_ using `rvs`, as links may train at Gen5 x16 at idle but downgrade due to signal noise when stressed.

**Phase 5**: Performance & Stress Testing

- **Insight:** "Passing" a functional test doesn't guarantee stability. Voltage droop (Vdroop) issues often only appear during rapid power state transitions.
- **Best Practice:** Run RCCL tests across all pairs to identify specific bad lanes or topology bottlenecks that general bandwidth tests might average out.

---

## Diagnostic Checks

| Check                                                   | Category                | Description                                                        | Command                                                                     | Expect                                                  |
| ------------------------------------------------------- | ----------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------- | ------------------------------------------------------- |
| [GPU Enumeration](#gpu-enumeration-hardware-detection)  | Hardware Detection      | Verify all AMD Instinct GPUs are detected by the OS and ROCm stack | `lspci \| grep -i vga`; `rocminfo`; `amd-smi list`                          | All GPUs listed with PCI IDs (e.g., 0x02ac MI300X) [1]  |
| [ROCm Stack Init](#rocm-stack-initialization)           | Software Stack          | Validate ROCm software stack initialization and HSA runtime        | `rocminfo --all`                                                            | Complete agent tree, no "unavailable" flags [2]         |
| [Driver/Firmware Match](#driver--firmware-validation)   | Driver Validation       | Verify driver and firmware versions are compatible and current     | `amd-smi static --driver`; `amd-smi firmware`; `dmesg \| grep amdgpu`       | Kernel 6.1+ matches ROCm 6.x; zero load failures [3]    |
| [Idle Temperature](#idle-temperature)                   | Thermal Health          | Monitor GPU temperature at idle to ensure proper cooling           | `amd-smi metric --temperature`                                              | <50°C across hotspots/junction [1]                      |
| [Clock/Power Baseline](#power-draw--clock-speeds)       | Power Management        | Validate baseline clock speeds and power draw at idle              | `amd-smi metric --clock --power`                                            | Stable idle clocks, <50W power [1]                      |
| [HBM Memory Health](#hbm-memory-health)                 | Memory Subsystem        | Check HBM memory capacity and identify any bad pages               | `amd-smi metric --mem-usage`; `amd-smi bad-pages --pending`                 | Full HBM3 capacity, zero bad pages [1]                  |
| [PCIe Link Status](#pcie-link-status)                   | PCIe Connectivity       | Verify PCIe link is running at expected generation and width       | `amd-smi metric --pcie`; `lspci -vv -s <GPU_PCI>`                           | Gen5 x16 @32GB/s bidirectional, 0% errors [1]           |
| [Kernel Ring Logs](#kernel-ring-logs)                   | Kernel Diagnostics      | Scan kernel logs for GPU-related errors and warnings               | `dmesg -T \| grep -iE 'amdgpu.*error\|RAS\|SMU' \| grep -vE 'initialized\|detected\|RAS INFO'` | Clean output, no critical faults [1]                    |
| [ECC Counters](#ecc-error-counters)                     | Memory Reliability      | Monitor ECC error counts and retired memory pages                  | `amd-smi metric --ecc`; `amd-smi bad-pages --retired`                       | ECC enabled, correctables <1000, zero retired pages [1] |
| [Firmware Versions](#driver--firmware-validation)       | Firmware Validation     | Confirm firmware versions match AMD recommendations                | `amd-smi firmware`; debugfs firmware check                                  | Matches latest AMD PSP/SMU releases [1]                 |
| [XGMI Fabric Manager](#xgmi-fabric-status)              | Fabric Management       | Verify XGMI fabric service is active and all links are operational | `systemctl status amd-xgmi-fabric`; `amd-smi xgmi --link-status`            | XGMI fabric manager active, all links up [1]            |
| [Power Features/Limits](#power-features--limits)        | Driver Tuning           | Check driver power management features are enabled                 | `amd-smi static --limit`; `cat /sys/module/amdgpu/parameters/ppfeaturemask` | 0xffffffff; power limits visible [1]                    |
| [CPU C-States](#cpu-c-states)                           | System Latency          | Ensure only shallow C-states are enabled for low latency           | `cpupower idle-info \| grep C1`; `cpupower idle-set -d 2`                   | Only C-states ≤C1 enabled [4]                           |
| [NUMA Balancing](#numa-balancing)                       | Memory Affinity         | Verify NUMA auto-balancing is disabled and topology is correct     | `cat /proc/sys/kernel/numa_balancing`; `numactl --hardware`                 | Value=0 (disabled); correct NUMA topology [4]           |
| [IOMMU Passthrough](#iommu-passthrough)                 | Virtualization          | Confirm IOMMU is in passthrough mode for performance               | `dmesg \| grep IOMMU`; `cat /proc/cmdline \| grep iommu=pt`                 | Passthrough mode active [4]                             |
| [IRQ Affinity](#irq-affinity)                           | Interrupt Handling      | Validate interrupt request affinity across NUMA nodes              | `cat /proc/interrupts \| grep amdgpu`                                       | IRQs balanced across NUMA nodes [4]                     |
| [RVS Mem Stress](#rvs-stress-tests-memory--compute)     | Memory Stress           | **[DISRUPTIVE]** Stress test HBM memory for stability and errors (~10 min) | `rvs --test gpu_memstress -j 192 -l 10m`                                    | Zero uncorrectable errors [1]                           |
| [RVS Compute Stress](#rvs-stress-tests-memory--compute) | Compute Validation      | **[DISRUPTIVE]** Validate compute performance under sustained load (~5 min) | `rvs --test gpu_stress_test -d 300`                                         | >60% peak FP16/FP8 GFLOPS [1]                           |
| [PCIe BW Test](#pcie-bandwidth-test)                    | PCIe Performance        | **[OPTIONAL]** Measure PCIe bandwidth to ensure link is performing optimally (~2 min) | `rvs --test pcie_bandwidth -i 10`                                           | >25GB/s read/write sustained [4]                        |
| [XGMI/NVLink Health](#xgmi-fabric-status)               | Interconnect Fabric     | Test XGMI interconnect bandwidth and error rates                   | `amd-smi topology --hops --link-type`; `amd-smi xgmi --metric` (NEW)        | All XGMI links max BW, <0.1% errors [1]                 |
| [RCCL Scaling](#rccl-scaling)                           | Multi-GPU Scaling       | **[OPTIONAL]** Measure multi-GPU collective communication scaling efficiency (~1 min) | `rccl-tests -b 8 -e AllReduce -f 2`                                         | >85% scaling efficiency [1]                             |
| [Roofline Profile](#roofline-profile)                   | Performance Analysis    | **[OPTIONAL]** Analyze compute kernel performance efficiency (requires custom kernel) | `rocprof --stats ./hip_app --csv`                                           | >70% Speed-of-Light, intensity >10 [1]                  |
| [Memcpy Latency](#memcpy-latency)                       | Data Transfer           | **[OPTIONAL]** Measure host-to-device and device-to-host transfer latency (~30 sec) | Compile/run HIP bandwidth test                                              | H2D/D2H <10μs small transfers [1]                       |
| [Pulse Power Test](#pulse-power-test)                   | Power Delivery (NEW)    | **[DISRUPTIVE]** Stress test power delivery under sustained high power load (~30 min) | `rvs --test gpu_power_stress -d 1800`; `amd-smi monitor --power-usage`      | Stable 1000W+ pulses, no VRM faults [1]                 |
| [GPU Reset Test](#gpu-reset-test)                       | Recovery Validation     | **[DESTRUCTIVE]** Validate GPU can recover from a forced reset (~10 sec, kills workloads) | `echo 1 > /sys/class/drm/card0/device/reset`                                | Recovery <5 seconds [1]                                 |
| [Perf Level Lock](#perf-level-lock)                     | Clock Control           | Lock GPU performance level to maximum for consistent performance   | `sudo amd-smi set --perf-level HIGH`                                        | Clocks pinned at maximum [1]                            |
| [DF Temp Spreads](#df-temp-spreads)                     | Thermal Distribution    | Monitor temperature distribution across GPU dies                   | `amd-smi metric --temperature`                                              | <10°C gradients across memory dies [1]                  |
| [Fan Control](#fan-control--cooling)                    | Cooling Validation      | **[DISRUPTIVE]** Test fan control capability at maximum speed (~10 sec, noisy) | `sudo amd-smi set --fan 100`; `amd-smi metric --fan`                        | 100% fan speed under load [1]                           |
| [RAS/XID Analysis](#ras-error-analysis)                 | Error Reporting (NEW)   | Check for Reliability, Availability, and Serviceability errors     | `sudo amd-smi ras --cper --severity all`; `dmesg \| grep -i 'RAS\|XID'`     | Zero critical RAS/XID errors [1]                        |
| [Live Monitoring](#live-monitoring)                     | Real-time Health        | Monitor GPU health metrics in real-time over extended period       | `amd-smi monitor --watch 1 --power-usage --temperature --gfx --mem`         | 24hr stability under load [1]                           |
| [DCGM Policy Equiv](#dcgm-policy-equiv)                 | Policy Validation (NEW) | Validate GPU configuration consistency across cluster              | Custom script: `watch -n60 'rvs --health; amd-smi metric'`                  | Zero config drift across fleet [5]                      |
| [SMU Metrics](#smu-metrics)                             | Power Management        | Verify System Management Unit metrics and overdrive tables         | `amd-smi static --smu`; sysfs OD tables                                     | Valid overdrive tables populated [1]                    |
| [Infinity Fabric](#infinity-fabric)                     | Fabric Latency          | Measure Infinity Fabric latency between GPU dies                   | `amd-smi topology --hops` (multi-node)                                      | All hops <5ns latency [1]                               |
| [DF CXL Check](#df-cxl-check)                           | CXL Protocol            | Verify Data Fabric CXL protocol integrity on CXL systems           | `ras-mc-ctrl --verify` (CXL systems)                                        | Zero DF protocol errors [4]                             |
| [Scheduler Latency](#scheduler-latency)                 | CPU-GPU Latency         | Measure CPU scheduler latency impacting GPU operations             | `perf sched latency`                                                        | <50μs average latency [4]                               |
| [Page Migration](#page-migration)                       | NUMA Stability          | Monitor NUMA page migration activity under GPU load                | `cat /proc/vmstat \| grep pgmigrate`                                        | Low migration counts under GPU load [4]                 |
| [Throttle Events](#throttle-events)                     | Power/Thermal           | Check for thermal or power throttling events                       | `amd-smi metric --violation`                                                | Zero thermal or power throttling [1]                    |
| [XGMI Detailed](#xgmi-detailed-analysis)                | GPU-GPU Links           | Detailed validation of all XGMI GPU-to-GPU links                   | `amd-smi xgmi --link-status --metric`                                       | All XGMI links full rate/error-free [1]                 |
| [Firmware Auth](#firmware-auth)                         | Security                | Verify secure boot and Platform Security Processor integrity       | `amd-smi static --ras`                                                      | Secure boot/PSP integrity confirmed [1]                 |
| [Full RVS Suite](#full-rvs-suite)                       | Complete Validation     | **[OPTIONAL]** Run complete ROCm Validation Suite for comprehensive testing (~2 hours) | `rvs --fulltest -d 7200`                                                    | All test modules pass [4]                               |
| [VRAM Bandwidth](#vram-bandwidth-utilization)           | Memory Bandwidth        | Measure peak HBM3 memory bandwidth utilization                     | `amd-smi monitor --vram-usage --pcie`                                       | HBM3 >3TB/s peak utilization [1]                        |
| [Compute Unit Util](#compute-unit-cu-utilization)       | CU Employment           | Monitor compute unit employment during kernel execution            | `amd-smi metric --usage`                                                    | >95% CUs active during kernels [1]                      |
| [PCIe AER Logs](#pcie-aer-logs)                         | PCIe Errors             | Check for PCIe Advanced Error Reporting events                     | `dmesg \| grep AER`                                                         | Zero Advanced Error Reports [4]                         |
| [DF Link Status](#df-link-status)                       | Die Fabric              | Verify all Data Fabric compute and memory dies are enumerated      | `amd-smi static --asic`                                                     | All compute/memory dies enumerated [1]                  |
| [Power Rail Check](#power-rail-check)                   | Voltage Stability       | Monitor GPU power rail voltage stability                           | `amd-smi metric --voltage`                                                  | Stable voltages, no droops [1]                          |
| [Module Parameters](#module-parameters)                 | Driver Config           | Verify optimal amdgpu kernel module parameters are set             | `cat /sys/module/amdgpu/parameters/* \| grep -E 'ppfeature\|power_profile'` | Optimal tuning values set [1]                           |
| [GPU Topology](#gpu-topology)                           | Peer-to-Peer            | Validate peer-to-peer GPU topology and affinities                  | `amd-smi topology --access --weight`                                        | Correct P2P affinities established [1]                  |
| [Interrupt Coalescing](#interrupt-coalescing)           | Latency Tuning          | Check interrupt coalescing settings for low latency                | `cat /sys/class/drm/card0/device/pp_od_clk_voltage`                         | Low latency interrupt mode active [1]                   |
| [Thermal Policy](#thermal-policy)                       | Thermal Management      | Verify thermal management policy is set for performance            | `amd-smi static --limit`                                                    | Manual/high performance policy active [1]               |
| [Production Burn](#production-burn)                     | Workload Validation     | **[OPTIONAL]** Extended burn-in test simulating production workloads (~24 hours) | Custom 24hr mixed workload (HIP/RCCL); `amd-smi monitor --watch 1`          | Zero faults across full production simulation [1]       |

---

## Detailed Troubleshooting

### GPU Enumeration (Hardware Detection)

**Symptom:** GPUs are missing from `lspci` or `amd-smi` output. `rocminfo` returns fewer agents than expected.

**Description:** Verify all AMD Instinct GPUs are detected by the OS and ROCm stack

**Command:**

```bash
lspci | grep -i vga
rocminfo
amd-smi list
```

**Expect:** All GPUs listed with PCI IDs (e.g., 0x02ac MI300X)

**Issue:** Hardware not detected by the OS. This can be caused by physical seating issues (improper installation in PCIe slot), power delivery failures (insufficient or disconnected PCIe power cables - MI300X requires multiple 8-pin connectors), or PCIe link training failures (signal integrity issues, incompatible riser cards, or BIOS PCIe configuration problems). GPU enumeration is the foundation of all GPU operations - without proper hardware detection, the ROCm stack cannot initialize and no compute workloads can execute.

**Impact:** Complete loss of GPU functionality. Workloads cannot run, training jobs will fail, and cluster capacity is reduced. In production environments, this represents immediate revenue loss and SLA violations. **Severity: Critical** - system is non-functional without GPU access.

**Fix:**

1. Check physical installation and power cables
2. Check `dmesg` for PCIe training errors
3. Perform a cold reboot of the node
4. If issue persists, reseat GPU in PCIe slot
5. Verify BIOS PCIe settings are configured correctly

---

### ROCm Stack Initialization

**Symptom:** Commands return "HSA_STATUS_ERROR" or agents are marked as "unavailable".

**Description:** Validate ROCm software stack initialization and HSA runtime

**Command:**

```bash
rocminfo --all
```

**Expect:** Complete agent tree, no "unavailable" flags

**Issue:** The ROCm software stack (KFD/ROCr) fails to initialize properly when users lack proper permissions (not in `video` or `render` groups preventing access to GPU devices), when kernel module versions mismatch (amdgpu driver incompatible with ROCm userspace libraries), when the Kernel Fusion Driver (KFD) cannot initialize due to firmware incompatibility, or when the HSA runtime cannot establish communication with GPU firmware. The ROCm stack provides the critical abstraction layer between applications and GPU hardware, meaning without proper initialization, GPU programming APIs (HIP, OpenCL) cannot function and the GPU remains completely inaccessible to compute frameworks like PyTorch and TensorFlow.

**Impact:** Applications will crash with "HSA_STATUS_ERROR" messages, distributed training will fail to utilize any GPUs, and developers cannot run any GPU-accelerated workloads, resulting in complete inability to use expensive GPU hardware investments that may be worth hundreds of thousands of dollars per system. **Severity: Critical** - complete loss of GPU compute capability.

**Fix:**

1. Verify user is in `render` and `video` groups: `groups $USER`
2. Add user to groups if missing: `sudo usermod -aG render,video $USER`
3. Check kernel module status: `lsmod | grep amdgpu`
4. Reinstall/reload kernel modules: `sudo modprobe -r amdgpu && sudo modprobe amdgpu`
5. Check `dmesg` for "kfd" errors: `dmesg | grep -i kfd`
6. Verify ROCm version compatibility: `apt list --installed | grep rocm`
7. If issues persist, reinstall ROCm stack

---

### Driver & Firmware Validation

**Symptom:** Version mismatches or firmware errors in logs.

**Description:** Verify driver and firmware versions are compatible and current

**Command:**

```bash
amd-smi static --driver
amd-smi firmware
```

**Expect:** Driver/firmware versions match across all GPUs; no errors in `dmesg`

**Issue:** Inconsistent software state across the ROCm stack creates severe stability and correctness issues. Driver/userspace version mismatches occur when the kernel module (e.g., ROCm 5.7) doesn't match userspace libraries (e.g., ROCm 6.0), firmware version inconsistencies arise when different GPUs in the same system run different PSP (Platform Security Processor) or SMU (System Management Unit) firmware versions, and partial upgrades leave mixed versions of components creating an unstable environment. The ROCm stack requires tight coupling between kernel drivers, firmware, and userspace libraries where version mismatches cause subtle bugs, API incompatibilities, and undefined behavior. Firmware mismatches on multi-GPU systems are particularly dangerous as they disrupt Infinity Fabric coherency, leading to silent data corruption during GPU-to-GPU transfers.

**Impact:** Training runs may produce incorrect results through silent data corruption, applications experience random crashes or hangs that are difficult to debug, XGMI links fail intermittently disrupting multi-GPU communication, and collective operations (AllReduce) become unreliable. This leads to wasted compute time running jobs that produce corrupted outputs, corrupted model checkpoints that ruin days of training work, and unpredictable system behavior that creates a maintenance nightmare. **Severity: Critical** - data integrity and system stability compromised.

**Fix:**

1. Check all GPU firmware versions: `amd-smi firmware` (all should match)
2. Check driver version: `amd-smi static --driver`
3. Check ROCm version: `apt list --installed | grep rocm`
4. For mismatches, upgrade all components together:
   - Update firmware: Use vendor firmware update tools
   - Update drivers: `sudo apt upgrade rocm-dkms amdgpu-dkms`
   - Update ROCm libraries: `sudo apt upgrade rocm-libs`
5. Reboot after updates to ensure clean state
6. Verify consistency: Re-check all versions match
7. Check dmesg for any firmware errors: `dmesg | grep -i firmware`

---

### Idle Temperature

**Symptom:** Idle temps >50°C or thermal warnings in logs.

**Description:** Monitor GPU temperature at idle to ensure proper cooling

**Command:**

```bash
amd-smi metric --temperature
```

**Expect:** <50°C across hotspots/junction

**Issue:** Thermal issues at idle indicate underlying cooling system problems including poor thermal paste application or air gaps between die and heatsink, loose heatsink mounting pressure from improper installation, blocked airflow from dust accumulation or failed fans or poor server placement, ambient temperature exceeding design limits (>35°C inlet temp), or zombie processes holding the GPU in an active state preventing idle power state transitions. High idle temperatures consume the thermal budget needed for boost clocks under load, as MI300X GPUs use dynamic frequency scaling where the cooler the GPU at idle, the higher it can boost under workload, meaning thermal headroom directly impacts peak performance capability.

**Impact:** Performance suffers due to aggressive thermal throttling under load (clock speeds dropping from 2100MHz to 1600MHz or lower representing a 25-30% performance loss), hardware experiences premature degradation from sustained high temperatures reducing GPU lifespan, datacenter cooling costs increase substantially, and potential thermal shutdown during training causes catastrophic job failures and checkpoint loss requiring expensive restarts. **Severity: High** - indicates cooling failure affecting performance and reliability.

**Fix:**

1. Check current temperatures: `amd-smi metric --temperature`
2. Identify zombie processes: `nvidia-smi` or `rocm-smi` to see process list
3. Kill GPU processes if idle: `sudo kill -9 <pid>`
4. Check fan operation: `amd-smi metric --fan` verify fans spinning
5. Inspect physical airflow: Check intake/exhaust not blocked
6. Clean dust filters and heatsinks
7. Verify ambient temperature: Should be <35°C inlet
8. For persistent issues: Reseat heatsink with fresh thermal paste

---

### Power Draw & Clock Speeds

**Symptom:** Idle TDP >200W or clocks stuck at min/max.

**Description:** Check GPU power draw and frequency scaling behavior

**Command:**

```bash
amd-smi metric --power --clock
```

**Expect:** Idle: <50W, clocks at minimum (500 MHz); Load: appropriate boost

**Issue:** System Management Unit (SMU) firmware issues or stuck GPU state manifests as high idle power (>200W) from zombie processes holding GPU compute context open and preventing idle P-state transitions, SMU firmware in an inconsistent state requiring cold reset to reinitialize, power management features disabled or misconfigured in the driver, or clocks stuck at minimum or maximum due to GPU P-state state machine failure (often after application crash or improper termination). Proper power management is critical for datacenter efficiency and thermal management, as GPUs should idle at <50W when not executing kernels and automatically transition to high-power states only during active compute. Stuck P-states indicate broken power management preventing the dynamic frequency scaling that balances performance and efficiency.

**Impact:** Excessive power consumption results in wastage (8 GPUs at 200W idle equals 1.6kW wasted continuously), increased datacenter energy costs that can amount to thousands of dollars monthly, elevated idle temperatures that reduce performance headroom when workloads do run, and potential for thermal runaway under load. Stuck low P-states limit performance to 20-30% of capability making the GPU nearly unusable for compute, while stuck high P-states waste power and generate excessive heat even during idle periods when no work is being performed. **Severity: High** - power efficiency and performance directly impacted.

**Fix:**

1. Check current power/clocks: `amd-smi metric --power --clock`
2. Kill zombie processes: Check `rocm-smi` for active processes
3. Reset GPU: `sudo amd-smi reset -G <gpu_id>`
4. Cold reboot if reset fails: Full system power cycle
5. Verify power management enabled in kernel: Check `dmesg | grep -i power`
6. Update SMU firmware if available
7. Monitor after fix to ensure proper P-state transitions

---

### HBM Memory Health

**Symptom:** Retired or pending bad pages reported.

**Description:** Check HBM memory capacity and identify any bad pages

**Command:**

```bash
amd-smi metric --mem-usage
amd-smi static --bad-pages
```

**Expect:** 0 pending/retired pages; full 192GB/256GB capacity available

**Issue:** Physical degradation of High Bandwidth Memory (HBM3) stack cells occurs through manufacturing defects manifesting under sustained use, electromigration and aging effects in memory cells, temperature-sensitive errors where errors increase at elevated temperatures (>85°C HBM temp), and row hammer effects from specific memory access patterns. HBM bad pages represent physical memory failures where the GPU's ECC system can correct single-bit errors but marks pages with recurring errors for retirement. "Pending" bad pages are identified failures waiting for reboot to be mapped out of the allocatable memory pool, and if pending pages aren't retired, they remain available for allocation, risking uncorrectable double-bit errors (DBE) that the ECC system cannot fix.

**Impact:** Uncorrectable memory errors cause training jobs to crash mid-run (losing hours of valuable compute time and progress), silent data corruption in model weights leads to poor convergence and wasted training cycles producing bad models, reduced effective HBM capacity occurs as more pages are retired (192GB shrinking to 180GB or less over time), and eventual GPU RMA becomes necessary if bad page count exceeds the threshold (typically >1000 bad pages indicates a failing HBM stack requiring complete hardware replacement at significant cost). **Severity: High** - data integrity risk and capacity degradation.

**Fix:**

1. Check bad pages: `amd-smi static --bad-pages`
2. If pending pages exist: Reboot to retire them
3. Verify pages retired after reboot
4. Monitor bad page count over time: Trending upward indicates failing memory
5. If >1000 bad pages: Plan GPU RMA/replacement
6. For critical systems: Proactively replace GPUs showing page retirement trend

---

### ECC Error Counters

**Symptom:** Rapidly incrementing Correctable Errors (Single Bit). Any presence of Uncorrectable Errors (Double Bit).

**Description:** Monitor ECC error counts and retired memory pages

**Command:**

```bash
amd-smi metric --ecc
amd-smi bad-pages --retired
```

**Expect:** ECC enabled, correctables <1000, zero uncorrectable errors

**Issue:** Signal integrity issues in High Bandwidth Memory or excessive memory errors manifest as rapidly incrementing correctable errors (>1000/hour indicating marginal HBM dying, voltage issues, or temperature stress), uncorrectable errors representing physical memory corruption that ECC cannot fix, pattern-specific errors where certain GPU kernels trigger errors (row hammer, burst access patterns), and environmental factors like temperature spikes and voltage droop during power transients. ECC protects against soft errors (cosmic rays, alpha particles) and masks minor hardware degradation, but has limits where it can correct single-bit errors but only detect (not correct) double-bit errors. High correctable error rates indicate the memory is approaching the edge of ECC's correction capability, and uncorrectable errors represent data corruption that propagates through computations affecting all downstream results.

**Impact:** Silent data corruption in training causes gradients to be calculated incorrectly and model weights to be corrupted (producing models that appear to train but don't learn properly), application crashes with "GPU memory error" messages halt production workloads unexpectedly, progressive HBM degradation leads to complete failure requiring replacement, unreliable results require re-training from scratch wasting days of expensive compute, and cluster instability requires frequent job restarts destroying productivity. In production inference, this causes wrong predictions and service degradation that impacts end users and damages reputation. **Severity: Critical** - data corruption and system instability.

**Fix:**

1. Monitor ECC error rate: `amd-smi metric --ecc` (watch for trends)
2. For correctable errors >1000/hour: Investigate thermal issues, reduce clock speeds
3. For uncorrectable errors: Immediate action required
4. Check HBM temperature: `amd-smi metric --temperature` (keep <85°C)
5. Run memory stress test to identify failing regions
6. If uncorrectable errors persist: GPU RMA required
7. Log errors for trend analysis: Script to track error rates over time

---

### PCIe Link Status

**Symptom:** Link width <x16 (e.g., x8, x4). Link speed <32GT/s (Gen5) or <16GT/s (Gen4). High replay timer/errors in `lspci`.

**Description:** Verify PCIe link is running at expected generation and width

**Command:**

```bash
amd-smi metric --pcie
lspci -vv -s <GPU_PCI>
```

**Expect:** Gen5 x16 @32GB/s bidirectional, 0% errors, >25GB/s read/write sustained

**Issue:** PCIe physical layer problems prevent the link from achieving full capability through poor seating in PCIe riser/slot (insufficient contact pressure, dirty connectors), signal loss in riser cables (damaged cables, excessive length >12 inches, improper shielding), link width downgrade where the connection trains at x8/x4 instead of x16 due to failed lanes, link speed downgrade running at Gen4 (16GT/s) instead of Gen5 (32GT/s) due to signal integrity issues, and high replay timer count indicating packet corruption requiring retransmission. PCIe is the critical data path between CPU and GPU for loading training data into GPU memory (host-to-device transfers), transferring results back to CPU (device-to-host), loading model weights and datasets, and peer-to-peer GPU communication when XGMI is unavailable or saturated. A degraded link at x8 instead of x16 cuts bandwidth in half, Gen4 instead of Gen5 cuts it in half again, and these effects compound: Gen4 x8 provides only 25% of expected bandwidth (128GB/s down to 32GB/s) creating a massive bottleneck.

**Impact:** Severe bottlenecks in data loading pipelines cause GPUs to starve waiting for data (dropping utilization from 100% to 40% or lower), increased training iteration time occurs as dataset loading dominates the workflow, peer-to-peer fallback to slow PCIe when XGMI is unavailable reduces multi-GPU scaling efficiency by 50-70%, and high replay errors indicate imminent link failure that will cause system crashes and data corruption. **Severity: High** - significant performance degradation in data-intensive workloads.

**Fix:**

1. Check link status: `lspci -vv -s <GPU_PCI> | grep -i "lnksta\|lnkcap"`
2. Verify physical seating: Reseat GPU in PCIe slot
3. Check riser cable: Replace if damaged or >12 inches
4. Clean connector contacts: Use compressed air or contact cleaner
5. Check BIOS PCIe settings: Ensure Gen5 enabled, not forced to lower gen
6. Test different PCIe slot if available
7. Monitor replay counter: `lspci -vv -s <GPU_PCI> | grep -i replay`
8. If persistent: GPU or motherboard PCIe lane failure requiring RMA

---

### XGMI Fabric Status

**Symptom:** XGMI links reporting "Down" or degraded bandwidth. Broken topology rings.

**Description:** Verify XGMI fabric service is active and all links are operational

**Command:**

```bash
amd-smi xgmi --link-status
amd-smi topology --hops
```

**Expect:** XGMI fabric manager active, all links up at max BW, <0.1% errors

**Issue:** Physical XGMI bridge connection failure or fabric management issues occur when XGMI bridges are not properly seated (MI300X multi-GPU systems use physical bridge connectors), fabric manager service (`amd-xgmi-fabric`) is not running or has crashed, XGMI link training fails due to signal integrity issues, topology detection errors create incorrect NUMA/GPU mapping, or broken topology rings where one failed link disrupts the entire ring and fragments GPU groups. XGMI (AMD's GPU-to-GPU Infinity Fabric interconnect) provides 896GB/s bidirectional bandwidth per link (8x faster than PCIe Gen5), and multi-GPU training relies on XGMI for AllReduce operations during distributed training (gradient synchronization), model parallelism transferring activations between pipeline stages, and direct GPU-to-GPU memory copies without CPU involvement. When XGMI fails, communication falls back to PCIe, creating a massive bottleneck where a single down link in an 8-GPU ring breaks the optimized topology and forces sub-optimal routing paths.

**Impact:** Catastrophic multi-GPU performance degradation occurs with 8-GPU training slowing from 7-8x speedup to only 2-3x speedup, AllReduce operations take 10-20x longer (5ms becomes 50-100ms), training throughput collapses (1000 samples/sec drops to 200 samples/sec), and complete inability to scale beyond 2-4 GPUs efficiently develops. Large model training (>70B parameters) becomes impossible as gradient synchronization overhead exceeds compute time, wasting expensive multi-GPU hardware investments. **Severity: Critical** - complete failure of multi-GPU scaling.

**Fix:**

1. Check XGMI link status: `amd-smi xgmi --link-status`
2. Verify fabric manager service: `systemctl status amd-xgmi-fabric`
3. Restart fabric manager if down: `sudo systemctl restart amd-xgmi-fabric`
4. Check physical XGMI bridge installation and seating
5. Verify topology: `amd-smi topology --hops` (should show direct connections)
6. Check for link errors: `amd-smi xgmi --errors`
7. Reseat XGMI bridges if link training fails
8. If persistent: Bridge or GPU XGMI PHY failure requiring RMA

---

### RVS Stress Tests (Memory & Compute)

**Symptom:** Tests fail or crash the node. Performance (GFLOPS/Bandwidth) is significantly below spec.

**Description:** Stress test HBM memory for stability and errors, and validate compute performance under sustained load

**Command:**

```bash
rvs --test gpu_memstress
rvs --test gpu_stress_test
```

**Expect:** Zero uncorrectable errors, >60% peak FP16/FP8 GFLOPS

**Issue:** GPU instability under sustained load occurs when weak power delivery to HBM cannot sustain full bandwidth stress causing Vdroop (voltage droop) leading to memory stress failures, inadequate VDD core power rail creates compute stress failures causing crashes under 100% CU (Compute Unit) utilization, performance below spec results from thermal throttling or insufficient cooling or firmware power limits capping performance, and power delivery issues from VRM (Voltage Regulator Module) defects or insufficient power supply capacity or poor power cable connections. Passing functional tests doesn't guarantee stability as GPUs may work fine at 80% utilization but crash at 100%, making memory and compute stress tests essential for revealing marginal hardware that will fail in production under full load. Peak performance validation ensures the system delivers the capability paid for (e.g., MI300X should deliver >600 TFLOPS FP16).

**Impact:** Random training crashes after hours of compute lose checkpoints and waste expensive time, inability to run production workloads at full utilization forces reduced batch sizes or clock speeds, 30-40% performance loss (getting 400 TFLOPS instead of 600 TFLOPS) means paying for capability not received, unpredictable system behavior makes debugging nearly impossible creating operational nightmares, and failure to meet SLAs for inference services damages business reputation. Hardware RMA often required for sustained failures. **Severity: High** - stability and performance critical for production readiness.

**Fix:**

1. Run RVS memory stress: `rvs --test gpu_memstress` for 30+ minutes
2. Run GPU_compute stress: `rvs --test gpu_stress_test`
3. Monitor power during stress: `amd-smi metric --power` (should stay <750W)
4. Check thermals during stress: `amd-smi metric --temperature`
5. Verify power supply capacity: 8 GPUs × 750W = 6kW+ required
6. Check power cable connections: All PCIe power connectors secure
7. For crashes: Check `dmesg` for power delivery errors
8. If performance <60% spec: Thermal throttling or power limits
9. For persistent failures: GPU or PSU RMA required

---

### RCCL Scaling

**Symptom:** Low bandwidth efficiency (<85% of theoretical peak). High latency outliers.

**Description:** Measure multi-GPU collective communication scaling efficiency

**Command:**

```bash
rccl-tests -b 8 -e AllReduce -f 2
```

**Expect:** >85% scaling efficiency for AllReduce operations

**Issue:** Multi-GPU collective communication bottlenecks stem from driver scheduling latency where CPU overhead in launching kernels and managing GPU synchronization creates delays, XGMI topology issues including degraded links or broken rings or sub-optimal routing paths forcing traffic over slower links, and BIOS NUMA configuration problems where incorrect NUMA Per Socket (NPS) settings cause remote memory access penalties. NPS4 provides 4 NUMA nodes per socket (lowest latency, recommended for HPC/AI), NPS1 provides 1 NUMA node per socket (higher latency but simpler), and mismatch between NPS setting and GPU mapping causes expensive cross-NUMA penalties that destroy performance. RCCL (ROCm Communication Collectives Library) is the foundational communication layer for distributed training, and AllReduce efficiency directly determines multi-GPU scaling where ideal scaling means N GPUs train N times faster, 85% efficiency means 8 GPUs train 6.8x faster (acceptable for production), but <60% efficiency means 8 GPUs train only 4.8x faster representing poor ROI on hardware and wasted investment.

**Impact:** Poor return on multi-GPU investment occurs when buying 8 GPUs but getting <5x speedup (essentially wasting 3+ GPUs worth of hardware and tens of thousands of dollars), prolonged training times stretch from days to weeks for large models making iteration impossible, inability to train large models requiring model parallelism across GPUs blocks cutting-edge research, communication overhead dominates compute time with GPUs spending 60% of time waiting for AllReduce instead of computing (inverting the compute/communication ratio and wasting expensive accelerators), and competitive disadvantage in time-to-market for model development as competitors with properly configured systems ship products faster. **Severity: Critical** - fundamental multi-GPU scaling failure.

**Fix:**

1. Run RCCL tests: `rccl-tests/build/all_reduce_perf -b 8 -e 1G -f 2 -g 8`
2. Verify BIOS NPS settings: Should be NPS4 for MI300X (4 NUMA nodes/socket)
3. Check NUMA-GPU mapping: `numactl --hardware` and `rocm-smi --showtopo`
4. Verify XGMI links: All links should be up and error-free
5. Check XGMI bandwidth: `amd-smi xgmi --matrix` for per-link bandwidth
6. Monitor during AllReduce: Look for stragglers in timing
7. For <85% efficiency: Check for CPU scheduling issues, NUMA misalignment
8. Verify ROCm RCCL version: Latest RCCL has significant performance improvements
9. Check kernel logs: `dmesg | grep -i rccl` for initialization warnings

---

### Power Features & Limits

**Symptom:** GPU not reaching expected power draw or clock speeds capped below maximum.

**Description:** Verify driver power management features are enabled and power limits are correctly configured

**Command:**

```bash
amd-smi static --limit
cat /sys/module/amdgpu/parameters/ppfeaturemask
```

**Expect:** ppfeaturemask=0xffffffff (all features enabled), power limits visible and set appropriately

**Issue:** Power management features control GPU performance scaling where ppfeaturemask disables critical features like overdrive, power profile switching, or thermal management when not set to 0xffffffff, incorrect power limits cap GPU below its TDP preventing full performance, disabled features cause GPU to ignore power/thermal management commands, and missing limit visibility prevents monitoring actual constraints. Default driver settings may be conservative for stability sacrificing performance.

**Impact:** GPU performance capped at 50-70% of capability wasting expensive hardware, power draw limited preventing GPU from sustaining boost clocks under load, thermal management disabled risking overheating or thermal throttling without warning, and inability to tune power profiles for workload-specific optimization. **Severity: High** - major performance limitation.

**Fix:**

1. Check ppfeaturemask: `cat /sys/module/amdgpu/parameters/ppfeaturemask`
2. Enable all features if not 0xffffffff: Add to kernel cmdline `amdgpu.ppfeaturemask=0xffffffff`
3. Update grub: `sudo update-grub` and reboot
4. Verify power limits: `amd-smi static --limit` should show TDP values
5. Set power limit if needed: `amd-smi set --power-cap <watts>`
6. Lock performance level: `amd-smi set --perf-level HIGH`
7. Monitor: `amd-smi monitor --power-usage` verify hitting expected watts

---

### CPU C-States

**Symptom:** Inconsistent GPU kernel launch latency, periodic performance drops.

**Description:** Ensure only shallow C-states (≤C1) enabled for low latency CPU-GPU interaction

**Command:**

```bash
cpupower idle-info | grep C1
cpupower idle-set -d 2
```

**Expect:** Only C-states ≤C1 enabled, deeper C-states (C2+) disabled

**Issue:** Deep CPU C-states create latency problems where C2+ states power down CPU cores taking milliseconds to wake up, GPU kernel launches stall waiting for CPU to exit deep sleep, interrupt processing delayed causing GPU command queue starvation, and frequency ramp-up time adds microseconds to milliseconds of jitter. C1 (halt) is safe providing power savings without wake latency, but C2+ (deeper sleep) incompatible with realtime GPU workloads.

**Impact:** GPU utilization drops to 60-80% as kernels wait for CPU scheduling, unpredictable latency spikes during training causing performance variability, poor benchmark reproducibility as CPU wake state varies, and collective operations timeout from delayed CPU responses. **Severity: Medium** - performance variability and GPU underutilization.

**Fix:**

1. Check current C-states: `cpupower idle-info`
2. Disable C2 and deeper: `cpupower idle-set -d 2` (disables C2+)
3. Alternative BIOS: Disable C-states >C1 in BIOS if available
4. Make persistent: Add to systemd service or rc.local
5. Verify: `cpupower idle-info | grep -E "C[2-9]"` should show disabled
6. Monitor latency: `perf sched latency` should show <50μs

---

### NUMA Balancing

**Symptom:** Memory access latency spikes, inconsistent training iteration times.

**Description:** Verify NUMA auto-balancing disabled and GPU-CPU topology correctly configured

**Command:**

```bash
cat /proc/sys/kernel/numa_balancing
numactl --hardware
```

**Expect:** numa_balancing=0 (disabled), GPUs correctly mapped to local NUMA nodes

**Issue:** NUMA automatic balancing creates severe problems where kernel migrates memory pages between NUMA nodes for load balancing, GPU pinned memory moved to remote NUMA node causing 2-3x latency penalty, page migration during active GPU operations causes data corruption, and TLB shootdowns required for migration stall all CPUs. GPUs should have memory allocated on local NUMA node based on PCIe topology, but auto-balancing ignores GPU affinity.

**Impact:** Random training crashes from memory corruption during page migration, 2-3x slower GPU memory access when pages migrated to remote NUMA node, unpredictable performance as migration happens asynchronously, and severe jitter making performance optimization impossible. **Severity: High** - data corruption and performance degradation.

**Fix:**

1. Disable NUMA balancing: `echo 0 | sudo tee /proc/sys/kernel/numa_balancing`
2. Make persistent: Add `kernel.numa_balancing=0` to `/etc/sysctl.conf`
3. Verify topology: `numactl --hardware` check GPU-CPU affinity
4. Check current mappings: `nvidia-smi topo -m` or `rocm-smi --showtopo`
5. Bind allocations: Use `numactl --membind=<node>` for GPU processes
6. Verify: Launch training job and check numa stats don't grow

---

### IOMMU Passthrough

**Symptom:** GPU peer-to-peer bandwidth significantly lower than expected.

**Description:** Confirm IOMMU in passthrough mode for direct GPU memory access without translation overhead

**Command:**

```bash
dmesg | grep IOMMU
cat /proc/cmdline | grep iommu=pt
```

**Expect:** IOMMU passthrough mode active, kernel cmdline shows `iommu=pt` or `amd_iommu=pt`

**Issue:** IOMMU translation overhead kills GPU performance where every GPU memory access requires IOMMU page table lookup adding latency, peer-to-peer GPU transfers routed through IOMMU instead of direct, DMA operations suffer translation overhead reducing bandwidth, and IOMMU miss rates cause expensive page table walks. Passthrough mode allows direct physical address access bypassing translation for trusted devices.

**Impact:** GPU memory bandwidth reduced 20-40% from IOMMU overhead, peer-to-peer GPU communication slowed by 2-3x versus direct, CPU overhead from IOMMU interrupts stealing cycles from training, and PCIe bandwidth utilization capped at 60-70% of link capacity. **Severity: High** - major GPU performance penalty.

**Fix:**

1. Check current mode: `dmesg | grep -i iommu | grep -i passthrough`
2. Add to kernel cmdline: `amd_iommu=pt iommu=pt` in `/etc/default/grub`
3. Update grub: `sudo update-grub`
4. Reboot: Required for cmdline changes
5. Verify after boot: `dmesg | grep IOMMU` should show passthrough
6. Test P2P: Run GPU bandwidth test to verify improvement

---

### Throttle Events

**Symptom:** GPU performance unexpectedly drops during workload execution.

**Description:** Check for thermal or power throttling events that limit GPU performance

**Command:**

```bash
amd-smi metric --violation
```

**Expect:** Zero thermal or power throttling events detected

**Issue:** Throttling events occur when GPU exceeds thermal limits where junction temperature >95°C triggers thermal throttling reducing clocks to prevent damage, power consumption exceeding TDP triggers power throttling capping performance, voltage droop under high current load causes emergency clock reduction, or inadequate cooling allows temperatures to climb during sustained workloads. Throttling is automatic GPU self-protection but indicates problem requiring intervention.

**Impact:** GPU performance drops 30-50% when throttled, training throughput collapses as GPU cannot maintain boost clocks, unpredictable performance variation as throttling engages/disengages, and potential hardware damage if thermal issues not addressed. **Severity: High** - performance degradation and reliability risk.

**Fix:**

1. Check violation history: `amd-smi metric --violation --watch 1`
2. Monitor temperature: `amd-smi metric --temperature` during workload
3. If thermal throttling: Increase fan speed `amd-smi set --fan 100`
4. Check ambient: Data center cooling should provide <25°C inlet air
5. If power throttling: Increase power limit `amd-smi set --power-cap <watts>`
6. Verify cooling: Ensure proper airflow, no blocked vents
7. Long-term: May need better cooling solution or lower ambient temp

---

### IRQ Affinity

**Symptom:** Unbalanced interrupt load, some CPUs saturated while others idle.

**Description:** Validate interrupt request affinity balanced across NUMA nodes for optimal GPU performance

**Command:**

```bash
cat /proc/interrupts | grep amdgpu
```

**Expect:** IRQs balanced across NUMA nodes, each GPU's interrupts handled by local NUMA node CPUs

**Issue:** Poor IRQ affinity creates bottlenecks where all GPU interrupts handled by single CPU core saturating it, interrupts routed to remote NUMA node adding latency, unbalanced interrupt load leaves some cores idle while others overloaded, and default interrupt routing ignores GPU-CPU NUMA topology. Each GPU generates thousands of interrupts per second for DMA completion, requiring efficient CPU handling.

**Impact:** GPU performance limited by single-CPU interrupt bottleneck, CPU core saturation at 100% handling interrupts blocks training threads, interrupt latency increases causing GPU stalls, and poor multi-GPU scaling as interrupt load concentrates. **Severity: Medium** - CPU bottleneck limits GPU.

**Fix:**

1. Check current IRQ distribution: `cat /proc/interrupts | grep amdgpu`
2. Identify GPU-CPU affinity: `rocm-smi --showtopo`
3. Set IRQ affinity: `echo <cpumask> > /proc/irq/<IRQ>/smp_affinity`
4. Use irqbalance: `sudo systemctl start irqbalance` for automatic balancing
5. Verify distribution: Monitor `/proc/interrupts` during workload
6. Alternative: Use `tuna` tool for advanced IRQ tuning

---

### PCIe AER Logs

**Symptom:** System crashes, GPU resets, or mysterious training failures.

**Description:** Check PCIe Advanced Error Reporting for bus-level errors

**Command:**

```bash
dmesg | grep AER
```

**Expect:** Zero Advanced Error Reports, no correctable or uncorrectable PCIe errors

**Issue:** PCIe AER errors indicate physical bus problems where correctable errors suggest marginal signal integrity that may degrade, uncorrectable errors mean data corruption requiring system recovery, errors from poor card seating, riser failures, or motherboard defects, and AER storms (many errors) indicate imminent hardware failure. These are serious hardware issues not fixable by software.

**Impact:** System crashes requiring reboot losing training progress, data corruption during PCIe transfers corrupting model weights, GPU falling off PCI bus becoming inaccessible, and unreliable system behavior making production deployment impossible. **Severity: Critical** - hardware failure.

**Fix:**

1. Check for errors: `dmesg | grep -iE "aer|pcie.*error" | tail -20`
2. If correctable errors: Reseat GPU and power cables
3. If uncorrectable: Immediate hardware intervention needed
4. Check riser card: Replace if using PCIe riser
5. Try different slot: Test in another PCIe x16 slot
6. Update BIOS: May have PCIe compatibility fixes
7. Contact support: Likely hardware RMA required

---

### Module Parameters

**Symptom:** Sub-optimal GPU performance despite proper workload configuration.

**Description:** Verify optimal amdgpu kernel module parameters are set for performance

**Command:**

```bash
cat /sys/module/amdgpu/parameters/* | grep -E 'ppfeature|power_profile'
```

**Expect:** ppfeaturemask=0xffffffff, power_profile optimized for compute workloads

**Issue:** Default amdgpu module parameters prioritize compatibility over performance where conservative power profiles limit clock speeds, disabled features prevent advanced power management, incorrect scheduling parameters cause GPU starvation, and default settings designed for general desktop use not HPC. Key parameters include ppfeaturemask (feature enable), power_dpm_force_performance_level (performance mode), and gpu_recovery (automatic reset capability).

**Impact:** GPU performance 20-40% below potential from conservative settings, power management features disabled preventing optimization, automatic recovery disabled requiring manual intervention on errors, and suboptimal scheduling causing GPU underutilization. **Severity: Medium** - performance left on table.

**Fix:**

1. Check all parameters: `ls /sys/module/amdgpu/parameters/`
2. Key settings to verify:
   - ppfeaturemask: Should be 0xffffffff
   - power_dpm_force_performance_level: high or manual
   - gpu_recovery: 1 (enabled)
3. Set via kernel cmdline: Add to `/etc/default/grub`:
   `amdgpu.ppfeaturemask=0xffffffff amdgpu.gpu_recovery=1`
4. Update grub and reboot: `sudo update-grub && sudo reboot`
5. Verify after boot: Check `/sys/module/amdgpu/parameters/`

---

### GPU Topology

**Symptom:** Poor peer-to-peer GPU bandwidth, slow multi-GPU collective operations.

**Description:** Validate peer-to-peer GPU topology and affinities are correctly established

**Command:**

```bash
amd-smi topology --access --weight
```

**Expect:** Correct P2P affinities showing XGMI connectivity between GPUs, proper distance weights

**Issue:** Incorrect GPU topology breaks multi-GPU performance where P2P access shows "disabled" preventing direct GPU- transfers, topology detection failures show GPUs as peers when not connected creating performance expectations that can't be met, missing XGMI connections force fallback to slow PCIe paths, and incorrect NUMA distance weights cause poor memory allocation decisions. ROCm relies on topology to optimize collective operations.

**Impact:** Multi-GPU training 5-10x slower than expected from missing P2P, AllReduce operations use slow PCIe instead of fast XGMI, poor scaling efficiency beyond 2-3 GPUs, and memory allocation on wrong NUMA nodes adding latency. **Severity: Critical** - multi-GPU broken.

**Fix:**

1. Check topology: `amd-smi topology --access`
2. Verify XGMI links: `amd-smi xgmi --link-status`
3. Check distance matrix: `amd-smi topology --weight`
4. If P2P disabled: Check IOMMU settings (should be passthrough)
5. Verify XGMI bridges: Physical connectivity must be correct
6. Reset topology: `sudo systemctl restart rocm`
7. Re-enumerate: May need cold boot for topology detection

---

### RAS Error Analysis

**Symptom:** Unexplained crashes, data corruption, or training divergence.

**Description:** Check Reliability, Availability, and Serviceability error counters for GPU failures

**Command:**

```bash
sudo amd-smi ras --cper --severity all
dmesg | grep -i 'RAS\|XID'
```

**Expect:** Zero critical RAS errors, no XID (exception ID) events in kernel logs

**Issue:** RAS errors indicate hardware reliability problems where uncorrectable ECC errors in GPU memory cause data corruption, compute errors from faulty CUs produce wrong results, memory controller failures affect data integrity, and XID events signal GPU exceptions requiring investigation. These represent actual hardware failures or marginal components that will cause production failures.

**Impact:** Silent data corruption producing incorrect model training results, random crashes losing hours of training progress, unreliable system behavior preventing production deployment, and progressive hardware degradation leading to complete GPU failure. **Severity: Critical** - data integrity and reliability.

**Fix:**

1. Check RAS counters: `amd-smi ras --cper --severity all`
2. Check kernel logs: `dmesg | grep -iE "ras|xid|gpu.*error"`
3. If uncorrectable errors: GPU RMA likely required
4. If correctable errors: Monitor for increase indicating degradation
5. Reset error counters: `amd-smi ras --reset` (for testing)
6. Run memory test: `rvs --test gpu_memstress` to stress test
7. Contact support: Provide RAS logs for hardware analysis

---

### Live Monitoring

**Symptom:** Intermittent failures that are difficult to reproduce or diagnose.

**Description:** Monitor GPU health metrics in real-time over extended period to catch transient issues

**Command:**

```bash
amd-smi monitor --watch 1 --power-usage --temperature --gfx --mem
```

**Expect:** 24hr stability under load with consistent metrics, no unexpected spikes or drops

**Issue:** Transient issues only appear under specific conditions where thermal problems emerge after sustained load, power delivery issues manifest during state transitions, memory errors occur at specific temperature ranges, and intermittent hardware failures happen randomly. Live monitoring captures these transients that snapshot checks miss.

**Impact:** Production failures from issues not caught in validation, mysterious crashes that can't be reproduced in testing, degraded performance under sustained load not visible in benchmarks, and inability to achieve reliable 24/7 operation. **Severity: High** - production reliability.

**Fix:**

1. Start long-term monitoring: `amd-smi monitor --watch 1 --json > gpu_monitor.log &`
2. Run representative workload: Training job or benchmark for 24+ hours
3. Monitor for anomalies: Temperature spikes, power fluctuations, clock throttling
4. Analyze log: `grep -E "temp|power|clock" gpu_monitor.log | sort -u`
5. If thermal issues: Improve cooling before production
6. If power issues: Check power supply capacity and cabling
7. Correlate with training: Match monitoring to training metrics

---

### PCIe Bandwidth Test

**Symptom:** Slow data transfers between Host and Device, training bottle-necked by data loading.

**Description:** Measure peak PCIe bandwidth to ensure link is performing optimally under load

**Command:**

```bash
rvs --test pcie_bandwidth -i 10
```

**Expect:** >25GB/s read/write sustained (for Gen4 x16), >50GB/s (for Gen5 x16)

**Issue:** Low PCIe bandwidth despite correct link rate training occurs from TLP protocol overhead, excessive retransmissions (correctable errors), NUMA misalignment where memory copies cross interconnects, or Driver DMA engine configuration issues. Link status shows capacity, but bandwidth test confirms actual throughput.

**Impact:** Training stalls waiting for data, GPU utilization fluctuates as starvation occurs, and effective scaling reduced as communication latency increases. **Severity: Medium** - specific workload impact.

**Fix:**

1. Run bandwidth test: `rvs --test pcie_bandwidth`
2. Check for NUMA issues: Ensure test runs on local CPU
3. Check PCIe MPS (Max Payload Size): `lspci -vvv | grep MPS`
4. Inspect BIOS Config: "PCIe Ten Bit Tag", "Performance" modes
5. If low: Check `dmesg` for huge page allocation failures

---

### GPU Reset Test

**Symptom:** GPU hangs, requires node reboot to recover from errors.

**Description:** Validate GPU can recover from a forced reset without hanging the system

**Command:**

```bash
echo 1 > /sys/class/drm/card0/device/reset
```

**Expect:** Recovery <5 seconds, `dmesg` shows successful reset sequence

**Issue:** GPU Reset failures indicate firmware or driver bugs where the ASIC cannot return to a known good state after a hang, hardware logic stuck in undefined state requiring power cycle, or deadlock in kernel driver preventing reset completion. Reliable reset is critical for cluster resiliency mechanisms that attempt to auto-recover hung jobs.

**Impact:** Any GPU hang requires full node cold boot (10-20 mins) instead of quick driver reset (<1 min), widespread job failures if recovery mechanism hangs the OS, and increased operational toil. **Severity: High** - availability/recovery.

**Fix:**

1. Quiesce GPU: Stop all processes using the GPU
2. Trigger reset: `cat /sys/kernel/debug/dri/0/amdgpu_gpu_recover` (alternate)
3. Check logs: `dmesg | grep -i "reset"`
4. Update Firmware: Reset logic often fixed in VBIOS/SOS updates
5. Update Kernel/Driver: Key reset patches in latest ROCm drivers

---

### Fan Control & Cooling

**Symptom:** Temperatures high despite low ambient, fans not spinning up.

**Description:** Test fan control capability and responsiveness at maximum speed

**Command:**

```bash
sudo amd-smi set --fan 100
amd-smi metric --fan
```

**Expect:** Fan speed ramps to 100% (or max RPM), temperature drops rapidly

**Issue:** Fan control failures occur from loose PWM cables, BMC/IPMI overriding OS control, firmware bugs in SMU (System Management Unit), or physical fan failure. Without granular control, the GPU relies on potentially slow or conservative firmware curves that may let thermal throttling occur.

**Impact:** Thermal throttling under load, potential component overheating if fans stuck at idle speed, and inability to preemptively cool before heavy jobs. **Severity: High** - thermal protection.

**Fix:**

1. Set Manual Mode: `amd-smi set --fan-level manual` (if supported)
2. Force 100%: `amd-smi set --fan 100`
3. Verify auditory/RPM: Fans should be loud
4. Check BMC: Ensure IPMI is not forcing low fan speeds
5. Return to Auto: `amd-smi set --fan-level auto` after test

---

### VRAM Bandwidth Utilization

**Symptom:** Kernel performance lower than modeled, memory-bound applications run slow.

**Description:** Measure peak HBM3/HBM2e memory bandwidth utilization

**Command:**

```bash
amd-smi monitor --vram-usage --pcie

# OR running a heavy kernel
rocprof --stats ./hip_app
```

**Expect:** HBM3 >3TB/s peak utilization (MI300X), HBM2e >1.2TB/s (MI250X)

**Issue:** Low memory bandwidth utilization indicates application not issuing enough transactions to saturate bus, memory clocks stuck at lower p-state, or thermal throttling reducing memory clock frequency. It may also indicate "Row Hammer" mitigation or ECC scrubbing stealing bandwidth.

**Impact:** Compute units starve for data, effective TFLOPS drops significantly, and rigorous architectural improvements in HBM wasted. **Severity: Low** - performance optimization.

**Fix:**

1. Monitor clocks: `amd-smi metric --mem-clock`
2. Force high performance: `amd-smi set --perf-level HIGH`
3. Check temperature: HBM throttles >95°C (HBM Junction)
4. Profile App: Ensure memory access patterns are coalesced (Unit Stride)

---

### Compute Unit (CU) Utilization

**Symptom:** GPU power draw low despite run state, TFLOPS poor.

**Description:** Monitor compute unit occupancy and activity levels

**Command:**

```bash
amd-smi metric --usage
```

**Expect:** >95% GFX/Compute activity during heavy kernels

**Issue:** Low CU utilization implies the scheduler cannot find enough work to keep cores busy, often due to Grid Size < Device capability, register pressure limiting occupancy (waves per SIMD), or heavy synchronization barriers (Workgroup/Device sync). It is rarely a hardware fault unless parts of the die are disabled.

**Impact:** Wasted compute potential, training runs take longer than necessary. **Severity: Low** - optimization.

**Fix:**

1. Monitor live: `amd-smi metric --usage --watch 1`
2. Increase Batch Size: Feed more data to populate CUs
3. Profile: Use `Omnitrace` or `Rocprof` to see wave occupancy
4. Check for disabled CUs: `amd-smi static --asic` vs Datasheet

---

### Kernel Ring Logs

**Symptom:** Error messages appearing in dmesg, often "amdgpu", "RAS", or "SMU" related.

**Description:** Scan kernel logs for GPU-related errors and warnings

**Command:**

```bash
dmesg -T | grep -iE 'amdgpu.*error|RAS|SMU' | grep -vE 'initialized successfully|detected ip block|RAS INFO'
```

**Expect:** Clean output, no critical faults

**Issue:** The Linux kernel logs all hardware interactions; presence of "error", "RAS" (Reliability, Availability, Serviceability), or "SMU" (System Management Unit) messages indicates hardware or driver level faults. These can range from soft errors corrected by ECC to fatal hardware checks that precede a system crash.

**Impact:** Warning signs of imminent hardware failure or driver instability. Ignored errors can lead to unexpected system crashes, data corruption, or silent failure of GPU jobs. **Severity: High** - clear indicator of system health issues.

**Fix:**

1. Review log timestamps to correlate with workloads
2. For RAS errors: Check if correctable or uncorrectable
3. For SMU errors: Power cycle the node (cold boot)
4. Update firmware/driver if errors persist
5. Hardware RMA if uncorrectable errors recur

---

### Roofline Profile

**Symptom:** Application performance lower than theoretical maximum (GFLOPS) despite high utilization.

**Description:** Analyze compute kernel performance efficiency

**Command:**

```bash
rocprof --stats ./hip_app --csv
```

**Expect:** >70% Speed-of-Light, intensity >10

**Issue:** Applications may be bound by memory bandwidth or compute capacity. A Roofline profile visualizes where the application sits; if it's below the "roofline" (theoretical peak), it's underutilizing the hardware due to poor instruction mixing, cache misses, or latency hiding issues.

**Impact:** Inefficient use of expensive hardware. Running code at 20% efficiency means 80% of the GPU's potential is wasted, increasing time-to-result and energy costs. **Severity: Low** - performance optimization.

**Fix:**

1. Profile application: Identify bottleneck (Compute vs. Memory)
2. Optimize kernels: Improve memory access patterns or instruction parallelism
3. Increase arithmetic intensity: Do more ops per byte loaded
4. Use optimized libraries (MIOpen, rocBLAS)

---

### Memcpy Latency

**Symptom:** High latency in host-to-device (H2D) or device-to-host (D2H) data transfers.

**Description:** Measure host-to-device and device-to-host transfer latency

**Command:**

```bash
# Compile and run a standard HIP bandwidth/latency test
/opt/rocm/hip/samples/1_Utils/hipBandwidthTest/hipBandwidthTest
```

**Expect:** H2D/D2H <10μs for small transfers

**Issue:** High latency often results from CPU protocol overhead, PCIe scheduling delays, or non-pinned (pageable) memory being used for transfers which requires OS intervention and copying.

**Impact:** "Launch latency" problem where small kernels take longer to launch/feed than to execute. Critical for inference workloads or iterative algorithms with frequent CPU-GPU synchronization. **Severity: Medium** - latency critical workloads.

**Fix:**

1. Use Pinned Memory (`hipHostMalloc`): Avoids pageable memory overhead
2. Enable Large BAR: Ensure GPU BAR covers all VRAM
3. Check PCIe settings: Disable ASPM (power saving)
4. Tune CPU C-States: Ensure CPU is not sleeping

---

### Pulse Power Test

**Symptom:** System crashes or GPU resets specifically during rapid load changes.

**Description:** Stress test power delivery under sustained high power load

**Command:**

```bash
rvs --test gpu_power_stress -d 1800
amd-smi monitor --power-usage
```

**Expect:** Stable 1000W+ pulses, no VRM faults

**Issue:** Transient voltage droops (Vdroop) occur when the GPU demand spikes faster than the voltage regulator (VRM) can respond. Weak power supply units or VRMs may fail to maintain voltage, causing the GPU to brown out and reset.

**Impact:** Random instability that is hard to reproduce with constant loads. Training jobs often have varying power profiles; failure here causes intermittent job crashes. **Severity: High** - hardware power delivery failure.

**Fix:**

1. Monitor voltage: `amd-smi metric --voltage`
2. Check Power Supply Units: Ensure sufficient amperage
3. Distribute load: Balance GPUs across power phases/PDUs
4. RMA hardware: If VRM faults persist

---

### Perf Level Lock

**Symptom:** Performance jitter or clock speeds fluctuating unnecessarily.

**Description:** Lock GPU performance level to maximum for consistent performance

**Command:**

```bash
sudo amd-smi set --perf-level HIGH
```

**Expect:** Clocks pinned at maximum

**Issue:** Dynamic power management attempts to save power by lowering clocks during brief idle periods. For HPC/AI, this "ramp up" latency introduces jitter and can desynchronize collective operations across a cluster.

**Impact:** Unpredictable performance and micro-stutters. In distributed training, one slow GPU slows down the entire group. **Severity: Low** - performance consistency.

**Fix:**

1. Set determinism: `amd-smi set --perf-level HIGH`
2. Disable deep sleep: Prevent memory clock down-clocking
3. Verify: Monitor clocks to ensure they remain flat

---

### DF Temp Spreads

**Symptom:** Significant temperature difference between memory dies or compute dies on the same package.

**Description:** Monitor temperature distribution across GPU dies

**Command:**

```bash
amd-smi metric --temperature
```

**Expect:** <10°C gradients across memory dies

**Issue:** Uneven thermal interface material (TIM) application or heatsink mounting pressure. If one HBM stack is 20°C hotter than others, it indicates a physical contact issue.

**Impact:** The entire GPU is throttled by the hottest component. One hot die limits the performance of the whole package. **Severity: Medium** - cooling assembly QA.

**Fix:**

1. Check individual die temps: `amd-smi metric --temperature`
2. Reseat heatsink: Re-apply thermal paste/pads
3. Check screw torque: Ensure even pressure pattern

---

### DCGM Policy Equiv

**Symptom:** "It works on Node A but not Node B".

**Description:** Validate GPU configuration consistency across cluster

**Command:**

```bash
# Custom script logic
watch -n60 'rvs --health; amd-smi metric'
```

**Expect:** Zero config drift across fleet

**Issue:** Configuration drift where some nodes have different firmware, BIOS settings, or kernel parameters than others. "Snowflake" nodes cause unpredictable cluster behavior.

**Impact:** Debugging nightmare. Jobs fail stochastically depending on which node they are scheduled on. **Severity: Medium** - operational hygiene.

**Fix:**

1. Use Configuration Management (Ansible/Puppet): Enforce state
2. Audit tools: Regularly scan all nodes for diffs
3. Re-image: Wipe and re-provision drifting nodes

---

### SMU Metrics

**Symptom:** Incorrect power reporting or fan behavior.

**Description:** Verify System Management Unit metrics and overdrive tables

**Command:**

```bash
amd-smi static --smu

# Check sysfs for OverDrive tables usually in /sys/class/drm/cardX/device/pp_od_clk_voltage
```

**Expect:** Valid overdrive tables populated

**Issue:** The System Management Unit (SMU) manages power, thermal, and clocks. Corrupted tables or firmware bugs prevent it from managing the hardware correctly.

**Impact:** GPU runs in "safe mode" with reduced performance, or fans run at 100% continuously. **Severity: Low** - management control.

**Fix:**

1. Reset SMU: Cold boot usually required
2. Flash Firmware: Update VBIOS/SMU firmware
3. Check driver loading: Ensure `amdgpu` loaded correctly

---

### Infinity Fabric

**Symptom:** High latency scaling across multi-node jobs.

**Description:** Measure Infinity Fabric latency between GPU dies

**Command:**

```bash
amd-smi topology --hops
```

**Expect:** All hops <5ns latency (intra-node)

**Issue:** High latency indicates sub-optimal routing or fabric congestion. On multi-socket systems, going through the CPU interconnect (xGMI via CPU) adds significant latency compared to direct links.

**Impact:** Slows down fine-grained communication patterns (scatter/gather). Reduced scaling efficiency. **Severity: Medium** - multi-node performance.

**Fix:**

1. Check topology: Ensure correct NPS (NUMA Per Socket) setting
2. Verify link widths: xGMI links should be full width
3. Route optimization: Driver usually handles this, but BIOS settings affect it

---

### DF CXL Check

**Symptom:** Memory errors or protocol violations on CXL-attached memory.

**Description:** Verify Data Fabric CXL protocol integrity on CXL systems

**Command:**

```bash
ras-mc-ctrl --verify
```

**Expect:** Zero DF protocol errors

**Issue:** For systems using CXL (Compute Express Link) memory expansion, protocol errors in the Data Fabric indicate signal integrity issues or protocol mismatches.

**Impact:** Data corruption or device drop-off. CXL is new technology and sensitive to signal quality. **Severity: High** - data integrity (if CXL used).

**Fix:**

1. Check physical link: Reseat CXL modules
2. Update Firmware: Critical for CXL stability
3. Lower speed: If possible, for stability

---

### Scheduler Latency

**Symptom:** Micro-stutters in inference or training loops.

**Description:** Measure CPU scheduler latency impacting GPU operations

**Command:**

```bash
perf sched latency
```

**Expect:** <50μs average latency

**Issue:** If the OS scheduler is overloaded or not tuned for low latency (e.g., `kernel.sched_min_granularity_ns`), it may delay scheduling the threads responsible for launching GPU kernels.

**Impact:** Jitter in kernel submission times. **Severity: Medium** - real-time performance.

**Fix:**

1. Tune sysctl: `sysctl -w kernel.sched_min_granularity_ns=10000000`
2. Isolate CPUs: Use `isolcpus` kernel boot parameter
3. Prioritize threads: Set `chrt -r 99 <pid>` for critical threads

---

### Page Migration

**Symptom:** High system (sys) CPU usage and unexplainable performance drops.

**Description:** Monitor NUMA page migration activity under GPU load

**Command:**

```bash
cat /proc/vmstat | grep pgmigrate
```

**Expect:** Low migration counts under GPU load

**Issue:** The kernel's AutoNUMA balancing may aggressively move memory pages between NUMA nodes if it thinks they are being accessed remotely, even if pinned for GPU DMA.

**Impact:** Massive latency spikes during migration (pages are locked) and TLB shootdowns. **Severity: High** - performance stability.

**Fix:**

1. Disable AutoNUMA: `sysctl -w kernel.numa_balancing=0`
2. Check `numastat`: Ensure memory is allocated on local node

---

### XGMI Detailed Analysis

**Symptom:** Specific GPU-to-GPU transfers are slow while others are fast.

**Description:** Detailed validation of all XGMI GPU-to-GPU links

**Command:**

```bash
amd-smi xgmi --link-status --metric
```

**Expect:** All XGMI links full rate/error-free

**Issue:** A single lane failure in an x16 XGMI link can degrade bandwidth or increase error rates. Aggregate checks might pass, but detailed per-link metrics reveal the specific failing lane.

**Impact:** Reduced bisection bandwidth. **Severity: High** - interconnect integrity.

**Fix:**

1. Identify specific link: Use the matrix output
2. Reseat Bridge: If physical bridges are used
3. RMA: If SERDES failure on GPU

---

### Firmware Auth

**Symptom:** Driver load warnings about "PSP" or "Trusted Execution Environment".

**Description:** Verify secure boot and Platform Security Processor integrity

**Command:**

```bash
amd-smi static --ras
```

**Expect:** Secure boot/PSP integrity confirmed

**Issue:** AMD GPUs have a Platform Security Processor (PSP) that validates firmware signatures. If validation fails, the GPU may refuse to initialize or enter a restricted mode.

**Impact:** GPU inaccessible or limited functionality. **Severity: Critical** - security/boot failure.

**Fix:**

1. Check VBIOS version: Ensure it matches system requirements
2. Disable Secure Boot: In system BIOS (if allowed/debugging)
3. Re-flash firmware: If header corrupted

---

### Full RVS Suite

**Symptom:** Intermittent failures not caught by quick checks.

**Description:** Run complete ROCm Validation Suite for comprehensive testing

**Command:**

```bash
rvs --fulltest -d 7200
```

**Expect:** All test modules pass

**Issue:** Fast checks often miss edge cases like specific instruction sequences or complex thermal transients. The full suite exercises all subsystems.

**Impact:** Systems passing quick checks fail in production. **Severity: High** - validation completeness.

**Fix:**

1. Review log: `rvs.log` for specific module failure
2. Bisect: Run individual modules to isolate failure
3. RMA: If hardware consistently fails specific stress tests

---

### DF Link Status

**Symptom:** Missing memory channels or compute dies.

**Description:** Verify all Data Fabric compute and memory dies are enumerated

**Command:**

```bash
amd-smi static --asic
```

**Expect:** All compute/memory dies enumerated

**Issue:** On chiplet-based architectures (MI300), a failure of a single die-to-die link within the package can cause parts of the GPU to disappear or become inaccessible.

**Impact:** Reduced core count or memory capacity. **Severity: Critical** - hardware failure.

**Fix:**

1. Cold Boot: Retrain intra-package links
2. RMA: Essential if die failure persists

---

### Power Rail Check

**Symptom:** Random resets under load.

**Description:** Monitor GPU power rail voltage stability

**Command:**

```bash
amd-smi metric --voltage
```

**Expect:** Stable voltages, no droops

**Issue:** Unstable voltage regulation on the main graphics rail (VDD_GFX) or SoC rail (VDD_SOC) causes logic errors or brownouts.

**Impact:** System instability. **Severity: High** - electrical integrity.

**Fix:**

1. Check PSU: Input 12V rail stability
2. Check connection: Resistance in power connectors
3. RMA: If VRM regulation is failing

---

### Interrupt Coalescing

**Symptom:** High CPU usage handling interrupts.

**Description:** Check interrupt coalescing settings for low latency

**Command:**

```bash
cat /sys/class/drm/card0/device/pp_od_clk_voltage
```

**Expect:** Low latency interrupt mode active

**Issue:** Excessive interrupt generation saturates the CPU. Coalescing groups interrupts but adds latency. For low-latency apps, we want minimal coalescing; for throughput, we want more.

**Impact:** CPU bottleneck. **Severity: Low** - tuning.

**Fix:**

1. Adjust parameters: via driver module options
2. Balance: Use `irqbalance` or manual affinity

---

### Thermal Policy

**Symptom:** GPU fans running slow despite high temps.

**Description:** Verify thermal management policy is set for performance

**Command:**

```bash
amd-smi static --limit
```

**Expect:** Manual/high performance policy active

**Issue:** Default consumer policies prioritize silence over cooling. In datacenters, we want aggressive cooling to maximize boost clocks.

**Impact:** Premature throttling. **Severity: Medium** - performance capping.

**Fix:**

1. Set Policy: `amd-smi set --fan-level manual`
2. Update VBIOS: If default policy is too conservative

---

### Production Burn

**Symptom:** System passes all synthetic tests but fails real apps.

**Description:** Extended burn-in test simulating production workloads

**Command:**

```bash
# Custom 24hr mixed workload (HIP/RCCL)
amd-smi monitor --watch 1
```

**Expect:** Zero faults across full production simulation

**Issue:** Synthetic benchmarks (GEMM) are constant/predictable. Real apps (Large Language Models) have varying spurts of compute, communication, and memory access that stress transient response.

**Impact:** Production reliability. **Severity: High** - final acceptance.

**Fix:**

1. Capture trace: Replay actual workload traces if possible
2. Improve margins: Lower clock speeds slightly for stability

---

### References

[1] [ROCm Documentation](https://rocm.docs.amd.com/)
[2] [ROCm GitHub](https://github.com/ROCm/ROCm)
[3] [ROCm-SMI Documentation](https://cgmb-rocm-docs.readthedocs.io/en/latest/)
[4] [AMD Instinct System Acceptance Guide](https://instinct.docs.amd.com/projects/system-acceptance/en/latest/)

---

### Error Counters

**Symptom:** Unexplained training crashes, data corruption, or correctable error warnings.

**Description:** Monitor ECC error counts for single/double bit errors and PCIe replay counters

**Command:**

```bash
amd-smi monitor --ecc
```

**Expect:** Single/Double bit ECC errors: 0 across all HBM stacks, PCIe SkyCounter/replays: near-zero.

**Issue:** Detailed error counters provide visibility into memory and interconnect reliability beyond simple pass/fail checks. High single-bit (correctable) error rates often precede uncorrectable errors and indicate marginal memory hardware or thermal stress. PCIe replay counters indicate physical link issues (cables, seating) causing packet retransmissions, which degrade bandwidth and latency even if the link appears to remain UP.

**Impact:** Application crashes from double-bit errors, silent data corruption impacting model training, and performance degradation from PCIe retransmissions. **Severity: High** - hardware reliability risk.

**Fix:**

1. Check counters: `amd-smi monitor --ecc` (look for non-zero values)
2. If correctable errors >1000: Investigate thermal conditions
3. If uncorrectable errors >0: Hardware failure likely, RMA required
4. If PCIe replays high: Reseat GPU/cables, check signal integrity
5. Monitor trends: Increasing error rates indicate degradation

---

### Bad Pages & Firmware

**Symptom:** Reduced memory capacity or initialization warnings.

**Description:** Verify HBM memory health and firmware version consistency

**Command:**

```bash
amd-smi bad-pages --summary; amd-smi firmware
```

**Expect:** Bad pages: 0% across all HBM, firmware matches latest MI355X BKC release (no corruption).

**Issue:** "Bad pages" represent physical areas of HBM memory that have been mapped out due to defects. While a small number of retired pages is handled by the GPU, a high percentage indicates failing memory stacks. Firmware consistency ensures that all GPU subcomponents (SOS, Driver, integrated firmware) are aligned with the validated Best Known Configuration (BKC) for the specific hardware revision (e.g., MI355X).

**Impact:** Reduced available memory capacity limits model size, firmware mismatches cause undefined behavior and stability issues. **Severity: High** - capacity and stability risk.

**Fix:**

1. Check for bad pages: `amd-smi bad-pages --summary`
2. If significant bad pages: Plan for hardware replacement
3. Check firmware: `amd-smi firmware`
4. Compare with release notes: Ensure versions match BKC
5. Update firmware: Use standard update tools to align versions
