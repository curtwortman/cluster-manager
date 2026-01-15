# CPU Diagnostics & Performance Guide (CPU_DEBUG)

## Overview

This guide details the diagnostic checks and performance validations used in `healthcheck_cpu.yaml` and manual tuning workflows. It strictly focuses on **dual-socket AMD EPYC** hosts in High Performance Computing (HPC) and AI environments, ensuring the host system is tuned to support maximum throughput for attached accelerators (GPUs/NICs).

For both NVIDIA and AMD Instinct GPU servers, CPU and host-OS tuning must ensure predictable CPU frequency, clean NUMA locality to GPUs, and low-jitter I/O handling.

## Diagnostic Checks

| # | Check | Category | Command | Pass/Warn/Fail Criteria |
|---|---|---|---|---|
| 1 | [Dependencies](#dependencies-software-stack) | Software Stack | `gcc --version`; `sysbench --version` | PASS: Tools Installed<br>FAIL: Command not found |
| 2 | [CPU Governor](#cpu-governor-latency) | Power Management | `cpupower frequency-info` | PASS: performance/userspace<br>WARN: schedutil<br>FAIL: ondemand/powersave |
| 3 | [Boost State](#boost-state-disabled) | Power Management | `cat /sys/devices/system/cpu/cpufreq/boost` | PASS: 1 (Enabled)<br>FAIL: 0 (Disabled) |
| 4 | [NUMA Balancing](#os-jitter-numa-balancing) | OS Scheduler | `cat /proc/sys/kernel/numa_balancing` | PASS: 0 (Disabled)<br>WARN: 1 (Enabled - check workload)<br>FAIL: N/A |
| 5 | [Transparent Huge Pages](#transparent-huge-pages-thp) | Memory Management | `cat /sys/kernel/mm/transparent_hugepage/enabled` | PASS: [always] (AI) or [madvise]<br>WARN: [never]<br>FAIL: N/A |
| 6 | [SMT Status](#smt-status-mismatch) | CPU Topology | `lscpu \| grep Thread` | PASS: 2 (AI/Throughput) or 1 (Latency)<br>FAIL: Mismatch with policy |
| 7 | [Memory Channels](#memory-bandwidth-issues) | Hardware Config | `dmidecode -t 17 \| grep "Configured Memory Speed" \| wc -l` | PASS: Matches CPU Cap (e.g. 12/24)<br>FAIL: Mismatch (e.g. 10/24) |
| 8 | [DDR Speed](#memory-bandwidth-issues) | Hardware Config | `dmidecode -t 17 \| grep -E "Speed|Configured"` | PASS: Configured == Max Cap (e.g. 4800)<br>FAIL: < Max Cap (e.g. 3600) |
| 9 | [NUMA Topology](#numa-node-mismatch-nps) | Hardware Config | `numactl --hardware` | PASS: Node count == BIOS NPS (e.g. 1, 4)<br>FAIL: Mismatch |
| 10 | [Sysbench CPU](#sysbench-cpu-performance) | Compute Performance | `sysbench cpu --cpu-max-prime=20000 run` | PASS: Events/s > 95% Baseline<br>FAIL: Events/s < 90% Baseline |
| 11 | [STREAM Bandwidth](#memory-bandwidth-issues) | Memory Bandwidth | `./stream` (pinned per NUMA) | PASS: > 80% Theoretical Peak<br>WARN: 70-80%<br>FAIL: < 70% |
| 12 | [Stress Test](#thermal-throttling) | System Stability | `stress-ng --cpu 0 --timeout 300` | PASS: 0 Failures, <85°C<br>FAIL: Failures or Throttling |
| 13 | [PCIe Locality](#pcienuma-misalignment) | I/O Topology | `cat /sys/bus/pci/devices/*/numa_node` | PASS: Local NUMA node aligned<br>FAIL: Remote node (-1 or mismatch) |
| 14 | [Error Logs](#machine-check-exceptions-mce) | Reliability | `dmesg \| grep -i "MCE\|hardware error"` | PASS: Empty output<br>FAIL: MCE/Hardware Errors found |
| 15 | [Core C-States](#frequency-jitter-power-management) | Latency | `cpupower idle-info` | PASS: Deep C-states disabled<br>WARN: C2 enabled<br>FAIL: C6 enabled |
| 16 | [AI Instruct Sets](#ai-instruction-sets-avx-512vnni) | Hardware Config | `lscpu \| grep -E "avx512|vnni|bf16"` | PASS: All flags present<br>FAIL: Missing flags (BIOS/Hypervisor) |
| 17 | [ZenDNN Library](#zendnn-library) | AI Software | `python3 -c "..." 2>/dev/null \| grep zendnn` | PASS: ZenDNN found<br>WARN: Standard TensorFlow<br>FAIL: Import Error |
| 18 | [PCIe Relaxed Ordering](#pcie-relaxed-ordering) | I/O Config | `lspci -vv \| grep DevCtl \| grep "RlxdOrd+"` | PASS: Enabled (RlxdOrd+)<br>FAIL: Disabled (RlxdOrd-) |
| 19 | [IOMMU Status](#iommu-status) | I/O Config | `dmesg \| grep -i iommu` | PASS: Passthrough/Lazy<br>FAIL: Strict Translation (slow I/O) |
| 20 | [L3 Cache NUMA (ACPI)](#l3-cache-numa-acpi-srat) | BIOS/ACPI | `dmesg \| grep -i "ACPI: SRAT: Node"` | PASS: L3 Cache exposed as NUMA nodes (if NPS > 1)<br>FAIL: Flat topology when NPS4 expected |
| 21 | [Hardware Prefetcher](#hardware-prefetcher-configuration) | CPU Config | `rdmsr -a 0xC0011022` (requires msr-tools) | PASS: Check against workload guide (typically Enabled)<br>FAIL: Mismatch |
| 22 | [Configurable TDP (cTDP)](#configurable-tdp-ctdp-cap) | Power Mgmt | `cat /sys/class/powercap/intel-rapl/intel-rapl:0/constraint_0_power_limit_uw` | PASS: Matches Max cTDP (e.g. 400000000)<br>FAIL: Capped at default/lower TDP |

---

## Insights & Best Practices

Optimizing CPU performance for AI workloads involves minimizing jitter, maximizing memory bandwidth, and leveraging specific AI instruction sets (AVX-512, VNNI).

### Methodology
Debug from the BIOS/Hardware level up to the Application level. For AI inference on CPU, ensuring **ZenDNN** integration and **AVX-512** support is as critical as memory bandwidth.

### Key Insights & Best Practices by Phase

#### Phase 1: Hardware & Topology Diagnostics
*   **Insight:** "Populated" does not mean "Optimized". Memory DIMMs must be populated in the correct balanced configuration (1 DIMM per channel, 2 DIMMs per channel) to achieve full bandwidth.
*   **Best Practice:** Run `lscpu -e` to confirm SMT status. Verify **AVX-512** and **VNNI** flags are present, as these drive the primary speedups for CPU-based inference.

#### Phase 2: BIOS Tuning (Core, Power, NUMA)
*   **Insight:** OS tuning cannot fix suboptimal firmware. Aggressive power-saving (C-states, APBDIS=0) introduces frequency jitter that kills tail latency.
*   **Best Practice:**
    *   **Power:** Set system profile to "Performance" or "HPC". Limit C-states to C0/C1. **Disable Data Fabric (DF) C-States**.
    *   **P-States:** Enable fixed P0 (max performance). Set **APBDIS=1** (or enable BIOS **Deterministic Performance** mode) to disable automatic P-state downshifts.
    *   **Determinism:** For MI300X clusters, set **Determinism Slider = Power Determinism** to ensure consistent power delivery across all nodes.
    *   **NUMA (NPS):** Use **NPS1** (flat) for simple AI frameworks, or **NPS2/4** for HPC/InfiniBand locality. Sync FCLK 1:1 with MEMCLK.
    *   **Architecture:** Disable `MemoryInterleaving` (Socket/Die) for NUMA-aware OSes. Disable **PCIe ASPM** globally.
    *   **EPYC 9005 (Turin) Specifics:**
        *   **SMT:** Disable SMT for strict HPC/Latency-sensitive benchmarks (unlike 9004 where On is common for AI).
        *   **NPS:** **NPS4** is highly recommended for maximum bandwidth/lowest latency on 9005.
        *   **Power:** Ensure **cTDP** is set to Maximum (e.g., 400W/500W) manually if not default.

#### Phase 3: OS-Level Tuning (Linux)
*   **Insight:** The Linux kernel loves to move processes to "balance" load (`numa_balancing`), destroying cache locality for pinned jobs.
*   **Best Practice:**
    *   **Scheduler:** Disable automatic NUMA balancing (`kernel.numa_balancing=0`). Use an enterprise kernel (SLES/RHEL/HWE).
    *   **Isolation:** Boot with `isolcpus`, `nohz_full`, `rcu_nocbs` to reserve cores for housekeeping vs. workload.
    *   **Binding:** Use `numactl --cpunodebind --membind` to lock MPI ranks/AI workers to the same NUMA node as their target NIC/GPU.
    *   **Huge Pages:** Configure `transparent_hugepage=always` for modern AI workloads on EPYC 9004 (SLES15 SP2+), or static huge pages (`vm.nr_hugepages`) for strict determinism.
    *   **Kernel Optimizations:**
        *   **Mandatory:** `iommu=pt` (Passthrough), `pcie_aspm=off`.
        *   **Performance:** `init_on_alloc=0`, `vm.dirty_ratio=40`.

#### Phase 4: I/O, Network & Validation
*   **Insight:** A misaligned interrupt can force data to traverse the inter-socket interconnect (xGMI/QPI), doubling latency. PCIe Relaxed Ordering allows NICs to write optimally to memory, bypassing strict ordering checks.
*   **Best Practice:**
    *   **Interrupts:** Disable `irqbalance`. Manually bind NIC/Storage interrupts (`/proc/irq/*/smp_affinity`) to cores on the **device-local NUMA node**.
    *   **PCIe Optimization:** Ensure **Relaxed Ordering (RO)** is enabled on NICs. Increase NIC ring buffers (`ethtool -G`) to max to absorb bursts.
    *   **Validation:** Run `stream` *per NUMA node*. Asymmetric results indicate physical cabling/DIMM errors or bad BIOS interleaving.

---

## Detailed Troubleshooting

### Dependencies (Software Stack)

#### Symptom:
`sysbench: command not found` or missing libraries.

#### Command:
`which sysbench stress-ng`

#### Issue:
Required benchmarking tools are missing, preventing validation.

#### Fix:
Install required packages: `apt-get install sysbench stress-ng build-essential`.

---

### Memory Bandwidth Issues

#### Symptom:
STREAM benchmark results are 50% of expected values.

#### Command:
`dmidecode -t 17`

#### Issue:
1.  **Unbalanced Population:** Not all memory channels are populated. EPYC 9004 requires 12 channels for peak bandwidth.
2.  **Frequency Mismatch:** DIMMs running at 3600 MT/s instead of 4800 MT/s.

#### Fix:
Reseat DIMMs or adjust BIOS memory frequency settings.

---

### PCIe/NUMA Misalignment

#### Symptom:
High latency in GPU-to-NIC or Host-to-Device transfers.

#### Command:
`lspci -vv` and `cat /sys/bus/pci/devices/*/numa_node`

#### Issue:
Card plugged into riser connected to remote socket, or software binding not matching hardware topology.

#### Fix:
Move card to correct slot or update `numactl` binding scripts.

---

### NUMA Node Mismatch (NPS)

#### Symptom:
High remote memory access latency.

#### Command:
`numactl --hardware`

#### Issue:
NPS setting in BIOS does not match workload expectation.
*   **NPS1:** Single domain, simplest, best for general parallel AI.
*   **NPS4:** Four domains, lowest latency if app is strictly NUMA-aware.

#### Fix:
Change NPS setting in BIOS (CBS -> DF -> memory addressing).

---

### Frequency Jitter (Power Management)

#### Symptom:
Variable performance, frame drops in training.

#### Command:
`turbostat` or `cpupower monitor`

#### Issue:
Deep C-states (C2/C6) or P-state transitions active.

#### Fix:
BIOS: Enable "HPC Mode", set **APBDIS=1**.

---

### Boost State Disabled

#### Symptom:
CPU frequency stuck at base clock (e.g., 2.4GHz) and never boosts to turbo.

#### Command:
`cat /sys/devices/system/cpu/cpufreq/boost`

#### Issue:
Core Performance Boost (CPB) disabled in BIOS or OS.

#### Fix:
Enable CPB in BIOS or `echo 1 > /sys/devices/system/cpu/cpufreq/boost`.

---

### CPU Governor Latency

#### Symptom:
Slow ramp-up time for bursty workloads.

#### Command:
`cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor`

#### Issue:
Governor set to `powersave` or `ondemand`.

#### Fix:
`sudo cpupower frequency-set -g performance`

---

### OS Jitter (NUMA Balancing)

#### Symptom:
Performance fluctuates during long runs.

#### Command:
`cat /proc/sys/kernel/numa_balancing`

#### Issue:
Kernel actively migrating pages.

#### Fix:
`echo 0 | sudo tee /proc/sys/kernel/numa_balancing`

---

### Transparent Huge Pages (THP)

#### Symptom:
High sys/kernel CPU time or lower than expected memory bandwidth.

#### Command:
`cat /sys/kernel/mm/transparent_hugepage/enabled`

#### Issue:
THP setting conflicts with application memory patterns (e.g. Databases preferring `never`).

#### Fix:
`echo madvise > /sys/kernel/mm/transparent_hugepage/enabled` (or `always` for HPC).

---

### SMT Status Mismatch

#### Symptom:
Lower total throughput (SMT Off) or high latency variance (SMT On).

#### Command:
`lscpu`

#### Issue:
Simultaneous Multithreading not optimized for workload.

#### Fix:
Toggle SMT in BIOS or Kernel boot param (`mitigations=auto,nosmt`).

---

### Sysbench CPU Performance

#### Symptom:
Events per second significantly below baseline for CPU model.

#### Command:
`sysbench cpu run`

#### Issue:
Thermal throttling or background process interference.

#### Fix:
Isolate benchmark with `taskset` and check cooling.

---

### Thermal Throttling

#### Symptom:
Performance drops significantly after a few minutes.

#### Command:
`sensors` or `ipmitool sdr`

#### Issue:
CPU temp > 85-95°C (PROCHOT).

#### Fix:
Check fan curves (`ipmitool`), heatsink seating, or airflow.

---

### Machine Check Exceptions (MCE)

#### Symptom:
System crash or "Hardware Error" in dmesg.

#### Command:
`dmesg | grep -i MCE`

#### Issue:
Physical hardware failure (Core or DIMM).

#### Fix:
Capture MCE log; replace component identified by bank/address.

---

### AI Instruction Sets (AVX-512/VNNI)

#### Symptom:
Low AI inference performance (e.g. ResNet-50 < 100 images/sec).

#### Command:
`lscpu | grep -E "avx512|vnni|bf16"`

#### Issue:
CPU capabilities hidden by virtualization/container (Docker) or disabled in BIOS.

#### Fix:
Pass CPU flags to container (`--cpu-period` limits or `--cpuset-cpus`). Update BIOS.

---

### ZenDNN Library

#### Symptom:
TensorFlow/PyTorch runs slowly on CPU.

#### Command:
Check TensorFlow build info for ZenDNN optimizations.

#### Issue:
Standard TensorFlow build used instead of AMD-optimized build.

#### Fix:
Install `tensorflow-zendnn` or set `TF_ENABLE_ZENDNN_OPTS=1` if supported.

---

### PCIe Relaxed Ordering

#### Symptom:
NIC throughput plateau below line rate (e.g., 160Gbps on 200Gbps link).

#### Command:
`lspci -vv | grep "RlxdOrd+"`

#### Issue:
PCIe Strict Ordering forces CPU to acknowledge every write, saturating the interconnect.

#### Fix:
Enable Relaxed Ordering in NIC firmware (`ethtool`) or BIOS.

---

### IOMMU Status

#### Symptom:
High CPU usage (softirq) during network/disk I/O; lower bandwidth.

#### Command:
`dmesg | grep -i iommu`

#### Issue:
Strict IOMMU translation adds overhead to every DMA transaction.

#### Fix:
Enable Passthrough mode: add `iommu=pt` to kernel boot parameters.

---

### L3 Cache NUMA (ACPI SRAT)

#### Symptom:
Higher than expected cache latency or poor scaling in memory-bound HPC apps.

#### Command:
`dmesg | grep -i "ACPI: SRAT: Node"`

#### Issue:
ACPI System Resource Affinity Table (SRAT) not correctly mapping L3 caches to NUMA nodes, often due to NPS settings or correct BIOS option "L3 as NUMA" being disabled.

#### Fix:
Enable "ACPI SRAT L3 Cache as NUMA" in BIOS (common on 9005).

---

### Hardware Prefetcher Configuration

#### Symptom:
Unexpected performance regression in random-access heavy workloads (e.g. GraphDBs) or specific sparse AI updates.

#### Command:
`rdmsr -a 0xC0011022` (Verify specific bits per Processor Programming Reference).

#### Issue:
L1/L2 Stream Prefetchers may be too aggressive (polluting cache) or disabled (starving core).

#### Fix:
Toggle "Hardware Prefetcher" or "L1/L2 Stream Prefetcher" in BIOS. Typically ENABLE for AI/HPC, but test DISABLE for specific irregular workloads.

---

### Configurable TDP (cTDP) Cap

#### Symptom:
CPU frequency throttles under heavy load despite low thermals; benchmark scores plateaus.

#### Command:
`cat /sys/class/powercap/intel-rapl/intel-rapl:0/constraint_0_power_limit_uw`

#### Issue:
BIOS defaulting to a lower TDP (e.g. 320W) rather than the processor's maximum capability (e.g. 400W/500W).

#### Fix:
Set cTDP and Package Power Limit (PPL) to Maximum in BIOS. Verify with `powercap-info` or `turbostat`.

---

## References

1.  **AMD Instinct System Optimization Guide (MI300X):**
    [https://instinct.docs.amd.com/projects/amdgpu-docs/en/latest/system-optimization/mi300x.html](https://instinct.docs.amd.com/projects/amdgpu-docs/en/latest/system-optimization/mi300x.html)
    *Primary reference for BIOS settings, system topology, and performance tuning.*

2.  **AMD EPYC 9004 Series Tuning Guide for AI/ML:**
    [https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58205-epyc-9004-tg-aiml.pdf](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58205-epyc-9004-tg-aiml.pdf)
    *Deep dive into Zen 4 architecture, NUMA tuning, and AI software stacks (ZenDNN).*

3.  **ROCm Documentation Portal:**
    [https://rocm.docs.amd.com/en/latest/](https://rocm.docs.amd.com/en/latest/)
    *Comprehensive guide for the ROCm software stack, drivers, and libraries.*

4.  **HPC Tuning Guide for AMD EPYC:**
    [https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/high-performance-computing-tuning-guide-amd-epyc9004-series-processors.pdf](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/high-performance-computing-tuning-guide-amd-epyc9004-series-processors.pdf)
    *Focuses on MPI, memory bandwidth, and process pinning strategies.*

5.  **AMD EPYC 9005 Series HPC Tuning Guide:**
    [https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58479_amd-epyc-9005-tg-hpc.pdf](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58479_amd-epyc-9005-tg-hpc.pdf)
    *Latest optimization guide for "Turin" processors, covering SMT settings and power profiles.*
