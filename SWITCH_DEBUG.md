# Switch Diagnostics & Fabric Troubleshooting Handbook (switch_debug)

This guide serves as a comprehensive handbook for diagnosing, validating, and debugging 3-tier Layer 3 Ethernet/RoCE fabrics (Leaf, Spine, Superspine) running SONiC OS. It moves beyond simple playbook execution to a phased engineering approach for identifying root causes.

## Fabric Architecture Overview

The target topology consists of a **3-Tier CLOS Network**:
*   **Tier 1 (Leaf)**: Connected to GPU Nodes.
*   **Tier 2 (Spine)**: Interconnects Leaves.
*   **Tier 3 (Superspine)**: Global interconnect.

We employ a **Distributed Discovery** model:
1.  **Distributed Collection**: Ansible playbooks (`switch_info.yaml`, `switch_debug.yaml`, `net_debug.yaml`) run in parallel to gather local state and perform automated health checks.
2.  **Centralized Aggregation**: `fabric_check.py` stitches this data together to form a global view.

---

## Phase 1: Basic Health (Physical & Data Link)

**Goal**: Ensure all physical links are UP, stable, and operating at the correct speed (e.g., 400G).

### Host Side (GPU Nodes)
Use `net_debug.yaml` for fleet-wide checks, or manual tools for spot checks.

*   **Physical Link**:
    ```bash
    ibstat | grep "State:"
    # Expected: State: Active (on all ports)
    # If "Initializing": SM/Discovery issue.
    # If "Down": Cable/Transceiver issue.
    ```
*   **Module/Cable Health**:
    ```bash
    # Check for temperature/voltage alarms
    ethtool -m <interface>
    ```

### Switch Side (SONiC)
Use `switch_info.yaml` to capture state across the fabric.

*   **Interface Status**:
    ```bash
    show interfaces status
    # Verify Speed (400G) and Admin/Oper Status (UP/UP).
    ```
*   **Transceiver Presence**:
    ```bash
    show interfaces transceiver presence
    # Check for "Not Present" or bad EEPROM reads.
    ```
*   **Link Flapping**:
    ```bash
    show interface counters -a | grep -E "Down"
    # High "LinkDown" counts indicate a flapping cable or bad lane.
    ```

---

## Phase 2: Network & Routing (BGP/SONiC)

**Goal**: Verify that Layer 3 routing is established and equal-cost multipath (ECMP) is functioning.

### Verification Steps
1.  **BGP Summary (Underlay)**:
    ```bash
    show ip bgp summary
    # Check "State/PfxRcd". Should be numeric (e.g., "123").
    # If "Active" or "Connect", the session is down.
    ```
2.  **Route Counts (Multipath)**:
    ```bash
    show ip route
    # Ensure you have the expected number of ECMP paths (e.g., 32 or 64) for remote destinations.
    # Missing paths = efficient hashing will fail.
    ```
3.  **EVPN Status (If applicable)**:
    ```bash
    show bgp l2vpn evpn
    # Verify Type-2 routes (MAC/IP) are being learned.
    ```
4.  **Routing Policies**:
    ```bash
    show route-map
    # Verify that maps are correctly permitting/denying prefixes.
    ```

---

## Phase 3: Performance & Congestion (RDMA/PFC)

**Goal**: Ensure the fabric is "Lossless" and congestion-free for RDMA traffic.

### Switch Buffers & PFC
RDMA relies on Priority Flow Control (PFC) to prevent packet loss. However, excessive PFC (Storms) or Head-of-Line blocking ruins performance.

*   **PFC Counters**:
    ```bash
    show pfc counters
    # Look for rapidly climbing "RX Pause" or "TX Pause" counters.
    # Rx Pause climbing on Leaf = Bottleneck in Spine.
    # Tx Pause climbing on Leaf = Host is backpressuring the switch.
    ```
*   **Queue Drops**:
    ```bash
    show queue counters
    # "DROPS" should be 0. Any drops in a lossless queue (UC) mean PFC failed to trigger fast enough.
    ```
*   **Error Counters (Signal Integrity)**:
    ```bash
    show interface counters errors
    # Rx/Tx Err should be 0.
    # Symbol Errors indicate bad fiber/optical lanes.
    ```

### Host Tuning
Refer to `net_debug.yaml` tags `check` to validate:
*   PCIe Width/Speed (Gen4/Gen5 x16).
*   Correct DSCP tagging (e.g., DSCP 26 or 48) for RDMA traffic.

---

## Phase 4: Workload Verification (Performance)

**Goal**: Validate actual data throughput and latency across the fabric "Rails".

### Strategy: Rail-Optimized Testing
Test "Rail 1" (NIC #1 on all nodes) simultaneously, then "Rail 2", etc. This isolates specific sets of Spine/Superspine switches associated with that rail.

### 1. Bandwidth (`ib_write_bw`)
"The Gold Standard" for point-to-point throughput.

*   **Server**:
    ```bash
    ib_write_bw -d mlx5_0 -p 18515 -q 1
    ```
*   **Client**:
    ```bash
    ib_write_bw -d mlx5_0 -p 18515 -q 1 <SERVER_IP> --report_gbits
    ```
    *   *Acceptance*: **>380 Gbps** (for 400G link).

### 2. Connectivity & Latency (`rping`)
Quick verification of RDMA CM connection establishment.

*   **Server**:
    ```bash
    rping -s -a <SERVER_IP> -v -C 3
    ```
*   **Client**:
    ```bash
    rping -c -a <SERVER_IP> -v -C 3
    ```

---

## Tool Reference & Feature Matrix

The following playbooks map to the debugging phases above:

| Debug Phase | Primary Playbook | Key Checks |
| :--- | :--- | :--- |
| **Automated Root Cause** | `switch_debug.yaml` | Phased PASS/FAIL on Physical, BGP, ECMP, and Congestion. |
| **Automated Root Cause** | `net_debug.yaml` | Phased PASS/FAIL on PCIe, RDMA State, and Symbol Errors. |
| **1. Basic Health** | `switch_info.yaml` | Interfaces UP (plural), Transceivers Present. |
| **2. Routing** | `switch_info.yaml` | BGP Neighbors, Route Counts. |
| **3. Congestion** | `switch_info.yaml` | `show pfc counters`, Queue Drops. |
| **4. Workload** | Manual / Script | `ib_write_bw`, `rping`. |
| **Configuration Backup** | `switch_config.yaml` (default) | Save running ConfigDB to JSON for backup/version control. |
| **Configuration Restore** | `switch_config.yaml --tags load` | Load configs with merge (safe) or replace (full reload) modes. |

### Feature Matrix (Implemented)

| Feature | Implementation | Tool |
| :--- | :--- | :--- |
| **Fabric Sweep** | Distributed LLDP + Global Check | `switch_info.yaml` |
| **Duplicate GUIDs** | Global Aggregation | `fabric_check.py` |
| **Zombie Links** | Phy UP / Proto DOWN detection | `switch_info.yaml` |
| **Bit Error Rate** | Symbol Error Monitoring | `net_debug.yaml` |
| **RDMA Tuning** | DCQCN, ECN, QoS Config Dump | `net_debug.yaml` |
