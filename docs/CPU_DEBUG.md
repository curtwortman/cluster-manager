# CPU Diagnostics & Performance Guide (CPU_DEBUG)

## Overview

This guide details the diagnostic checks and performance validations used in `playbooks/debug/cpu_debug.yaml`. It focuses on **dual-socket AMD EPYC** hosts in High Performance Computing (HPC) and AI environments, ensuring the host system is configured for maximum throughput and minimum jitter.

Key validation areas include:

- **BIOS/Firmware**: Power profiles, SMT settings, and cTDP.
- **Hardware Topology**: PCIe placement, NUMA affinity, and memory channel population.
- **OS Tuning**: Kernel parameters, frequency governors, and scheduling policies.

---

## Usage - Running CPU Diagnostics

```bash
# Run standard CPU health checks
ansible-playbook playbooks/debug/cpu_debug.yaml

# Run specific validation tags
ansible-playbook playbooks/debug/cpu_debug.yaml --tags "numa"
ansible-playbook playbooks/debug/cpu_debug.yaml --tags "power,security"

# Run on specific node group
ansible-playbook playbooks/debug/cpu_debug.yaml -l cpu_nodes
```

---

## Diagnostic Checks

| Check                                                     | Category            | Description                                                                                      | Command                                                               | Expect                                                                                                                                          |
| --------------------------------------------------------- | ------------------- | ------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| [Dependencies](#dependencies-software-stack)              | Software Stack      | Verify required diagnostic and benchmarking tools are installed                                  | `gcc --version`; `sysbench --version`                                 | ✓ Required tools installed<br>✗ Tools missing - install build-essential and sysbench                                                            |
| [CPU Governor](#cpu-governor-latency)                     | Power Management    | Check CPU frequency governor for performance optimization                                        | `cpupower frequency-info`                                             | ✓ Governor set to performance/userspace<br>⚠ Using schedutil - acceptable for some workloads<br>✗ Power-saving mode (ondemand/powersave) active |
| [Boost State](#boost-state-disabled)                      | Power Management    | Verify CPU boost/turbo is enabled for maximum clock speeds                                       | `cat /sys/devices/system/cpu/cpufreq/boost`                           | ✓ CPU boost enabled (1)<br>✗ CPU boost disabled (0) - enable for performance                                                                    |
| [NUMA Balancing](#os-jitter-numa-balancing)               | OS Scheduler        | Check if automatic NUMA memory balancing is disabled                                             | `cat /proc/sys/kernel/numa_balancing`                                 | ✓ NUMA balancing disabled (0)<br>⚠ NUMA balancing enabled (1) - verify workload compatibility<br>✗ N/A                                          |
| [Transparent Huge Pages](#transparent-huge-pages-thp)     | Memory Management   | Verify Transparent Huge Pages configuration for workload                                         | `cat /sys/kernel/mm/transparent_hugepage/enabled`                     | ✓ THP set to [always] (AI) or [madvise]<br>⚠ THP set to [never] - may reduce performance<br>✗ N/A                                               |
| [SMT Status](#smt-status-mismatch)                        | CPU Topology        | Validate Simultaneous Multithreading matches workload requirements                               | `lscpu \| grep Thread`                                                | ✓ SMT configuration matches policy (2 for AI, 1 for latency)<br>✗ SMT setting conflicts with workload requirements                              |
| [Memory Channels](#memory-bandwidth-issues)               | Hardware Config     | Verify all memory channels are populated for maximum bandwidth                                   | `dmidecode -t 17 \| grep "Configured Memory Speed" \| wc -l`          | ✓ Populated channels match CPU capability (e.g. 12/24)<br>✗ Channel count mismatch (e.g. 10/24) - check DIMM population                         |
| [DDR Speed](#memory-bandwidth-issues)                     | Hardware Config     | Check memory is running at configured maximum speed                                              | `dmidecode -t 17 \| grep -E "Speed\|Configured"`                      | ✓ Configured speed at maximum (e.g. 4800 MT/s)<br>✗ Running below capability (e.g. 3600 vs 4800)                                                |
| [NUMA Topology](#numa-node-mismatch-nps)                  | Hardware Config     | Validate NUMA node configuration matches BIOS NPS setting                                        | `numactl --hardware`                                                  | ✓ Node count matches BIOS NPS setting (e.g. 1, 4)<br>✗ NUMA topology mismatch - verify BIOS configuration                                       |
| [Sysbench CPU](#sysbench-cpu-performance)                 | Compute Performance | Benchmark CPU compute performance against baseline                                               | `sysbench cpu --cpu-max-prime=20000 run`                              | ✓ Performance ≥95% of baseline<br>✗ Performance <90% of baseline - check throttling                                                             |
| [STREAM Bandwidth](#memory-bandwidth-issues)              | Memory Bandwidth    | **[OPTIONAL]** Measure memory bandwidth per NUMA node (~3-5 min)                                 | `./stream` (pinned per NUMA)                                          | ✓ Bandwidth >80% of theoretical peak<br>⚠ Bandwidth 70-80% - acceptable but not optimal<br>✗ Bandwidth <70% - investigate configuration         |
| [Stress Test](#thermal-throttling)                        | System Stability    | **[DISRUPTIVE]** Stress test CPU for thermal and stability issues (~5 min, generates heavy load) | `stress-ng --cpu 0 --timeout 300`                                     | ✓ Zero failures, temp <85°C<br>✗ Test failures or thermal throttling detected                                                                   |
| [PCIe Locality](#pcienuma-misalignment)                   | I/O Topology        | Verify PCIe devices are assigned to correct NUMA nodes                                           | `cat /sys/bus/pci/devices/*/numa_node`                                | ✓ All devices on local NUMA nodes<br>✗ Remote NUMA assignment (-1 or mismatch)                                                                  |
| [Error Logs](#machine-check-exceptions-mce)               | Reliability         | Scan kernel logs for Machine Check Exceptions and hardware errors                                | `dmesg \| grep -iE "Hardware Error\|Machine Check: [0-9]+ Bank\|MCA"` | ✓ Empty or just MCE decoder init<br>✗ [Hardware Error] with CPU/bank details                                                                    |
| [Core C-States](#frequency-jitter-power-management)       | Latency             | Check that deep CPU C-states are disabled for low latency                                        | `cpupower idle-info`                                                  | ✓ Deep C-states disabled<br>⚠ C2 enabled - may impact latency<br>✗ C6 enabled - disable for HPC workloads                                       |
| [AI Instruct Sets](#ai-instruction-sets-avx-512vnni)      | Hardware Config     | Verify CPU supports required AI instruction sets (AVX-512, VNNI)                                 | `lscpu \| grep -E "avx512\|vnni\|bf16"`                               | ✓ All AI instruction flags present<br>✗ Missing required flags - check BIOS/hypervisor settings                                                 |
| [ZenDNN Library](#zendnn-library)                         | AI Software         | Check if AMD-optimized ZenDNN library is being used                                              | `python3 -c "..." 2>/dev/null \| grep zendnn`                         | ✓ ZenDNN optimized library found<br>⚠ Using standard TensorFlow - acceptable but slower<br>✗ Library import error - check installation          |
| [PCIe Relaxed Ordering](#pcie-relaxed-ordering)           | I/O Config          | Verify PCIe Relaxed Ordering is enabled for performance                                          | `lspci -vv \| grep DevCtl \| grep "RlxdOrd+"`                         | ✓ Relaxed ordering enabled (RlxdOrd+)<br>✗ Relaxed ordering disabled (RlxdOrd-) - enable for performance                                        |
| [IOMMU Status](#iommu-status)                             | I/O Config          | Check IOMMU mode is set to passthrough for performance                                           | `dmesg \| grep -i iommu`                                              | ✓ IOMMU in passthrough or lazy mode<br>✗ Strict translation mode - impacts I/O performance                                                      |
| [L3 Cache NUMA (ACPI)](#l3-cache-numa-acpi-srat)          | BIOS/ACPI           | Verify L3 cache is correctly exposed as NUMA nodes                                               | `dmesg \| grep -i "ACPI: SRAT: Node"`                                 | ✓ L3 cache exposed as NUMA nodes (NPS>1 systems)<br>✗ Flat topology when NPS4 expected - check BIOS                                             |
| [Hardware Prefetcher](#hardware-prefetcher-configuration) | CPU Config          | Check hardware prefetcher configuration matches workload                                         | `rdmsr -a 0xC0011022` (requires msr-tools)                            | ✓ Settings match workload requirements (typically enabled)<br>✗ Configuration mismatch - verify against tuning guide                            |
| [Configurable TDP (cTDP)](#configurable-tdp-ctdp-cap)     | Power Mgmt          | Verify CPU TDP limit is set to maximum for performance                                           | `cat /sys/class/hwmon/*/power1_cap` or RAPL path                      | ✓ TDP at maximum (e.g. 400000000 µW)<br>✗ TDP capped below maximum - increase for performance                                                   |

---

## Insights & Best Practices

Optimizing CPU performance for AI workloads involves minimizing jitter, maximizing memory bandwidth, and leveraging specific AI instruction sets (AVX-512, VNNI).

### Methodology

Debug from the BIOS/Hardware level up to the Application level. For AI inference on CPU, ensuring **ZenDNN** integration and **AVX-512** support is as critical as memory bandwidth.

### Key Insights & Best Practices by Phase

**Phase 1**: Hardware & Topology Diagnostics

- **Insight:** "Populated" does not mean "Optimized". Memory DIMMs must be populated in the correct balanced configuration (1 DIMM per channel, 2 DIMMs per channel) to achieve full bandwidth.
- **Best Practice:** Run `lscpu -e` to confirm SMT status. Verify **AVX-512** and **VNNI** flags are present, as these drive the primary speedups for CPU-based inference.

**Phase 2**: BIOS Tuning (Core, Power, NUMA)

- **Insight:** OS tuning cannot fix suboptimal firmware. Aggressive power-saving (C-states, APBDIS=0) introduces frequency jitter that kills tail latency.
- **Best Practice:**
  - **Power:** Set system profile to "Performance" or "HPC". Limit C-states to C0/C1. **Disable Data Fabric (DF) C-States**.
  - **P-States:** Enable fixed P0 (max performance). Set **APBDIS=1** (or enable BIOS **Deterministic Performance** mode) to disable automatic P-state downshifts.
  - **Determinism:** For MI300X clusters, set **Determinism Slider = Power Determinism** to ensure consistent power delivery across all nodes.
  - **NUMA (NPS):** Use **NPS1** (flat) for simple AI frameworks, or **NPS2/4** for HPC/InfiniBand locality. Sync FCLK 1:1 with MEMCLK.
  - **Architecture:** Disable `MemoryInterleaving` (Socket/Die) for NUMA-aware OSes. Disable **PCIe ASPM** globally.
  - **EPYC 9005 (Turin) Specifics:**
    - **SMT:** Disable SMT for strict HPC/Latency-sensitive benchmarks (unlike 9004 where On is common for AI).
    - **NPS:** **NPS4** is standard for max bandwidth/latency, but **NPS1** is perfectly acceptable if workload achieves >99.5% local memory access.
    - **Power:** Ensure **cTDP** is set to Maximum (e.g., 400W/500W) manually if not default.

**Phase 3**: OS-Level Tuning (Linux)

- **Insight:** The Linux kernel loves to move processes to "balance" load (`numa_balancing`), destroying cache locality for pinned jobs.
- **Best Practice:**
  - **Scheduler:** Disable automatic NUMA balancing (`kernel.numa_balancing=0`). Use an enterprise kernel (SLES/RHEL/HWE).
  - **Isolation:** Boot with `isolcpus`, `nohz_full`, `rcu_nocbs` to reserve cores for housekeeping vs. workload.
  - **Binding:** Use `numactl --cpunodebind --membind` to lock MPI ranks/AI workers to the same NUMA node as their target NIC/GPU.
  - **Huge Pages:** Configure `transparent_hugepage=always` for modern AI workloads on EPYC 9004 (SLES15 SP2+), or static huge pages (`vm.nr_hugepages`) for strict determinism.
  - **Kernel Optimizations:**
    - **Mandatory:** `iommu=pt` (Passthrough), `pcie_aspm=off`.
    - **Performance:** `init_on_alloc=0`, `vm.dirty_ratio=40`.

**Phase 4**: I/O, Network & Validation

- **Insight:** A misaligned interrupt can force data to traverse the inter-socket interconnect (xGMI/QPI), doubling latency. PCIe Relaxed Ordering allows NICs to write optimally to memory, bypassing strict ordering checks.
- **Best Practice:**
  - **Interrupts:** Disable `irqbalance`. Manually bind NIC/Storage interrupts (`/proc/irq/*/smp_affinity`) to cores on the **device-local NUMA node**.
  - **PCIe Optimization:** Ensure **Relaxed Ordering (RO)** is enabled on NICs. Increase NIC ring buffers (`ethtool -G`) to max to absorb bursts.
  - **Validation:** Run `stream` _per NUMA node_. Asymmetric results indicate physical cabling/DIMM errors or bad BIOS interleaving.

---

## Detailed Troubleshooting

### Dependencies (Software Stack)

**Symptom:** `sysbench: command not found` or missing libraries.

**Description:** Verify required diagnostic and benchmarking tools are installed

**Command:** `which sysbench stress-ng`

**Expect:** ✓ Required tools installed | ✗ Tools missing - install build-essential and sysbench

**Issue:** Required benchmarking tools are missing, preventing validation of CPU performance, memory bandwidth, and system stability. These tools are essential for establishing performance baselines and identifying hardware issues.

**Impact:** Cannot perform diagnostic validation or troubleshooting. Unable to establish performance baselines, identify bottlenecks, or verify system configuration. **Severity: Medium** - diagnostics blocked but system may still function for production workloads.

**Fix:** Install required packages: `apt-get install sysbench stress-ng build-essential`

---

### Memory Bandwidth Issues

**Symptom:** STREAM benchmark results are 50% of expected values.

**Description:** Verify all memory channels are populated for maximum bandwidth and check memory is running at configured maximum speed

**Command:** `dmidecode -t 17`

**Expect:** ✓ Populated channels match CPU capability (e.g. 12/24) | ✗ Channel count mismatch (e.g. 10/24) | ✓ Configured speed at maximum (e.g. 4800 MT/s) | ✗ Running below capability (e.g. 3600 vs 4800)

**Issue:** Unbalanced memory population or frequency mismatch. EPYC 9004 requires 12 channels (1 DIMM per channel) for peak bandwidth. Missing channels or DIMMs running at reduced speeds (3600 MT/s instead of 4800 MT/s) directly reduce available memory bandwidth, which is critical for HPC and AI workloads that are memory-bound.

**Impact:** 30-50% performance loss in memory-intensive workloads. Training throughput reduced proportionally to bandwidth loss. Large model inference severely impacted. Multi-socket NUMA systems experience amplified penalties. **Severity: High** - significant performance degradation affecting ROI on hardware investment.

**Fix:**

1. Check DIMM population pattern against vendor guide
2. Reseat DIMMs ensuring all channels populated
3. Verify matching DIMM specifications (speed, capacity)
4. Adjust BIOS memory frequency settings to maximum supported
5. Re-run STREAM benchmark to verify improvement

---

### PCIe/NUMA Misalignment

**Symptom:** High latency in GPU-to-NIC or Host-to-Device transfers.

**Description:** Verify PCIe devices are assigned to correct NUMA nodes

**Command:** `lspci -vv` and `cat /sys/bus/pci/devices/*/numa_node`

**Expect:** ✓ All devices on local NUMA nodes | ✗ Remote NUMA assignment (-1 or mismatch)

**Issue:** PCIe device plugged into riser connected to remote socket, or software binding not matching hardware topology. When a device is on a remote NUMA node, all data transfers must traverse the inter-socket interconnect (xGMI/Infinity Fabric), doubling latency and consuming interconnect bandwidth needed for other operations.

**Impact:** 2-3x latency increase for device I/O operations. Reduced effective bandwidth due to cross-socket traffic. GPU training performance degraded by 20-40% due to data loading bottlenecks. Network throughput reduced for remote NIC placement. **Severity: High** - significant performance impact on multi-socket systems.

**Fix:**

1. Identify device location: `lspci -vv -s <device>` and check NUMA node
2. Move card to correct PCIe slot on matching socket
3. Update `numactl` binding scripts to match hardware topology
4. Use `numactl --cpunodebind=X --membind=X` to bind processes to device-local NUMA node
5. Verify with `numastat` showing local memory access

---

### NUMA Node Mismatch

**Symptom:** High remote memory access latency.

**Description:** Validate NUMA node configuration matches BIOS NPS setting

**Command:** `numactl --hardware`

**Expect:** ✓ NPS4: 4 nodes per socket, 2 sockets = 8 nodes | ✗ NPS mismatch (e.g. 2 nodes when BIOS is NPS4)

**Issue:** BIOS configured for NPS4 (4 NUMA nodes per socket for lowest L3 latency) but OS only seeing NPS1 (1 node per socket). NPS (NUMA Per Socket) controls L3 cache segmentation and memory controller assignment. Mismatch causes incorrect memory affinity and cross-CCD traffic within the same socket.

**Impact:** Increased L3 cache latency (additional 20-30ns). Suboptimal memory controller routing. False remote memory access within same socket. 15-25% performance loss in latency-sensitive HPC workloads. **Severity: Medium-High** - affects memory-bound workloads significantly.

**Fix:**

1. Verify BIOS NPS setting (NPS1 or NPS4)
2. **Check Locality:** Run `numastat -p <pid>` on workload.
   - **>99.5% Local:** NPS1 is Healthy/Optimal. No action needed.
   - **<95% Local:** Poor locality. Switch BIOS to NPS4.
3. Update kernel with `numa=fake=<N>` parameter if kernel detection fails
4. Regenerate initramfs: `update-initramfs -u`
5. Reboot and verify with `numactl --hardware`

---

### Frequency Jitter (C-States)

**Symptom:** AI training iteration time variance (>5%), NCCL all-reduce stalls, or "slow" gradients.

**Description:** Check that deep CPU C-states are disabled for low latency

**Command:** `cpupower monitor` or `cat /sys/module/processor/parameters/max_cstate`

**Expect:** ✓ max_cstate=1 (C0/C1 only) | ✗ max_cstate unrestricted (C6/C7 active)

**Issue:** Deep C-states (C6/C7) save power by parking cores but introduce **100-300µs wake-up latency**. In AI workloads (like MI355X training), the CPU coordinates GPU synchronization (NCCL). If the CPU sleeps during valid wait times, it triggers a latency spike when waking up to handle the completion interrupt.

**Specific Impact:**

- **NCCL Stalls:** GPU waits for CPU wake-up during all-reduce synchronization.
- **Training Variance:** Iteration time fluctuates (e.g., 2.3s → 2.6s, ~15% variance).
- **Inference Jitter:** P99 latency spikes of 50-200µs.
- **Severity: High** - "Demo killer" for benchmarks; limits consistent top-end performance.

**Fix:**

**1. Immediate Runtime Fix:**

```bash
echo 1 | sudo tee /sys/module/processor/parameters/max_cstate

# Verify:
watch -n1 "cpupower monitor 1 1 | grep -E 'C1|C3|C6|C7'"

# Expect C1: ~100%, C6/C7: 0%
```

**2. Persistent Fix (GRUB):**
Add `processor.max_cstate=1` and `intel_idle.max_cstate=1` (if applicable) to kernel command line.

```bash
sudo sed -i 's/GRUB_CMDLINE_LINUX_DEFAULT="/&processor.max_cstate=1 /' /etc/default/grub
sudo update-grub && sudo reboot
```

### Validation: A/B Test Impact Protocol

You can demonstrate the impact of C-state jitter without a reboot using `scripts/debug/cstate_control.sh`.

#### Phase 1: Baseline (Deep C-states Enabled)

```bash
# 1. Start workload (e.g., training or sysbench)
sysbench cpu --threads=$(nproc) --time=60 run &

# 2. Enable deep C-states
./scripts/debug/cstate_control.sh reset

# 3. Monitor Jitter
watch -n 1 'turbostat --show Busy,C1,C3,C6,C7 --interval 1 | tail -5'

# EXPECT: C6/C7 residency > 5%, measurable iteration variance
```

#### Phase 2: Performance Mode (Restricted)

```bash
# 1. Runtime Disable C-states
./scripts/debug/cstate_control.sh restrict

# 2. Verify Residency
# EXPECT: C1 ~100%, C6/C7 = 0%
# RESULT: Iteration variance drops by 50-80%, throughput increases 5-10%
```

---

### Boost State Disabled

**Symptom:** CPU frequency stuck at base clock (e.g., 2.4GHz) and never boosts to turbo.

**Description:** Verify CPU boost/turbo is enabled for maximum clock speeds

**Command:** `cat /sys/devices/system/cpu/cpufreq/boost`

**Expect:** ✓ Value = 1 (boost enabled) | ✗ Value = 0 (boost disabled)

**Issue:** CPU boost disabled in BIOS or via OS cpufreq driver, limiting cores to base frequency. Modern CPUs rely heavily on boost - EPYC 9004 base is ~2.4GHz but boosts to 3.7GHz+, representing a 50%+ frequency increase. Without boost, single-threaded performance is cut nearly in half.

**Impact:** 30-50% performance loss in single-threaded and lightly-threaded workloads. Training initialization and data preprocessing bottlenecks. Reduced peak performance for low-parallel workloads. Inference latency increased by 40-60%. **Severity: High** - massive performance loss for non-fully-parallel workloads.

**Fix:**

1. Enable in BIOS: Look for "Core Performance Boost" or "Turbo Mode"
2. Enable via OS: `echo 1 > /sys/devices/system/cpu/cpufreq/boost`
3. Verify frequency under load: `watch -n1 "grep MHz /proc/cpuinfo"`
4. For persistent OS setting, add to `/etc/rc.local` or systemd service
5. Check BIOS power limits (TDP) not artificially capping boost

---

### CPU Governor Latency

**Symptom:** Slow ramp-up time for bursty workloads.

**Description:** Check CPU frequency governor for performance optimization

**Command:** `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor`

**Expect:** ✓ Governor set to performance/userspace | ⚠ Using schedutil - acceptable | ✗ Power-saving mode (ondemand/powersave) active

**Issue:** Governor set to `powersave` or `ondemand` introduces frequency scaling latency. When workload suddenly increases, the governor must detect the load change and ramp up frequency, introducing 10-100ms delay. During this ramp-up period, performance is degraded as cores run below target frequency.

**Impact:** Slow response time for bursty inference requests. Training iteration variability during data loading spikes. Batch processing suffers from slow start. P99 latency increases by 50-200ms. **Severity: Medium** - affects latency-sensitive and bursty workloads more than sustained compute.

**Fix:**

1. Set to performance governor: `sudo cpupower frequency-set -g performance`
2. Verify all CPUs: `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor`
3. Make persistent: Add to `/etc/rc.local` or create systemd service
4. Alternative: Use `userspace` governor with fixed frequency
5. Monitor frequency: `watch -n1 "grep MHz /proc/cpuinfo"`

---

### OS Jitter (NUMA Balancing)

**Symptom:** Performance fluctuates during long runs.

**Description:** Check if automatic NUMA memory balancing is disabled

**Command:** `cat /proc/sys/kernel/numa_balancing`

**Expect:** ✓ NUMA balancing disabled (0) | ⚠ NUMA balancing enabled (1) - verify workload compatibility

**Issue:** Kernel automatic NUMA balancing actively migrates memory pages between NUMA nodes to optimize locality. While beneficial for some workloads, it introduces unpredictable page migration overhead during execution. Each migration pauses application threads, scans page access patterns, and copies memory across NUMA interconnect. For AI/HPC workloads with static memory patterns, this creates jitter without benefit.

**Impact:** Performance variability of 5-15% iteration-to-iteration. Training progress becomes unpredictable. Memory bandwidth consumed by unnecessary page migrations. Occasional latency spikes during migration events. **Severity: Medium** - creates consistency issues rather than average performance loss.

**Fix:**

1. Disable NUMA balancing: `echo 0 | sudo tee /proc/sys/kernel/numa_balancing`
2. Make persistent: Add `kernel.numa_balancing=0` to `/etc/sysctl.conf`
3. Apply immediately: `sudo sysctl -p`
4. Verify: `cat /proc/sys/kernel/numa_balancing` should return 0
5. For NUMA-aware apps, use explicit `numactl` binding instead

---

### Transparent Huge Pages (THP)

**Symptom:** High sys/kernel CPU time or lower than expected memory bandwidth.

**Description:** Verify Transparent Huge Pages configuration for workload

**Command:** `cat /sys/kernel/mm/transparent_hugepage/enabled`

**Expect:** ✓ THP set to madvise or never (for most AI workloads) | ⚠ THP set to always - may cause issues

**Issue:** THP set to `always` causes kernel to aggressively create 2MB pages by compacting memory. While 2MB pages improve TLB efficiency, aggressive compaction introduces unpredictable latency spikes as the kernel pauses applications to defragment and coalesce memory. For large memory allocations (training), this creates excessive compaction overhead. `madvise` mode provides huge pages only when explicitly requested by applications.

**Impact:** Kernel CPU time spikes consuming 10-30% during memory allocation. Latency spikes of 100-500ms during compaction. Reduced effective memory bandwidth. Training initialization slowdown. **Severity: Medium** - primarily affects memory allocation patterns and system responsiveness.

**Fix:**

1. Set to madvise mode: `echo madvise | sudo tee /sys/kernel/mm/transparent_hugepage/enabled`
2. Disable defrag: `echo madvise | sudo tee /sys/kernel/mm/transparent_hugepage/defrag`
3. Make persistent: Add to `/etc/rc.local` or systemd service
4. For databases, consider `never` mode
5. Verify: `cat /sys/kernel/mm/transparent_hugepage/enabled` should show `[madvise]`

---

### SMT Status Mismatch

**Symptom:** Lower total throughput (SMT Off) or high latency variance (SMT On).

**Description:** Validate Simultaneous Multithreading matches workload requirements

**Command:** `lscpu`

**Expect:** ✓ Thread(s) per core = 2 for throughput workloads | ✓ Thread(s) per core = 1 for latency-critical workloads

**Issue:** SMT (Simultaneous Multithreading / Hyper-Threading) allows two threads per physical core, sharing execution resources. When enabled, total thread count doubles but individual thread performance may degrade by 10-30% due to resource contention. Throughput workloads (batch training, parallel inference) benefit from higher thread count. Latency-critical workloads (real-time inference, HPC simulations) suffer from performance variability when cores share resources.

**Impact:** SMT OFF: 20-40% throughput loss for parallel workloads. SMT ON: 15-25% latency variability, reduced per-thread performance. Mismatch creates suboptimal resource utilization. **Severity: Medium** - workload-dependent impact.

**Fix:**

1. Determine workload preference (throughput → SMT ON, latency → SMT OFF)
2. Disable SMT: `echo off | sudo tee /sys/devices/system/cpu/smt/control`
3. Enable SMT: `echo on | sudo tee /sys/devices/system/cpu/smt/control`
4. BIOS setting (persistent): Look for "SMT" or "Logical Processors"
5. Verify with `lscpu | grep "Thread(s) per core"`
6. Adjust application thread count accordingly

---

### Sysbench CPU Performance

**Symptom:** Events per second significantly below baseline for CPU model.

**Description:** Benchmark CPU compute performance against baseline

**Command:** `sysbench cpu run`

**Expect:** ✓ Performance ≥ 95% of baseline | ✗ Performance <90% of baseline - check throttling

**Issue:** CPU performance significantly below expected baseline due to thermal throttling, background process interference, power limits, or incorrect frequency settings. Baseline should be established on known-good system for comparison.

**Impact:** 10-30% performance loss impacts all compute workloads. Training times extended proportionally. Benchmark variability makes capacity planning unreliable. **Severity: High** - indicates systemic performance problem.

**Fix:**

1. Isolate benchmark: `taskset -c 0-N sysbench cpu run` (dedicate cores)
2. Check thermal state: `sensors` or `ipmitool sdr` for temperature
3. Verify CPU frequency: `watch -n1 "grep MHz /proc/cpuinfo"`
4. Kill interfering processes: `top` and identify high-CPU processes
5. Check power limits aren't capping performance
6. Establish baseline on known-good hardware for comparison

---

### Thermal Throttling

**Symptom:** Performance drops significantly after a few minutes.

**Description:** Stress test CPU for thermal and stability issues

**Command:** `sensors` or `ipmitool sdr`

**Expect:** ✓ Zero failures, temp <85°C | ✗ Test failures or thermal throttling detected

**Issue:** CPU temperature exceeding 85-95°C triggers PROCHOT (Processor Hot) thermal throttling. Causes include inadequate cooling (fan failure, blocked airflow, poor heatsink contact), excessive ambient temperature, or insufficient thermal paste. Sustained high temperatures reduce component lifespan and trigger frequency scaling to protect hardware.

**Impact:** Performance drops by 30-60% when throttling activates. Unpredictable performance degradation during sustained workloads. Hardware lifespan reduced by sustained high temps. System may emergency shutdown at critical temp (~105°C). **Severity: Critical** - hardware protection mechanism indicating cooling failure.

**Fix:**

1. Check temperatures: `sensors` or `ipmitool sdr` to identify hot components
2. Verify fan operation: Check fan speeds and listen for abnormal noise
3. Inspect airflow: Ensure intake/exhaust not blocked, check dust filters
4. Check heatsink seating: Reseat if loose, reapply thermal paste if dried
5. Adjust fan curves: `ipmitool` to increase fan speeds
6. Verify ambient temperature within spec (<35°C inlet)
7. For persistent issues, upgrade cooling solution

---

### Machine Check Exceptions (MCE)

**Symptom:** System crash or "Hardware Error" in dmesg.

**Description:** Scan kernel logs for Machine Check Exceptions and hardware errors

**Command:** `dmesg | grep -iE 'Hardware Error|Machine Check: [0-9]+ Bank|MCA'`

**Expect:** ✓ Empty or just MCE decoder init | ✗ [Hardware Error] with CPU/bank details - investigate hardware

**Issue:** Machine Check Exceptions indicate hardware-level errors detected by the CPU: memory ECC errors, cache parity errors, bus/interconnect errors, or CPU internal errors. These are serious hardware faults that can cause data corruption, system instability, or crashes. Common causes include failing memory DIMMs, CPU degradation, overclocking instability, or power delivery issues.

**Impact:** System crashes and unexpected reboots. Data corruption risking model checkpoint integrity. Unpredictable application failures. Training jobs aborted. **Severity: Critical** - indicates hardware failure requiring immediate attention.

**Fix:**

1. Check MCE logs: `dmesg | grep -i MCE` and `mcelog` for detailed error info
2. Identify failing component from MCE bank information
3. For memory errors: Run `memtest86+` to identify failing DIMM, replace if needed
4. For CPU errors: Check for overclocking, verify power delivery, consider RMA
5. For cache errors: Disable affected cache in BIOS if possible, or RMA CPU
6. Monitor with `mcelog --daemon` for ongoing error tracking
7. Replace failing hardware - MCEs indicate imminent component failure

---

### AI Instruction Sets

**Symptom:** Low AI inference performance (e.g. ResNet-50 <100 images/sec).

**Description:** Verify CPU supports required AI instruction sets (AVX-512, VNNI)

**Command:** `lscpu | grep -E "avx512|vnni|bf16"`

**Expect:** ✓ AVX-512, VNNI present | ✗ Missing AI extensions

**Issue:** CPU lacks modern AI-optimized instruction sets. AVX-512 provides 512-bit SIMD operations (8x FP64 or 16x FP32 per instruction), VNNI (Vector Neural Network Instructions) accelerates INT8 inference, and BF16 improves mixed-precision training. Without these extensions, AI frameworks fall back to slower scalar or AVX2 operations, dramatically reducing performance.

**Impact:** 3-5x slower AI inference without VNNI/AVX-512. Training performance reduced by 40-60% without modern SIMD. Frameworks may not support older CPUs for optimized operations. **Severity: High** - fundamental capability gap for AI workloads.

**Fix:**

1. Verify CPU model supports required extensions: Check Intel/AMD specifications
2. Enable in BIOS if disabled: Look for "AVX-512" or "Advanced Vector Extensions"
3. Update BIOS firmware to latest version (may enable new features)
4. For permanent limitation, upgrade to newer CPU generation:
   - Intel: Cascade Lake+ for VNNI, Sapphire Rapids for AMX
   - AMD: Zen 4+ for AVX-512, Zen 3+ for competitive AI performance
5. Use CPU-optimized AI frameworks: oneDNN, OpenVINO, ZenDNN

---

### ZenDNN Library

**Symptom:** TensorFlow/PyTorch runs slowly on CPU.

**Description:** Check if AMD-optimized ZenDNN library is being used

**Command:** Check TensorFlow build info for ZenDNN optimizations

**Expect:** ✓ ZenDNN optimized library found | ⚠ Using standard TensorFlow - acceptable but slower | ✗ Library import error - check installation

**Issue:** Standard TensorFlow/PyTorch build used instead of AMD-optimized build with ZenDNN. ZenDNN provides optimized primitives for AMD CPUs, leveraging AVX-512, VNNI, and AMD-specific performance tuning. Without ZenDNN, frameworks use generic x86 operations that don't exploit AMD architecture features.

**Impact:** 2-4x slower AI training and inference on AMD CPUs. Missing performance optimizations for matrix ops, convolutions, and pooling. Unable to leverage full CPU compute capability. **Severity: High** - fundamental performance loss on AMD platforms.

**Fix:**

1. Install AMD-optimized TensorFlow: `pip install tensorflow-zendnn`
2. For PyTorch: Install from AMD repository with ZenDNN support
3. Enable ZenDNN at runtime: Set `TF_ENABLE_ZENDNN_OPTS=1` environment variable
4. Verify optimization: Check logs for "ZenDNN" messages during model load
5. For production, use AMD Docker containers with pre-optimized frameworks
6. Benchmark before/after to measure improvement

---

### PCIe Relaxed Ordering

**Symptom:** NIC throughput plateau below line rate (e.g., 160Gbps on 200Gbps link).

**Description:** Verify PCIe Relaxed Ordering is enabled for performance

**Command:** `lspci -vv | grep "RlxdOrd+"`

**Expect:** ✓ Relaxed ordering enabled (RlxdOrd+) | ✗ Relaxed ordering disabled (RlxdOrd-) - enable for performance

**Issue:** PCIe Strict Ordering forces CPU to acknowledge every write transaction in order, saturating the interconnect with acknowledgment traffic. Relaxed Ordering allows out-of-order completion, dramatically improving throughput by enabling pipelining and reducing round-trip latency penalties. Critical for high-bandwidth NICs (200Gbps) and NVMe storage.

**Impact:** 20-40% throughput reduction on high-speed NICs. Network bandwidth plateaus at 120-160Gbps instead of 200Gbps. Increased latency for PCIe transactions. NVMe storage IOPS reduced. **Severity: High** - significant I/O performance loss.

**Fix:**

1. Check current status: `lspci -vv -s <device> | grep -i relax`
2. Enable in NIC firmware: `ethtool -set-priv-flags <interface> relaxed-ordering on`
3. Enable in BIOS: Look for "PCIe Relaxed Ordering" under Advanced/PCIe settings
4. For Mellanox NICs: Use `mlxconfig` to set `PCI_WR_ORDERING=per_mkey`
5. Verify after reboot: Confirm `RlxdOrd+` in lspci output
6. Test bandwidth improvement with `iperf3` or `fio`

---

### IOMMU Status

**Symptom:** High CPU usage (softirq) during network/disk I/O; lower bandwidth.

**Description:** Check IOMMU mode is set to passthrough for performance

**Command:** `dmesg | grep -i iommu`

**Expect:** ✓ IOMMU in passthrough or lazy mode | ✗ Strict translation mode - impacts I/O performance

**Issue:** Strict IOMMU translation mode adds address translation overhead to every DMA transaction. The IOMMU (Input-Output Memory Management Unit) translates device addresses to physical memory, providing isolation but consuming CPU cycles. Passthrough mode bypasses translation for trusted devices, eliminating overhead while sacrificing isolation benefits.

**Impact:** 10-25% I/O throughput reduction. Increased CPU soft interrupt time (softirq) consuming cores. Higher latency for network and storage operations. Reduced effective bandwidth. **Severity: Medium-High** - affects I/O-intensive workloads significantly.

**Fix:**

1. Check current mode: `dmesg | grep -i iommu` (look for "passthrough" or "strict")
2. Enable passthrough: Add `iommu=pt` to kernel boot parameters in `/etc/default/grub`
3. Update GRUB: `sudo update-grub` (Debian/Ubuntu) or `grub2-mkconfig` (RHEL/CentOS)
4. Reboot system to apply changes
5. Verify after reboot: `dmesg | grep -i "iommu.*passthrough"`
6. Measure improvement: Test I/O bandwidth with `fio` or network throughput
7. Note: Passthrough reduces isolation - acceptable for trusted hardware in controlled environments

---

### L3 Cache NUMA (ACPI SRAT)

**Symptom:** Higher than expected cache latency or poor scaling in memory-bound HPC apps.

**Description:** Verify L3 cache is correctly exposed as NUMA nodes

**Command:** `dmesg | grep -i "ACPI: SRAT: Node"`

**Expect:** ✓ L3 cache properly enumerated per CCD | ✗ L3 cache NUMA topology incorrect

**Issue:** BIOS/ACPI tables incorrectly reporting L3 cache NUMA topology. On EPYC CPUs, each CCD (Core Complex Die) has dedicated L3 cache (32-96MB). Correct NUMA mapping ensures threads access local L3 first. Incorrect mapping causes cross-CCD L3 access, adding 40-60ns latency for what should be local cache hits.

**Impact:** 15-30% performance loss in cache-sensitive HPC workloads. Increased memory bandwidth consumption from L3 misses. Poor scaling on multi-CCD systems. NUMA-aware applications confused by incorrect topology. **Severity: Medium-High** - affects memory-bound HPC and scientific computing.

**Fix:**

1. Check SRAT table: `dmesg | grep -i "SRAT: Node"` to see cache proximity domains
2. Verify L3 topology: `lstopo` or `hwloc-info` to visualize cache hierarchy
3. Update BIOS to latest version (often fixes ACPI table bugs)
4. Check BIOS NPS setting: NPS4 exposes correct L3 topology, NPS1 may aggregate
5. For kernel issues: Update to latest kernel (5.15+ has better EPYC support)
6. Verify with `numactl --hardware` showing correct distances between nodes
7. If persistent, contact vendor for BIOS fix or ACPI override

---

### Hardware Prefetcher Configuration

**Symptom:** Unexpected performance regression in random-access heavy workloads (e.g. GraphDBs) or specific sparse AI updates.

**Description:** Check hardware prefetcher configuration matches workload

**Command:** `rdmsr -a 0xC0011022` (Verify specific bits per Processor Programming Reference)

**Expect:** ✓ Prefetchers configured for workload pattern | ⚠ Default settings - may not be optimal

**Issue:** Hardware prefetchers aggressively predict and preload memory patterns. For sequential access (training), prefetchers provide massive benefit. For random access (graph traversal, sparse updates), prefetchers pollute cache with incorrect predictions, evicting useful data. Modern CPUs have multiple prefetchers (L1D, L2, L3) that can be independently enabled/disabled.

**Impact:** 10-40% performance loss in random-access workloads from cache pollution. Wasted memory bandwidth from incorrect prefetches. For sequential workloads, disabling prefetchers causes opposite problem (30-50% loss). **Severity: Medium** - workload-specific impact.

**Fix:**

1. Identify workload pattern: Sequential (training) benefits from prefetch, random (graphs) may not
2. Read current settings: `rdmsr -a 0xC0011022` (AMD) or check via BIOS
3. For random-access workloads, consider disabling aggressive prefetchers in BIOS
4. Settings usually in BIOS: Advanced → AMD CBS → NBIO → Prefetchers
5. Test impact: Benchmark with prefetchers on/off to measure actual change
6. For fine control, use MSR writes: `wrmsr 0xC0011022 <value>` (requires careful study of PPR)
7. Most workloads benefit from default settings - only tune if measured problem

---

### Configurable TDP (cTDP) Cap

**Symptom:** CPU frequency throttles under heavy load despite low thermals; benchmark scores plateau.

**Description:** Verify CPU power limit allows maximum performance (handles both BIOS-controlled and HWMON cases).

**Command:**

```bash
# Primary check - turbostat MSR (works universally)
sudo turbostat --Summary --show PKG_LIM -n 1

# Secondary - HWMON power cap detection
find /sys/class/hwmon -name "power1_cap*" -exec echo "Found: {} -> $(cat {}) µW" \; 2>/dev/null
```

**Expect:** ✓ 280-400W/socket via turbostat OR no restrictive power1_cap | ✗ <250W under load or artificial cap

**Issue:** BIOS cTDP or HWMON power1_cap can limit EPYC below maximum (e.g., 280W vs 400W capable). **1400W caps typically = GPU domain**, not CPU. turbostat MSR shows true CPU limit; HWMON may show system/GPU.

**Impact:** 10-25% frequency loss → NCCL sync/CPU→HBM3 staging slows. **Severity: Medium** - only problematic if power < spec under load.

**Accurate Status Check:**

```bash
# 1. CPU max power capability (definitive)
sudo turbostat --Summary --show PKG_LIM -n 1 | grep -i watt

# ✓ 280W+ per socket = healthy
# 2. HWMON cap context (1400W = GPU/system typical)
POWER_CAP=$(find /sys/class/hwmon -name "power1_cap*" | head -1 | xargs cat 2>/dev/null)
[ -n "$POWER_CAP" ] && echo "Runtime cap: $(echo "scale=0; $POWER_CAP/1000000" | bc)W (likely GPU)" || echo "No runtime CPU cap = BIOS controlled"

# 3. Load test validation
sudo turbostat --show PkgWatt,Bzy_MHz --interval 3 | tee ctDP_test.log | grep -E "350|3.[5-9]"
```

**Fix Workflow (Only If Needed):**

No action if `turbostat: PKG_LIM ≥280W` AND `PkgWatt` hits limit under load.

Fix only if power <250W under sysbench/training:

- **BIOS:** Advanced → AMD CBS → NBIO Common → cTDP → Maximum
- **Runtime cap too low (rare):** `echo 400000000 | sudo tee /sys/class/hwmon/hwmon*/power1_cap`

**Decision Matrix:**

| turbostat PKG_LIM | Load PkgWatt | HWMON power1_cap | Status          | Action           |
| :---------------- | :----------- | :--------------- | :-------------- | :--------------- |
| 280-400W          | Hits limit   | 1400W (GPU)      | ✅ Optimal      | None             |
| <250W             | Throttles    | N/A              | ⚠️ BIOS limited | BIOS cTDP=Max    |
| 280W              | <200W load   | <1000W           | ❌ Capped       | Runtime/BIOS fix |

---

## References

1. **AMD Instinct System Optimization Guide (MI300X):**
   [https://instinct.docs.amd.com/projects/amdgpu-docs/en/latest/system-optimization/mi300x.html](https://instinct.docs.amd.com/projects/amdgpu-docs/en/latest/system-optimization/mi300x.html)
   _Primary reference for BIOS settings, system topology, and performance tuning._

2. **AMD EPYC 9004 Series Tuning Guide for AI/ML:**
   [https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58205-epyc-9004-tg-aiml.pdf](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58205-epyc-9004-tg-aiml.pdf)
   _Deep dive into Zen 4 architecture, NUMA tuning, and AI software stacks (ZenDNN)._

3. **ROCm Documentation Portal:**
   [https://rocm.docs.amd.com/en/latest/](https://rocm.docs.amd.com/en/latest/)
   _Comprehensive guide for the ROCm software stack, drivers, and libraries._

4. **HPC Tuning Guide for AMD EPYC:**
   [https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/high-performance-computing-tuning-guide-amd-epyc9004-series-processors.pdf](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/high-performance-computing-tuning-guide-amd-epyc9004-series-processors.pdf)
   _Focuses on MPI, memory bandwidth, and process pinning strategies._

5. **AMD EPYC 9005 Series HPC Tuning Guide:**
   [https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58479_amd-epyc-9005-tg-hpc.pdf](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58479_amd-epyc-9005-tg-hpc.pdf)
   _Latest optimization guide for "Turin" processors, covering SMT settings and power profiles._
