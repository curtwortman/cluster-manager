# AMD Instinct GPU Debugging Guide

This guide details the diagnostic checks used in `gpu_debug.yaml` for debugging AMD Instinct GPUs (MI300X, MI250) in a ROCm Linux environment.

## AMD Instinct GPU Diagnostic Checks

| #  | Title | Category | Command | Expected Outcome/Measure |
|---|---|---|---|---|
|1|GPU Enumeration|Hardware Detection|`lspci \| grep -i vga`; `rocminfo`; `amd-smi list`|All GPUs listed with PCI IDs (e.g., 0x02ac MI300X) [1]|
|2|ROCm Stack Init|Software Stack|`rocminfo --all`|Complete agent tree, no "unavailable" flags [2]|
|3|Driver/Firmware Match|Driver Validation|`amd-smi static --driver`; `amd-smi firmware`; `dmesg \| grep amdgpu`|Kernel 6.1+ matches ROCm 6.x; zero load failures [3]|
|4|Idle Temperature|Thermal Health|`amd-smi metric --temperature`|<50°C across hotspots/junction [1]|
|5|Clock/Power Baseline|Power Management|`amd-smi metric --clock --power`|Stable idle clocks, <50W power [1]|
|6|HBM Memory Health|Memory Subsystem|`amd-smi metric --mem-usage`; `amd-smi bad-pages --pending`|Full HBM3 capacity, zero bad pages [1]|
|7|PCIe Link Status|PCIe Connectivity|`amd-smi metric --pcie`; `lspci -vv -s <GPU_PCI>`|Gen5 x16 @32GB/s bidirectional, 0% errors [1]|
|8|Kernel Ring Logs|Kernel Diagnostics|`dmesg -T \| grep -i 'amdgpu.*error\|RAS\|SMU'`|Clean output, no critical faults [1]|
|9|ECC Counters|Memory Reliability|`amd-smi metric --ecc`; `amd-smi bad-pages --retired`|ECC enabled, correctables <1000, zero retired pages [1]|
|10|Firmware Versions|Firmware Validation|`amd-smi firmware`; debugfs firmware check|Matches latest AMD PSP/SMU releases [1]|
|11|XGMI Fabric Manager|Fabric Management|`systemctl status amd-xgmi-fabric`; `amd-smi xgmi --link-status`|XGMI fabric manager active, all links up [1]|
|12|Power Features/Limits|Driver Tuning|`amd-smi static --limit`; `cat /sys/module/amdgpu/parameters/ppfeaturemask`|0xffffffff; power limits visible [1]|
|13|CPU C-States|System Latency|`cpupower idle-info \| grep C1`; `cpupower idle-set -d 2`|Only C-states ≤C1 enabled [4]|
|14|NUMA Balancing|Memory Affinity|`cat /proc/sys/kernel/numa_balancing`; `numactl --hardware`|Value=0 (disabled); correct NUMA topology [4]|
|15|IOMMU Passthrough|Virtualization|`dmesg \| grep IOMMU`; `cat /proc/cmdline \| grep iommu=pt`|Passthrough mode active [4]|
|16|IRQ Affinity|Interrupt Handling|`cat /proc/interrupts \| grep amdgpu`|IRQs balanced across NUMA nodes [4]|
|17|RVS Mem Stress|Memory Stress|`rvs --test gpu_memstress -j 192 -l 10m`|Zero uncorrectable errors [1]|
|18|RVS Compute Stress|Compute Validation|`rvs --test gpu_stress_test -d 300`|>60% peak FP16/FP8 GFLOPS [1]|
|19|PCIe BW Test|PCIe Performance|`rvs --test pcie_bandwidth -i 10`|>25GB/s read/write sustained [4]|
|20|XGMI/NVLink Health|Interconnect Fabric|`amd-smi topology --hops --link-type`; `amd-smi xgmi --metric` (NEW)|All XGMI links max BW, <0.1% errors [1]|
|21|RCCL Scaling|Multi-GPU Scaling|`rccl-tests -b 8 -e AllReduce -f 2`|>85% scaling efficiency [1]|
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

### References

[1] [ROCm Documentation](https://rocm.docs.amd.com/)
[2] [ROCm GitHub](https://github.com/ROCm/ROCm)
[3] [ROCm-SMI Documentation](https://cgmb-rocm-docs.readthedocs.io/en/latest/)
[4] [AMD Instinct System Acceptance Guide](https://instinct.docs.amd.com/projects/system-acceptance/en/latest/)
