# Network Diagnostics & Fabric Discovery Toolset (NET_DEBUG)

## Overview

This toolset provides a comprehensive solution for discovering, diagnosing, and validating large-scale Ethernet/RoCE fabrics. Unlike traditional centralized Subnet Managers, this solution uses a **Distributed Discovery** model:

1.  **Distributed Collection**: Ansible playbooks run in parallel across all nodes (Switches and Servers) to collect local state (neighbors, counters, config).
2.  **Centralized Aggregation**: A post-processing script (`fabric_check.py`) aggregates these local logs to build a global view of the fabric, checking for consistency, duplicates, and topology changes.

### Components

- **`sw_info.yaml`**: Diagnostics for SONiC Switches. Collects Interfaces, BGP Neighbors, LLDP Neighbors, and Switch GUIDs.
- **`net_debug.yaml`**: Diagnostics for Server Network/RDMA. Collects Link Speed/Width, Symbol Errors (BER), SR-IOV VFs, and Transceiver/Cable Info.
- **`net_info.yaml`**: System Fingerprinting. Collects Chassis Serial, UUID, and Product Name to uniquely identify nodes in the fabric topology.
- **`scripts/fabric_check.py`**: Global Analysis Tool. Scans results to find duplicate GUIDs/Serials and verify fabric topology.

## Usage

### 1. Collect Data (Distributed Phase)
Run the playbooks against your inventory.

```bash
# 1. Collect Switch Data (neighbors, protocols)
ansible-playbook sw_info.yaml --tags detailed

# 2. Collect Server Data (errors, signal integrity, cables)
ansible-playbook net_debug.yaml --tags info,dump,check

# 3. Collect System Fingerprints (optional, for finding cloned nodes)
ansible-playbook net_info.yaml --tags detailed
```

### 2. Analyze Fabric (Global Phase)
Run the aggregation script to check for global issues.

```bash
# Standard Check (Duplicates + Topology)
python3 scripts/fabric_check.py --results ./results

# Fast Check (Compare against cached topology)
python3 scripts/fabric_check.py --results ./results --fast
```

## Feature Matrix: Implemented vs. Requested

The following table maps the requested "Fabric Discovery" features to their implemented equivalents in this toolset.

| Feature Check | Description (Requirement) | Implementation Method | Tool / Playbook |
| :--- | :--- | :--- | :--- |
| **Sweep Fabric** | Sweeps the fabric and collects info from Switches, HCAs, Routers. | Distributed LLDP + Global Aggregation | `sw_info` + `fabric_check.py` |
| **Duplicate GUIDs** | Checks and reports duplicated Node and Port GUIDs in the fabric. | Global Check of Node/Port GUIDs | `fabric_check.py` |
| **Duplicate Node Desc** | Checks and warns regarding duplicated node description. | Global Check of Chassis Serial/UUID | `fabric_check.py` |
| **LIDs Check** | Performs correct LID assignment and duplicated LID check. | IP/MAC Uniqueness Check | `fabric_check.py` |
| **Links in INIT/Unresponsive** | Reports links in INIT logical state and unresponsive devices. | "Zombie" Link Checks (Phys UP / Proto DOWN) | `sw_info.yaml` |
| **Split Cables** | Reports split cables in dumps. | (Implicit via `ethtool` dump) | `net_debug.yaml` |
| **Counters Fetch** | Fetches various counters (standard, extended, diagnostic). | Standard & Extended Counters Dump | `sw_info` / `net_debug` |
| **Error Counters Check** | Checks RSFEC for uncorrectable errors (detects wrong cable type e.g., UPC vs APC). | Symbol Error (BER) & RS-FEC Checks | `net_debug.yaml` |
| **Routing Fetch/Checks** | Correctness check of routing tables and credit-loop free routing. | Route Table Dump (Check is manual/offline) | `sw_info.yaml` |
| **Link Width/Speed** | Checks that fabric links are operating at maximum supported speed/width. | Width/Speed Verification (Gen4x16 / 400G) | `net_debug.yaml` |
| **Virtualization Info** | Dumps virtualization information from channel adaptors. | SR-IOV VF Configuration Scan | `net_debug.yaml` |
| **Topology Matching** | Performs matching of fabric topology with previously stored one. | Fingerprinting (Serial/Product) & Caching | `net_info` + `fabric_check.py` |
| **Fast Discovery** | Avoids rediscovering the fabric by using previously cached fabric data. | Cache-based comparison | `fabric_check.py` |
| **IB Partition Checks** | Dumps and validates HCA and switch partition tables (PKeys). | VLAN/VXLAN Config (Dump Only) | `sw_info.yaml` |
| **BER Test** | Reports links with high Bit Error Rate (BER). | Symbol Error (BER) Monitoring | `net_debug.yaml` |
| **Dump PCI Data** | Dump PCI Data from Servers. | PCIe Speed/Width Checks | `net_debug.yaml` |
| **Dump Cable/PHY Info** | Dump Cable/PHY Info and Module Temperature (identifying cooling needs). | Transceiver EEPROM Dump (`ethtool -m`) | `net_debug.yaml` |

## Link Status and Real-Time Bandwidth Verification

To verify the link status and real-time bandwidth across your 72-GPU fabric (SONiC switches + GPU Nodes), you need to look at both the switch side (SONiC) and the host side (Linux/RDMA).

### 1. Host-Side Tools (The "GPU Nodes")

These tools are part of the `infiniband-diags` and `perftest` packages. They are essential for verifying that the NICs on your 9 nodes are actually talking to the fabric.

*   **`ibstat` or `ibv_devinfo`**: The first line of defense.
    *   **Use case**: Check if the physical link is "Up" and the state is "Active."
    *   **Command**: `ibstat`
    *   **What to look for**: `State: Active` and `Physical state: LinkUp`. If it says `Initializing`, the Subnet Manager (SM) hasn't assigned a LID yet.

*   **`ib_write_bw` (The Gold Standard)**:
    *   **Use case**: Measuring point-to-point RDMA throughput.
    *   **Command (Server)**: `ib_write_bw -d ionic_0 -p 18515`
    *   **Command (Client)**: `ib_write_bw -d ionic_0 -p 18515 --report_gbits`
    *   **Tip**: Use the `-d` flag to specify which of your 8 NICs you are testing.

*   **`watch -n 1 "ethtool -S <interface> | grep -E 'rdma|vport|pfc'"`**:
    *   **Use case**: Real-time hardware counter monitoring.
    *   **What to look for**: `rx_vport_rdma_unicast_bytes` or `tx_vport_rdma_unicast_bytes`. This confirms the hardware is actually offloading RDMA traffic rather than dropping back to standard TCP.

### 2. Switch-Side Tools (SONiC OS)

Since your Leaf, Spine, and Superspine switches run SONiC, use these commands to ensure the fabric isn't bottlenecking your GPUs.

*   **`show interface status`**:
    *   **Use case**: View all 72 ports (across multiple switches) at once.
    *   **What to look for**: Ensure Speed matches your NIC (e.g., 100G, 200G, or 400G).

*   **`show interfaces counters`**:
    *   **Use case**: Check for drops or errors at the ASIC level.
    *   **Command**: `show interfaces counters -a` (The `-a` shows all interfaces).
    *   **What to look for**: High values in `RX_ERR` or `TX_ERR`. In a lossless AI fabric, these should ideally be zero.

*   **`show priority-flow-control watch`**:
    *   **Use case**: Debugging congestion.
    *   **Why it matters**: RDMA requires a lossless network. If you see PFC "Storms" or high pause frame counts, your `ib_write_bw` results will be inconsistent.

### 3. Comprehensive Verification Workflow

To verify a single "Rail" (e.g., NIC #1 on all 9 nodes), follow this flow:

| Step | Tool | Goal |
|---|---|---|
| 1. Physical | `ibstat` | Confirm all 72 NICs are LinkUp. |
| 2. Logical | `show bgp summary` | (On SONiC) Ensure the fabric routing is established. |
| 3. Bandwidth | `ib_write_bw` | Run a pair-wise test between Node 1 and Node 9. |
| 4. Errors | `ethtool -S` | Check for `rx_discards_phy` (indicates cable/port issues). |

> **Pro-Tip: Automated Benchmarking**
> For 72 GPUs, manual testing is tedious. Use a simple bash loop to run `ib_write_bw` across your nodes, or use an open-source tool like NVIDIA's ClusterKit or NCCL-tests (`all_reduce_perf`) to saturate all 72 links simultaneously. This is the only way to find "hidden" congestion in your Spine/Superspine layer.

## Automated Verification & Debugging

To automate the verification of all 72 GPU links (8 per node), you can use this script. It uses a "Rail-Optimized" testing strategy—meaning it tests all NIC #1s, then all NIC #2s, etc. This is the best way to identify if a specific SONiC Leaf switch is underperforming.

### 1. Automated RDMA Benchmarking Script

This script assumes you have SSH keys set up between nodes. Run this from your "Head Node."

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

### 2. Low-Level Debugging: InfiniBand Diags

If the script above shows a link underperforming (e.g., getting 50Gbps on a 200Gbps link), use these command-line tools to find the bottleneck:

#### A. Link Quality (The "Error" Check)
Run this on the node with the slow link. It queries the local HCA counters for symbols errors.

```bash
perfquery -d ionic_0
```

* **SymbolErrorCounter**: If this is non-zero, you likely have a bad transceiver or fiber optic cable.
* **LinkDownedCounter**: If this is high, the link is flapping at the physical layer.

#### B. Path Verification (The "Route" Check)
Since you have a Leaf-Spine-Superspine setup, verify the path your data is taking through the SONiC switches.

```bash
ibtracert
```

#### C. SONiC Congestion Monitoring (The "Fabric" Check)
On your SONiC switches, check if PFC (Priority Flow Control) is being triggered, which "pauses" RDMA traffic to prevent packet loss.

```bash
show priority-flow-control counters
```

* If **Rx Pause** is climbing on a Leaf port, the Spine is congested.
* If **Tx Pause** is climbing, the GPU node cannot keep up with the incoming data.

### 3. Summary of Debug Tools

| Tool | Focus Area | When to Use |
|---|---|---|
| `ibstat` | Physical Layer | Link is "Down" or "Initializing". |
| `ib_write_bw` | Performance | Measuring actual throughput (Gbps). |
| `perfquery` | Signal Integrity | Checking for CRC or Symbol errors (bad cables). |
| `show interface counters` | SONiC Ports | Verifying ASIC-level drops or discards. |
| `ibdiagnet` | Entire Fabric | Running a full scan of all 72 links for topology errors. |

## Future Enhancements (Missing Features)

The following features require a centralized controller or specific hardware support not currently present:

- [ ] **Routing Correctness / Credit-Loops**: Requires a global routing solver/verifier to analyze switch tables.
- [ ] **SHARP / SHIELD Trees**: Specific to propriety In-Network Computing features; not currently accessible via standard shells.
- [ ] **IB Partition Checks**: P_Key table validation is specific to InfiniBand; equivalent VLAN/VXLAN validation is not yet implemented.
- [ ] **Real-time Event Monitoring**: The current toolset is snapshot-based. A daemonized collector would be needed for real-time traps.
