# Scaleout Utils: Debugging Guide & Handbook

## Overview

This master handbook details the unified debugging workflow used to identify and resolve issues across the Scaleout Utils environment. It serves as the central entry point for diagnosing health, configuration, and performance issues across Compute (CPU/GPU) and Network (NIC/Switch) subsystems.

The workflow is orchestrated by `debug.sh`, which triggers specific Ansible playbooks to collect data, validate configurations against baselines, and flag potential hardware or software failures.

## Usage - Running the Debug Suite

```bash
# Execute the full debug suite (Discovery + Checks)
./debug.sh

# The script performs the following phases:
# 1. Hardware Discovery (Inventory generation)
# 2. Basic Health Checks (Ping, SSH, Service status)
# 3. Component Diagnostics (CPU, GPU, NIC, Switch)
# 4. Global Analysis (Topology verification)
```

Logs and reports are generated in the `results/` directory, organized by hostname and timestamp.

---

## Detailed Debugging Workflow

The `debug.sh` wrapper orchestrates the following specialized diagnostics. Refer to the specific handbooks below for detailed interpretation of results (Symptom, Issue, Fix).

### Specialized Debug Handbooks

| Subsystem            | Guide                                | Focus Area                                                                     |
| :------------------- | :----------------------------------- | :----------------------------------------------------------------------------- |
| **Compute (CPU)**    | [`CPU_DEBUG.md`](CPU_DEBUG.md)       | BIOS settings, NUMA topology, Frequency jitter, cTDP profiles.                 |
| **Compute (GPU)**    | [`GPU_DEBUG.md`](GPU_DEBUG.md)       | AMD Instinct health, ROCm stack, PCIe/XGMI link status, Thermal throttling.    |
| **Network (NIC)**    | [`NIC_DEBUG.md`](NIC_DEBUG.md)       | Host networking, Ionic drivers, RDMA/RoCE transfers, Signal integrity (BER).   |
| **Network (Switch)** | [`SWITCH_DEBUG.md`](SWITCH_DEBUG.md) | SONiC OS capability, BGP routing, Congestion control (PFC/ECN), Drop counters. |

### Diagnostic Phases

#### Phase 1: Discovery & Baseline

Collects configuration to ensure all components are visible and reporting correctly.

- **Tools**: `sys_info.yaml`, `gpu_info.yaml`, `nic_info.yaml`, `switch_info.yaml`
- **Goal**: Verify inventory matches physical reality (cable map, component counts).

#### Phase 2: Metrics & Performance

Captures point-in-time performance indicators to identify degradation.

- **Tools**: `switch_metrics.yaml`, `nic_info.yaml --tags stats`
- **Goal**: Identify active congestion (drops, pauses) or error rate growth.

#### Phase 3: Root Cause Analysis (RCA)

Performs deep-dive logic to validate configuration against golden rules.

- **Tools**: `cpu_debug.yaml`, `gpu_debug.yaml`, `nic_debug.yaml`, `switch_debug.yaml`
- **Goal**: Output specific PASS/FAIL verdicts with actionable fix instructions.

---

## Troubleshooting References

- **Fabric Issues**: See [`FABRIC_DISCOVERY.md`](FABRIC_DISCOVERY.md) and [`FABRIC_ANALYZER.md`](FABRIC_ANALYZER.md) for help interpreting topology maps and identifying cabling errors.
- **SONiC CLI**: Refer to [`SONIC_COMMANDS.md`](SONIC_COMMANDS.md) for manual verification commands on switches.

## Interpreting Debug Results

- **Log Location**: Checks `results/<hostname>/` for detailed logs from each run.
- **Consolidated Summary**: `debug.sh` outputs a summary table at the end of execution. Look for `FAIL` or `WARN` indicators.
- **Common Failures**:
  - **PCIe Link Degradation**: Check `nic_debug.yaml` logs for link width/speed downgrades (e.g., x8 instead of x16).
  - **RDMA Connection Issues**: Check `ainic_debug.yaml` output for `GID` table errors or QP state issues.
  - **Packet Loss**: Correlate `switch_metrics.yaml` drop counters with application performance drops.
