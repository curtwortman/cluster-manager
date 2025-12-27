# Host Network Diagnostics & Fabric Discovery Handbook (NET_DEBUG)

## Overview

This toolset provides a comprehensive solution for discovering, diagnosing, and validating large-scale Ethernet/RoCE fabrics. Unlike traditional centralized Subnet Managers, this solution uses a **Distributed Discovery** model:

1.  **Distributed Collection**: Ansible playbooks run in parallel across all nodes (Switches and Servers) to collect local state (neighbors, counters, config).
2.  **Centralized Aggregation**: A post-processing script (`fabric_check.py`) aggregates these local logs to build a global view of the fabric, checking for consistency, duplicates, and topology changes.

### Components

- **`switch_info.yaml`**: Data collection for SONiC Switches (Neighbors, BGP, detailed tables).
- **`switch_debug.yaml`**: Root cause tool for Switches. Phased PASS/FAIL check (Physical -> Routing -> Congestion -> QoS Optimization).
- **`net_debug.yaml`**: Root cause tool for Servers. Phased PASS/FAIL check (Software Stack -> PCIe -> RDMA/NIC -> Signal Integrity -> Resource Health).
- **`net_info.yaml`**: Server Network Fingerprinting for fabric topology validation.
- **`sys_info.yaml`**: Server System Diagnostics (Kernel, NUMA, CPU, Environment).
- **`gpu_info.yaml`**: Server GPU Diagnostics (AMD-SMI, ROCm, P2P Topology).
- **`scripts/fabric_check.py`**: Global Analysis Tool to find duplicates and verify topology consistency.

## Usage

### 1. Collect Data (Distributed Phase)
Run the playbooks against your inventory.

```bash
# 1. Root Cause Switches (Summary Output + Detailed Diagnostics)
ansible-playbook switch_debug.yaml

# 2. Root Cause Servers (Summary Output + Detailed Diagnostics)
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

### 3. Output Files

Each playbook generates two types of output:

**Summary (Console Output):**
- Concise PASS/FAIL/WARN status for each check
- Quick assessment of system health
- Location of detailed diagnostic logs

**Detailed Diagnostics (`results/net_debug/<hostname>/net_debug_details.<timestamp>.log`):**
- Comprehensive diagnostic information for every FAIL/WARN condition
- Expected vs. Found states
- Problem descriptions and impact analysis
- Specific troubleshooting actions with exact commands

---

## Phase 1: Software Stack & Environment

**Goal**: Ensure the OS, kernel, and software stack are correctly configured for RDMA.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **RCCL/UCX Libraries** | Libraries present at `/opt/rocm/lib/librccl.so` | RCCL collectives unusable |
| **Ionic Driver** | `ionic` module loaded | NICs not accessible |
| **TAWK-IPC DKMS** | `tawk-ipc` module installed | GPU-NIC communication degraded |
| **System Ulimits** | `memlock=unlimited`, `nofile≥1048576` | RDMA registration failures |

### Example Summary Output
```
Phase 1: Software Stack (RCCL/UCX): PASS
Phase 1: Ionic Driver Loaded: PASS
Phase 1: TAWK-IPC DKMS Installed: PASS
Phase 1: System Ulimits (memlock/nofile): FAIL - ulimits too low, update limits.conf
```

### Manual Verification
```bash
# Check ulimits (should be > 1048576)
ulimit -n

# Check kernel modules
lsmod | grep ionic
dkms status | grep tawk

# Verify RCCL installation
ls -l /opt/rocm/lib/librccl.so
```

### Detailed Diagnostic Example (Ulimits Failure)
```
=== FAIL DIAGNOSTIC: System Ulimits Incorrect ===
Expected Configuration:
  - Soft/Hard Open Files (nofile): 1048576
  - Soft/Hard Memlock: unlimited
Current Configuration:
  - Soft Open Files: 1024
  - Hard Open Files: 4096
  - Soft Memlock: 65536
  - Hard Memlock: 65536
Problem: System limits too restrictive for RDMA operations
Impact: RDMA registration failures, connection errors
Recommended Actions:
  1. Edit /etc/security/limits.conf:
     * soft memlock unlimited
     * hard memlock unlimited
     * soft nofile 1048576
     * hard nofile 1048576
  2. Reboot or re-login to apply changes
  3. Verify: ulimit -a
```

---

## Phase 2: Host System & PCIe Health

**Goal**: Verify the physical connection and host system tuning.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **PCIe Link** | Gen4 (16GT/s) x16 | Reduced bandwidth (~50 Gb/s instead of 200 Gb/s) |
| **NUMA Balancing** | Disabled (0) | Performance degradation, latency jitter |
| **PCIe ACS** | Disabled | GPU Direct RDMA (GDR) not working |
| **CPU Governor** | Performance mode | Inconsistent latency, reduced throughput |
| **THP** | Disabled `[never]` | Unpredictable performance, jitter (WARN) |
| **PCIe Advanced (RO)** | Relaxed Ordering Enabled | Lower throughput, higher CPU usage |
| **PCIe Advanced (MPS/MRRS)** | MPS≥256, MRRS≥512 | Reduced PCIe efficiency (WARN) |
| **PCIe ASPM** | Disabled | Increased latency |
| **CPU SMT** | Disabled for HPC | Slightly reduced per-core performance (WARN) |

### Example Summary Output
```
Phase 2: PCIe Link (Gen4 x16): PASS
Phase 2: NUMA Balancing (Disabled): FAIL - enabled, disable in sysctl
Phase 2: PCIe ACS (Disabled): PASS
Phase 2: CPU Governor (Performance): PASS
Phase 2: Transparent Huge Pages (Disabled): WARN - THP enabled, recommend disabling for RDMA
Phase 2: PCIe Advanced (RO/MPS/MRRS): PASS
Phase 2: PCIe ASPM (Disabled): PASS
Phase 2: CPU SMT (Disabled): PASS
```

### Manual Verification
```bash
# Validate PCIe Gen4 x16 Speed
lspci -d 1dd8: -vvv | grep -E "LnkSta|LnkCap"

# Check ASPM (Should be Disabled)
lspci -vvv | grep ASPM

# Check Hugepages (Should be [never])
cat /sys/kernel/mm/transparent_hugepage/enabled

# Check PCIe Advanced (RO, MPS, MRRS)
lspci -vvv -d 1dd8: | grep -E "RlxdOrd|MaxPayload|MaxReadReq"

# Check NUMA Balancing
cat /proc/sys/kernel/numa_balancing

# Check CPU Governor
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c
```

### Detailed Diagnostic Example (NUMA Balancing Failure)
```
=== FAIL DIAGNOSTIC: NUMA Balancing Enabled ===
Expected: NUMA balancing disabled (0)
Found: NUMA balancing enabled (1)
Problem: Kernel automatically migrating pages across NUMA nodes
Impact: Performance degradation, increased latency jitter
Recommended Actions:
  1. Disable immediately: echo 0 | sudo tee /proc/sys/kernel/numa_balancing
  2. Persistent fix - add to /etc/sysctl.conf:
     kernel.numa_balancing=0
  3. Or add to kernel command line: numa_balancing=disable
  4. Reboot or: sudo sysctl -p
```

---

## Phase 3: RDMA & NIC Configuration

**Goal**: Verify network interface parameters and firmware.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **NIC Port Links** | All ports UP | NICs unusable for RDMA traffic |
| **NIC Port Speed** | 400G | Reduced bandwidth |
| **Ethernet MTU** | ≥9000 (Jumbo Frames) | Packet fragmentation, reduced performance |
| **RDMA Active MTU** | ≥4096 (MTU size 5) | Smaller packets, lower efficiency |
| **Auto-Negotiation** | Disabled | Potential link flaps (WARN) |
| **RDMA Device State** | Active | RDMA operations will fail |
| **Firmware Consistency** | Same version on all NICs | Unpredictable behavior, compatibility issues |

### Example Summary Output
```
Phase 3: NIC Port Links (UP): PASS
Phase 3: NIC Port Speed (400G): PASS
Phase 3: Ethernet MTU (>= 9000): PASS
Phase 3: RDMA Active MTU (>= 4096): FAIL - active_mtu < 4096, check RDMA config
Phase 3: Auto-Negotiation (Disabled): PASS
Phase 3: RDMA Device State (Active): PASS
Phase 3: Firmware Consistency: FAIL - firmware mismatch, upgrade all NICs
```

### Manual Verification
```bash
# Check RDMA Device State (Active/LinkUp)
ibstat

# Verify Ethernet MTU (Should be >= 9000)
cat /sys/class/net/<interface>/mtu

# Verify RDMA MTU (Should be >= 4096)
ibv_devinfo | grep mtu

# Check NIC Port Status
nicctl show port

# Verify Firmware Versions
nicctl show version firmware

# Check Auto-Negotiation (Should be off)
ethtool <interface> | grep "Auto-negotiation"
```

### Detailed Diagnostic Example (Firmware Mismatch)
```
=== FAIL DIAGNOSTIC: Firmware Version Mismatch ===
Expected: All NICs running same firmware version
Found: 3 different firmware versions detected
Problem: Inconsistent firmware across NICs
Impact: Unpredictable behavior, potential compatibility issues
Firmware Versions:
  NIC 0: v1.2.3
  NIC 1: v1.2.3
  NIC 2: v1.2.5
  NIC 3: v1.2.4
  ...
Recommended Actions:
  1. Identify target firmware version
  2. Update all NICs to same version
  3. Use nicctl to update firmware
  4. Reboot after firmware update
  5. Verify: nicctl show version firmware
```

---

## Phase 4: Performance & Signal Integrity

**Goal**: Detect physical layer or signal quality issues.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **Port Errors/Drops/Pause** | Zero errors, drops, pause frames | Packet loss, reduced throughput |
| **Signal Integrity (FEC)** | Zero uncorrectable FEC errors | Data corruption, packet loss |
| **PCIe Uncorrectable Errors** | No errors in dmesg | Potential data corruption (WARN) |
| **ECN Activity** | Minimal ECN marks | Performance degraded by congestion (WARN) |

### Example Summary Output
```
Phase 4: Port Errors/Drops/Pause: PASS
Phase 4: Signal Integrity (FEC): FAIL - uncorrectable FEC errors, check cables
Phase 4: PCIe Uncorrectable Errors (dmesg): PASS
Phase 4: ECN Activity (Active QPs): WARN - ECN marks detected, check congestion
```

### Manual Verification
```bash
# Check Port Counters for Errors/Drops
nicctl show port statistics | grep -E "PAUSE|ERR|DROP"

# Check Signal Integrity (BER)
nicctl show port statistics | grep -E "SYMBOL_ERR|UNCOR_FEC|RSFEC_UNCORRECTABLE"

# Check PCIe Errors
dmesg | grep "Uncorrectable"

# Check ECN Activity
nicctl show rdma queue-pair --state active | grep -i ecn
```

### Detailed Diagnostic Example (FEC Failures)
```
=== FAIL DIAGNOSTIC: FEC Uncorrectable Errors ===
Expected: Zero uncorrectable FEC words
Found: Non-zero RSFEC_UNCORRECTABLE_WORD count
Problem: Severe signal integrity issues
Impact: Data corruption, packet loss
FEC Status:
  RSFEC_CORRECTABLE_WORD_CNT: 1234
  RSFEC_UNCORRECTABLE_WORD_CNT: 56
  RSFEC_SYMBOL_ERR_CNT: 789
Recommended Actions:
  1. Check cable quality and seating
  2. Clean fiber optic connectors
  3. Verify transceiver is compatible
  4. Test with known-good cable
  5. Check switch port for errors
  6. Replace cable/transceiver if persistent
```

---

## Phase 5: Resource Health & Cleanup

**Goal**: Ensure the system is clean for new jobs.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **Queue Pairs** | <100 active QPs, no orphaned processes | Resource exhaustion, memory leaks |

### Example Summary Output
```
Phase 5: Resource Health (QP/Orphans): PASS
Phase 5: Resource Health (QP/Orphans): FAIL - high QPs or orphaned procs, clean up
```

### Manual Verification
```bash
# Check for stuck Queue Pairs
rdma res show qp -d

# Check for orphaned processes
ps aux | grep -E 'ib_write_bw|rccl_perf|all_reduce'

# Kill orphaned processes
pkill -9 ib_write_bw
```

### Detailed Diagnostic Example (High QP Count)
```
=== FAIL DIAGNOSTIC: Resource Health Issues ===
Expected: Low QP count (<100 active), no orphaned processes
Found: Total QPs=250, Active=180, Reset=70
Problem: High number of active queue pairs detected
Impact: Resource exhaustion, potential memory leaks
Orphaned Processes:
  user  12345  ... ib_write_bw -d ionic_0 ...
  user  12346  ... rccl_perf --nthreads 8 ...
Recommended Actions:
  1. Kill orphaned processes: pkill -9 ib_write_bw
  2. Check for stuck RDMA connections
  3. Review: rdma res show qp -d
  4. Consider restarting RDMA services if excessive QPs
  5. Investigate application cleanup logic
```

---

## Diagnostic Logging Format

All FAIL and WARN conditions generate detailed diagnostics in the `detail_log` file with this consistent structure:

```
=== [FAIL|WARN] DIAGNOSTIC: <Problem Title> ===
Expected: <what should be>
Found: <what was actually found>
Problem: <why this is an issue>
Impact: <consequences>
<Optional: Detailed Data>
Recommended Actions:
  1. <specific action with command>
  2. <next action>
  3. <verification step>
  ...
```

This format ensures:
- ✅ **Quick Understanding** - What's wrong
- ✅ **Context** - Why it matters
- ✅ **Actionable Steps** - How to fix it
- ✅ **Verification** - How to confirm the fix

---

## Automated Performance Testing

### 1. "Rail-Optimized" Benchmarking Script
To automate the verification of all GPU links, use this script. It tests all NIC #1s, then all NIC #2s, etc., to identify underperforming switches.

```bash
#!/bin/bash
# Define your 9 GPU Nodes
NODES=("node-01" "node-02" "node-03" "node-04" "node-05" "node-06" "node-07" "node-08" "node-09")
# Define the 8 RDMA devices per node (ionic_0 through ionic_7)
DEVICES=("ionic_0" "ionic_1" "ionic_2" "ionic_3" "ionic_4" "ionic_5" "ionic_6" "ionic to_7")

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
| `rdma res show qp` | Resource Health | Checking for stuck queue pairs and connections. |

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

## Fabric-Wide Verification Workflow

To verify a single "Rail" (e.g., NIC #1 on all 9 nodes), follow this flow using both Host and Switch tools:

| Step | Level | Tool | Goal |
|---|---|---|---|
| **1. Physical** | Host | `ibstat` | Confirm all 72 NICs are `LinkUp`. |
| **2. Physical** | Switch | `show interface status` | Verify speeds (400G) and cable presence. |
| **3. Logical** | Switch | `show bgp summary` | Ensure fabric routing is established. |
| **4. Bandwidth** | Host | `ib_write_bw` | Run the rail-optimized script (see above). |
| **5. Congestion** | Switch | `show priority-flow-control watch` | Check for PFC storms during the bandwidth test. |
| **6. Errors** | Host | `ethtool -S` | Check for `rx_discards_phy` or symbol errors. |

> **Pro-Tip: Automated Cloud Verification**
> For 72 GPUs, manual testing is tedious. Use a simple bash loop to run `ib_write_bw` across your nodes, or use an open-source tool like NVIDIA's ClusterKit or NCCL-tests (`all_reduce_perf`) to saturate all 72 links simultaneously. This is the only way to find "hidden" congestion in your Spine/Superspine layer.

---

## 25 Comprehensive Health Checks

The `net_debug.yaml` playbook performs **25 comprehensive checks** across all phases:

### ✅ Phase 1: Software Stack & Environment (4 checks)
1. Software Stack (RCCL/UCX)
2. Ionic Driver Loaded
3. TAWK-IPC DKMS Installed
4. System Ulimits

### ✅ Phase 2: Host System & PCIe Health (8 checks)
5. PCIe Link (Gen4 x16)
6. NUMA Balancing
7. PCIe ACS
8. CPU Governor
9. Transparent Huge Pages
10. PCIe Advanced (Relaxed Ordering)
11. PCIe Advanced (MPS/MRRS)
12. PCIe ASPM
13. CPU SMT

### ✅ Phase 3: RDMA & NIC Configuration (7 checks)
14. NIC Port Links
15. NIC Port Speed
16. Ethernet MTU
17. RDMA Active MTU
18. Auto-Negotiation
19. RDMA Device State
20. Firmware Consistency

### ✅ Phase 4: Performance & Signal Integrity (4 checks)
21. Port Errors/Drops/Pause
22. Signal Integrity (FEC)
23. PCIe Uncorrectable Errors
24. ECN Activity

### ✅ Phase 5: Resource Health (1 check)
25. Resource Health (QP/Orphans)

**Every check provides:**
- Concise PASS/FAIL/WARN summary
- Detailed diagnostic information for failures
- Specific remediation steps with exact commands

---

## Future Enhancements (Missing Features)

The following features require a centralized controller or specific hardware support not currently present:

- [ ] **Routing Correctness / Credit-Loops**: Requires a global routing solver/verifier to analyze switch tables.
- [ ] **SHARP / SHIELD Trees**: Specific to propriety In-Network Computing features; not currently accessible via standard shells.
- [ ] **IB Partition Checks**: P_Key table validation is specific to InfiniBand; equivalent VLAN/VXLAN validation is not yet implemented.
- [ ] **Real-time Event Monitoring**: The current toolset is snapshot-based. A daemonized collector would be needed for real-time traps.
