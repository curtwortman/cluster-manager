# Switch Diagnostics & Fabric Troubleshooting Handbook (SWITCH_DEBUG)

This guide serves as a comprehensive handbook for diagnosing, validating, and debugging 3-tier Layer 3 Ethernet/RoCE fabrics (Leaf, Spine, Superspine) running SONiC OS. It provides a phased engineering approach for identifying root causes with detailed diagnostic outputs.

## Fabric Architecture Overview

The target topology consists of a **3-Tier CLOS Network**:
*   **Tier 1 (Leaf)**: Connected to GPU Nodes.
*   **Tier 2 (Spine)**: Interconnects Leaves.
*   **Tier 3 (Superspine)**: Global interconnect.

We employ a **Distributed Discovery** model:
1.  **Distributed Collection**: Ansible playbooks (`switch_info.yaml`, `switch_debug.yaml`, `net_debug.yaml`) run in parallel to gather local state and perform automated health checks.
2.  **Centralized Aggregation**: `fabric_check.py` stitches this data together to form a global view.

---

## Usage

### Running Switch Diagnostics

```bash
# Run comprehensive health checks on all switches
ansible-playbook switch_debug.yaml

# Test specific phases only
ansible-playbook switch_debug.yaml --tags phase1
ansible-playbook switch_debug.yaml --tags phase2
ansible-playbook switch_debug.yaml --tags phase3,phase4

# Run optimization compliance checks
ansible-playbook switch_debug.yaml --tags phase5
```

### Output Files

Each playbook run generates two types of output:

**Summary (Console Output):**
- Concise PASS/FAIL/WARN status for each check
- Quick assessment of switch health
- Location of detailed diagnostic logs

**Detailed Diagnostics (`results/switch_debug/<hostname>/switch_debug_details.<timestamp>.log`):**
- Comprehensive diagnostic information for every FAIL/WARN condition
- Expected vs. Found configurations
- Problem descriptions and impact analysis
- Specific troubleshooting actions with exact SONiC commands

---

## Phase 1: Basic Health (Physical & Data Link)

**Goal**: Ensure all physical links are UP, stable, and operating at the correct speed (400G).

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **Zombie Links** | All Admin UP links are Oper UP | Physical layer issues, unusable links |
| **Port Speeds** | All ports at 400G | Reduced bandwidth, possible breakout misconfiguration |

### Example Summary Output
```
Phase 1: Zombie Links (Admin UP/Oper DOWN): PASS
Phase 1: Port Speeds (Expected 400G): FAIL - speed mismatch, check breakout config
```

### Manual Verification

#### Switch Side (SONiC)
```bash
# Check interface status
show interfaces status
# Verify Speed (400G) and Admin/Oper Status (UP/UP)

# Check transceiver presence
show interfaces transceiver presence
# Look for "Not Present" or bad EEPROM reads

# Check link flapping
show interface counters -a | grep -E "Down"
# High "LinkDown" counts indicate flapping cable or bad lane
```

#### Host Side (GPU Nodes)
```bash
# Physical link state
ibstat | grep "State:"
# Expected: State: Active (on all ports)

# Module/Cable health
ethtool -m <interface>
# Check for temperature/voltage alarms
```

### Detailed Diagnostic Example (Zombie Links)
```
=== FAIL DIAGNOSTIC: Zombie Links Detected ===
Expected: All interfaces with Admin=UP should have Oper=UP
Found: Links administratively enabled but operationally down
Problem: Physical layer issues preventing link establishment
Affected Interfaces:
  Ethernet0   up    down   400G
  Ethernet8   up    down   400G
Recommended Actions:
  1. Check cable seating on both ends
  2. Verify transceiver is properly inserted
  3. Check for transceiver faults: show interfaces transceiver dom
  4. Verify remote peer interface is admin UP
  5. Check LLDP neighbors to confirm expected peer
```

---

## Phase 2: Network & Routing (BGP/ECMP)

**Goal**: Verify that Layer 3 routing is established and equal-cost multipath (ECMP) is functioning.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **BGP Sessions** | All neighbors in Established state | Routing underlay not converged |
| **ECMP Paths** | Multiple routes detected for destinations | Traffic not load-balanced |

### Example Summary Output
```
Phase 2: BGP Sessions established: FAIL - sessions down, check neighbors/ASN
Phase 2: ECMP Paths detected: FAIL - no multipath routes, check BGP
```

### Manual Verification
```bash
# BGP Summary (Underlay)
show ip bgp summary
# Check "State/PfxRcd". Should be numeric (e.g., "123")
# If "Active" or "Connect", the session is down

# Route Counts (Multipath)
show ip route
# Ensure expected number of ECMP paths (e.g., 32 or 64)

# EVPN Status (if applicable)
show bgp l2vpn evpn
# Verify Type-2 routes (MAC/IP) are being learned

# Routing Policies
show route-map
# Verify maps correctly permit/deny prefixes
```

### Detailed Diagnostic Example (BGP Sessions Down)
```
=== FAIL DIAGNOSTIC: BGP Sessions Down ===
Expected: All BGP neighbors in Established state (numeric PfxRcd)
Found: BGP neighbors in Active, Connect, or Idle state
Problem: Routing underlay not fully converged
Affected Neighbors:
  10.1.1.1    Active    0
  10.1.1.2    Connect   0
Recommended Actions:
  1. Verify IP connectivity: ping <neighbor-ip>
  2. Check ASN configuration matches on both sides
  3. Verify BGP neighbor config: vtysh -c 'show run bgp'
  4. Check for firewalls blocking TCP 179
  5. Review BGP logs: show logging | grep bgp
```

---

## Phase 3: Performance & Congestion (RDMA/PFC)

**Goal**: Ensure the fabric is "Lossless" and congestion-free for RDMA traffic.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **Interface Errors/Drops** | Zero errors and drops | Signal integrity issues, packet loss |
| **PFC Activity** | Minimal PFC frames (RX=0, TX=0) | Network congestion, backpressure |

### Example Summary Output
```
Phase 3: Interface Errors/Drops: PASS
Phase 3: PFC Activity (RX: 0, TX: 0): FAIL - PFC backpressure, check congestion
```

### Manual Verification

#### Switch Buffers & PFC
```bash
# PFC Counters
show pfc counters
# Look for climbing "RX Pause" or "TX Pause" counters
# Rx Pause climbing on Leaf = Bottleneck in Spine
# Tx Pause climbing on Leaf = Host backpressuring switch

# Queue Drops
show queue counters
# "DROPS" should be 0 on lossless queues (UC3)
# Drops mean PFC failed to trigger fast enough

# Error Counters (Signal Integrity)
show interface counters errors
# Rx/Tx Err should be 0
# Symbol Errors indicate bad fiber/optical lanes
```

### Detailed Diagnostic Example (PFC Activity)
```
=== FAIL DIAGNOSTIC: PFC Activity Detected ===
Expected: Zero PFC frames (RX=0, TX=0) under normal operation
Found: RX=12345, TX=6789
Problem: Network congestion triggering flow control
  - RX PFC > 0: This switch receiving backpressure from downstream
    Indicates congestion in spine or superspine layers
  - TX PFC > 0: This switch sending backpressure upstream
    Indicates local buffer filling or host congestion
Recommended Actions:
  1. Check queue depths: show queue watermark
  2. Verify buffer configuration: show buffer priority-group
  3. Check for queue drops: show queue counters
  4. Review WRED/ECN thresholds: show qos wred-policy ROCE
  5. Monitor for PFC storms: watch 'show pfc counters'
```

---

## Phase 4: Signal Integrity & Error Analysis

**Goal**: Detect physical layer or signal quality issues.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **RX ERR Count** | Zero receive errors | Data corruption possible |
| **TX ERR Count** | Zero transmit errors | Data corruption possible |
| **RX DRP Count** | Zero receive drops | Packet loss |
| **TX DRP Count** | Zero transmit drops | Packet loss |
| **RX OVR Count** | Zero receive overruns | Buffer exhaustion |
| **TX OVR Count** | Zero transmit overruns | Buffer exhaustion |
| **FEC Enabled** | FEC active on all 400G/200G ports | Higher bit error rate (WARN) |

### Example Summary Output
```
Phase 4: RX ERR Count (0): PASS
Phase 4: TX ERR Count (0): PASS
Phase 4: RX DRP Count (0): PASS
Phase 4: TX DRP Count (0): PASS
Phase 4: RX OVR Count (0): PASS
Phase 4: TX OVR Count (0): PASS
Phase 4: FEC Enabled on Ports: WARN - FEC disabled on some ports, check transceiver compatibility
```

### Manual Verification
```bash
# Check detailed error counters
show interface counters detailed

# Check FEC status
show interfaces status | grep -i fec

# Check for CRC errors
show interface counters | grep -i crc

# Monitor symbol error rate
show interfaces transceiver dom
```

### Detailed Diagnostic Example (FEC Disabled Warning)
```
=== WARN DIAGNOSTIC: FEC Disabled on Some Ports ===
Expected: FEC (RS or FC) enabled on all 400G/200G interfaces
Found: 4 interfaces without FEC
Warning: FEC provides error correction critical for high-speed links
Impact: Higher bit error rate, potential link instability
Recommended Actions:
  1. Check transceiver compatibility with RS-FEC
  2. Verify config: show interfaces status | grep -v rs
  3. Enable FEC if supported: config interface <if> fec rs
  4. Some DAC cables may not support FEC (acceptable)
```

---

## Phase 5: Optimization & Compliance

**Goal**: Verify QoS configurations match recommended RoCEv2 settings.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **WRED ROCE Policy - Min Threshold** | 256 | Suboptimal ECN marking |
| **WRED ROCE Policy - Max Threshold** | 1024 | Suboptimal ECN marking |
| **WRED ROCE Policy - Drop Probability** | 20% | Excessive drops or no drops |
| **WRED ROCE Policy - ECN** | Green (enabled) | No congestion signaling |
| **PFC Configuration - Priorities** | [3, 4] | Wrong traffic classes protected |
| **PFC Configuration - Watchdog** | Drop action with detect/restore timers | PFC deadlocks possible |
| **ARS Adaptive Routing** | flowlet-quality mode | Suboptimal path selection |
| **UC3 Queue Health** | Zero drops | PFC not triggering correctly (WARN) |
| **Config DB Consistency** | Entries present | Configuration issues |
| **Telemetry Service** | Active | Limited observability (WARN) |

### Example Summary Output
```
Phase 5: WRED ROCE Policy - Min Threshold (256): PASS
Phase 5: WRED ROCE Policy - Max Threshold (1024): FAIL - check threshold config
Phase 5: WRED ROCE Policy - Drop Probability (20%): PASS
Phase 5: WRED ROCE Policy - ECN Green: FAIL - ECN not enabled
Phase 5: PFC Configuration - Priorities ([3, 4]): PASS
Phase 5: PFC Configuration - Watchdog (drop, detect=200ms, restore=400ms): FAIL - watchdog not configured
Phase 5: ARS Adaptive Routing (Expected: mode=flowlet-quality): FAIL - wrong ARS mode
Phase 5: UC3 Queue Health (Expected: 0 drops): WARN - drops detected, check PFC
Phase 5: Config DB Consistency (Current: 1298 ROCE/ARS entries): PASS
Phase 5: Telemetry Service (Expected: active | Current: active): PASS
```

### Phase 5 Compliance Report

The playbook also generates a detailed compliance report:

```
========== Phase 5 Optimization Compliance (Rail-1-L1: leaf) ==========
WRED ROCE Policy:
  - Min Threshold (256): PASS
  - Max Threshold (1024): FAIL - check threshold config
  - Drop Probability (20%): PASS
  - ECN Green: FAIL - ECN not enabled
PFC Configuration:
  - Priorities [3, 4]: PASS
  - Watchdog (drop): FAIL - watchdog not configured
ARS Adaptive Routing:
  - Mode (flowlet-quality): FAIL - wrong ARS mode
QoS Buffers:
  - UC3 Queue Health: WARN - drops detected, check PFC
System:
  - Config DB Entries: 1298 (PASS)
  - Telemetry: PASS
================================================================================
```

### Manual Verification
```bash
# Check WRED Policy
show qos wred-policy ROCE

# Check PFC Configuration
show pfc priority

# Check ARS Configuration
show ars

# Check Queue Counters
show queue counters

# Check Telemetry
systemctl status telemetry

# Review Config DB
redis-cli -n 4 keys "*ROCE*"
redis-cli -n 4 keys "*ARS*"
```

### Detailed Diagnostic Example (WRED Policy Mismatch)
```
=== FAIL DIAGNOSTIC: WRED ROCE Policy Mismatch ===
Expected Configuration:
  - minimum-threshold: 256
  - maximum-threshold: 1024
  - drop-probability: 20%
  - ecn: green
Current Configuration:
  minimum-threshold: 128
  maximum-threshold: 512
  drop-probability: 10%
  ecn: none
Problem: WRED/ECN thresholds not optimized for RoCEv2 lossless operation
Impact: Suboptimal congestion signaling, potential packet drops
Recommended Actions:
  1. Apply correct WRED policy: config qos wred-policy ROCE
  2. Set thresholds based on BDP calculation
  3. Enable ECN for RoCE queues
  4. Verify: show qos wred-policy ROCE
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
  1. <specific SONiC command or action>
  2. <next action>
  3. <verification step>
  ...
```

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

## Fabric-Wide Verification Workflow

To verify a single "Rail" (e.g., NIC #1 on all nodes), follow this flow:

| Step | Level | Tool | Goal |
|---|---|---|---|
| **1. Physical** | Host | `ibstat` | Confirm all NICs are `LinkUp`. |
| **2. Physical** | Switch | `show interface status` | Verify speeds (400G) and cable presence. |
| **3. Logical** | Switch | `show bgp summary` | Ensure fabric routing is established. |
| **4. Bandwidth** | Host | `ib_write_bw` | Run rail-optimized bandwidth tests. |
| **5. Congestion** | Switch | `show priority-flow-control watch` | Check for PFC storms during tests. |
| **6. Errors** | Switch | `show interface counters errors` | Check for symbol errors or drops. |
| **7. QoS** | Switch | `show qos wred-policy ROCE` | Verify ECN/WRED configuration. |

---

## Tool Reference & Feature Matrix

The following playbooks map to the debugging phases:

| Debug Phase | Primary Playbook | Key Checks |
| :--- | :--- | :--- |
| **Automated Root Cause** | `switch_debug.yaml` | 19 comprehensive checks across 5 phases |
| **Automated Root Cause** | `net_debug.yaml` | 25 comprehensive checks across 5 phases |
| **1. Basic Health** | `switch_info.yaml` | Interfaces UP, Transceivers Present |
| **2. Routing** | `switch_info.yaml` | BGP Neighbors, Route Counts |
| **3. Congestion** | `switch_info.yaml` | `show pfc counters`, Queue Drops |
| **4. Workload** | Manual / Script | `ib_write_bw`, `rping` |
| **Configuration Backup** | `switch_config.yaml` (default) | Save running ConfigDB to JSON |
| **Configuration Restore** | `switch_config.yaml --tags load` | Load configs with merge or replace |

### Switch Debug Check Summary (19 Checks)

#### ✅ Phase 1: Physical Layer (2 checks)
1. Zombie Links (Admin UP/Oper DOWN)
2. Port Speeds (400G)

#### ✅ Phase 2: Routing Layer (2 checks)
3. BGP Sessions Established
4. ECMP Paths Detected

#### ✅ Phase 3: Congestion & Errors (2 checks)
5. Interface Errors/Drops
6. PFC Activity

#### ✅ Phase 4: Signal Integrity (7 checks)
7. RX ERR Count
8. TX ERR Count
9. RX DRP Count
10. TX DRP Count
11. RX OVR Count
12. TX OVR Count
13. FEC Enabled on Ports

#### ✅ Phase 5: QoS Optimization (6 checks)
14. WRED ROCE Policy - Min Threshold
15. WRED ROCE Policy - Max Threshold
16. WRED ROCE Policy - Drop Probability
17. WRED ROCE Policy - ECN Green
18. PFC Configuration - Priorities
19. PFC Configuration - Watchdog
20. ARS Adaptive Routing Mode
21. UC3 Queue Health (WARN)
22. Config DB Consistency
23. Telemetry Service (WARN)

**Every check provides:**
- Concise PASS/FAIL/WARN summary
- Detailed diagnostic information for failures
- Specific remediation steps with exact SONiC commands

### Feature Matrix (Implemented)

| Feature | Implementation | Tool |
| :--- | :--- | :--- |
| **Fabric Sweep** | Distributed LLDP + Global Check | `switch_info.yaml` |
| **Duplicate GUIDs** | Global Aggregation | `fabric_check.py` |
| **Zombie Links** | Phy UP / Proto DOWN detection | `switch_debug.yaml` |
| **BGP Status** | Session state and ECMP validation | `switch_debug.yaml` |
| **PFC Monitoring** | Real-time backpressure detection | `switch_debug.yaml` |
| **Signal Integrity** | FEC and error counter monitoring | `switch_debug.yaml` |
| **QoS Compliance** | WRED/PFC/ARS configuration validation | `switch_debug.yaml` |
| **Bit Error Rate** | Symbol Error Monitoring | `net_debug.yaml` |
| **RDMA Tuning** | DCQCN, ECN, QoS Config Dump | Both playbooks |

---

## Future Enhancements

- [ ] **Automated WRED/PFC Configuration**: Apply recommended settings automatically
- [ ] **Real-time PFC Storm Detection**: Daemonized monitoring with alerts
- [ ] **Credit-Loop Detection**: Advanced routing table analysis
- [ ] **Historical Trend Analysis**: Track counter changes over time
- [ ] **Correlation with Host Events**: Cross-reference switch and host issues
