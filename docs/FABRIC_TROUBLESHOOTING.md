# Fabric Troubleshooting Guide

This guide provides comprehensive troubleshooting steps for issues identified by the `fabric_analyzer.py` validation engine.

## Quick Reference Table

| Category         | Check                                                | Symptom                                  | Severity      |
| :--------------- | :--------------------------------------------------- | :--------------------------------------- | :------------ |
| **Physical**     | [Link Integrity (FEC)](#link-integrity-fec-uncorr)   | `FEC Uncorrectable` errors (>15 symbols) | Critical      |
| **Physical**     | [Bit Error Rate](#symbol--crc-errors)                | `RX_SYM` or `RX_CRC` errors              | Critical/Warn |
| **Physical**     | [Transceiver Temperature](#transceiver-temperature)  | Transceiver Temp > Threshold             | Warning       |
| **Physical**     | [Link Speed/State](#link-speed--state-mismatch)      | Speed mismatch or Link Down              | Critical      |
| **Physical**     | [Lane Health](#lane-health-per-lane-diagnostics)     | Single-lane FEC/Symbol errors            | Critical      |
| **Physical**     | [Tx Bias/Voltage](#tx-biasvoltage-dom)               | DOM Tx bias or voltage out of spec       | Warning       |
| **Connectivity** | [Missing Links](#missing-links)                      | Actual link count < Expected             | Critical      |
| **Connectivity** | [Cable Swap](#cable-swap)                            | Incorrect wiring detected                | Critical      |
| **Connectivity** | [LLDP Mismatch](#lldp-mismatch)                      | Neighbor identity/port mismatch          | Critical      |
| **Topology**     | [Architecture & Rail Topo](#architecture--rail-topo) | Invalid Rail/Plane design                | Critical      |
| **Topology**     | [Topology Consistency](#topology-consistency)        | Graph rules violation                    | Warning       |
| **Topology**     | [Rail Balance](#rail-balance)                        | Uneven host distribution                 | Warning       |
| **Routing**      | [BGP Sessions](#bgp-session-issues)                  | Idle or Missing BGP sessions             | Critical      |
| **Routing**      | [ECMP Path Asymmetry](#ecmp-path-asymmetry)          | Unequal path counts across leaves        | Warning       |
| **Capacity**     | [Oversubscription](#oversubscription-capacity)       | Bandwidth ratio > 1:1 (or Design Spec)   | Info/Warn     |
| **Capacity**     | [PFC Deadlock Risk](#pfc-deadlock-risk)              | PFC pause frames > threshold             | Critical      |
| **Config**       | [QoS/PFC Consistency](#qos--pfc-consistency)         | Mismatched QoS profiles across hosts     | Warning       |
| **Config**       | [DCQCN Config](#dcqcn-config)                        | Inconsistent Congestion Control          | Warning       |
| **Config**       | [PFC Config](#pfc-config)                            | Inconsistent Flow Control                | Critical      |
| **Config**       | [Cross-Layer PFC](#cross-layer-pfc)                  | Host-Switch PFC negotiation fail         | Critical      |
| **Config**       | [MTU Mismatch](#mtu-mismatch)                        | Frame drops due to MTU variance          | Critical      |
| **System**       | [IP Configuration](#ip-configuration)                | Invalid RDMA/BDF/Netplan                 | Critical      |
| **System**       | [Leaf-Host IP Pattern](#leaf-host-ip-pattern)        | Subnet/Rack alignment mismatch           | Warning       |
| **System**       | [Host Redundancy](#host-redundancy-bonding)          | Bond interface degraded / Non-LACP       | Critical      |
| **System**       | [Buffer Exhaustion](#buffer-exhaustion)              | Queue drops or memory pressure           | Critical      |
| **Security**     | [MAC Flapping](#mac-flapping)                        | Port security violations                 | Critical      |
| **Performance**  | [Congestion Signals](#congestion-signals)            | ECN marks or queue buildup               | Warning       |

---

## Physical Layer Validation

### Quantitative Health Thresholds

#### Good / Marginal / Bad Guidance

- **Pre-FEC BER & FEC**:
  - **Marginal**: If FEC correctable counters are climbing quickly or BER exceeds `1e‑12` on a correctly configured 400G link, treat the module or fiber as marginal and plan replacement.
  - **Critical**: Repeated uncorrectables on a single lane (per-lane counters) are a strong replacement signal, even if the aggregate link is technically up.
- **DOM Power & Laser Health**:
  - **Laser Off**: Rx or Tx power reading `0.0001` typically means laser off / no signal; investigate admin state or module fault.
  - **Lane Check**: Perform per-lane TX/RX checks on QSFP-DD when only one lane is failing.

---

### Link Integrity (FEC Uncorr)

**Forward Error Correction (FEC) uncorrectable errors** occur when the 400GE PHY detects too many bit errors in a received data block (codeword) for its algorithm to fix—typically more than 15 symbol errors per codeword for RS(544,514)-FEC used in 400GE PAM4 links. Though FEC corrects most random bit errors, uncorrectable ones indicate bursts of corruption severe enough to cause packet loss or CRC errors because the affected codeword is dropped once it is flagged as uncorrectable. The link stays up because the overall Symbol Error Rate (SER) has not yet crossed the high-SER threshold that would trigger a link retrain or down event, which often requires multiple consecutive uncorrectable codewords.

FEC uncorrectable errors are an **early** but serious indication that the physical path is operating beyond the safety margin of RS-FEC, even if the link remains administratively up. Most persistent FEC issues on 400GE PAM4 links ultimately trace back to dirty or marginal optics, poor Rx power, or degraded transceivers rather than upper-layer problems, so always exhaust physical hygiene and DOM validation before chasing higher-layer causes.

**Common Causes**:

- **Physical contamination (most common)**: 400GE uses PAM4 modulation, which is highly sensitive to reduced Signal-to-Noise Ratio (SNR); dust, dirt, oil, or slightly mis-seated connectors introduce loss and reflections that manifest as burst errors FEC cannot repair.
- **Low optical power**: Receive power operating near the module’s sensitivity floor pushes pre-FEC BER toward the RS(544,514)-FEC design limit (around 2.4×10^-4), causing frequent FEC corrections and occasional uncorrectable events.
- **Fiber/patch cord defects**: Crushed jackets, tight bends, micro-bends, or damaged ferrules intermittently increase attenuation and modal noise, creating sporadic error bursts instead of uniform loss.
- **Transceiver degradation**: Aging lasers, laser clipping near power limits, or internal analog noise inside a QSFP-DD module can distort PAM4 levels and increase lane-specific error density even when DOM looks “in spec.”
- **Electrical signal issues**: Poor signal integrity or crosstalk on the electrical lanes (SerDes) between the switch/NIC ASIC and the QSFP-DD cage can create correlated symbol errors that overwhelm FEC on one or more lanes.

**Troubleshooting**:

1. **Inspect and clean connectors (mandatory first step)**
   Use a proper inspection scope and one-click cleaner on both cable connectors and transceiver ports, and only mate “clean to clean” after inspection. Reseating without cleaning can grind contamination into the ferrule and permanently increase insertion loss.

2. **Reseat modules and cables**
   Fully remove and firmly reinsert the QSFP-DD module, then reinsert the MPO/LC connector until you feel and hear it click; marginal mechanical contact can cause intermittent loss and error bursts.

3. **Check Digital Optical Monitoring (DOM)**
   - Run `show interface transceiver details` (or equivalent).
   - Verify Rx power is comfortably within the module’s recommended range (for many 400G DR4/FR4 optics, this is typically around -2 to -8 dBm, not merely above the absolute sensitivity limit).
   - If Rx is hovering near the sensitivity floor (for example, around -10 to -12 dBm depending on optic and vendor spec), suspect dirty patch panels, long runs near budget, or failing fibers upstream.

4. **Isolate the component**
   - **Swap fiber**: Replace the patch cable with a known-good, short, reference cable and recheck FEC and symbol error counters.
   - **Swap transceivers**: Move the optic to a different port, or swap with a spare; if the errors follow the transceiver, the module is likely faulty.
   - **Loopback test**: If supported, run a physical loopback (Tx to Rx on the same module) and generate traffic; persistent uncorrectable errors in loopback strongly implicate the module or port rather than the external fiber plant.

5. **Verify FEC mode and settings**
   Ensure both sides use the same FEC type (for example, RS-FEC for 400GE PAM4) and that FEC is not disabled on one side while enabled on the other. While many mismatches will prevent link-up, misconfigured “auto” modes can occasionally negotiate marginal combinations that stay up but experience high error counts.

6. **Firmware/driver and platform checks**
   If issues persist across multiple known-good cables and modules, check:
   - NIC or switch PHY/SerDes firmware release notes for known PAM4/FEC issues.
   - Driver and OS versions on hosts for bugs related to 400G link stability or statistics reporting.
   - Vendor-recommended settings for pre-emphasis, equalization, and FEC tuning where applicable.

7. **Monitor trend and thresholds**
   Track pre-FEC and post-FEC error counters over time; rising pre-FEC BER with increasing FEC corrections is often an early indicator that a path is slowly degrading and will eventually produce frequent uncorrectables even before the link flaps.

---

### Lane Health (Per-Lane Diagnostics)

**Alert**: Single lane shows disproportionate FEC uncorrectables, symbol errors, or Rx power compared to other lanes in the same QSFP-DD.

400G links comprise 4×100G or 8×50G lanes multiplexed into one logical link. A single failing lane can cause packet loss while the aggregate link appears "healthy," making this a critical blind spot for fabric stability.

**Common Causes**:

- **Lane-specific contamination**: Dust covering only one fiber position in MPO connector.
- **Laser failure**: Single VCSEL or EML in the QSFP-DD module failing.
- **SerDes issues**: ASIC-to-cage electrical lane problems affecting one specific lane.
- **Fiber position error**: MPO polarity flip or fiber mis-map puts wrong Tx/Rx pair together.

**Troubleshooting**:

1. **Check per-lane DOM**: `show interfaces transceiver detail lane` - look for one lane with low Rx power or high errors.
2. **Lane-specific FEC counters**: Most platforms expose per-lane FEC stats; identify the failing lane.
3. **MPO inspection**: Use MPO inspection scope - contamination often hits edge fibers first.
4. **Lane swap test**: Some platforms allow lane remapping to confirm electrical vs optical issue.

---

### Tx Bias/Voltage (DOM)

**Alert**: Transceiver Tx bias current, Tx power, or supply voltage outside module specifications.

While Rx power gets most attention, Tx-side DOM parameters indicate laser health and electrical supply issues that can cause intermittent failures under load.

**Common Causes**:

- **Aging laser**: Tx bias climbing as laser degrades to maintain target power.
- **Power supply noise**: Voltage ripple affecting laser driver stability.
- **Thermal runaway**: Module overheating causing bias current spikes.

**Troubleshooting**:

1. **Trend Tx bias**: Rising bias over time = aging laser, plan replacement.
2. **Check voltage rails**: Supply voltage < spec often precedes total module failure.
3. **Correlate with Tx power**: If bias is high but Tx power is low, laser is failing.

---

### Symbol & CRC Errors

**Symbol Errors (`RX_SYM`)** indicate corruption detected at or near the PCS/SerDes layer, often representing low-level symbol flips or bursts that FEC had to correct or could not fully repair. **CRC Errors (`RX_CRC`)** represent Ethernet frames whose payload failed the frame check sequence and were discarded by the MAC, usually after the underlying FEC and PCS processing has already flagged uncorrectable conditions.

In a healthy 400GE PAM4 environment with FEC enabled, a small number of raw symbol errors are expected and should be mostly masked by FEC; sustained growth in CRC errors or rapidly increasing `RX_SYM` counts indicates that the physical link has moved beyond normal operating margins. Symbol and CRC errors are often the visible manifestation of the same underlying SNR, power, or integrity problems that also produce FEC uncorrectables.

**Common Causes**:

- **Marginal signal quality**: Dirty optics, low Rx power, and marginal link budgets cause elevated pre-FEC BER and concentrated error bursts that eventually surface as symbol or CRC errors even when FEC is active.
- **Loose or intermittently seated connections**: Partially inserted MPO/LC connectors or QSFP-DD modules cause micro-interrupts, brief loss-of-signal events, and clusters of symbol errors that may not fully drop the link.
- **Fiber stress or bend radius violations**: Tight bends near the transceiver or in cable management, crushed bundles, or kinked jumpers can introduce time-varying attenuation and reflections that lead to burst errors rather than constant loss.
- **Electrical integrity issues**: Poor signal integrity on host-side electrical lanes (PCB routing, cages, or NIC connectors) manifests as `RX_SYM` increments without clear optical DOM changes.
- **Incompatible or failing optics**: Mismatched vendor-coded optics, modules operating out of spec, or early-life failures can show up first as intermittent CRC errors under load.

**Troubleshooting**:

1. **Quantify the error rate**
   - Use `show interfaces counters` plus `watch` or repeated polling to determine how fast `RX_SYM` and `RX_CRC` counters increment under typical load.
   - Correlate with application metrics (packet drops, retransmissions, congestion signals) to judge operational impact.

2. **Clean and reseat**
   Apply the same **clean → inspect → reseat** workflow used for FEC issues; many symbol and CRC problems disappear once you remove contamination and restore firm mechanical contact.

3. **Check DOM and link budget**
   - Validate Rx/Tx power, temperature, and voltage.
   - Ensure the optical budget has margin relative to the transceiver’s spec and distance; if the path is at or near budget, consider shorter or higher-grade fiber or reducing the number of intermediate patch panels.

4. **Replace cable or patch path**
   Swap the suspect patch cord with a short, known-good cord; if errors immediately stop, tag and remove the bad jumper from circulation rather than returning it to spares.

5. **Port and module swap**
   - Move the transceiver to another port on the same device, or to a different device if possible.
   - If the error pattern follows the module, replace the optic; if it follows the port regardless of optic, investigate ASIC or cage issues.

6. **Traffic pattern and load checks**
   Some marginal links only show errors under high throughput or certain modulation stress patterns; run synthetic line-rate tests (e.g., `iperf`, vendor traffic generator) to validate stability across full utilization.

---

### Transceiver Temperature

**Alert**: Transceiver temperature exceeding threshold (commonly around 65–70°C for commercial QSFP-DD modules).

Modern 400G optics integrate on-board temperature sensors and thermal protection; when modules approach or exceed their rated operating range, they can increase error rates, throttle performance, or shut down to protect themselves. Even before automatic shutdown, elevated temperatures often correlate with rising FEC, symbol, or CRC error counters.

**Common Causes**:

- **Poor airflow through the chassis**: Blocked intake/exhaust, reversed airflow modules, or dense cabling directly in front of fans increases back-pressure and local hot spots.
- **High ambient temperature**: A hot aisle or rack with insufficient cooling margin can push all modules toward the top of their specified temperature range.
- **Module-specific fault**: A single module drawing abnormal power, with internal component failure or miscalibrated sensors, can run significantly hotter than neighbors in the same environment.

**Troubleshooting**:

1. **Check fan status and thermal sensors**
   - Verify fan speeds, direction, and health via `show environment` / `show platform` commands.
   - Confirm that the chassis and line card ambient temperatures are within spec for the platform.

2. **Inspect physical airflow**
   - Ensure cables are dressed to allow front-to-back or back-to-front airflow as designed.
   - Remove obstructions in front of intake vents, and avoid coiling excess fiber directly in front of fan trays.

3. **Compare with adjacent modules**
   - If all or most modules in a line card or row are hot, suspect systemic airflow or ambient issues.
   - If a single module is significantly hotter than others in the same environment and slot type, treat it as a likely hardware defect.

4. **Mitigate and re-test**
   - Increase fan speed policy if supported, or improve rack-level cooling.
   - If a specific module repeatedly hits high-temperature alarms even after airflow remediation, replace it and monitor whether the condition clears.

---

### Link Speed & State Mismatch

**Alert**: Link is `DOWN` or negotiated speed is lower than expected (for example, 200G instead of 400G).

This typically indicates that the two ends could not agree on compatible parameters (speed, FEC, lane mapping) or that the physical media cannot support the requested mode. For modular systems and breakouts, miswiring or unsupported breakout combinations can also result in partial link-up at a lower rate.

**Common Causes**:

- **Auto-negotiation or configuration mismatch**: Different `speed`, `fec`, or `autoneg` settings on each end, or mismatched breakout definitions.
- **Cable or transceiver incompatibility**: Using a lower-speed DAC/AOC or an optic that only supports 2×100G or 4×100G modes in a port expecting 1×400G.
- **Administrative shutdown**: Interface set to `shutdown` or disabled by higher-level orchestration.
- **Unsupported mix of FEC and speed modes**: Certain optics require FEC to be enabled at specific speeds and will not link otherwise.

**Troubleshooting**:

1. **Validate configuration on both ends**
   - Confirm `speed`, `fec`, `mtu`, and `autoneg` settings match.
   - For breakouts, ensure the logical port structure on the switch matches the physical cable/fanout.

2. **Toggle interface**
   - Perform `shutdown` / `no shutdown` or equivalent to clear transient negotiation state.
   - Observe logs for negotiation failures, FEC mismatches, or module compliance warnings.

3. **Check media support**
   - Verify that the exact DAC/AOC/optic model is supported at the configured speed and FEC mode on this platform.
   - For DACs, check length limits; overly long passive DACs at 400G may only be supported with specific FEC or not at all.

4. **Swap cable or transceiver**
   Use a known-good, supported module or cable; if the link comes up at the expected speed, the original media is faulty or unsupported.

5. **Inspect for link flaps**
   If the link repeatedly comes up at 400G and then falls back or flaps, correlate with FEC and error counters; an unstable physical layer can manifest as apparent speed negotiation problems.

---

### Advanced Optical Validation

#### Pre-Deployment

- **OTDR/Reflectometry**: Perform interpretation for each fiber run, insertion loss, and return loss measurement. Optional CD/PMD characterization on long-haul paths.
- **Baseline**: Establish a baseline to distinguish “day-0 plant problems” from later hardware failures.

#### During Troubleshooting

- **Targeted OTDR**: Recommended on chronic-problem links.
- **Deep Analysis**: Use an optical spectrum analyzer or protocol/bit‑error‑rate tester for stubborn high-BER/FEC cases.
- **Stress Testing**: Use PRBS/BERT or traffic-generator tests in conjunction with loopbacks to validate stability under load, not just idle.

---

## Connectivity Validation

### Missing Links

**Alert**: Actual link count is lower than expected (for example, `Act: 7, Exp: 8`).

Missing links reduce available bandwidth and redundancy and can create asymmetric topologies that break equal-cost multipath (ECMP) assumptions in leaf–spine designs. The validation engine cross-checks the discovered topology against the design to flag absent or mis-placed connections.

**Common Causes**:

- **Cabling miss or human error**: A planned link was never physically installed, or was left disconnected at one end.
- **Dead or disabled hardware**: A switch or NIC port with no light because it is failed, administratively down, or blocked by hardware policy.
- **Wrong destination port**: Cable patched to the wrong device or wrong port, often discovered by separate topology-consistency checks.

**Troubleshooting**:

1. **Identify the specific missing edge**
   - Use `fabric_topology.png`, `connections.csv`, or equivalent design artifacts to pinpoint the exact source and destination ports that should be connected.
   - Cross-reference with LLDP or CDP neighbor information where available.

2. **Perform a physical audit**
   - Walk the row or rack and visually inspect the expected ports for connected cables.
   - Verify labels and color codes against the design documents.

3. **Check link lights and interface state**
   - If the cable is present but there is no link light, inspect DOM (for optics) or cable health (for DAC/AOC).
   - Swap the cable; if the new cable comes up immediately, tag the original as bad.

4. **Validate logical configuration**
   - Confirm the associated interfaces are enabled and not in an error-disabled state.
   - Ensure the port is in the correct VLAN, VRF, or LAG where relevant, and not blocked by STP or other control-plane policies.

---

### Cable Swap

**Alert**: Physical cabling does not match the valid topology design (e.g., Leaf connected to wrong Spine port or wrong Spine entirely).

**Common Causes**:

- **Human Error**: Technician plugged cable into adjacent port or wrong panel.
- **Labeling Error**: Cable tags incorrect during installation.

**Troubleshooting**:

1. **Trace Cable**: Physically trace the cable from source to destination.
2. **Check LLDP**: `show lldp neighbors` to identify what is actually connected.
3. **Rewire**: Move connection to the correct port as per `fabric_topology.png`.

---

### LLDP Mismatch

**Alert**: Discovered neighbor via LLDP/CDP doesn't match expected topology (wrong chassis/port).

Even with physical connectivity, logical topology mismatches break ECMP, cause blackholing, or create loops.

**Common Causes**:

- **Cable mis-patch**: Plugged into wrong switch port.
- **Config drift**: Interface moved to wrong VLAN/LAG after initial deployment.
- **Dual-homing confusion**: Server NIC cabled to multiple leafs incorrectly.

**Troubleshooting**:

1. **show lldp neighbors**: Compare discovered vs expected chassis/port.
2. **Cross-reference topology**: Use `fabric_topology.png` or cabling spreadsheet.
3. **Physical verification**: Follow cable from port to confirm termination point.

---

## Topology Validation

### Architecture & Rail Topo

**Alert**: Fabric does not match the standard Rail-Optimized design (e.g., missing planes, wrong spine count).

**Common Causes**:

- **Design Deviation**: Ad-hoc expansion without following reference architecture.
- **Missing Hardware**: Spines or Leaves not yet racked/powered.

**Troubleshooting**:

1. **Inventory Check**: Verify all switches are powered and reachable.
2. **Review Design**: Compare against reference architecture documents.

---

### Topology Consistency

**Alert**: Graph theoretical rules violated (e.g., disconnected graph, leaf-to-leaf links).

**Common Causes**:

- **Cabling Mess**: Random links connected for testing and left in place.
- **Loops**: Accidental connection between two leaf ports.

**Troubleshooting**:

1. **Remove Rouge Links**: Disconnect cables not in the design.
2. **Check Spanning Tree**: `show spanning-tree` for blocks.

---

### Rail Balance

**Alert**: Uneven distribution of hosts across leaf switches (e.g., one leaf has 10 hosts, another has 2).

**Common Causes**:

- **Rack Density Variance**: Some racks fully populated, others sparse.
- **Cabling convenience**: Connecting hosts to nearest switch regardless of rail assignment.

**Troubleshooting**:

1. **Rebalance**: Physically move host uplinks to distribute load evenly.
2. **Impact**: Uneven balance causes straggler issues in AI training (waiting for slowest rail).

---

## Routing Validation

### BGP Session Issues

**Alert**: BGP session is `Idle` or `Active` instead of `Established`.

A non-established BGP session indicates a failure either at the underlying IP connectivity layer or in the BGP configuration (peering parameters, policies, or security). Because many fabric designs rely on BGP for underlay, unresolved BGP issues can impact large portions of the topology.

**Common Causes**:

- **L3 connectivity problems**: Interface or subinterface down, wrong IP address, missing route to the peer, or mismatched subnet mask.
- **ASN or peering parameter mismatch**: Incorrect `remote-as`, wrong neighbor address, or misaligned `update-source` or VRF.
- **Security and policy blocks**: Firewall, ACL, or CoPP policy blocking TCP port 179 or BGP packets from specific neighbors.
- **BGP timers or capability mismatch**: Aggressive timers or unsupported capabilities causing session resets.

**Troubleshooting**:

1. **Verify basic IP reachability**
   - From the router or switch VRF/namespace used by the BGP session, `ping <remote_ip>` and, if needed, `traceroute <remote_ip>`.
   - Confirm that the interface toward the peer is `up/up` and has the correct IP and mask.

2. **Check BGP configuration**
   - Verify `router bgp <asn>` and `neighbor <ip> remote-as <asn>` on both sides.
   - Confirm any `update-source`, `ebgp-multihop`, or VRF settings match the design.

3. **Inspect logs and BGP diagnostics**
   - Use `show logging`, `show bgp neighbors`, or vendor equivalent to look for notification codes and reason phrases (for example, "Bad Peer AS", "Hold Timer Expired").
   - Frequent state transitions (Idle ↔ Active ↔ Connect) often indicate reachability or TCP-session issues.

4. **Check ACLs, firewalls, and CoPP**
   - Ensure there is no ACL or firewall blocking TCP port 179 between peers.
   - Review control-plane policing to make sure BGP packets are not being dropped under load.

5. **Stability and convergence testing**
   After resolving configuration or reachability issues, flap the session in a controlled window if needed and validate that it converges predictably, with routes learned and installed as expected.

---

### ECMP Path Asymmetry

**Alert**: Leaf-to-spine paths show unequal link counts (e.g., Leaf1 has 4/6 spines reachable).

Uneven ECMP paths cause hash polarization and uneven load distribution across the fabric.

**Common Causes**:

- **Selective BGP failure**: Some spine-leaf BGP sessions down.
- **IGP metric issues**: OSPF/IS-IS costs causing suboptimal path selection.
- **ACL/policy blocking**: Selective route filtering between specific leaf-spine pairs.

**Troubleshooting**:

1. **show bgp summary on each leaf**: confirm all expected spine neighbors Established.
2. **show ip route spine-prefix**: verify equal-cost paths exist.
3. **Traceroute validation**: Test connectivity to spine anycast IPs from multiple leaves.

---

## Capacity Validation

### Oversubscription (Capacity)

**Alert**: Ratio of downlink bandwidth (toward hosts) to uplink bandwidth (toward spines) exceeds the configured design target (for example, >1:1 or >3:1).

Oversubscription is not inherently a fault—it is often a deliberate design choice—but unexpected or elevated oversubscription can create congestion, increased latency, and head-of-line blocking, especially in lossless or PFC-enabled fabrics. The analyzer flags conditions where the realized spine–leaf ratio diverges from the documented intent.

**Common Causes**:

- **Intentional architecture trade-offs**: Designs that accept 3:1, 4:1, or higher oversubscription to reduce spine count or optics cost.
- **Failed or down uplinks**: Spine or uplink port failures reduce effective uplink capacity, increasing oversubscription beyond the intended ratio without changing the host-facing capacity.
- **Incremental growth without uplink scaling**: Adding more hosts or higher-speed NICs on leaves without adding corresponding spine bandwidth.

**Troubleshooting**:

1. **Check uplink health and status**
   - Verify all expected spine-facing links are up and error-free.
   - Resolve any physical or configuration issues causing uplinks to remain down or degraded.

2. **Reconcile with the design**
   - Compare the measured ratio against the documented design intent; if they match, treat the alert as informational and ensure capacity planning accounts for expected congestion.
   - If the ratio is worse than intended, plan remediation such as adding more spines, upgrading spine links, or reducing per-leaf host density.

3. **Observe operational impact**
   - Monitor queue depths, congestion signals (ECN, PFC), and flow completion times during peak load.
   - If oversubscription is intentional but impact is unacceptable, consider revising the design target.

---

### PFC Deadlock Risk

**Alert**: PFC pause frames transmitted/received exceed threshold (indicates congestion risk).

PFC storms can deadlock lossless fabrics, especially when hosts and switches have mismatched pause configurations.

**Common Causes**:

- **Congestion hotspot**: Oversubscribed leaf or spine link.
- **PFC asymmetry**: Host sends PFC but switch doesn't honor, or vice versa.
- **Misconfigured priorities**: Wrong traffic class mapped to lossless PFC.

**Troubleshooting**:

1. **show interface pfc stats**: identify which priority experiencing pauses.
2. **Check PFC config consistency**: across fabric using your existing QoS section.
3. **Correlate with queue stats**: identify the congested queue/priority.

---

## Configuration & Consistencies

### QoS & PFC Consistency

**Alert**: Messages such as "Host X has different QoS profile" or "PFC enabled in Lossy fabric."

Mismatched QoS and PFC policies can create asymmetric behavior where some flows see strict priority handling while others are treated as best effort, and misconfigured PFC in a fabric designed to be lossy can cause deadlocks or unexpected pause storms. Consistency is critical for predictable latency and throughput.

**Common Causes**:

- **Configuration drift**: Manual changes, emergency fixes, or one-off overrides on select nodes that were never merged back into the golden configuration.
- **Partial orchestration failure**: Ansible or other automation skipped a subset of hosts due to temporary failures, leaving them with outdated profiles.
- **Different hardware or OS capabilities**: Not all devices support the same QoS queue structures or PFC granularity, leading to approximate mappings.

**Troubleshooting**:

1. **Re-apply golden configuration**
   - Re-run the relevant automation to push the intended QoS and PFC profiles across all fabric nodes.
   - Example:

     ```bash
     ansible-playbook playbooks/network/switch_config.yaml
     ```

2. **Diff against a known-good node**
   - Use `show running-config` or API dumps to compare an outlier against a properly configured reference.
   - Pay attention to queue maps, trust settings (CoS/DSCP), PFC priority mappings, and buffer allocations.

3. **Validate end-to-end behavior**
   - Run controlled tests (for example, DSCP-marked flows) to confirm that packets receive the expected treatment across multiple hops.
   - Ensure that PFC is only enabled on traffic classes that are intended to be lossless and that all devices on those paths honor the same priorities.

---

### DCQCN Config

**Alert**: Inconsistent DCQCN parameters (CNP, Alpha, Beta) across RoCE devices.

**Troubleshooting**:

1. **Show RoCE Params**: Verify ECN thresholds.
2. **Align**: Ensure all NICs match switch standard.

---

### PFC Config

**Alert**: Priority Flow Control enabled on some ports/priorities but not others.

**Troubleshooting**:

1. **Show PFC**: Check priorities enabled (usually 3 or 4).
2. **Buffer headroom**: Ensure sufficient headroom configured.

---

### Cross-Layer PFC

**Alert**: Host NIC expects Lossless but Switch Port configured as Lossy (or vice versa).

**Troubleshooting**:

1. **Negotiation**: Check DCBX (LLDP) status.
2. **Map**: Verify partial config drift.

---

### MTU Mismatch

**Alert**: Jumbo frame size mismatch causing drops (typical: host 9216 vs switch 9234).

MTU mismatches silently drop large frames, killing AI/ML training throughput.

**Common Causes**:

- **Host vs switch mismatch**: Different default MTU settings.
- **VXLAN overhead**: Insufficient headroom for encapsulation.
- **Config drift**: Manual MTU changes on subset of devices.

**Troubleshooting**:

1. **ping -s 9000 df-bit**: end-to-end test between hosts.
2. **show interface | include mtu**: across all fabric devices.
3. **Standardize**: Set consistent system-wide MTU (recommend 9216 or 9234).

---

## System Health Sections

### IP Configuration

**Alert**: Invalid IP/Subnet or BDF assignment on Host Interface.

**Troubleshooting**:

1. **Check Netplan**: Verify static IP assignments.
2. **Check RDMA**: `show rdma link` for state.

---

### Leaf-Host IP Pattern

**Alert**: Host IP address does not match the Rack/Leaf subnet pattern (e.g., Host in Rack 5 has IP from Rack 3's subnet: 10.5.10.50/24 when it should be 10.3.10.50/24).

**Why This Matters**: In rail-optimized AI/ML fabrics, each rack/leaf switch serves a dedicated subnet for optimal ECMP hashing, local ARP resolution, and failure domain isolation. Always validate: Host Location → Leaf Location → IP Subnet → Gateway. Fix wiring first, then IP assignments. Deploy automation to catch drift before it impacts production jobs. Misaligned IPs cause:

- **Hash polarization**: Flows from one rack hash to wrong leaf spines, creating hotspots.
- **ARP flooding**: Cross-rack ARP requests overwhelm switches.
- **Training stragglers**: All-reduce operations wait for misaligned nodes.

**Automated Validation Strategy**:
The `fabric_analyzer.py` utilizes **Subnet Inference** when direct Switch IP data is unavailable:

- **Pattern**: `172.<RailSubnet>.<LeafGroup>.<HostID>`
- **RailSubnet**: Derived from `fabric_rules.yaml` RDMA mapping (e.g., `ionic_5` → 33).
- **LeafGroup**: Inferred from connected Leaf Hostname (e.g., `Rail1-L1` → 1).

**Validation Methods**:

#### Method 1: Subnet-to-Leaf Mapping (Used by Analyzer)

Expected Pattern: `172.<RDMA_NET>.<LEAF_ID>.X`

- `ionic_5` on `Rail1-L1` must be `172.33.1.X`.
- `ionic_5` on `Rail1-L2` must be `172.33.2.X`.

#### Method 2: Leaf ARP Table Validation

```bash
# On each leaf switch
show ip arp | grep -E "172\.[0-9]" | awk '{print $2" "$1}' | sort -k2 -V | uniq -c
# Expected: Each /24 subnet appears only on its designated leaf pair
```

#### Method 3: End-to-End Ping + Traceroute

```bash
# From host, verify local leaf is gateway (1 hop)
ping -c3 172.<NET>.<LEAF>.1  # Primary leaf gateway
traceroute -n -m1 172.<NET>.<LEAF>.1   # Should show 1 hop
```

**Common Causes**:

1. **Wiring cross-connect**: Host in Rack 5 cabled to Rack 3 leaf switches.
2. **Netplan/DHCP misconfig**: Static IPs assigned wrong rack prefixes.
3. **Rack relocation**: Server moved between racks but IP unchanged.
4. **Automation failure**: Ansible inventory rack_id drifted from physical location.

**Comprehensive Troubleshooting Workflow**:

1. **Map Current State**:

   ```bash
   # Generate current host->rack mapping
   ansible hosts -m shell -a "echo \$(hostname -s).$(ip -4 addr show ens3f0 | grep inet | awk '{print \$2}' | cut -d/ -f1)" --one-line
   # Extract leaf neighbor per host
   ansible hosts -m shell -a "lldpcli show neighbors"
   ```

2. **Physical Wiring Audit**:
   - Trace cables from host checks to patch panel labels.
   - Document Mismatches: Host Rack # → Leaf Rack #.

3. **IP Assignment Correction (Immediate)**:
   - **Static Netplan Fix**:

     ```yaml
     # /etc/netplan/01-fabric.yaml
     addresses: [172.33.1.22/24] # CORRECT for Rail1-L1
     gateway4: 172.33.1.1
     ```

   - **Apply**: `sudo netplan apply`

---

### Host Redundancy (Bonding)

**Alert**: Bond has fewer than 2 slaves or mode is not `802.3ad` (LACP) where LACP is expected.

Host link redundancy relies on LAG/bonding to tolerate individual link or transceiver failures without impacting service. A degraded bond reduces resilience and can also distort load balancing across the remaining links.

**Common Causes**:

- **Cable or link failure**: One member link is down due to physical issues, causing the bond to operate on a single active leg.
- **Switch port-channel misconfiguration**: Switch ports not configured as LACP members, incorrect LAG ID, or inconsistent hashing policies.
- **Host-side bonding misconfiguration**: Bond mode set to an active–backup or balance mode instead of `802.3ad`, or incorrect LACP parameters.

**Troubleshooting**:

1. **Check member interface status on the host**
   - Use `ip link show` or equivalent to verify that all expected slave interfaces are `UP`.
   - Confirm that the bond interface itself is up and passing traffic.

2. **Inspect LACP state**
   - On Linux, examine `/proc/net/bonding/bond0` (or appropriate bond name) to verify that each slave is in the correct aggregator and in `ACTIVE` state.
   - Look for consistent “Aggregator ID” values; if one leg is in a different aggregator or shows `standby`, the switch side may be misconfigured.

3. **Validate switch-side port-channel configuration**
   - Confirm that all member ports are in the same port-channel, using LACP where required, and that they are not err-disabled.
   - Ensure hashing algorithms and VLAN/tenant configurations are consistent across all members.

4. **End-to-end functional test**
   - Pass traffic over the bond and manually disable one leg at a time to confirm that failover is lossless or within acceptable convergence bounds.
   - If failover results in noticeable disruption, investigate both host and switch logs for LACP and link events.

---

### Buffer Exhaustion

**Alert**: Hardware queue drops, memory buffer pressure, or tail drops under load.

Buffer exhaustion kills throughput during microbursts common in AI training workloads.

**Common Causes**:

- **Microburst traffic**: GPU all-reduce patterns overwhelm leaf buffers.
- **VOQ imbalance**: Virtual Output Queue starvation on specific destinations.
- **ASIC memory leak**: Firmware bug consuming packet buffer over time.

**Troubleshooting**:

1. **show queue stats**: identify which queues/port experiencing drops.
2. **show platform buffer**: check global buffer pool utilization.
3. **Traffic capture**: Use SPAN/ERSAPAN to characterize burst patterns.

---

## Security Validation

### MAC Flapping

**Alert**: MAC address instability (flapping between ports), port security violations.

MAC flapping indicates loops, mis-cabled bonds, or silent link flaps.

**Common Causes**:

- **Spanning tree issues**: Loops from mis-cabled redundant paths.
- **Bond misconfig**: LACP negotiation failure causing MAC to flap.
- **Silent link flaps**: Physical instability moving MAC between ports.

**Troubleshooting**:

1. **show mac address-table dynamic**: identify flapping MACs.
2. **show spanning-tree inconsistentports**: check for port state issues.
3. **show logging | include flap**: correlate with physical link events.

---

## Performance Validation

### Congestion Signals

**Alert**: ECN marks, explicit congestion notification, or growing queue depths.

Early congestion detection prevents full buffer exhaustion and PFC storms.

**Common Causes**:

- **Hotspot leaf/spine**: Uneven traffic distribution.
- **Elephant flows**: Single large flow consuming link capacity.
- **Hash polarization**: Poor ECMP hashing sending multiple flows same path.

**Troubleshooting**:

1. **show queuing ecn**: identify marked packets by class/port.
2. **show flow telemetry**: find elephant flows (>10% link utilization).
3. **ECMP hash validation**: Test same 5-tuple across multiple sources.
