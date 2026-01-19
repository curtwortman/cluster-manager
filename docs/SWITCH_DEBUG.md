# Switch Diagnostics & Debug Handbook (SWITCH_DEBUG)

## Overview

This guide details the diagnostic checks used in `playbooks/debug/switch_debug.yaml` for diagnosing SONiC-based 3-tier Layer 3 Ethernet/RoCE fabrics. It provides a phased engineering approach for identifying root causes, covering physical links, routing protocols (BGP), and congestion control (PFC/WRED).

### Fabric Architecture Overview

The target topology consists of a **3-Tier CLOS Network**:

- **Tier 1 (Leaf)**: Connected to GPU Nodes (Host-facing).
- **Tier 2 (Spine)**: Interconnects Leaves (Fabric-facing).
- **Tier 3 (Superspine)**: Global interconnect.

---

## Usage - Running Switch Diagnostics

```bash
# Run comprehensive health checks in RoCEv2 mode (default)
ansible-playbook playbooks/debug/switch_debug.yaml

# Run in UEC mode (Ultra Ethernet with packet spray)
ansible-playbook playbooks/debug/switch_debug.yaml -e "uec=true"

# Customize GPU subnet for ECMP validation
ansible-playbook playbooks/debug/switch_debug.yaml -e "gpu_subnet=192.168.0.0/16"

# Run optimization compliance checks (mode-specific)
ansible-playbook playbooks/debug/switch_debug.yaml --tags phase5
ansible-playbook playbooks/debug/switch_debug.yaml --tags phase5 -e "uec=true"
```

---

## Insights & Best Practices

Diagnosing 3-tier CLOS fabrics requires distinguishing between single-link failures and systemic architecture issues.

### Methodology

We follow a "Layer 1 to Layer 3" approach. A stable physical layer is the prerequisite for all higher-level protocols.

### Key Insights & Best Practices by Phase

**Phase 1**: Basic Health (Physical)

- **Insight:** A "flapping" link is worse than a hard-down link. Flapping causes constant BGP reconvergence, churning the routing tables of the entire fabric.
- **Best Practice:** If a link is unstable, administratively shut it down immediately to stabilize the routing plane before troubleshooting.

**Phase 2**: Network & Routing

- **Insight:** ECMP imbalance usually points to a "silent drop" issue on one path, not a routing configuration error.
- **Best Practice:** Use `show ip route <subnet>` to verify the _number_ of next-hops matches the number of spines. Missing next-hops means BGP sessions are down.

**Phase 3**: Performance (Congestion)

- **Insight:** In RoCE fabrics, "PFC Storms" propagate backpressure, making the victim look like the aggressor.
- **Best Practice:** Monitor `PFC_WD` (Watchdog) triggers. If the watchdog is firing, the switch is actively mitigating a frozen queue to save the rest of the fabric.

**Phase 4**: Signal Integrity

- **Insight:** A single link with high Bit Error Rate (BER) can degrade the effective goodput of an entire large-scale training job due to stragglers.
- **Best Practice:** Enforce a "Zero Tolerance" policy for `Uncorrected FEC` errors. Replace components immediately rather than waiting for failure.

**Phase 5**: Optimization

- **Insight:** UEC and RoCE require diametrically opposing buffer strategies (Shallow vs. Deep).
- **Best Practice:** Never mix UEC and RoCE configurations on the same queue/priority group. Ensure the `switch_debug.yaml` mode matches your intended traffic class.

---

## Diagnostic Checks

This table documents all health checks performed by `switch_debug.yaml`, showing mode applicability, SONiC commands, validation logic, and pass/warn/fail criteria.

| Check                                                          | Category         | Mode | Description                                                                           | Command                                    | Expect                                                                                                       |
| -------------------------------------------------------------- | ---------------- | ---- | ------------------------------------------------------------------------------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| [Zombie Links](#zombie-links-admin-up--oper-down)              | Basic Health     | Both | Identify ports that are administratively UP but operationally DOWN (physical failure) | `show interfaces status`                   | ✓ No zombie links found<br>⚠ N/A<br>✗ Zombie links present - verify cabling and optics                       |
| [Port Speeds](#port-speeds)                                    | Basic Health     | Both | Confirm negotiated speed matches capability (400G) on all AI fabric host/spine ports  | `show interfaces status`                   | ✓ All ports at expected speed<br>⚠ N/A<br>✗ Speed mismatch or downgraded links detected                      |
| [BGP Sessions](#bgp-sessions)                                  | Network          | Both | Verify BGP sessions are Established with all expected spine/leaf neighbors            | `show bgp summary`                         | ✓ All required sessions established<br>⚠ Some sessions idle<br>✗ Sessions down - routing unavailable         |
| [ECMP Paths](#ecmp-multipathing)                               | Network          | Both | Validate full Equal-Cost Multi-Path fan-out to next tier for bandwidth maximization   | `show ip route \<AI-subnet\>`              | ✓ Full multipath fan-out (≥N paths)<br>⚠ Reduced path count<br>✗ Single path - bandwidth bottleneck          |
| [GPU Subnet ECMP](#ecmp-multipathing)                          | Network          | Both | Ensure specific GPU subnets have redundant paths to prevent blackholes                | `show ip route \<gpu_subnet\>`             | ✓ Multiple paths available (≥2)<br>⚠ Single path or missing route<br>✗ N/A                                   |
| [Interface Errors/Drops](#interface-errors--drops)             | Perf Counters    | Both | Monitor physical integrity (CRC) and congestion (Drops) counters for growth           | `show interfaces counters`                 | ✓ Minimal or no increments<br>⚠ Low static error rate<br>✗ Errors incrementing - physical layer issue        |
| [PFC Activity](#pfc-activity-priority-flow-control)            | Perf Counters    | RoCE | In RoCE mode, check for Priority Flow Control frames indicating backpressure          | `show pfc counters`                        | ✓ Moderate balanced RX/TX activity<br>⚠ Zero frames under load<br>✗ Excessive activity or PFC storm          |
| [PFC Activity](#pfc-activity-priority-flow-control)            | Perf Counters    | UEC  | In UEC mode, ensure NO pause frames are generated (relies on drops/spray)             | `show pfc counters`                        | ✓ Zero PFC frames (RX:0, TX:0)<br>⚠ N/A<br>✗ PFC frames detected - config mismatch                           |
| [RX ERR Count](#interface-errors--drops)                       | Perf Counters    | Both | Aggregate Receive Errors (CRC/Symbol) across all AI ports                             | `show interfaces counters`                 | ✓ Zero errors<br>⚠ Low static count<br>✗ Rapidly incrementing - physical failure                             |
| [TX ERR Count](#interface-errors--drops)                       | Perf Counters    | Both | Aggregate Transmit Errors indicating local hardware/cable issues                      | `show interfaces counters`                 | ✓ Zero errors<br>⚠ Low static count<br>✗ Rapidly incrementing - hardware issue                               |
| [RX DRP Count](#interface-errors--drops)                       | Perf Counters    | RoCE | Monitor Receive Drops in RoCE (Lossless) mode – should be near zero                   | `show interfaces counters`                 | ✓ Zero drops (lossless)<br>⚠ Occasional drops<br>✗ Persistent drops - lossless violation                     |
| [TX DRP Count](#interface-errors--drops)                       | Perf Counters    | RoCE | Monitor Transmit Drops in RoCE mode – indicates buffer exhaustion                     | `show interfaces counters`                 | ✓ Zero drops (lossless)<br>⚠ Occasional drops<br>✗ Persistent drops - buffer exhaustion                      |
| [RX DRP Count](#interface-errors--drops)                       | Perf Counters    | UEC  | Monitor Receive Drops in UEC mode – drops are expected for congestion control         | `show interfaces counters`                 | ✓ Minimal drops<br>ℹ Drops tolerated in UEC mode<br>✗ N/A                                                    |
| [TX DRP Count](#interface-errors--drops)                       | Perf Counters    | UEC  | Monitor Transmit Drops in UEC mode – drops are expected behavior                      | `show interfaces counters`                 | ✓ Minimal drops<br>ℹ Drops expected in UEC mode<br>✗ N/A                                                     |
| [RX OVR Count](#detailed-error-counters-crc-overruns)          | Perf Counters    | Both | Check for Receive Overruns (ASIC/PCIe bottleneck)                                     | `show interfaces counters`                 | ✓ Zero overruns<br>⚠ Minimal count<br>✗ Growing under load - ASIC bottleneck                                 |
| [TX OVR Count](#detailed-error-counters-crc-overruns)          | Perf Counters    | Both | Check for Transmit Overruns (Head-of-Line blocking or buffer exhaustion)              | `show interfaces counters`                 | ✓ Zero overruns<br>⚠ Minimal count<br>✗ Growing under load - buffer issue                                    |
| [FEC Enabled](#forward-error-correction-fec-status)            | Signal Integrity | Both | Confirm Forward Error Correction is enabled on all high-speed ports                   | `show interfaces status`                   | ✓ FEC enabled on all ports<br>⚠ Some ports without FEC<br>✗ Most ports missing FEC - signal degradation risk |
| [FEC Uncorrected Errors](#forward-error-correction-fec-status) | Signal Integrity | Both | **Critical:** Check for Uncorrectable FEC blocks indicating data corruption           | `show interfaces fec status`               | ✓ Zero uncorrectable errors<br>⚠ N/A<br>✗ Uncorrectable errors present - data corruption                     |
| [FEC Mode (RS-FEC)](#forward-error-correction-fec-status)      | Signal Integrity | Both | Verify Reed-Solomon (RS-FEC) mode is negotiated for 400G reliability                  | `show interfaces fec status`               | ✓ All ports using RS-FEC<br>⚠ N/A<br>✗ Non-RS FEC mode detected - reliability concern                        |
| [DCN Counters](#dcn-counters)                                  | Congestion       | UEC  | Check for Drop Congestion Notification packets (UEC specific signaling)               | `show queue counters \| grep dcn`          | ✓ DCN signaling active<br>ℹ DCN counters not exposed<br>✗ N/A                                                |
| [WRED Min Threshold](#wred--ecn-configuration)                 | QoS              | RoCE | Verify WRED Min Threshold is high (e.g., 256KB) to absorb bursts in RoCE              | `show qos wred-policy ROCE`                | ✓ Threshold at 256KB<br>⚠ N/A<br>✗ Value mismatch - verify DCQCN headroom                                    |
| [WRED Max Threshold](#wred--ecn-configuration)                 | QoS              | RoCE | Verify WRED Max Threshold (e.g., 1024KB) for buffer headroom                          | `show qos wred-policy ROCE`                | ✓ Threshold at 1024KB<br>⚠ N/A<br>✗ Value mismatch - buffer undersized                                       |
| [WRED Drop Probability](#wred--ecn-configuration)              | QoS              | RoCE | Ensure WRED Drop Probability is low (0-5%) to prefer ECN over drops                   | `show qos wred-policy ROCE`                | ✓ Low probability (0-5%)<br>⚠ N/A<br>✗ High probability (>5%) - prefer ECN marking                           |
| [WRED ECN Green](#wred--ecn-configuration)                     | QoS              | RoCE | Confirm ECN marking is enabled (Green) to signal congestion to senders                | `show qos wred-policy ROCE`                | ✓ ECN marking enabled<br>⚠ N/A<br>✗ ECN marking disabled - congestion signaling lost                         |
| [CONFIG_DB WRED Min](#wred--ecn-configuration)                 | Config           | RoCE | Validate saved RoCE WRED Min configuration matches running state                      | `cat /etc/sonic/config_db.json`            | ✓ Config matches (256KB)<br>⚠ N/A<br>✗ Value mismatch or missing entry                                       |
| [CONFIG_DB WRED Max](#wred--ecn-configuration)                 | Config           | RoCE | Validate saved RoCE WRED Max configuration matches running state                      | `cat /etc/sonic/config_db.json`            | ✓ Config matches (1024KB)<br>⚠ N/A<br>✗ Value mismatch or missing entry                                      |
| [CONFIG_DB ECN Green](#wred--ecn-configuration)                | Config           | RoCE | Validate saved RoCE ECN configuration is enabled                                      | `cat /etc/sonic/config_db.json`            | ✓ ECN green enabled<br>⚠ N/A<br>✗ ECN not enabled in config                                                  |
| [WRED Min Threshold](#wred--ecn-configuration)                 | QoS              | UEC  | Verify WRED Min Threshold is low (e.g., 64KB) for fast UEC reaction                   | `show qos wred-policy UEC`                 | ✓ Low threshold (64KB)<br>⚠ N/A<br>✗ Threshold too high - queue depth excessive                              |
| [WRED Max Threshold](#wred--ecn-configuration)                 | QoS              | UEC  | Verify WRED Max Threshold is moderate for UEC queues                                  | `show qos wred-policy UEC`                 | ✓ Moderate threshold (256KB)<br>⚠ N/A<br>✗ Threshold excessive - latency impact                              |
| [WRED Drop Probability](#wred--ecn-configuration)              | QoS              | UEC  | Ensure WRED Drop Probability is non-zero (UEC uses drops as signal)                   | `show qos wred-policy UEC`                 | ✓ Non-zero probability (~5%)<br>⚠ N/A<br>✗ Zero probability - congestion signaling broken                    |
| [WRED ECN Green](#wred--ecn-configuration)                     | QoS              | UEC  | Confirm ECN marking is enabled for UEC queues                                         | `show qos wred-policy UEC`                 | ✓ ECN marking enabled<br>⚠ N/A<br>✗ ECN marking disabled                                                     |
| [PFC Priorities](#pfc-watchdog--config)                        | PFC Config       | RoCE | Verify PFC is enabled only on lossless traffic classes (e.g., 3, 4)                   | `show pfc priority`                        | ✓ Correct priorities configured [3, 4]<br>⚠ N/A<br>✗ Incorrect priority configuration                        |
| [PFC Watchdog](#pfc-watchdog--config)                          | PFC Config       | RoCE | Ensure PFC Watchdog is configured to detect and break deadlocks                       | `show pfcwd config`                        | ✓ Watchdog properly configured<br>⚠ N/A<br>✗ Missing or misconfigured watchdog                               |
| [PFC Watchdog Detect](#pfc-watchdog--config)                   | PFC Config       | RoCE | Specific check for Watchdog Detection time (e.g., 200ms)                              | `show pfcwd config`                        | ✓ Detection time at 200ms<br>⚠ N/A<br>✗ Detection time incorrect                                             |
| [PFC Watchdog Restore](#pfc-watchdog--config)                  | PFC Config       | RoCE | Specific check for Watchdog Restoration time (e.g., 400ms)                            | `show pfcwd config`                        | ✓ Restoration time at 400ms<br>⚠ N/A<br>✗ Restoration time incorrect                                         |
| [PFC Disabled](#pfc-watchdog--config)                          | PFC Config       | UEC  | Confirm PFC is strictly disabled for UEC priorities/queues                            | `show pfc priority`                        | ✓ PFC fully disabled<br>⚠ N/A<br>✗ PFC enabled on UEC queues - config error                                  |
| [PFC Suppression](#pfc-watchdog--config)                       | PFC Config       | UEC  | Validation check: Zero total PFC frames in UEC mode                                   | `show pfc counters`                        | ✓ Zero PFC frames<br>⚠ N/A<br>✗ PFC frames detected - mode violation                                         |
| [ARS Adaptive Routing](#adaptive-routing-ars)                  | Routing          | RoCE | Verify Adaptive Routing Strategy is 'flowlet-quality' for RoCE                        | `show ars`                                 | ✓ Mode set to flowlet-quality<br>⚠ N/A<br>✗ Routing mode mismatch                                            |
| [ARS Adaptive Routing](#adaptive-routing-ars)                  | Routing          | UEC  | Verify Adaptive Routing Strategy is 'packet-spray' for UEC                            | `show ars`                                 | ✓ Mode set to packet-spray<br>⚠ N/A<br>✗ Routing mode mismatch                                               |
| [CONFIG_DB ARS Profile](#adaptive-routing-ars)                 | Config           | UEC  | Validate saved ARS profile matches the running UEC configuration                      | `cat /etc/sonic/config_db.json`            | ✓ Profile set to packet-spray<br>⚠ N/A<br>✗ Config mode mismatch                                             |
| [DLB Hardware Spray](#dlb-hardware-spray)                      | Routing          | UEC  | Confirm Broadcom DLB hardware groups are active for packet spray                      | `docker exec syncd bcmcmd "dlb stat show"` | ✓ Hardware spray active<br>ℹ bcmcmd tool unavailable<br>✗ N/A                                                |
| [UC3 Queue Health](#queue-health-uc3--uec)                     | Queue Health     | RoCE | Monitor UC3 (Lossless) queue for drops (should be zero in RoCE)                       | `show queue counters`                      | ✓ Zero drops in lossless queue<br>⚠ Rare drop events<br>✗ Sustained drops - lossless violation               |
| [UEC Queue Health](#queue-health-uc3--uec)                     | Queue Health     | UEC  | Monitor UEC queue for ECN marks and tolerable drops                                   | `show queue counters`                      | ✓ ECN marking with moderate drops<br>⚠ Excessive drop rate<br>✗ No ECN activity or deep queues               |
| [Config DB Consistency](#config-db-consistency)                | Config           | Both | Audit config_db.json for expected RoCE/ARS entry counts                               | `cat /etc/sonic/config_db.json`            | ✓ Entry count matches expected (e.g. 1298)<br>⚠ N/A<br>✗ Entry count mismatch - config drift                 |
| [PBR Policies](#pbr-policies)                                  | Routing          | Both | Detect Policy Based Routing rules applied to AI interfaces                            | `show policy-map`                          | ✓ PBR policies configured on AI interfaces<br>ℹ No PBR configured<br>✗ N/A                                   |
| [Telemetry Service](#telemetry-service)                        | System           | Both | Verify the system telemetry/gNMI service is running and healthy                       | `systemctl status telemetry`               | ✓ Service active and healthy<br>⚠ Service intermittent<br>✗ Service inactive or failed                       |

---

## Detailed Troubleshooting

### Zombie Links (Admin UP / Oper DOWN)

**Symptom:** Interfaces are administratively enabled (`admin status: up`) but physically disconnected or failed (`oper status: down`).

**Description:** Identify ports that are administratively UP but operationally DOWN (physical failure)

**Command:**

```bash
show interfaces status | grep "up" | grep "down"
```

**Expect:** ✓ No zombie links found | ⚠ N/A | ✗ Zombie links present - verify cabling and optics

**Issue:** Physical layer link establishment fails when transceivers cannot complete auto-negotiation or detect valid optical/electrical signals. This occurs from improperly seated cables (insufficient connector click-in), failed or dirty transceivers (dust on optical interface degrading signal), mismatched speed or FEC settings between peers (400G vs. 200G, RS-FEC vs. disabled), damaged fiber or DAC cables (physical breaks, bent beyond minimum bend radius), or remote peer interface being administratively down or misconfigured. "Zombie links" waste switch port resources, create confusion during troubleshooting, and indicate potential cabling infrastructure issues affecting multiple ports.

**Impact:** Port capacity is lost reducing fabric bandwidth, misleading monitoring shows ports as "up" in admin view, troubleshooting is complicated requiring physical inspection, and pattern of multiple zombie links indicates systematic cabling or installation issues. **Severity: Medium** - capacity loss and operational confusion.

**Fix:**

1. Verify cable physical seating: Reseat both ends, ensure proper click/lock
2. Inspect transceiver: `show interfaces transceiver dom` for RX power, temperature
3. Clean transceiver optical interfaces: Use proper fiber cleaning tools
4. Verify speed/FEC match with peer: Both sides must agree on 400G/RS-FEC
5. Check remote peer status: Ensure peer interface is admin UP
6. Test cable: Swap with known-good cable to isolate failure
7. Replace failed transceiver if DOM shows hardware fault

---

### Port Speeds

**Symptom:** GPU fabric ports running at speeds lower than 400G (e.g., 200G, 100G) or unexpected breakout mode.

**Description:** Confirm negotiated speed matches capability (400G) on all AI fabric host/spine ports

**Command:**

```bash
show interfaces status | grep -v "400G"
```

**Expect:** ✓ All ports at expected speed | ⚠ N/A | ✗ Speed mismatch or downgraded links detected

**Issue:** Speed negotiation failures occur when auto-negotiation is disabled on one end forcing manual speed configuration, mismatched hardcoded speeds between switch and NIC (switch at 400G, NIC at 200G), unexpected breakout configuration applied (1x400G split into 4x100G), or transceivers downgrading due to signal integrity issues where poor cable quality forces fallback to lower speed. AI fabric depends on 400G links for critical north-south (host-to-leaf) and east-west (spine-to-leaf) bandwidth, and any speed reduction creates immediate bottlenecks.

**Impact:** Bandwidth reduced by 50-75% (400G → 200G/100G) creating severe throughput degradation, training job completion times doubled or tripled, All-to-All collective operations bottlenecked causing multi-GPU scaling to collapse, and potential for asymmetric configurations where some paths run 400G while others run 200G creating unpredictable load balancing behavior. **Severity: High** - critical bandwidth reduction.

**Fix:**

1. Check current speed: `show interfaces status` for all AI fabric ports
2. Verify config_db.json: Look for hardcoded speed settings
3. Set correct speed: `config interface speed <interface> 400000`
4. Enable auto-negotiation if disabled: `config interface autoneg <interface> enabled`
5. Check transceiver capability: Some transceivers don't support 400G
6. Verify cable spec: Ensure cables rated for 400G (AOC, DAC length limits)
7. Reboot interface if needed: `config interface shutdown/startup <interface>`

---

### BGP Sessions

**Symptom:** BGP neighbors in `Active`, `Connect`, or `Idle` state instead of `Established` (with numeric prefix count).

**Description:** Verify BGP sessions are Established with all expected spine/leaf neighbors

**Command:**

```bash
show bgp summary
```

**Expect:** ✓ All required sessions established | ⚠ Some sessions idle | ✗ Sessions down - routing unavailable

**Issue:** BGP session failures prevent route exchange breaking the routing control plane. Causes include IP connectivity loss where physical link is up but Layer 3 routing to peer IP fails, ASN mismatch between peers (switch configured for AS 65000, peer is AS 65001), BGP authentication failures if MD5 passwords don't match, BGP timer mismatches causing premature session teardown, firewall or ACL blocking TCP port 179, or BGP process restart/crash leaving sessions in limbo. Without established BGP sessions, the switch cannot learn routes to GPU subnets creating blackholes where traffic destined for specific nodes is dropped.

**Impact:** Complete loss of connectivity to destinations behind failed BGP peer, routing tables incomplete causing traffic blackholes, ECMP paths reduced as missing BGP neighbors means missing next-hops, and cascading failures where one failed link causes route instability across the fabric as BGP constantly reconverges. **Severity: Critical** - routing plane failure causing connectivity loss.

**Fix:**

1. Verify IP connectivity: `ping <neighbor-ip>` to confirm Layer 3 reachability
2. Check BGP configuration: `show running-config | grep bgp`
3. Verify ASN matches: Ensure both sides configured with correct ASN
4. Check BGP timers: `show bgp neighbors` for timer values
5. Review BGP logs: `show logging | grep bgp` for error messages
6. Verify no ACLs blocking: Check for rules blocking TCP/179
7. Restart BGP if needed: `config bgp shutdown/startup`
8. Check for BGP authentication failures in logs

---

### ECMP Multipathing

**Symptom:** Single next-hop visible for a destination subnet that should be load-balanced across multiple spines/leaves.

**Description:** Validate full Equal-Cost Multi-Path fan-out to next tier for bandwidth maximization

**Command:**

```bash
show ip route <AI-subnet>
show ip route <gpu_subnet>
```

**Expect:** ✓ Full multipath fan-out (≥N paths) | ⚠ Reduced path count | ✗ Single path - bandwidth bottleneck

**Issue:** ECMP path reduction occurs when parallel BGP sessions to multiple spines are down reducing available next-hops, routing policy errors prefer single path over ECMP, maximum paths configuration limits ECMP width (default may be 8, need 16+), or asymmetric link states where some links flap causing inconsistent path counts across time. 3-tier CLOS architecture depends on ECMP to distribute traffic across all available paths (8 GPUs × 400G = 3.2Tbps requires 8+ uplinks at 400G each), and loss of ECMP means traffic concentrates on single link creating massive hotspots. Bisection bandwidth collapses from N×400G to 1×400G.

**Impact:** Severe bandwidth bottleneck reduces fabric capacity by 90%+ (8 paths → 1 path = 87.5% loss), single uplink saturates at 400G while others sit idle creating massive congestion, training jobs slow dramatically as All-to-All collectives bottle​neck on single path, and hash polarization causes uneven traffic distribution where some flows collide on same path while other paths remain empty. **Severity: Critical** - fabric bisection bandwidth collapse.

**Fix:**

1. Check route table: `show ip route <gpu_subnet>` count next-hops
2. Verify expected path count: Should match number of spine connections
3. Check BGP sessions: All parallel sessions must be Established
4. Verify ECMP max-paths: `show running-config | grep maximum-paths`
5. Increase max-paths if needed: `config bgp maximum-paths 32`
6. Check link status: All parallel uplinks must be operationally UP
7. Monitor path stability: Flapping links cause ECMP churn
8. Verify route metrics are equal: Unequal metrics break ECMP

### PBR Policies

**Symptom:** AI traffic not following specific routing policies or incorrectly routed to management interfaces.

**Description:** Detect Policy Based Routing rules applied to AI interfaces

**Command:**

```bash
show policy-map
```

**Expect:** ✓ PBR policies configured on AI interfaces | ℹ No PBR configured | ✗ N/A

**Issue:** Policy-Based Routing (PBR) overrides standard destination-based routing to steer traffic based on source IP, specific protocols, or other fields. In AI clusters, PBR often segregates control traffic from compute traffic. Missing PBR rules can cause high-bandwidth compute traffic to leak onto the management plane or default routes, causing blackholes or crowding out critical control signals.

**Impact:** Traffic blackholing, management network saturation, or inability to reach specific GPU subnets. **Severity: High** - routing logic failure.

**Fix:**

1. Check interface applied policies: `show policy-map interface`
2. specific policies: `show policy-map type pbr`
3. Verify ACL matches: Ensure traffic matches the defined ACLs
4. Re-apply policy: `config interface pbr <interface> add <policy-name>`

---

### Interface Errors & Drops

**Symptom:** `RX_ERR`, `TX_ERR`, `RX_DRP`, or `TX_DRP` counters incrementing rapidly.

**Description:** Monitor physical integrity (CRC) and congestion (Drops) counters for growth

**Command:**

```bash
show interfaces counters
```

**Expect:** ✓ Minimal or no increments | ⚠ Low static error rate | ✗ Errors incrementing - physical layer issue

**Issue:** Interface errors and drops indicate different failure modes. RX_ERR/TX_ERR (CRC errors, symbol errors) point to physical layer degradation from dirty or damaged fiber optics, bad transceivers with failing lasers, cable damage from excessive bending or crushing, or environmental interference (EMI from adjacent power cables). RX_DRP/TX_DRP indicate buffer exhaustion where switch ASIC cannot process packets fast enough, typically from congestion where inbound traffic exceeds egress capacity, microbursts overwhelming shallow buffers, or ACL/policy drops rejecting traffic. In RoCE lossless mode, drops should be near zero as PFC prevents buffer overflow, while UEC mode tolerates drops as congestion signal.

**Impact:** Physical errors cause packet retransmissions increasing latency by 10-100x, silent data corruption if FEC cannot correct errors, application-level timeouts and failures, and progressive link degradation leading to complete failure. Drops in RoCE mode violate lossless guarantees causing RDMA operations to fail, training job crashes from dropped gradient updates, and PFC storms propagating backpressure across fabric. **Severity: High** - Data integrity and performance critical.

**Fix:**

1. Identify error type: Check if RX_ERR/TX_ERR (physical) or RX_DRP/TX_DRP (congestion)
2. For physical errors: `show interfaces counters errors` for detailed breakdown
3. Clean/replace optics: Use proper fiber cleaning tools, swap transceivers
4. Check cable: Inspect for damage, test with cable tester
5. For drops in RoCE: Check PFC configuration `show pfc counters`
6. For drops in UEC: Verify WRED/ECN configuration `show qos wred-policy`
7. Monitor trends: Rapidly incrementing counters indicate active failure
8. Check environmental: EMI sources, temperature, humidity

---

### PFC Activity (Priority Flow Control)

**Symptom:** **RoCE Mode:** Excessive XOFF (pause) frames indicating a "PFC Storm". **UEC Mode:** Any PFC frames detected (UEC should be PFC-free).

**Description:** In RoCE mode, check for Priority Flow Control frames indicating backpressure; in UEC mode, ensure NO pause frames are generated

**Command:**

```bash
show pfc counters
```

**Expect:** **RoCE:** ✓ Moderate balanced RX/TX activity | ⚠ Zero frames under load | ✗ Excessive activity or PFC storm | **UEC:** ✓ Zero PFC frames (RX:0, TX:0) | ✗ PFC frames detected - config mismatch

**Issue:** PFC behavior differs critically between modes. In RoCE lossless mode, PFC PAUSE frames (XOFF) signal buffer congestion to upstream switches creating backpressure, while excessive PFC indicates "PFC storms" where cascading backpressure locks up entire fabric (Head-of-Line blocking), slow receivers unable to drain buffers fast enough, or microburst traffic overwhelming buffer capacity. In UEC mode, ANY PFC frames indicate catastrophic configuration mismatch as UEC relies on packet spray and ECN/drops for congestion control, not pause frames, meaning PFC enabled on wrong priority classes or config_db contains stale RoCE settings.

**Impact:** RoCE PFC storms cause fabric-wide performance collapse with all switches paused, training job throughput drops to near-zero as GPUs wait for network, deadlock scenarios requiring manual intervention to break, and innocent bystanders affected by contagion (one slow NIC pauses entire fabric). UEC PFC frames indicate broken congestion control with packet spray defeated by pauses, severe performance degradation from conflicting mechanisms, and potential data loss from unexpected lossless behavior. **Severity: Critical** - fabric-wide failure.

**Fix:**

1. Check PFC counter trends: `show pfc counters` look for rapid TX increases
2. For RoCE PFC storm: Identify source with highest TX count
3. Check PFC watchdog: `show pfcwd config` should detect and mitigate
4. Tune buffer thresholds: Increase WRED min/max to absorb bursts
5. Identify slow receiver: Check host-side NIC for issues
6. For UEC PFC detection: Verify mode configuration `show qos`
7. Disable PFC on UEC priorities: `config pfc priority disable`
8. Audit config_db.json: Remove stale PFC configuration

### Queue Health (UC3 & UEC)

**Symptom:** **RoCE:** Drops in UC3 queue. **UEC:** Deep queues without ECN marking.

**Description:** Monitor specific queue counters for drops (lossless violation) and watermarks (latency)

**Command:**

```bash
show queue counters
```

**Expect:** **RoCE:** ✓ Zero drops in lossless queue | ✗ Sustained drops - lossless violation | **UEC:** ✓ ECN marking with moderate drops | ✗ No ECN activity or deep queues

**Issue:** Queue counters provide granular visibility into congestion. In RoCE (lossless), `UC3` drops are forbidden and indicate PFC failed to pause the link fast enough or HEAD-OF-LINE blocking. In UEC, queue depth should be dynamic; constantly deep queues indicate the congestion control loop (ECN/Packet Spray) is reacting too slowly.

**Impact:** RoCE drops kill performance via retransmissions. Deep UEC queues introduce latency variances (jitter) that desynchronize parallel training jobs. **Severity: High** - performance bottleneck.

**Fix:**

1. Check specific queue: Identify if UC3 (Lossless) or UC0-2 (Lossy)
2. For RoCE drops: Check PFC configuration upstream
3. For Deep Queues: Tune WRED profiles (lower min threshold)
4. Check Watermarks: `show queue watermarks` to see peak usage

---

### Forward Error Correction (FEC) Status

**Symptom:** `Uncorrected` errors > 0. FEC mode is not `rs` (Reed-Solomon) for 400G ports.

**Description:** Confirm Forward Error Correction is enabled on all high-speed ports and check for uncorrectable errors

**Command:**

```bash
show interfaces fec status
```

**Expect:** ✓ FEC enabled on all ports, RS-FEC mode, zero uncorrectable errors | ⚠ Some ports without FEC | ✗ Uncorrectable errors present - data corruption risk

**Issue:** FEC operates at the physical layer correcting bit errors before they corrupt frames. RS-FEC (Reed-Solomon Forward Error Correction) is mandatory for 400G links due to higher bit error rates at extreme speeds, providing ability to correct multiple bit errors per block. Uncorrected errors occur when error density exceeds FEC correction capability indicating severe signal degradation from damaged cables, failing transceivers with weak optical power, excessive link length beyond specification, or connector contamination. Each uncorrected FEC block represents corrupted data requiring retransmission causing massive latency spikes (microseconds to milliseconds), and in worst case silent data corruption if application-layer checksums don't catch errors.

**Impact:** Uncorrected FEC errors cause data corruption requiring expensive retransmissions, latency spikes of 100-1000x normal as packets must be resent, training gradients corrupted leading to model divergence and wasted compute, TCP retransmit storms consuming bandwidth, and progressive link degradation as signal quality worsens over time. Missing RS-FEC on 400G links means operating without safety net where even minor signal issues cause immediate failures. **Severity: Critical** - data corruption and reliability.

**Fix:**

1. Check FEC status: `show interfaces fec status` on all ports
2. Verify RS-FEC mode: Should show "rs" for 400G links
3. Enable FEC if disabled: `config interface fec <interface> rs`
4. For uncorrected errors: Immediate action required
5. Check optical power: `show interfaces transceiver dom` verify RX power in range
6. Clean optical interfaces: Use proper cleaning tools
7. Replace cable: Swap with known-good to isolate failure
8. Replace transceiver: If cable swap doesn't fix, transceiver likely failing
9. Monitor: Set alert for any uncorrected FEC errors

---

### Detailed Error Counters (CRC, Overruns)

**Symptom:** Incrementing Overruns (OVR) or CRC errors.

**Description:** Check for Receive/Transmit Overruns and CRC errors indicating ASIC bottleneck or physical corruption

**Command:**

```bash
show interfaces counters | grep -E "OVR|CRC"
```

**Expect:** ✓ Zero overruns/CRC | ⚠ Minimal count | ✗ Growing under load - hardware or physical issue

**Issue:** Overruns and CRC errors represent distinct physical/hardware failures. RX/TX Overruns (OVR) indicate switch ASIC cannot process packets fast enough (rare on modern high-speed ASICs) or PCIe backplane backpressure preventing data movement to CPU, typically from Head-of-Line blocking in queues or buffer management bugs. CRC errors represent physical bit corruption where frame check sequence fails validation, caused by fiber damage, dirty optics, bad transceivers, or cable exceeding length specification. These errors occur below FEC layer meaning signal degradation exceeded FEC correction capability.

**Impact:** CRC errors force frame retransmission doubling latency and consuming bandwidth with duplicate traffic, corrupted data if not caught by higher-layer checksums causing silent failures, and progressive link quality degradation eventually causing complete link failure. Overruns indicate ASIC saturation creating traffic drops, potential fabric-wide congestion as one bottleneck affects all flows, and need for immediate vendor support as modern ASICs should not overrun under normal conditions. **Severity: High** - physical layer integrity compromised.

**Fix:**

1. Isolate error location: Note which interface(s) showing errors
2. For CRC errors: Physical layer issue
   - Clean optical interfaces thoroughly
   - Swap cable with known-good, note if error follows cable
   - Check cable length: Verify within spec for optics type
   - Replace transceiver if cable swap doesn't help
3. For Overruns: ASIC/buffer issue
   - Check buffer utilization: `show queue watermarks`
   - Review QoS policy: May have misconfiguration
   - Contact vendor support: Overruns on modern ASIC are unusual
4. Monitor trends: Rapidly growing counters indicate active failure
5. Document: Note error patterns for RMA/support cases

---

### WRED & ECN Configuration

**Symptom:** **RoCE:** Deep thresholds missing (min=256KB+), or ECN disabled. **UEC:** Shallow thresholds missing (min=64KB), or drop probability is zero.

**Description:** Verify WRED (Weighted Random Early Detection) and ECN (Explicit Congestion Notification) thresholds are correctly configured for the traffic mode

**Command:**

```bash
# RoCE
show qos wred-policy ROCE

# UEC
show qos wred-policy UEC
```

**Expect:** **RoCE:** ✓ Min=256KB, Max=1024KB, ECN enabled | ✗ Mismatch - verify DCQCN headroom | **UEC:** ✓ Min=64KB, Max=256KB, Drop probability ~5% | ✗ Mismatch - congestion signaling broken

**Issue:** RoCE and UEC require opposite buffer strategies. RoCE (lossless) needs deep buffers (min 256KB, max 1024KB) to absorb microbursts without packet drops, as any drop breaks RDMA semantics and triggers expensive retransmissions, early ECN marking to trigger DCQCN congestion control before buffers fill, and low drop probability (<5%) preferring ECN signaling over drops. UEC (lossy with recovery) needs shallow buffers (min 64KB, max 256KB) for fast queue drain reducing latency, aggressive ECN marking and drops as primary congestion signals, and non-zero drop probability (~5%) as UEC uses drops for path load feedback to packet spray algorithm. Configuration mismatches break congestion control with RoCE dropping packets violating lossless guarantees or UEC accumulating deep queues adding hundreds of microseconds latency.

**Impact:** RoCE with shallow buffers causes frequent drops breaking lossless semantics, RDMA connection failures and training crashes, and poor burst absorption leading to PFC storms. UEC with deep buffers creates latency bloat with queue depths reaching milliseconds, delayed congestion reaction allowing problems to cascade, and packet spray ineffectiveness as feedback signals come too late. Wrong ECN settings break control loops DCQCN relying on early warnings or UEC packet spray ignoring congestion. **Severity: High** - mode-specific performance failure.

**Fix:**

1. Verify current mode: Determine if running RoCE or UEC
2. Check WRED config: `show qos wred-policy <MODE>`
3. For RoCE misconfig:
   - Set min threshold: 256KB minimum
   - Set max threshold: 1024KB for headroom
   - Enable ECN: green marking essential
   - Low drop probability: 0-5%
4. For UEC misconfig:
   - Set min threshold: 64KB for fast reaction
   - Set max threshold: 256KB moderate depth
   - Enable ECN: green marking
   - Non-zero drops: ~5% for signaling
5. Update config_db.json: Persist changes
6. Verify with Ansible: Run tags=phase5 validation

---

### Adaptive Routing (ARS)

**Symptom:** **RoCE:** Mode is not `flowlet-quality`. **UEC:** Mode is not `packet-spray`.

**Description:** Verify Adaptive Routing Strategy matches traffic mode requirements (flowlet for RoCE, spray for UEC)

**Command:**

```bash
show ars
```

**Expect:** **RoCE:** ✓ Mode set to flowlet-quality | ✗ Routing mode mismatch | **UEC:** ✓ Mode set to packet-spray | ✗ Routing mode mismatch

**Issue:** Adaptive routing determines how traffic load-balances across ECMP paths. RoCE flowlet-quality mode maintains packet ordering within TCP-like flows by keeping flowlets together (burst of packets with <50μs gaps stay on same path), prevents packet reordering that breaks RDMA/RoCE assumptions, and uses link quality metrics for path selection avoiding degraded links. UEC packet-spray mode sprays individual packets across all available ECMP paths for maximum bandwidth utilization, relies on receiver-side reordering and forward error correction to handle out-of-order delivery, and dynamically adjusts spray based on congestion feedback (drops/ECN). Wrong mode causes RoCE packet reordering breaking connection state or UEC hash polarization where all flows collide on same paths due to static hashing.

**Impact:** RoCE with packet-spray causes massive packet reordering and out-of-sequence delivery breaks RDMA connection reliability requiring expensive retransmissions, throughput collapse as connections constantly reset, and training failures from communication errors. UEC with flowlet-quality creates hash polarization where traffic concentrates on subset of paths leaving others idle, bandwidth underutilization with perhaps 30-40% of fabric capacity unused, and hotspots causing unnecessary congestion and drops. **Severity: Critical** - fundamental load balancing broken.

**Fix:**

1. Check current ARS mode: `show ars`
2. Verify against deployment mode: RoCE or UEC
3. For RoCE: Set flowlet-quality mode
   - Edit config_db.json: Set ARS profile
   - Apply configuration
   - Verify: `show ars` confirms flowlet-quality
4. For UEC: Set packet-spray mode
   - Edit config_db.json: Set spray profile
   - Verify DLB hardware groups: `docker exec syncd bcmcmd "dlb stat show"`
   - Confirm spray is active
5. Restart switch if needed for profile change
6. Monitor traffic distribution: Verify balanced across paths

### DCN Counters

**Symptom:** Zero DCN packets detected despite congestion in UEC mode.

**Description:** Check for Drop Congestion Notification packets (UEC specific signaling)

**Command:**

```bash
show queue counters | grep dcn
```

**Expect:** ✓ DCN signaling active | ℹ DCN counters not exposed | ✗ N/A

**Issue:** DCN (Drop Congestion Notification) is a specific signaling mechanism for UEC where switches generate notification packets upon dropping traffic to inform senders immediately. Absence of DCN activity during congestion means senders are relying solely on timeouts or ACKs, which is too slow for modern high-speed fabrics.

**Impact:** Slow reaction to congestion, massive packet loss before sources throttle. **Severity: Medium** - UEC optimization.

**Fix:**

1. Verify DCN feature: Check ASIC capability
2. Enable DCN: Via QoS profile configuration
3. Monitor: Check if DCNs increase with drops

---

### DLB Hardware Spray

**Symptom:** Traffic polarization (imbalanced links) despite UEC mode being generated.

**Description:** Confirm Broadcom DLB hardware groups are active for packet spray

**Command:**

```bash
docker exec syncd bcmcmd "dlb stat show"
```

**Expect:** ✓ Hardware spray active | ℹ bcmcmd tool unavailable | ✗ N/A

**Issue:** Dynamic Load Balancing (DLB) in Broadcom ASICs enables packet-level spraying across ECMP members. If the hardware groups aren't initialized or are stuck, the switch falls back to static hashing (flow-based), which is inefficient for AI workloads.

**Impact:** Bandwidth fragmentation. A 400G flow matches one link, capping throughput at 400G instead of full bisection bandwidth. **Severity: High** - UEC requirement.

**Fix:**

1. Check SDK status: Run the bcmcmd
2. Reload Profile: Re-apply the UEC config profile
3. Capacity: Ensure DLB groups aren't exhausted

---

### PFC Watchdog & Config

**Symptom:** Watchdog timer not set to detect "storms" (e.g. 200ms) or restore flows (400ms). PFC enabled on wrong priorities.

**Description:** Ensure PFC Watchdog is configured to detect and break deadlocks in RoCE mode

**Command:**

```bash
show pfcwd config
show pfc priority
```

**Expect:** **RoCE:** ✓ Watchdog configured (detect=200ms, restore=400ms), priorities [3,4] | ✗ Missing or misconfigured | **UEC:** ✓ PFC fully disabled | ✗ PFC enabled - mode violation

**Issue:** PFC Watchdog protects RoCE fabrics from deadlock scenarios where circular dependencies in pause frame propagation freeze entire fabric (NIC A pauses Switch B pauses NIC C pauses Switch A creating cycle), single failed NIC continuously transmitting PAUSE frames permanently stops traffic on an entire priority class, or software bugs in flow control logic cause stuck queues. Without watchdog, these scenarios require manual intervention (reboot switches/NICs) causing extended outages. Watchdog detects stuck queues (no traffic for detection_time_ms), temporarily drops the lossless guarantee on frozen queue allowing traffic to drain, and restores normal PFC operation after restoration_time_ms. PFC on wrong priorities (e.g., enabled on best-effort traffic or UEC) breaks traffic separation and creates unintended lossless behavior.

**Impact:** Missing PFC watchdog means single bad NIC freezes entire fabric requiring manual recovery, extended outages measured in minutes to hours as operators identify and resolve deadlock, and cascading failures as frozen ports affect routing protocol keepalives causing BGP sessions to drop. PFC on wrong priorities causes traffic class conflicts, UEC mode falsely operating as lossless defeating packet spray, and mysterious performance issues difficult to debug without deep packet inspection. **Severity: Critical** - fabric availability protection.

**Fix:**

1. For RoCE mode:
   - Check watchdog configuration: `show pfcwd config`
   - Set detection time: 200ms typical `config pfcwd interval 200 400`
   - Set restoration time: 400ms (2x detection)
   - Verify on all interfaces: Should apply to lossless priorities
   - Check PFC priorities: `show pfc priority` - should be [3, 4] typically
   - Enable on correct priorities only: `config pfc priority 3,4 enable`
2. For UEC mode:
   - Verify PFC fully disabled: `show pfc priority` all should be disabled
   - Disable if present: `config pfc priority disable`
   - Verify no PFC frames: `show pfc counters` should show zeros
3. Persist to config: Update config_db.json
4. Monitor: Set alerts for watchdog triggers

---

### Config DB Consistency

**Symptom:** Running state works, but `config_db.json` has old/missing entries.

**Description:** Audit config_db.json for expected RoCE/ARS entry counts

**Command:**

```bash
cat /etc/sonic/config_db.json
```

**Expect:** ✓ Entry count matches expected | ✗ Entry count mismatch - config drift

**Issue:** SONiC architecture relies on `config_db.json` as the persistent source of truth. Changes made via CLI often update running state (Redis) but might not persist to disk if `config save` isn't run, or if automation scripts fail. A reboot will revert the switch to the last saved state.

**Impact:** "It worked until we rebooted." potential for massive outages after maintenance windows. **Severity: Medium** - operational risk.

**Fix:**

1. Diff: Compare running config with saved config
2. Save: `config save`
3. Audit: Automated checks of line counts/checksums

---

### Telemetry Service

**Symptom:** Dashboards (Grafana) showing gaps or "No Data".

**Description:** Verify the system telemetry/gNMI service is running and healthy

**Command:**

```bash
systemctl status telemetry
```

**Expect:** ✓ Service active and healthy | ✗ Service inactive or failed

**Issue:** The telemetry container or service usually handles gNMI/streaming telemetry. If it crashes or leaks memory, the control plane is fine, but observability is lost.

**Impact:** Flying blind. Cannot debug issues retrospectively. **Severity: Low** - observability only.

**Fix:**

1. Status: `systemctl status telemetry`
2. Restart: `systemctl restart telemetry`
3. Logs: `docker logs telemetry`

---

**Goal**: Validate actual data throughput and latency across the fabric "Rails".

**Strategy: Rail-Optimized Testing**:
Test "Rail 1" (NIC #1 on all nodes) simultaneously, then "Rail 2", etc. This isolates specific sets of Spine/Superspine switches associated with that rail.

**Tools**:

- `ib_write_bw` (Throughput)
- `rping` (Connectivity)

---

## Future Enhancements

- [ ] **Automated WRED/PFC Configuration**: Apply recommended settings automatically
- [ ] **Real-time PFC Storm Detection**: Daemonized monitoring with alerts
- [ ] **Credit-Loop Detection**: Advanced routing table analysis
- [ ] **Historical Trend Analysis**: Track counter changes over time
- [ ] **Correlation with Host Events**: Cross-reference switch and host issues
