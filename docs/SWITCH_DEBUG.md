# Switch Diagnostics & Debug Handbook (SWITCH_DEBUG)

## Overview

This guide serves as a comprehensive handbook for diagnosing, validating, and debugging 3-tier Layer 3 Ethernet/RoCE fabrics (Leaf, Spine, Superspine) running SONiC OS. It provides a phased engineering approach for identifying root causes with detailed diagnostic outputs.

### Fabric Architecture Overview

The target topology consists of a **3-Tier CLOS Network**:
*   **Tier 1 (Leaf)**: Connected to GPU Nodes.
*   **Tier 2 (Spine)**: Interconnects Leaves.
*   **Tier 3 (Superspine)**: Global interconnect.

We employ a **Distributed Discovery** model:
1.  **Distributed Collection**: Ansible playbooks (`switch_info.yaml`, `switch_debug.yaml`, `nic_debug.yaml`) run in parallel to gather local state and perform automated health checks.
2.  **Centralized Aggregation**: `fabric_check.py` stitches this data together to form a global view.

---

## Diagnostic Checks

This table documents all health checks performed by `switch_debug.yaml`, showing mode applicability, SONiC commands, validation logic, and pass/warn/fail criteria.

| # | Check | Category | Mode | Description | Command | Pass/Warn/Fail Criteria |
|---|---|---|---|---|---|---|
| 1 | [Zombie Links](#zombie-links-admin-up--oper-down) | Basic Health | Both | Identify ports that are administratively UP but operationally DOWN (physical failure) | `show interfaces status` | PASS: None detected<br>WARN: N/A<br>FAIL: Any detected - check cabling/optics |
| 2 | [Port Speeds](#port-speeds) | Basic Health | Both | Confirm negotiated speed matches capability (400G) on all AI fabric host/spine ports | `show interfaces status` | PASS: All at expected speed<br>WARN: N/A<br>FAIL: Mismatched/downlinks |
| 3 | [BGP Sessions](#bgp-sessions) | Network | Both | Verify BGP sessions are Established with all expected spine/leaf neighbors | `show bgp summary` | PASS: All required Established<br>WARN: Some idle<br>FAIL: Sessions down |
| 4 | [ECMP Paths](#ecmp-multipathing) | Network | Both | Validate full Equal-Cost Multi-Path fan-out to next tier for bandwidth maximization | `show ip route \<AI-subnet\>` | PASS: Expected fan-out (>=N paths)<br>WARN: Reduced<br>FAIL: Single path |
| 5 | [GPU Subnet ECMP](#ecmp-multipathing) | Network | Both | Ensure specific GPU subnets have redundant paths to prevent blackholes | `show ip route \<gpu_subnet\>` | PASS: >= 2 paths detected<br>WARN: Single path or no route<br>FAIL: N/A |
| 6 | [Interface Errors/Drops](#interface-errors--drops) | Perf Counters | Both | Monitor physical integrity (CRC) and congestion (Drops) counters for growth | `show interfaces counters` | PASS: Near-zero increment<br>WARN: Low/static rate<br>FAIL: Growing errors |
| 7 | [PFC Activity](#pfc-activity-priority-flow-control) | Perf Counters | RoCE | In RoCE mode, check for Priority Flow Control frames indicating backpressure | `show pfc counters` | PASS: Modest, balanced RX/TX<br>WARN: Zero under load<br>FAIL: Excessive/storm |
| 8 | [PFC Activity](#pfc-activity-priority-flow-control) | Perf Counters | UEC | In UEC mode, ensure NO pause frames are generated (relies on drops/spray) | `show pfc counters` | PASS: RX:0, TX:0<br>WARN: N/A<br>FAIL: Any PFC detected |
| 9 | [RX ERR Count](#interface-errors--drops) | Perf Counters | Both | Aggregate Receive Errors (CRC/Symbol) across all AI ports | `show interfaces counters` | PASS: 0<br>WARN: Low/static<br>FAIL: Incrementing rapidly |
| 10 | [TX ERR Count](#interface-errors--drops) | Perf Counters | Both | Aggregate Transmit Errors indicating local hardware/cable issues | `show interfaces counters` | PASS: 0<br>WARN: Low/static<br>FAIL: Incrementing rapidly |
| 11 | [RX DRP Count](#interface-errors--drops) | Perf Counters | RoCE | Monitor Receive Drops in RoCE (Lossless) mode – should be near zero | `show interfaces counters` | PASS: 0<br>WARN: Occasional<br>FAIL: Persistent/high |
| 12 | [TX DRP Count](#interface-errors--drops) | Perf Counters | RoCE | Monitor Transmit Drops in RoCE mode – indicates buffer exhaustion | `show interfaces counters` | PASS: 0<br>WARN: Occasional<br>FAIL: Persistent/high |
| 13 | [RX DRP Count](#interface-errors--drops) | Perf Counters | UEC | Monitor Receive Drops in UEC mode – drops are expected for congestion control | `show interfaces counters` | PASS: 0<br>INFO: Drops tolerated in UEC<br>FAIL: N/A |
| 14 | [TX DRP Count](#interface-errors--drops) | Perf Counters | UEC | Monitor Transmit Drops in UEC mode – drops are expected behavior | `show interfaces counters` | PASS: 0<br>INFO: Drops tolerated in UEC<br>FAIL: N/A |
| 15 | [RX OVR Count](#detailed-error-counters-crc-overruns) | Perf Counters | Both | Check for Receive Overruns (ASIC/PCIe bottleneck) | `show interfaces counters` | PASS: 0<br>WARN: Few<br>FAIL: Growing under load |
| 16 | [TX OVR Count](#detailed-error-counters-crc-overruns) | Perf Counters | Both | Check for Transmit Overruns (Head-of-Line blocking or buffer exhaustion) | `show interfaces counters` | PASS: 0<br>WARN: Few<br>FAIL: Growing under load |
| 17 | [FEC Enabled](#forward-error-correction-fec-status) | Signal Integrity | Both | Confirm Forward Error Correction is enabled on all high-speed ports | `show interfaces status` | PASS: Enabled everywhere<br>WARN: Some disabled<br>FAIL: Most disabled |
| 18 | [FEC Uncorrected Errors](#forward-error-correction-fec-status) | Signal Integrity | Both | **Critical:** Check for Uncorrectable FEC blocks indicating data corruption | `show interfaces fec status` | PASS: Zero uncorrected errors<br>WARN: N/A<br>FAIL: Uncorrected errors detected |
| 19 | [FEC Mode (RS-FEC)](#forward-error-correction-fec-status) | Signal Integrity | Both | Verify Reed-Solomon (RS-FEC) mode is negotiated for 400G reliability | `show interfaces fec status` | PASS: All ports RS-FEC<br>WARN: N/A<br>FAIL: Non-RS FEC detected |
| 20 | [DCN Counters](#wred--ecn-configuration) | Congestion | UEC | Check for Drop Congestion Notification packets (UEC specific signaling) | `show queue counters \| grep dcn` | PASS: DCN signaling active<br>INFO: DCN not exposed<br>FAIL: N/A |
| 21 | [WRED Min Threshold](#wred--ecn-configuration) | QoS | RoCE | Verify WRED Min Threshold is high (e.g., 256KB) to absorb bursts in RoCE | `show qos wred-policy ROCE` | PASS: 256<br>WARN: N/A<br>FAIL: Mismatch - check DCQCN headroom |
| 22 | [WRED Max Threshold](#wred--ecn-configuration) | QoS | RoCE | Verify WRED Max Threshold (e.g., 1024KB) for buffer headroom | `show qos wred-policy ROCE` | PASS: 1024<br>WARN: N/A<br>FAIL: Mismatch |
| 23 | [WRED Drop Probability](#wred--ecn-configuration) | QoS | RoCE | Ensure WRED Drop Probability is low (0-5%) to prefer ECN over drops | `show qos wred-policy ROCE` | PASS: Low<br>WARN: N/A<br>FAIL: High (e.g. 20%) - use ECN not drops |
| 24 | [WRED ECN Green](#wred--ecn-configuration) | QoS | RoCE | Confirm ECN marking is enabled (Green) to signal congestion to senders | `show qos wred-policy ROCE` | PASS: Enabled<br>WARN: N/A<br>FAIL: Disabled |
| 25 | [CONFIG_DB WRED Min](#wred--ecn-configuration) | Config | RoCE | Validate saved RoCE WRED Min configuration matches running state | `cat /etc/sonic/config_db.json` | PASS: 256KB<br>WARN: N/A<br>FAIL: Mismatch or missing |
| 26 | [CONFIG_DB WRED Max](#wred--ecn-configuration) | Config | RoCE | Validate saved RoCE WRED Max configuration matches running state | `cat /etc/sonic/config_db.json` | PASS: 1024KB<br>WARN: N/A<br>FAIL: Mismatch or missing |
| 27 | [CONFIG_DB ECN Green](#wred--ecn-configuration) | Config | RoCE | Validate saved RoCE ECN configuration is enabled | `cat /etc/sonic/config_db.json` | PASS: green<br>WARN: N/A<br>FAIL: Not enabled |
| 28 | [WRED Min Threshold](#wred--ecn-configuration) | QoS | UEC | Verify WRED Min Threshold is low (e.g., 64KB) for fast UEC reaction | `show qos wred-policy UEC` | PASS: Low value (64)<br>WARN: N/A<br>FAIL: Too high - deep queues |
| 29 | [WRED Max Threshold](#wred--ecn-configuration) | QoS | UEC | Verify WRED Max Threshold is moderate for UEC queues | `show qos wred-policy UEC` | PASS: Moderate (256)<br>WARN: N/A<br>FAIL: Too high |
| 30 | [WRED Drop Probability](#wred--ecn-configuration) | QoS | UEC | Ensure WRED Drop Probability is non-zero (UEC uses drops as signal) | `show qos wred-policy UEC` | PASS: Non-zero (5%)<br>WARN: N/A<br>FAIL: Zero - needs drops for congestion signal |
| 31 | [WRED ECN Green](#wred--ecn-configuration) | QoS | UEC | Confirm ECN marking is enabled for UEC queues | `show qos wred-policy UEC` | PASS: Enabled<br>WARN: N/A<br>FAIL: Disabled |
| 32 | [PFC Priorities](#pfc-watchdog--config) | PFC Config | RoCE | Verify PFC is enabled only on lossless traffic classes (e.g., 3, 4) | `show pfc priority` | PASS: [3, 4]<br>WARN: N/A<br>FAIL: Wrong priorities |
| 33 | [PFC Watchdog](#pfc-watchdog--config) | PFC Config | RoCE | Ensure PFC Watchdog is configured to detect and break deadlocks | `show pfcwd config` | PASS: Configured correctly<br>WARN: N/A<br>FAIL: Missing/misconfig |
| 34 | [PFC Watchdog Detect](#pfc-watchdog--config) | PFC Config | RoCE | Specific check for Watchdog Detection time (e.g., 200ms) | `show pfcwd config` | PASS: 200ms<br>WARN: N/A<br>FAIL: Not 200ms |
| 35 | [PFC Watchdog Restore](#pfc-watchdog--config) | PFC Config | RoCE | Specific check for Watchdog Restoration time (e.g., 400ms) | `show pfcwd config` | PASS: 400ms<br>WARN: N/A<br>FAIL: Not 400ms |
| 36 | [PFC Disabled](#pfc-watchdog--config) | PFC Config | UEC | Confirm PFC is strictly disabled for UEC priorities/queues | `show pfc priority` | PASS: None enabled<br>WARN: N/A<br>FAIL: PFC on UEC queues |
| 37 | [PFC Suppression](#pfc-watchdog--config) | PFC Config | UEC | Validation check: Zero total PFC frames in UEC mode | `show pfc counters` | PASS: Zero PFC frames<br>WARN: N/A<br>FAIL: PFC frames detected |
| 38 | [ARS Adaptive Routing](#adaptive-routing-ars) | Routing | RoCE | Verify Adaptive Routing Strategy is 'flowlet-quality' for RoCE | `show ars` | PASS: flowlet-quality<br>WARN: N/A<br>FAIL: Mode mismatch |
| 39 | [ARS Adaptive Routing](#adaptive-routing-ars) | Routing | UEC | Verify Adaptive Routing Strategy is 'packet-spray' for UEC | `show ars` | PASS: packet-spray<br>WARN: N/A<br>FAIL: Mode mismatch |
| 40 | [CONFIG_DB ARS Profile](#adaptive-routing-ars) | Config | UEC | Validate saved ARS profile matches the running UEC configuration | `cat /etc/sonic/config_db.json` | PASS: packet-spray mode<br>WARN: N/A<br>FAIL: Mode mismatch |
| 41 | DLB Hardware Spray | Routing | UEC | Confirm Broadcom DLB hardware groups are active for packet spray | `docker exec syncd bcmcmd "dlb stat show"` | PASS: Hardware spray active<br>WARN: bcmcmd unavailable<br>FAIL: N/A |
| 42 | [UC3 Queue Health](#interface-errors--drops) | Queue Health | RoCE | Monitor UC3 (Lossless) queue for drops (should be zero in RoCE) | `show queue counters` | PASS: 0 drops<br>WARN: Rare drops<br>FAIL: Sustained drops |
| 43 | [UEC Queue Health](#wred--ecn-configuration) | Queue Health | UEC | Monitor UEC queue for ECN marks and tolerable drops | `show queue counters` | PASS: ECN+modest drops<br>WARN: High drops<br>FAIL: No ECN/deep queues |
| 44 | [Config DB Consistency](#wred--ecn-configuration) | Config | Both | Audit config_db.json for expected RoCE/ARS entry counts | `cat /etc/sonic/config_db.json` | PASS: Matches expected (e.g. 1298)<br>WARN: N/A<br>FAIL: Mismatch |
| 45 | PBR Policies | Routing | Both | Detect Policy Based Routing rules applied to AI interfaces | `show policy-map` | PASS: Policies configured on AI interfaces<br>INFO: No PBR configured<br>FAIL: N/A |
| 46 | Telemetry Service | System | Both | Verify the system telemetry/gNMI service is running and healthy | `systemctl status telemetry` | PASS: Active<br>WARN: Intermittent<br>FAIL: Inactive |

---

## Insights & Best Practices

Diagnosing 3-tier CLOS fabrics requires distinguishing between single-link failures and systemic architecture issues.

### Methodology
We follow a "Layer 1 to Layer 3" approach. A stable physical layer is the prerequisite for all higher-level protocols.

### Key Insights & Best Practices by Phase

#### Phase 1: Basic Health (Physical)
*   **Insight:** A "flapping" link is worse than a hard-down link. Flapping causes constant BGP reconvergence, churning the routing tables of the entire fabric.
*   **Best Practice:** If a link is unstable, administratively shut it down immediately to stabilize the routing plane before troubleshooting.

#### Phase 2: Network & Routing
*   **Insight:** ECMP imbalance usually points to a "silent drop" issue on one path, not a routing configuration error.
*   **Best Practice:** Use `show ip route <subnet>` to verify the *number* of next-hops matches the number of spines. Missing next-hops means BGP sessions are down.

#### Phase 3: Performance (Congestion)
*   **Insight:** In RoCE fabrics, "PFC Storms" propagate backpressure, making the victim look like the aggressor.
*   **Best Practice:** Monitor `PFC_WD` (Watchdog) triggers. If the watchdog is firing, the switch is actively mitigating a frozen queue to save the rest of the fabric.

#### Phase 4: Signal Integrity
*   **Insight:** A single link with high Bit Error Rate (BER) can degrade the effective goodput of an entire large-scale training job due to stragglers.
*   **Best Practice:** Enforce a "Zero Tolerance" policy for `Uncorrected FEC` errors. Replace components immediately rather than waiting for failure.

#### Phase 5: Optimization
*   **Insight:** UEC and RoCE require diametrically opposing buffer strategies (Shallow vs. Deep).
*   **Best Practice:** Never mix UEC and RoCE configurations on the same queue/priority group. Ensure the `switch_debug.yaml` mode matches your intended traffic class.

---

## Detailed Troubleshooting

 ### Usage - Running Switch Diagnostics

 ```bash
 # Run comprehensive health checks in RoCEv2 mode (default)
 ansible-playbook playbooks/networking/switch_debug.yaml

 # Run in UEC mode (Ultra Ethernet with packet spray)
 ansible-playbook switch_debug.yaml -e "uec=true"

 # Customize GPU subnet for ECMP validation
 ansible-playbook playbooks/networking/switch_debug.yaml -e "gpu_subnet=192.168.0.0/16"

 # Run optimization compliance checks (mode-specific)
 ansible-playbook playbooks/networking/switch_debug.yaml --tags phase5
 ansible-playbook playbooks/networking/switch_debug.yaml --tags phase5 -e "uec=true"
 ```

 ---

 ### Phase 1: Basic Health (Physical & Data Link)

 #### Zombie Links (Admin UP / Oper DOWN)

 #### Command:
 ```bash
 show interfaces status | grep "up" | grep "down"
 ```

#### Symptom:
 Interfaces are administratively enabled (`admin status: up`) but physically disconnected or failed (`oper status: down`).

#### Issue:
 Physical layer checks fail to establish a link. This usually indicates cabling issues, unseated transceivers, or mismatched speed/FEC settings on the other end.

#### Proposed Fix:
 1. Check cable seating on both ends.
 2. Verify transceiver is properly inserted.
 3. Check for transceiver faults: `show interfaces transceiver dom`.
 4. Verify remote peer interface is admin UP.

 ---

 #### Port Speeds

 #### Command:
 ```bash
 show interfaces status | grep -v "400G"
 ```

#### Symptom:
 GPU fabric ports running at speeds lower than 400G (e.g., 200G, 100G) or unexpected breakout mode.

#### Issue:
 Mismatched auto-negotiation or hardcoded speed settings between the switch and the NIC/neighbor switch.

#### Proposed Fix:
 Check `config_db.json` for speed configuration or use `config interface speed <interface> 400000`.

 ---

 ### Phase 2: Network & Routing (BGP/ECMP)

 #### BGP Sessions

 #### Command:
 ```bash
 show bgp summary
 ```

#### Symptom:
 BGP neighbors in `Active`, `Connect`, or `Idle` state instead of `Established` (with numeric prefix count).

#### Issue:
 Routing control plane is not converged. Traffic cannot be forwarded to specific destinations, leading to blackholes.

#### Proposed Fix:
 1. Verify IP connectivity: `ping <neighbor-ip>`.
 2. Check ASN configuration matches on both sides.
 3. Ensure BGP timers match.
 4. Review BGP logs: `show logging | grep bgp`.

 ---

 #### ECMP Multipathing

 #### Command:
 ```bash
 show ip route <AI-subnet>
 show ip route <gpu_subnet>
 ```

#### Symptom:
 Single next-hop visible for a destination subnet that should be load-balanced across multiple spines/leaves.

#### Issue:
 Lack of multipathing creates massive hotspots and bottlenecks. The fabric bisection bandwidth is severely reduced.

#### Proposed Fix:
 Ensure all parallel links to the next tier are UP and have established BGP sessions.

---

### Phase 3: Performance & Congestion (RDMA/PFC)

#### Interface Errors & Drops

#### Command:
```bash
show interfaces counters
```

#### Symptom:
`RX_ERR`, `TX_ERR`, `RX_DRP`, or `TX_DRP` counters incrementing rapidly.

#### Issue:
*   **Errors:** Physical layer integrity issues (bad cable, dirty optics).
*   **Drops:** Congestion (buffer exhaustion) or ACL drops.

#### Proposed Fix:
1. for Errors: Clean/replace fiber and transceivers.
2. For Drops: Check PFC/Flow control settings and buffer watermarks.

---

#### PFC Activity (Priority Flow Control)

#### Command:
```bash
show pfc counters
```

#### Symptom:
*   **RoCE Mode:** Excessive XOFF (pause) frames indicating a "PFC Storm".
*   **UEC Mode:** Any PFC frames detected (UEC should be PFC-free).

#### Issue:
*   **RoCE:** PFC backpressure propagates congestion, potentially locking up the entire fabric (Head-of-Line Blocking).
*   **UEC:** PFC indicates a configuration mismatch; UEC relies on packet spraying and ECN/Drops, not pause frames.

#### Proposed Fix:
*   **RoCE:** Tune buffer thresholds, check for slow receivers.
*   **UEC:** Ensure PFC is strictly disabled on UEC priorities.

---

### Phase 4: Signal Integrity & Error Analysis

#### Forward Error Correction (FEC) Status

#### Command:
```bash
show interfaces fec status
```

#### Symptom:
*   `Uncorrected` errors > 0.
*   FEC mode is not `rs` (Reed-Solomon) for 400G ports.

#### Issue:
Uncorrectable blocks mean data corruption that necessitates a retransmit (latency spike) or causes silent data corruption. 400G links require RS-FEC.

#### Proposed Fix:
1. Enable RS-FEC: `config interface fec <interface> rs`.
2. If uncorrected errors persist, replace the cable/transceiver immediately.

---

#### Detailed Error Counters (CRC, Overruns)

#### Command:
```bash
show interfaces counters | grep -E "OVR|CRC"
```

#### Symptom:
Incrementing Overruns (OVR) or CRC errors.

#### Issue:
*   **OVR:** The ASIC cannot process packets fast enough (rare on modern switches) or PCIe backpressure.
*   **CRC:** Physical bit errors corrupting the frame.

#### Proposed Fix:
Isolating the faulty cable or module is required. Swap cables to see if the error moves.

---

### Phase 5: Optimization & Compliance (Mode-Specific)

 #### WRED & ECN Configuration

 #### Command:
 ```bash
 # RoCE
 show qos wred-policy ROCE

 # UEC
 show qos wred-policy UEC
 ```

#### Symptom:
 *   **RoCE:** Deep thresholds missing (min=256KB+), or ECN disabled.
 *   **UEC:** Shallow thresholds missing (min=64KB), or drop probability is zero.

#### Issue:
 *   **RoCE:** Needs deep buffers to absorb bursts without drops. ECN must start early to trigger DCQCN control loops.
 *   **UEC:** Needs shallow buffers to trigger fast ECN/packet spray response. Drops are acceptable and used for signaling.

#### Proposed Fix:
 Verify `config_db.json` matches the reference architecture for the specific mode. Ansible `tags=phase5` will report mismatches.

 ---

 #### Adaptive Routing (ARS)

 #### Command:
 ```bash
 show ars
 ```

#### Symptom:
 *   **RoCE:** Mode is not `flowlet-quality`.
 *   **UEC:** Mode is not `packet-spray`.

#### Issue:
 Dynamic load balancing is critical for AI workloads (All-to-All). Wrong mode leads to hash polarization (collisions) and poor effective bandwidth.

#### Proposed Fix:
 Configure correct ARS profile in `config_db.json`.

 ---

 #### PFC Watchdog & Config

 #### Command:
 ```bash
 show pfcwd config
 show pfc priority
 ```

#### Symptom:
 Watchdog timer not set to detect "storms" (e.g. 200ms) or restore flows (400ms). PFC enabled on wrong priorities.

#### Issue:
 Without a watchdog, a single hung NIC can permanently pause an entire fabric lane.

#### Proposed Fix:
 ```bash
 config pfcwd interval 200 400
 ```

 ---

 ### Phase 4: Workload Verification (Performance)

 **Goal**: Validate actual data throughput and latency across the fabric "Rails".

 **Strategy: Rail-Optimized Testing**:
 Test "Rail 1" (NIC #1 on all nodes) simultaneously, then "Rail 2", etc. This isolates specific sets of Spine/Superspine switches associated with that rail.

 **Tools**:
 *   `ib_write_bw` (Throughput)
 *   `rping` (Connectivity)

 ---

 ## Future Enhancements

 - [ ] **Automated WRED/PFC Configuration**: Apply recommended settings automatically
 - [ ] **Real-time PFC Storm Detection**: Daemonized monitoring with alerts
 - [ ] **Credit-Loop Detection**: Advanced routing table analysis
 - [ ] **Historical Trend Analysis**: Track counter changes over time
 - [ ] **Correlation with Host Events**: Cross-reference switch and host issues
