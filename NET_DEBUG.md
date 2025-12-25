# Host Network Diagnostics & Fabric Discovery Handbook (NET_DEBUG)

## Overview

This toolset provides a comprehensive solution for discovering, diagnosing, and validating large-scale Ethernet/RoCE fabrics. Unlike traditional centralized Subnet Managers, this solution uses a **Distributed Discovery** model:

1.  **Distributed Collection**: Ansible playbooks run in parallel across all nodes (Switches and Servers) to collect local state (neighbors, counters, config).
2.  **Centralized Aggregation**: A post-processing script (`fabric_check.py`) aggregates these local logs to build a global view of the fabric, checking for consistency, duplicates, and topology changes.

### Components

- **`switch_info.yaml`**: Data collection for SONiC Switches (Neighbors, BGP, detailed tables).
- **`switch_debug.yaml`**: Root cause tool for Switches. Phased PASS/FAIL check (Physical -> Routing -> Congestion).
- **`net_debug.yaml`**: Root cause tool for Servers. Phased PASS/FAIL check (PCIe -> RDMA -> Signal/Errors).
- **`net_info.yaml`**: Server Network Fingerprinting for fabric topology validation.
- **`sys_info.yaml`**: Server System Diagnostics (Kernel, NUMA, CPU, Environment).
- **`gpu_info.yaml`**: Server GPU Diagnostics (AMD-SMI, ROCm, P2P Topology).
- **`scripts/fabric_check.py`**: Global Analysis Tool to find duplicates and verify topology consistency.

## Usage

### 1. Collect Data (Distributed Phase)
Run the playbooks against your inventory.

```bash
# 1. Root Cause Switches (Summary Output + Local Logs)
ansible-playbook switch_debug.yaml

# 2. Root Cause Servers (Summary Output + Local Logs)
ansible-playbook net_debug.yaml

# 3. Collect Detailed Fabric State (for fabric_check.py)
ansible-playbook switch_info.yaml --tags detailed
ansible-playbook net_info.yaml --tags detailed

# 4. Clear Port Statistics (for fresh baseline)
ansible-playbook net_debug.yaml --tags clear
```

### 2. Analyze Fabric (Global Phase)
Run the aggregation script to check for global issues.

```bash
# Standard Check (Duplicates + Topology)
python3 scripts/fabric_check.py --results ./results

# Fast Check (Compare against cached topology)
python3 scripts/fabric_check.py --results ./results --fast
```

## Phase 1: Software Stack & Environment
**Goal**: Ensure the OS, kernel, and software stack are correctly configured for RDMA.
*   **RCCL/UCX/MPI**: Verifies presence of key libraries (`librccl.so`, `ucx_info`, `mpirun`).
*   **System Ulimits**: Checks `memlock` (unlimited) and `nofile` (>1M).
*   **Kernel Modules**: Confirms `ionic` driver is loaded and `tawk-ipc` DKMS module is installed.

```bash
# Check ulimits (should be > 1048576)
ulimit -n

# Check kernel modules
lsmod | grep ionic
dkms status | grep tawk
```

## Phase 2: Host System & PCIe Health
**Goal**: Verify the physical connection and host system tuning.
*   **PCIe Validation**: Checks Gen4 x16 width and speed (`16GT/s`).
*   **Power Management**: Ensures CPU Governor is `performance` and PCIe ASPM is `Disabled`.
*   **Memory Tuning**:
    *   **NUMA Balancing**: Must be `0` (Disabled).
    *   **Transparent Hugepages (THP)**: Should be `[never]` (Warning if enabled).
*   **PCIe Advanced**:
    *   **Relaxed Ordering**: Must be `Enabled`.
    *   **Max Payload (MPS)**: Warns if low (e.g. 128 bytes).
    *   **Max Read Request (MRRS)**: Warns if low (< 512 bytes).
    *   **ACS**: Access Control Services must be `Disabled` for P2P performance.
*   **CPU SMT**: Alerts if Simultaneous Multithreading is enabled (HPC recommendation: Disabled).

```bash
# Validate PCIe Gen4 x16 Speed
lspci -d 1dd8: -vvv | grep -E "LnkSta|LnkCap"

# Check ASPM (Should be Disabled)
lspci -vvv | grep ASPM

# Check Hugepages (Should be [never])
cat /sys/kernel/mm/transparent_hugepage/enabled

# Check PCIe Advanced (RO, MPS, MRRS)
lspci -vvv -d 1dd8: | grep -E "RlxdOrd|MaxPayload|MaxReadReq"
```

## Phase 3: RDMA & NIC Configuration
**Goal**: Verify network interface parameters and firmware.
*   **Link Status**: All RDMA ports must be `Active` / `LinkUp`.
*   **Link Speed**: Validates operation at **400G**.
*   **Ethernet MTU**: Ensures Interface MTU is >= 9000.
*   **RDMA Active MTU**: Ensures Active RDMA MTU is >= 4096.
*   **Auto-Negotiation**: Should be `Disabled` to prevent link retraining.
*   **Firmware Consistency**: Checks for version mismatches across NICs.

```bash
# Check RDMA Device State (Active/LinkUp)
ibstat

# Verify Ethernet MTU (Should be >= 9000)
cat /sys/class/net/<interface>/mtu

# Verify RDMA MTU (Should be >= 4096)
ibv_devinfo | grep mtu

# Verify Relaxed Ordering (Should be Enabled)
nicctl show port | grep pcie_relaxed_ordering

# Check Auto-Negotiation (Should be off)
ethtool <interface> | grep "Auto-negotiation"
```

## Phase 4: Performance & Signal Integrity
**Goal**: Detect physical layer or signal quality issues.
*   **Port Statistics**: Checks for `PAUSE`, `DROP`, or `ERR` counters in `nicctl`.
*   **Signal Integrity**: Monitors `SYMBOL_ERR` and `UNCOR_FEC` (Uncorrectable FEC errors).
*   **PCIe Errors**: Scans `dmesg` for "Uncorrectable" PCIe bus errors.
*   **Congestion (ECN)**: Checks for Explicit Congestion Notification marking on active Queue Pairs.

```bash
# Check Port Counters for Errors/Drops
nicctl show port statistics | grep -E "PAUSE|ERR|DROP"

# Check Signal Integrity (BER)
nicctl show port statistics | grep -E "SYMBOL_ERR|UNCOR_FEC"

# Check PCIe Errors
dmesg | grep "Uncorrectable"
```

## Phase 5: Resource Health & Cleanup
**Goal**: Ensure the system is clean for new jobs.
*   **Active Resources**: Checks for stuck Queue Pairs (> 100), distinguishing Active from Reset stats.
*   **Orphan Processes**: Detects lingering benchmark processes (`ib_write_bw`, `rccl_perf`) that lock resources.

```bash
# Check for stuck Queue Pairs
rdma res show qp

# Check for orphaned processes
ps aux | grep -E 'ib_write_bw|rccl_perf'
```

---

## Automated Performance Testing

### 1. "Rail-Optimized" Benchmarking Script
To automate the verification of all GPU links, use this script. It tests all NIC #1s, then all NIC #2s, etc., to identify underperforming switches.

```bash
#!/bin/bash
# Define your 9 GPU Nodes
NODES=("node-01" "node-02" "node-03" "node-04" "node-05" "node-06" "node-07" "node-08" "node-09")
# Define the 8 RDMA devices per node (ionic_0 through ionic_7)
DEVICES=("ionic_0" "ionic_1" "ionic_2" "ionic_3" "ionic_4" "ionic_5" "ionic_6" "ionic_7")

echo "Starting Fabric-wide BW Verification..."

for dev in "${DEVICES[@]}"; do
    echo "--- Testing Rail: $dev ---"
    for i in $(seq 0 2 7); do
        SERVER=${NODES[$i]}
        CLIENT=${NODES[$((i+1))]}
        echo "Testing $CLIENT -> $SERVER on $dev"

        # Start server in background
        ssh $SERVER "ib_write_bw -d $dev -a -q 1 --report_gbits" > /dev/null &
        sleep 2

        # Run client and capture output
        ssh $CLIENT "ib_write_bw -d $dev $SERVER -a -q 1 --report_gbits --run_infinitely 2" | grep -A 2 "BW peak"

        # Cleanup
        ssh $SERVER "pkill ib_write_bw"
    done
done
```

### 2. Summary of Host Debug Tools

| Tool | Focus Area | When to Use |
|---|---|---|
| `nicctl` | Hardware/QoS | Checking for BDF, port stats, and Pollara-specific settings. |
| `ibstat` | RDMA Layer | Verifying `ionic_` state is ACTIVE and rate is 400G. |
| `ib_write_bw` | Throughput | Measuring actual point-to-point Gbps performance. |
| `ethtool -m` | Cables/EEPROM | Checking transceiver temperature, vendor, and serials. |
| `perfquery` | Signal Integrity | Generic InfiniBand counter check (symbol errors). |

---

## Feature Matrix: Functionality & Implementation

The following table maps requested fabric diagnostics features to their implemented equivalents in this toolset.

| Functionality | Description | Status | Implementation Method |
| :--- | :--- | :--- | :--- |
| **Fabric Discovery** | Sweeps the fabric and collects info from Switches, NICs, and Routers. | **Implemented** | Distributed LLDP + Global Aggregation (`switch_info` + `fabric_check.py`) |
| **Duplicated GUIDs** | Checks and reports duplicated Node and Port GUIDs/MACs in the fabric. | **Implemented** | Global Check of MACs/GUIDs in `fabric_check.py` |
| **Duplicate Node Desc** | Checks and warns regarding duplicated node descriptions (Hostnames/Serials). | **Implemented** | Fingerprinting (Duplicate Serial/Hostname) in `fabric_check.py` |
| **LIDs Check** | Performs correct LID assignment and duplicated LID check (Ethernet: IP/MAC). | **Implemented** | IP/MAC Uniqueness Check in `fabric_check.py` |
| **Links in INIT State** | Reports links in INIT logical state and unresponsive devices. | **Implemented** | "Zombie Link" detection (Phys UP / Proto DOWN) in `switch_info.yaml` |
| **Split Cables Support** | Reports split cables (Breakouts) in dumps and logs. | **Implemented** | `ethtool -m` and `nicctl` breakout detection. |
| **Counters Fetch** | Fetches standard, extended, and diagnostic port counters. | **Implemented** | `nicctl` + `ethtool` + `show interface counters`. |
| **Error Counters Check** | Checks error counters crossing thresholds between counter snapshots. | **Implemented** | `net_debug.yaml` (symbol errors, PFC frames tracking). |
| **Link Width/Speed** | Checks that fabric links are operating at maximum supported speed and width. | **Implemented** | PCIe Gen4x16 & 400G link rate verification in `net_debug.yaml`. |
| **Virtualization Info** | Dumps virtualization information (SR-IOV VFs) from channel adaptors. | **Implemented** | SR-IOV VF Configuration Scan in `net_debug.yaml`. |
| **Topology Matching** | Performs matching of fabric topology with previously stored snapshots. | **Implemented** | Fingerprinting & Caching in `fabric_check.py`. |
| **Fast Discovery** | Avoids rediscovering the fabric by using previously cached fabric data. | **Implemented** | `--fast` flag usage in `fabric_check.py`. |
| **BER Test** | Reports links with high Bit Error Rate (BER). | **Implemented** | Symbol Error Rate monitoring in `net_debug.yaml`. |
| **Dump PCI Data** | Dumps PCIe speed, width, and device information from servers. | **Implemented** | `lspci` validation in `net_debug.yaml`. |
| **Dump Cable Info** | Dumps Transceiver EEPROM data (Vendor, Serial, Temp). | **Implemented** | `ethtool -m` dump in `net_debug.yaml`. |
| **Dump PHY Info** | Dumps physical layer information and signal integrity stats. | **Implemented** | `nicctl` and `show interface counters` integration. |
| **Routing Fetch/Checks** | Performs correctness check of routing tables and credit-loop free routing. | **Partial** | Tables dumped via `switch_info`. Loop analysis is currently manual. |
| **Partition Checks** | Dumps and validates HCA and switch partition tables (VLANs/PKeys). | **Partial** | VLAN/VXLAN config dumped via `switch_info.yaml`. |
| **SHARP Trees/Counters** | Dumps In-Network Computing (SHARP) trees and counters. | **Not Implemented** | Proprietary to NVIDIA InfiniBand hardware. |
| **SHIELD Config** | Dumps Self-Healing (SHIELD) configuration and counters. | **Not Implemented** | Proprietary to NVIDIA InfiniBand hardware. |
| **Alias GUIDs Check** | Performs alias GUID checks (Relevant for legacy IB devices). | **N/A** | Not relevant for Ethernet/Pollara architectures. |

---

## Phase 4: Fabric-Wide Verification Workflow

To verify a single "Rail" (e.g., NIC #1 on all 9 nodes), follow this flow using both Host and Switch tools:

| Step | Level | Tool | Goal |
|---|---|---|---|
| **1. Physical** | Host | `ibstat` | Confirm all 72 NICs are `LinkUp`. |
| **2. Physical** | Switch | `show interface status` | Verify speeds (400G) and cable presence. |
| **3. Logical** | Switch | `show bgp summary` | Ensure fabric routing is established. |
| **4. Bandwidth** | Host | `ib_write_bw` | Run the rail-optimized script (see Phase 3). |
| **5. Congestion** | Switch | `show priority-flow-control watch` | Check for PFC storms during the bandwidth test. |
| **6. Errors** | Host | `ethtool -S` | Check for `rx_discards_phy` or symbol errors. |

> **Pro-Tip: Automated Cloud Verification**
> For 72 GPUs, manual testing is tedious. Use a simple bash loop to run `ib_write_bw` across your nodes, or use an open-source tool like NVIDIA's ClusterKit or NCCL-tests (`all_reduce_perf`) to saturate all 72 links simultaneously. This is the only way to find "hidden" congestion in your Spine/Superspine layer.

## Future Enhancements (Missing Features)

The following features require a centralized controller or specific hardware support not currently present:

- [ ] **Routing Correctness / Credit-Loops**: Requires a global routing solver/verifier to analyze switch tables.
- [ ] **SHARP / SHIELD Trees**: Specific to propriety In-Network Computing features; not currently accessible via standard shells.
- [ ] **IB Partition Checks**: P_Key table validation is specific to InfiniBand; equivalent VLAN/VXLAN validation is not yet implemented.
- [ ] **Real-time Event Monitoring**: The current toolset is snapshot-based. A daemonized collector would be needed for real-time traps.
