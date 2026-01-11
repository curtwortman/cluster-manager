# Scaleout Utils: Debugging Guide & Handbook

## Overview
This handbook details the procedures using `debug.sh` for debugging the Scaleout Utils environment. It provides a structured approach to identifying and resolving issues across the compute, network, and storage subsystems.

## Usage

To initiate the standard debugging workflow:

```bash
./debug.sh
```

This script orchestrates a multi-phase discovery and analysis process, generating detailed logs in the `results/` directory.

---

## Detailed Debugging Workflow (`debug.sh`)
The `debug.sh` script automates the collection and initial analysis of system state. It executes the following phased playbooks:

### Phase 1: Discovery & Information
Collects baseline configuration and status to ensure all components are visible and reporting correctly.
- **`playbooks/test/gpu_info.yaml`**:
    - **Purpose**: Validates AMD GPU presence, driver status, and VRAM health.
    - **Key Checks**: `amd-smi` output, ROCm version, GPU count.
- **`playbooks/test/net_info.yaml`**:
    - **Purpose**: Gathers host networking details.
    - **Key Checks**: interface status (`ip link`), IP addresses, RDMA device presence (`ibv_devinfo`).
- **`playbooks/test/switch_info.yaml`**:
    - **Purpose**: Collects switch-side status (SONiC/Linux).
    - **Key Checks**: Port status, transceiver info, LLDP neighbors.
- **`fabric_discovery.yaml`**:
    - **Purpose**: Maps the physical topology.
    - **Key Checks**: Verifies cabling consistency against expectations.

### Phase 2: Metrics & Monitoring
Captures real-time performance indicators to identify degradation or errors.
- **`switch_metrics.yaml`**:
    - **Purpose**: Snapshots switch counters and utilization.
    - **Key Checks**: Error counters (CRC, drops), buffer usage, link utilization.

### Phase 3: Detailed Debugging
Performs deep-dive diagnostics when issues are identified in the discovery or metrics phases.
- **`net_debug.yaml`**:
    - **Reference**: See [`NET_DEBUG.md`](NET_DEBUG.md) for an in-depth guide.
    - **Purpose**: Comprehensive host networking debug.
    - **Key Checks**: PCIe link errors, NUMA affinity, RDMA transport errors, PFC/ECN configuration mismatches.
- **`switch_debug.yaml`**:
    - **Reference**: See [`SWITCH_DEBUG.md`](SWITCH_DEBUG.md) for an in-depth guide.
    - **Purpose**: Comprehensive switch networking debug.
    - **Key Checks**: ASIC-level counters, queue depth, congestion events, route table verification.

---

## Specialized Debug Guides
For specific subsystems, refer to these dedicated handbooks:

### AI-NIC Debugging
**Guide**: [`AINIC_DEBUG.md`](AINIC_DEBUG.md)
*   **Focus**: AMD AI-NIC specific issues.
*   **Topics**: Firmware version validation, driver loading issues (`ionic`, `tawk-ipc`), and RDMA connection troubleshooting.

### Network Debugging
**Guide**: [`NET_DEBUG.md`](NET_DEBUG.md)
*   **Focus**: Host-side network stack.
*   **Topics**: Interpreting `net_debug.yaml` output, identifying "soft" failures (performance degradation), and common RDMA misconfigurations (MTU, Queue Pairs).

### Switch Debugging
**Guide**: [`SWITCH_DEBUG.md`](SWITCH_DEBUG.md)
*   **Focus**: Switch OS and hardware.
*   **Topics**: SONiC command reference, identifying link flaps, packet loss analysis, and buffer tuning.

---

## Troubleshooting References
- **Fabric Issues**: See [`FABRIC_DISCOVERY.md`](FABRIC_DISCOVERY.md) and [`FABRIC_ANALYZER.md`](FABRIC_ANALYZER.md) for help interpreting topology maps and identifying cabling errors.
- **SONiC CLI**: Refer to [`SONIC_COMMANDS.md`](SONIC_COMMANDS.md) for manual verification commands on switches.

## Interpreting Debug Results
- **Log Location**: Checks `results/<hostname>/` for detailed logs from each run.
- **Consolidated Summary**: `debug.sh` outputs a summary table at the end of execution. Look for `FAIL` or `WARN` indicators.
- **Common Failures**:
    - **PCIe Link Degradation**: Check `net_debug.yaml` logs for link width/speed downgrades (e.g., x8 instead of x16).
    - **RDMA Connection Issues**: Check `ainic_debug.yaml` output for `GID` table errors or QP state issues.
    - **Packet Loss**: Correlate `switch_metrics.yaml` drop counters with application performance drops.
