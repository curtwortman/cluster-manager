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
# Run comprehensive health checks in RoCEv2 mode (default)
ansible-playbook playbooks/networking/switch_debug.yaml

# Run in UEC mode (Ultra Ethernet with packet spray)
ansible-playbook switch_debug.yaml -e "uec=true"

# Customize GPU subnet for ECMP validation
ansible-playbook playbooks/networking/switch_debug.yaml -e "gpu_subnet=192.168.0.0/16"

# Test specific phases only
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase1
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase2
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase3,phase4

# Run optimization compliance checks (mode-specific)
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase5
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase5 -e "uec=true"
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

## Phase 5: Optimization & Compliance (Mode-Specific)

**Goal**: Verify QoS configurations match recommended settings for the active networking mode.

### Mode Selection

The playbook supports two distinct operating modes controlled by the `uec` variable:

- **RoCEv2 Mode (`uec: false`)**: Lossless Ethernet with PFC, DCQCN, and ECN
- **UEC Mode (`uec: true`)**: Ultra Ethernet with packet spraying and lossy transport

### RoCEv2 Mode Checks (uec: false)

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **WRED ROCE Policy - Min Threshold** | 256 cells | Suboptimal ECN marking |
| **WRED ROCE Policy - Max Threshold** | 1024 cells | Suboptimal ECN marking |
| **WRED ROCE Policy - Drop Probability** | Low (20%) | Excessive drops or no ECN |
| **WRED ROCE Policy - ECN** | Green (enabled) | No congestion signaling |
| **CONFIG_DB WRED Min** | 256KB persisted | Configuration not saved |
| **CONFIG_DB WRED Max** | 1024KB persisted | Configuration not saved |
| **CONFIG_DB ECN Green** | green persisted | Configuration not saved |
| **PFC Priorities** | [3, 4] | Wrong traffic classes protected |
| **PFC Watchdog** | Drop action enabled | PFC deadlocks possible |
| **PFC Watchdog Detect Timer** | 200ms | Delayed storm detection |
| **PFC Watchdog Restore Timer** | 400ms | Slow recovery from storms |
| **ARS Adaptive Routing** | flowlet-quality mode | Suboptimal path selection |
| **UC3 Queue Health** | Zero drops | PFC not triggering correctly (WARN) |

### UEC Mode Checks (uec: true)

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **WRED UEC Policy - Min Threshold** | 64 cells (shallow) | Deep queues, high latency |
| **WRED UEC Policy - Max Threshold** | 256 cells (moderate) | Excessive queuing delay |
| **WRED UEC Policy - Drop Probability** | 5% (non-zero) | No drop signaling |
| **WRED UEC Policy - ECN** | Green (enabled) | Missing congestion signal |
| **PFC Configuration** | Disabled on all UEC queues | Unexpected flow control |
| **PFC Suppression** | Zero PFC frames (RX+TX=0) | PFC misconfiguration |
| **ARS Adaptive Routing** | packet-spray mode | Wrong spray behavior |
| **CONFIG_DB ARS Profile** | packet-spray persisted | Configuration not saved |
| **DLB Hardware Spray Health** | Hardware groups active | Spray not functioning |
| **UEC Queue Health** | ECN marks + low drops | Excessive drops or no ECN |

### Common Checks (Both Modes)

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **Config DB Consistency** | Expected entry count (~1298) | Configuration issues |
| **Telemetry Service** | Active | Limited observability (WARN) |

### Example Summary Output (RoCEv2 Mode)

```
Phase 5: WRED ROCE Policy - Min Threshold (256): PASS
Phase 5: WRED ROCE Policy - Max Threshold (1024): FAIL - check threshold config
Phase 5: WRED ROCE Policy - Drop Probability (20%): PASS
Phase 5: WRED ROCE Policy - ECN Green: FAIL - ECN not enabled
Phase 5: CONFIG_DB WRED Min (256KB): PASS
Phase 5: CONFIG_DB WRED Max (1024KB): FAIL - mismatch or missing
Phase 5: CONFIG_DB ECN Green: FAIL - not enabled
Phase 5: PFC Configuration - Priorities ([3, 4]): PASS
Phase 5: PFC Configuration - Watchdog (drop, detect=200ms, restore=400ms): PASS
Phase 5: PFC Watchdog Detect Timer: PASS (200ms)
Phase 5: PFC Watchdog Restore Timer: PASS (400ms)
Phase 5: ARS Adaptive Routing (Expected: mode=flowlet-quality): PASS
Phase 5: UC3 Queue Health (Expected: 0 drops): WARN - drops detected, check PFC
Phase 5: Config DB Consistency (Current: 1298 ROCE/ARS entries): PASS
Phase 5: Telemetry Service (Expected: active | Current: active): PASS
```

### Example Summary Output (UEC Mode)

```
Phase 5: WRED UEC Policy - Min Threshold (64): PASS
Phase 5: WRED UEC Policy - Max Threshold (256): PASS
Phase 5: WRED UEC Policy - Drop Probability (5%): PASS
Phase 5: WRED UEC Policy - ECN Green: PASS
Phase 5: PFC Configuration: FAIL - PFC enabled on UEC queues, must be disabled
Phase 5: PFC Suppression (UEC): PASS - zero PFC frames
Phase 5: ARS Adaptive Routing (Expected: mode=packet-spray): PASS
Phase 5: DLB Spray Health (UEC): WARN - bcmcmd unavailable or no DLB groups
Phase 5: UEC Queue Health (Expected: ECN marks with low drops): PASS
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

### Switch Debug Check Summary (48 Total Checks)

The playbook performs **48 comprehensive health checks** across 5 phases, with mode-specific logic for RoCEv2 vs UEC:

#### ✅ Phase 1: Physical Layer (2 checks)
1. Zombie Links (Admin UP/Oper DOWN) - Both modes
2. Port Speeds (400G) - Both modes

#### ✅ Phase 2: Routing Layer (3 checks)
3. BGP Sessions Established - Both modes
4. ECMP Paths Detected - Both modes (WARN bypass in UEC)
5. GPU Subnet ECMP Paths - Both modes (NEW)

#### ✅ Phase 3: Congestion & Errors (3 checks)
6. Interface Errors/Drops - Both modes
7. PFC Activity (RoCE: modest/balanced expected) - RoCE mode
8. PFC Activity (UEC: zero PFC expected) - UEC mode

#### ✅ Phase 4: Signal Integrity (12 checks)
9. RX ERR Count - Both modes
10. TX ERR Count - Both modes
11. RX DRP Count (RoCE: strict zero) - RoCE mode
12. TX DRP Count (RoCE: strict zero) - RoCE mode
13. RX DRP Count (UEC: tolerated) - UEC mode
14. TX DRP Count (UEC: tolerated) - UEC mode
15. RX OVR Count - Both modes
16. TX OVR Count - Both modes
17. FEC Enabled on Ports - Both modes
18. FEC Uncorrected Errors (NEW) - Both modes
19. FEC Mode (RS-FEC) (NEW) - Both modes
20. DCN Counters (NEW) - UEC mode only

#### ✅ Phase 5: QoS Optimization (28 checks)

**WRED Policy Validation (11 checks):**
21. WRED ROCE Min Threshold - RoCE mode
22. WRED ROCE Max Threshold - RoCE mode
23. WRED ROCE Drop Probability - RoCE mode
24. WRED ROCE ECN Green - RoCE mode
25. CONFIG_DB WRED Min (NEW) - RoCE mode
26. CONFIG_DB WRED Max (NEW) - RoCE mode
27. CONFIG_DB ECN Green (NEW) - RoCE mode
28. WRED UEC Min Threshold (NEW) - UEC mode
29. WRED UEC Max Threshold (NEW) - UEC mode
30. WRED UEC Drop Probability (NEW) - UEC mode
31. WRED UEC ECN Green (NEW) - UEC mode

**PFC Configuration (6 checks):**
32. PFC Priorities [3, 4] - RoCE mode
33. PFC Watchdog Action - RoCE mode
34. PFC Watchdog Detect Timer (NEW) - RoCE mode
35. PFC Watchdog Restore Timer (NEW) - RoCE mode
36. PFC Disabled (NEW) - UEC mode
37. PFC Suppression (zero frames) (NEW) - UEC mode

**Adaptive Routing (4 checks):**
38. ARS Mode (flowlet-quality) - RoCE mode
39. ARS Mode (packet-spray) (NEW) - UEC mode
40. CONFIG_DB ARS Profile (NEW) - UEC mode
41. DLB Hardware Spray Health (NEW) - UEC mode

**Policy-Based Routing (1 check):**
42. PBR Policies (NEW) - Both modes

**Queue Health (2 checks):**
43. UC3 Queue Health (zero drops) - RoCE mode
44. UEC Queue Health (ECN + low drops) (NEW) - UEC mode

**System Validation (2 checks):**
45. Config DB Consistency - Both modes
46. Telemetry Service - Both modes

**TOTAL BREAKDOWN:**
- **Core checks (both modes):** 34 checks
- **RoCE-specific checks:** 14 checks
- **UEC-specific checks:** 14 checks
- **Total unique checks:** 48 checks

**(NEW)** indicates checks added for UEC mode support and enhanced validation.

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

## Comprehensive Health Check Matrix

This table documents all health checks performed by `switch_debug.yaml`, showing mode applicability, SONiC commands, validation logic, and pass/warn/fail criteria.

| Mode | Check                  | Target                          | Logic                                                  | Pass/Warn/Fail Criteria                                                              |
| ---- | ---------------------- | ------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------------------ |
| Both | Zombie Links           | show interfaces status          | Parse ports with admin UP/oper DOWN in AI fabric       | PASS: None detected<br>WARN: N/A<br>FAIL: Any detected - check cabling/optics          |
| Both | Port Speeds            | show interfaces status          | Verify speed=400G (or expected breakout) on AI ports   | PASS: All at expected speed<br>WARN: N/A<br>FAIL: Mismatched/downlinks               |
| Both | BGP Sessions           | show bgp summary                | Count Established sessions vs expected neighbors       | PASS: All required Established<br>WARN: Some idle<br>FAIL: Sessions down             |
| Both | ECMP Paths             | show ip route \<AI-subnet\>       | Count multipath next-hops per key subnet               | PASS: Expected fan-out (>=N paths)<br>WARN: Reduced<br>FAIL: Single path        |
| Both | GPU Subnet ECMP        | show ip route \<gpu_subnet\>      | Count nexthop entries for AI fabric subnet             | PASS: >= 2 paths detected<br>WARN: Single path or no route<br>FAIL: N/A |
| Both | Interface Errors/Drops | show interfaces counters        | Track delta CRC/errors/discards over sample window     | PASS: Near-zero increment<br>WARN: Low/static rate<br>FAIL: Growing errors         |
| RoCE | PFC Activity           | show pfc counters               | Compare RX/TX pause frames on RoCE priority under load | PASS: Modest, balanced RX/TX<br>WARN: Zero under load<br>FAIL: Excessive/storm   |
| UEC  | PFC Activity           | show pfc counters               | Verify zero PFC on UEC queues/priorities               | PASS: RX:0, TX:0<br>WARN: N/A<br>FAIL: Any PFC detected                     |
| Both | RX ERR Count           | show interfaces counters        | Sum RX errors across AI ports                          | PASS: 0<br>WARN: Low/static<br>FAIL: Incrementing rapidly                          |
| Both | TX ERR Count           | show interfaces counters        | Sum TX errors across AI ports                          | PASS: 0<br>WARN: Low/static<br>FAIL: Incrementing rapidly                          |
| RoCE | RX DRP Count           | show interfaces counters        | Sum RX drops across AI ports                           | PASS: 0<br>WARN: Occasional<br>FAIL: Persistent/high                               |
| RoCE | TX DRP Count           | show interfaces counters        | Sum TX drops across AI ports                           | PASS: 0<br>WARN: Occasional<br>FAIL: Persistent/high                               |
| UEC  | RX DRP Count           | show interfaces counters        | Sum RX drops across AI ports                           | PASS: 0<br>INFO: Drops tolerated in UEC<br>FAIL: N/A                               |
| UEC  | TX DRP Count           | show interfaces counters        | Sum TX drops across AI ports                           | PASS: 0<br>INFO: Drops tolerated in UEC<br>FAIL: N/A                               |
| Both | RX OVR Count           | show interfaces counters        | Sum RX overruns across AI ports                        | PASS: 0<br>WARN: Few<br>FAIL: Growing under load                                   |
| Both | TX OVR Count           | show interfaces counters        | Sum TX overruns across AI ports                        | PASS: 0<br>WARN: Few<br>FAIL: Growing under load                                   |
| Both | FEC Enabled            | show interfaces status          | Check FEC mode on all AI ports                         | PASS: Enabled everywhere<br>WARN: Some disabled<br>FAIL: Most disabled           |
| Both | FEC Uncorrected Errors | show interfaces fec status      | Parse Uncorrected column, fail if > 0                  | PASS: Zero uncorrected errors<br>WARN: N/A<br>FAIL: Uncorrected errors detected |
| Both | FEC Mode (RS-FEC)      | show interfaces fec status      | Verify all active ports use RS-FEC                     | PASS: All ports RS-FEC<br>WARN: N/A<br>FAIL: Non-RS FEC detected |
| UEC  | DCN Counters           | show queue counters \| grep dcn  | Check for Drop Congestion Notification signals        | PASS: DCN signaling active<br>INFO: DCN not exposed<br>FAIL: N/A |
| RoCE | WRED Min Threshold     | show qos wred-policy ROCE       | Verify RoCE queue min thresh=256 cells                 | PASS: 256<br>WARN: N/A<br>FAIL: Mismatch - check DCQCN headroom                  |
| RoCE | WRED Max Threshold     | show qos wred-policy ROCE       | Verify RoCE queue max thresh=1024 cells                | PASS: 1024<br>WARN: N/A<br>FAIL: Mismatch                                        |
| RoCE | WRED Drop Probability  | show qos wred-policy ROCE       | Verify RoCE queue drop prob low (0-5%)                 | PASS: Low<br>WARN: N/A<br>FAIL: High (e.g. 20%) - use ECN not drops              |
| RoCE | WRED ECN Green         | show qos wred-policy ROCE       | Verify ECN enabled on RoCE queue                       | PASS: Enabled<br>WARN: N/A<br>FAIL: Disabled                                 |
| RoCE | CONFIG_DB WRED Min     | cat /etc/sonic/config_db.json   | Verify WRED_PROFILE.ROCE.green_min_threshold=256       | PASS: 256KB<br>WARN: N/A<br>FAIL: Mismatch or missing |
| RoCE | CONFIG_DB WRED Max     | cat /etc/sonic/config_db.json   | Verify WRED_PROFILE.ROCE.green_max_threshold=1024      | PASS: 1024KB<br>WARN: N/A<br>FAIL: Mismatch or missing |
| RoCE | CONFIG_DB ECN Green    | cat /etc/sonic/config_db.json   | Verify WRED_PROFILE.ROCE.ecn=green                     | PASS: green<br>WARN: N/A<br>FAIL: Not enabled |
| UEC  | WRED Min Threshold     | show qos wred-policy UEC        | Verify UEC queue min thresh low (shallow)              | PASS: Low value (64)<br>WARN: N/A<br>FAIL: Too high - deep queues                |
| UEC  | WRED Max Threshold     | show qos wred-policy UEC        | Verify UEC queue max thresh moderate                   | PASS: Moderate (256)<br>WARN: N/A<br>FAIL: Too high                               |
| UEC  | WRED Drop Probability  | show qos wred-policy UEC        | Verify UEC queue drop prob non-zero (tolerable drops)  | PASS: Non-zero (5%)<br>WARN: N/A<br>FAIL: Zero - needs drops for congestion signal |
| UEC  | WRED ECN Green         | show qos wred-policy UEC        | Verify ECN enabled on UEC queue                        | PASS: Enabled<br>WARN: N/A<br>FAIL: Disabled                                |
| RoCE | PFC Priorities         | show pfc priority               | Verify PFC on expected priorities (e.g. [3, 4])        | PASS: [3, 4]<br>WARN: N/A<br>FAIL: Wrong priorities                                      |
| RoCE | PFC Watchdog           | show pfcwd config               | Verify watchdog drop, detect=200ms, restore=400ms      | PASS: Configured correctly<br>WARN: N/A<br>FAIL: Missing/misconfig                   |
| RoCE | PFC Watchdog Detect    | show pfcwd config               | Parse and validate detect timer                        | PASS: 200ms<br>WARN: N/A<br>FAIL: Not 200ms |
| RoCE | PFC Watchdog Restore   | show pfcwd config               | Parse and validate restore timer                       | PASS: 400ms<br>WARN: N/A<br>FAIL: Not 400ms |
| UEC  | PFC Disabled           | show pfc priority               | Verify no PFC on UEC priorities                        | PASS: None enabled<br>WARN: N/A<br>FAIL: PFC on UEC queues                    |
| UEC  | PFC Suppression        | show pfc counters               | Sum all RX+TX PFC frames, must be zero                 | PASS: Zero PFC frames<br>WARN: N/A<br>FAIL: PFC frames detected |
| RoCE | ARS Adaptive Routing   | show ars                        | Verify mode=flowlet-quality                            | PASS: flowlet-quality<br>WARN: N/A<br>FAIL: Mode mismatch                       |
| UEC  | ARS Adaptive Routing   | show ars                        | Verify mode=packet-spray                               | PASS: packet-spray<br>WARN: N/A<br>FAIL: Mode mismatch                       |
| UEC  | CONFIG_DB ARS Profile  | cat /etc/sonic/config_db.json   | Verify ARS_PROFILE mode field                          | PASS: packet-spray mode<br>WARN: N/A<br>FAIL: Mode mismatch |
| UEC  | DLB Hardware Spray     | docker exec syncd bcmcmd "dlb stat show" | Verify hardware-level DLB groups active     | PASS: Hardware spray active<br>WARN: bcmcmd unavailable<br>FAIL: N/A |
| RoCE | UC3 Queue Health       | show queue counters             | Verify 0 drops on RoCE queue (UC3)                     | PASS: 0 drops<br>WARN: Rare drops<br>FAIL: Sustained drops                         |
| UEC  | UEC Queue Health       | show queue counters             | Verify ECN marks + low drops on UEC queue              | PASS: ECN+modest drops<br>WARN: High drops<br>FAIL: No ECN/deep queues      |
| Both | Config DB Consistency  | cat /etc/sonic/config_db.json   | Count ROCE/ARS entries vs expected                     | PASS: Matches expected (e.g. 1298)<br>WARN: N/A<br>FAIL: Mismatch                    |
| Both | PBR Policies           | show policy-map                 | Detect source-based routing policies                   | PASS: Policies configured on AI interfaces<br>INFO: No PBR configured<br>FAIL: N/A  |
| Both | Telemetry Service      | systemctl status telemetry      | Verify telemetry/gNMI process active                   | PASS: Active<br>WARN: Intermittent<br>FAIL: Inactive                               |


**Total Checks:** 48 (34 core + 14 mode-specific)

**Mode Legend:**
- **Both**: Applies to both RoCEv2 and UEC modes
- **RoCE**: RoCEv2 mode only (uec: false) - Lossless with PFC/DCQCN
- **UEC**: Ultra Ethernet mode only (uec: true) - Lossy with packet spray

---

## Future Enhancements

- [ ] **Automated WRED/PFC Configuration**: Apply recommended settings automatically
- [ ] **Real-time PFC Storm Detection**: Daemonized monitoring with alerts
- [ ] **Credit-Loop Detection**: Advanced routing table analysis
- [ ] **Historical Trend Analysis**: Track counter changes over time
- [ ] **Correlation with Host Events**: Cross-reference switch and host issues

