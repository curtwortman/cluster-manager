# AMD Instinct GPU Debugging Guide

This guide details the diagnostic checks used in `gpu_debug.yaml` for debugging AMD Instinct GPUs (MI300X, MI250) in a ROCm Linux environment.

## Diagnostic Checks

| #  | Check | Category | Command | Expected Outcome/Measure |
|---|---|---|---|---|
|1|[GPU Enumeration](#gpu-enumeration-hardware-detection)|Hardware Detection|`lspci \| grep -i vga`; `rocminfo`; `amd-smi list`|All GPUs listed with PCI IDs (e.g., 0x02ac MI300X) [1]|
|2|[ROCm Stack Init](#rocm-stack-initialization)|Software Stack|`rocminfo --all`|Complete agent tree, no "unavailable" flags [2]|
|3|[Driver/Firmware Match](#driver--firmware-validation)|Driver Validation|`amd-smi static --driver`; `amd-smi firmware`; `dmesg \| grep amdgpu`|Kernel 6.1+ matches ROCm 6.x; zero load failures [3]|
|4|[Idle Temperature](#idle-temperature)|Thermal Health|`amd-smi metric --temperature`|<50°C across hotspots/junction [1]|
|5|[Clock/Power Baseline](#power-draw--clock-speeds)|Power Management|`amd-smi metric --clock --power`|Stable idle clocks, <50W power [1]|
|6|[HBM Memory Health](#hbm-memory-health)|Memory Subsystem|`amd-smi metric --mem-usage`; `amd-smi bad-pages --pending`|Full HBM3 capacity, zero bad pages [1]|
|7|[PCIe Link Status](#pcie-link-status)|PCIe Connectivity|`amd-smi metric --pcie`; `lspci -vv -s <GPU_PCI>`|Gen5 x16 @32GB/s bidirectional, 0% errors [1]|
|8|Kernel Ring Logs|Kernel Diagnostics|`dmesg -T \| grep -i 'amdgpu.*error\|RAS\|SMU'`|Clean output, no critical faults [1]|
|9|[ECC Counters](#ecc-error-counters)|Memory Reliability|`amd-smi metric --ecc`; `amd-smi bad-pages --retired`|ECC enabled, correctables <1000, zero retired pages [1]|
|10|[Firmware Versions](#driver--firmware-validation)|Firmware Validation|`amd-smi firmware`; debugfs firmware check|Matches latest AMD PSP/SMU releases [1]|
|11|[XGMI Fabric Manager](#xgmi-fabric-status)|Fabric Management|`systemctl status amd-xgmi-fabric`; `amd-smi xgmi --link-status`|XGMI fabric manager active, all links up [1]|
|12|Power Features/Limits|Driver Tuning|`amd-smi static --limit`; `cat /sys/module/amdgpu/parameters/ppfeaturemask`|0xffffffff; power limits visible [1]|
|13|CPU C-States|System Latency|`cpupower idle-info \| grep C1`; `cpupower idle-set -d 2`|Only C-states ≤C1 enabled [4]|
|14|NUMA Balancing|Memory Affinity|`cat /proc/sys/kernel/numa_balancing`; `numactl --hardware`|Value=0 (disabled); correct NUMA topology [4]|
|15|IOMMU Passthrough|Virtualization|`dmesg \| grep IOMMU`; `cat /proc/cmdline \| grep iommu=pt`|Passthrough mode active [4]|
|16|IRQ Affinity|Interrupt Handling|`cat /proc/interrupts \| grep amdgpu`|IRQs balanced across NUMA nodes [4]|
|17|[RVS Mem Stress](#rvs-stress-tests-memory--compute)|Memory Stress|`rvs --test gpu_memstress -j 192 -l 10m`|Zero uncorrectable errors [1]|
|18|[RVS Compute Stress](#rvs-stress-tests-memory--compute)|Compute Validation|`rvs --test gpu_stress_test -d 300`|>60% peak FP16/FP8 GFLOPS [1]|
|19|[PCIe BW Test](#pcie-link-status)|PCIe Performance|`rvs --test pcie_bandwidth -i 10`|>25GB/s read/write sustained [4]|
|20|[XGMI/NVLink Health](#xgmi-fabric-status)|Interconnect Fabric|`amd-smi topology --hops --link-type`; `amd-smi xgmi --metric` (NEW)|All XGMI links max BW, <0.1% errors [1]|
|21|[RCCL Scaling](#rccl-scaling)|Multi-GPU Scaling|`rccl-tests -b 8 -e AllReduce -f 2`|>85% scaling efficiency [1]|
|22|Roofline Profile|Performance Analysis|`rocprof --stats ./hip_app --csv`|>70% Speed-of-Light, intensity >10 [1]|
|23|Memcpy Latency|Data Transfer|Compile/run HIP bandwidth test|H2D/D2H <10μs small transfers [1]|
|24|Pulse Power Test|Power Delivery (NEW)|`rvs --test gpu_power_stress -d 1800`; `amd-smi monitor --power-usage`|Stable 1000W+ pulses, no VRM faults [1]|
|25|GPU Reset Test|Recovery Validation|`echo 1 > /sys/class/drm/card0/device/reset`|Recovery <5 seconds [1]|
|26|Perf Level Lock|Clock Control|`sudo amd-smi set --perf-level HIGH`|Clocks pinned at maximum [1]|
|27|DF Temp Spreads|Thermal Distribution|`amd-smi metric --temperature`|<10°C gradients across memory dies [1]|
|28|Fan Control|Cooling Validation|`sudo amd-smi set --fan 100`; `amd-smi metric --fan`|100% fan speed under load [1]|
|29|RAS/XID Analysis|Error Reporting (NEW)|`sudo amd-smi ras --cper --severity all`; `dmesg \| grep -i 'RAS\|XID'`|Zero critical RAS/XID errors [1]|
|30|Live Monitoring|Real-time Health|`amd-smi monitor --watch 1 --power-usage --temperature --gfx --mem`|24hr stability under load [1]|
|31|DCGM Policy Equiv|Policy Validation (NEW)|Custom script: `watch -n60 'rvs --health; amd-smi metric'`|Zero config drift across fleet [5]|
|32|SMU Metrics|Power Management|`amd-smi static --smu`; sysfs OD tables|Valid overdrive tables populated [1]|
|33|Infinity Fabric|Fabric Latency|`amd-smi topology --hops` (multi-node)|All hops <5ns latency [1]|
|34|DF CXL Check|CXL Protocol|`ras-mc-ctrl --verify` (CXL systems)|Zero DF protocol errors [4]|
|35|Scheduler Latency|CPU-GPU Latency|`perf sched latency`|<50μs average latency [4]|
|36|Page Migration|NUMA Stability|`cat /proc/vmstat \| grep pgmigrate`|Low migration counts under GPU load [4]|
|37|Throttle Events|Power/Thermal|`amd-smi metric --violation`|Zero thermal or power throttling [1]|
|38|XGMI Detailed|GPU-GPU Links|`amd-smi xgmi --link-status --metric`|All XGMI links full rate/error-free [1]|
|39|Firmware Auth|Security|`amd-smi static --ras`|Secure boot/PSP integrity confirmed [1]|
|40|Full RVS Suite|Complete Validation|`rvs --fulltest -d 7200`|All test modules pass [4]|
|41|VRAM Bandwidth|Memory Bandwidth|`amd-smi monitor --vram-usage --pcie`|HBM3 >3TB/s peak utilization [1]|
|42|Compute Unit Util|CU Employment|`amd-smi metric --usage`|>95% CUs active during kernels [1]|
|43|PCIe AER Logs|PCIe Errors|`dmesg \| grep AER`|Zero Advanced Error Reports [4]|
|44|DF Link Status|Die Fabric|`amd-smi static --asic`|All compute/memory dies enumerated [1]|
|45|Power Rail Check|Voltage Stability|`amd-smi metric --voltage`|Stable voltages, no droops [1]|
|46|Module Parameters|Driver Config|`cat /sys/module/amdgpu/parameters/* \| grep -E 'ppfeature\|power_profile'`|Optimal tuning values set [1]|
|47|GPU Topology|Peer-to-Peer|`amd-smi topology --access --weight`|Correct P2P affinities established [1]|
|48|Interrupt Coalescing|Latency Tuning|`cat /sys/class/drm/card0/device/pp_od_clk_voltage`|Low latency interrupt mode active [1]|
|49|Thermal Policy|Thermal Management|`amd-smi static --limit`|Manual/high performance policy active [1]|
|50|Production Burn|Workload Validation|Custom 24hr mixed workload (HIP/RCCL); `amd-smi monitor --watch 1`|Zero faults across full production simulation [1]|


---

## Insights & Best Practices

Debugging AMD Instinct GPUs requires a systematic approach, isolating variables from the physical layer up to the application layer.

### Methodology
The diagnostic process is divided into five distinct phases to verify functionality from the bottom up. **Do not skip phases.** Debugging a performance issue (Phase 5) on a node with firmware mismatches (Phase 1) is inefficient and often misleading.

### Key Insights & Best Practices by Phase

#### Phase 1: Basic Health & Initialization
*   **Insight:** A missing GPU in `lspci` is rarely a software issue; check physical seating and power first.
*   **Best Practice:** Always check `dmesg` for "PSP" or "security" errors if the driver fails to load; secure boot violations often manifest here.

#### Phase 2: Thermal & Power Health
*   **Insight:** High idle power (>100W) often indicates a "zombie" process or an SMU firmware state that requires a cold reset.
*   **Best Practice:** Use `amd-smi monitor` to log thermal trends during workload ramp-up; instantaneous snapshots often miss throttling events.

#### Phase 3: Memory Subsystem (HBM & ECC)
*   **Insight:** HBM memory errors are often temperature-sensitive.
*   **Best Practice:** Regularly audit "Pending" bad pages. These are pages the GPU has identified as failing but can only be mapped out (retired) after a reboot.

#### Phase 4: Fabric & Interconnects (PCIe & XGMI)
*   **Insight:** Application performance drops in multi-GPU training are frequently caused by a single degraded XGMI link forcing traffic over slower PCIe paths.
*   **Best Practice:** Validate PCIe link status *under load* using `rvs`, as links may train at Gen5 x16 at idle but downgrade due to signal noise when stressed.

#### Phase 5: Performance & Stress Testing
*   **Insight:** "Passing" a functional test doesn't guarantee stability. Voltage droop (Vdroop) issues often only appear during rapid power state transitions.
*   **Best Practice:** Run RCCL tests across all pairs to identify specific bad lanes or topology bottlenecks that general bandwidth tests might average out.

---

## Detailed Troubleshooting

### Usage - Running GPU Diagnostics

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

### Phase 1: Basic Health & Initialization

#### GPU Enumeration (Hardware Detection)

#### Command:
```bash
lspci | grep -i vga
rocminfo
amd-smi list
```

#### Symptom:
GPUs are missing from `lspci` or `amd-smi` output. `rocminfo` returns fewer agents than expected.

#### Issue:
Hardware not detected by the OS. This can be caused by physical seating issues, power delivery failures, or PCIe link training failures.

#### Proposed Fix:
1. Check physical installation and power cables.
2. Check `dmesg` for PCIe training errors.
3. Perform a cold reboot of the node.

---

#### ROCm Stack Initialization

#### Command:
```bash
rocminfo --all
```

#### Symptom:
Commands return "HSA_STATUS_ERROR" or agents are marked as "unavailable".

#### Issue:
The ROCm software stack (KFD/ROCr) failed to initialize properly, often due to permission issues (`video`/`render` group) or kernel module mismatches.

#### Proposed Fix:
1. Verify user is in `render` and `video` groups.
2. Reinstall/reload kernel modules (`amdgpu`).
3. Check `dmesg` for "kfd" errors.

---

#### Driver & Firmware Validation

#### Command:
```bash
amd-smi static --driver
amd-smi firmware
dmesg | grep amdgpu
```

#### Symptom:
Driver version does not match the installed ROCm user-space libraries. Firmware versions mismatch between GPUs.

#### Issue:
Inconsistent software state leading to API failures. Mismatched firmware can cause stability issues on the Infinity Fabric.

#### Proposed Fix:
1. Update `amdgpu-dkms` and `rocm-core`.
2. Flash consistent firmware using `amdgpu-firmware` tools.
3. Reboot to load new driver/firmware.

---

### Phase 2: Thermal & Power Health

#### Idle Temperature

#### Command:
```bash
amd-smi metric --temperature
```

#### Symptom:
Idle temperatures significantly >50°C (e.g., 70°C+ without load). HBM or Junction/Hotspot variations.

#### Issue:
Poor thermal paste application, loose heatsink, or blocked airflow. High idle temps reduce thermal headroom for boost clocks.

#### Proposed Fix:
1. Check server fan speeds.
2. Inspect physical cooling solution.
3. Verify ambient inlet temperature.

---

#### Power Draw & Clock Speeds

#### Command:
```bash
amd-smi metric --clock --power
```

#### Symptom:
Power draw stuck at high levels (e.g., >200W) when idle. Clocks stuck at minimum (300MHz) or maximum (Peak) regardless of load ("P-State stuck").

#### Issue:
Power management firmware (SMU) issues or a process "zombie" holding the GPU context.

#### Proposed Fix:
1. Run `amd-smi reset` (if supported).
2. Kill stray processes using the GPU.
3. Cold reboot to reset the SMU.

---

### Phase 3: Memory Subsystem (HBM & ECC)

#### HBM Memory Health

#### Command:
```bash
amd-smi metric --mem-usage
amd-smi bad-pages --pending
```

#### Symptom:
`bad-pages` count is increasing. Pending pages indicate memory rows marked for retirement on next boot.

#### Issue:
Physical degradation of HBM stack cells. Too many bad pages can lead to uncorrectable errors (SBE/DBE) and application crashes.

#### Proposed Fix:
1. If "Pending" pages exist, reboot to retire them.
2. If "Uncorrectable" errors persist, RMA the GPU.

---

#### ECC Error Counters

#### Command:
```bash
amd-smi metric --ecc
amd-smi bad-pages --retired
```

#### Symptom:
Rapidly incrementing Correctable Errors (Single Bit). Any presence of Uncorrectable Errors (Double Bit).

#### Issue:
Signal integrity issues in HBM or excessive cosmetic errors masked by ECC.

#### Proposed Fix:
1. Monitor rate of correctable errors; slow checks are acceptable.
2. Uncorrectable errors usually require hardware replacement.

---

### Phase 4: Fabric & Interconnects (PCIe & XGMI)

#### PCIe Link Status

#### Command:
```bash
amd-smi metric --pcie
lspci -vv -s <GPU_PCI>
```

#### Symptom:
Link width < x16 (e.g., x8, x4). Link speed < 32GT/s (Gen5) or < 16GT/s (Gen4). High replay timer/errors in `lspci`.

#### Issue:
Poor seating in PCIe riser/socket. Signal loss due to riser cabling issues.

#### Proposed Fix:
1. Reseat GPU.
2. Check/Replace PCIe riser cables.

---

#### XGMI Fabric Status

#### Command:
```bash
amd-smi xgmi --link-status
amd-smi topology --hops
```

#### Symptom:
XGMI links reporting "Down" or degraded bandwidth. Broken topology rings.

#### Issue:
Physical XGMI bridge connection failure or fabric manager service issues.

#### Proposed Fix:
1. Verify `amd-xgmi-fabric` service is running.
2. Check XGMI bridge installation.

---

### Phase 5: Performance & Stress Testing

#### RVS Stress Tests (Memory & Compute)

#### Command:
```bash
rvs --test gpu_memstress
rvs --test gpu_stress_test
```

#### Symptom:
Tests fail or crash the node. Performance (GFLOPS/Bandwidth) is significantly below spec.

#### Issue:
Instability under load. Can indicate weak power delivery (VDD Droop) or thermal throttling.

#### Proposed Fix:
1. Check power supply health.
2. Monitor thermals during test.

---

#### RCCL Scaling

#### Command:
```bash
rccl-tests -b 8 -e AllReduce -f 2
```

#### Symptom:
Low bandwidth efficiency (<85% of theoretical peak). High latency outliers.

#### Issue:
Driver scheduling latency, XGMI topology issues, or BIOS NUMA configuration (should be NPS1 for most AI workloads).

#### Proposed Fix:
1. Verify BIOS NPS settings.
2. Check for XGMI link errors affecting ring bandwidth.

---

### References


[1] [ROCm Documentation](https://rocm.docs.amd.com/)
[2] [ROCm GitHub](https://github.com/ROCm/ROCm)
[3] [ROCm-SMI Documentation](https://cgmb-rocm-docs.readthedocs.io/en/latest/)
[4] [AMD Instinct System Acceptance Guide](https://instinct.docs.amd.com/projects/system-acceptance/en/latest/)
