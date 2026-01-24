# Fabric Troubleshooting Guide

This guide provides comprehensive troubleshooting steps for issues identified by the `fabric_analyzer.py` validation engine.

## Quick Reference Table

| Category | Check | Symptom | Severity |
| :-- | :-- | :-- | :-- |
| **Physical** | [Link Integrity (FEC)](#link-integrity-fec-uncorr) | `FEC Uncorrectable` errors (>15 symbols) | Critical |
| **Physical** | [Bit Error Rate](#symbol--crc-errors) | `RX_SYM` or `RX_CRC` errors | Critical/Warn |
| **Physical** | [Temperature](#transceiver-temperature) | Transceiver Temp > Threshold | Warning |
| **Physical** | [Link Speed/State](#link-speed--state-mismatch) | Speed mismatch or Link Down | Critical |
| **Connectivity** | [Missing Links](#missing-links-connectivity) | Actual link count < Expected | Critical |
| **Routing** | [BGP Sessions](#bgp-session-issues) | Idle or Missing BGP sessions | Critical |
| **Capacity** | [Oversubscription](#oversubscription-capacity) | Bandwidth ratio > 1:1 (or Design Spec) | Info/Warn |
| **Config** | [QoS/PFC Consistency](#qos--pfc-consistency) | Mismatched QoS profiles across hosts | Warning |
| **System** | [Host Redundancy](#host-redundancy-bonding) | Bond interface degraded / Non-LACP | Critical |


---

## Physical Layer Validation

### Link Integrity (FEC Uncorr)

**Forward Error Correction (FEC) uncorrectable errors** occur when the 400GE PHY detects too many bit errors in a received data block (codeword) for its algorithm to fix—typically more than 15 symbol errors per codeword. Though FEC corrects most random bit errors, uncorrectable ones indicate bursts of corruption severe enough to cause packet loss or CRC errors. The link stays up because the overall Symbol Error Rate (SER) hasn’t yet crossed the threshold that would force a link retrain or down event.

#### Common Causes

* **Physical contamination (most common)**: PAM4 modulation is highly sensitive; dust, dirt, or loose connectors reduce optical SNR, leading to intermittent burst errors.
* **Low optical power**: Received light levels too close to module sensitivity limits (e.g., -10 dBm or lower).
* **Fiber/patch cord defects**: Crushed, bent, or poorly terminated cables.
* **Transceiver degradation**: Laser aging, clipping, or internal electrical noise in the QSFP-DD module.
* **Electrical signal issues**: Noise or impedance mismatches on the electrical lanes between the ASIC and transceiver cage.


#### Recommended Troubleshooting Workflow

1. **Inspect and clean connectors**: Use a fiber scope and lint-free cleaner for both connectors and transceiver ports.
2. **Reseat modules and cables**: Reconnect firmly to eliminate poor physical or electrical contact.
3. **Check Digital Optical Monitoring (DOM)**: Verify Rx power levels are comfortably within normal (**-2 to -8 dBm**). Anything near or below -10 dBm indicates a marginal optical path.
4. **Isolate components**:
    *   Replace patch cable.
    *   Swap or relocate transceivers.
    *   Run a loopback test to localize whether the issue is fiber, module, or port.
5. **Check FEC configuration**: Ensure both ends use the same FEC mode (e.g., KP4 / RS-FEC).
6. **Update firmware/drivers**: Address possible PHY or SerDes tuning issues in the ASIC or NIC firmware.

#### Key Takeaway

FEC uncorrectable errors are an **early warning** of optical or electrical path degradation. Clean, inspect, and verify signal strength before replacing hardware or adjusting FEC/firmware settings. Persistent or escalating error rates almost always trace back to dirty optics or marginal Rx power in 400GE PAM4 systems.

---

### Symbol \& CRC Errors

**Symbol Errors (`RX_SYM`)** indicate corruption at the physical coding sublayer. **CRC Errors (`RX_CRC`)** indicate corrupted frames that had to be discarded.

#### Common Causes

* **Marginal Signal Quality**: Similar to FEC errors, often caused by dirty optics or low light levels.
* **Loose Connections**: Cable not fully clicked in.
* **Bent Fiber**: Exceeding bend radius.


#### Troubleshooting

1. **Check Error Rate**: Run `watch` on the interface counters. If errors are incrementing rapidly, the link is unstable.
2. **Clean \& Reseat**: Standard first step for all detailed errors.
3. **Replace Cable**: If errors persist after cleaning.
4. **Port Swap**: Move transceiver to another port to rule out switch ASIC issues.

---

### Transceiver Temperature

**Alert**: Transceiver temperature exceeding threshold (typically >65°C or >70°C).

#### Common Causes

* **Poor Airflow**: Blocked vents, fan failures, or back-pressure in hot aisle.
* **High Ambient Temp**: Datacenter hot aisle exceeding spec.
* **Module Fault**: Internal sensor failure or runaway power consumption.


#### Troubleshooting

1. **Check Fan Status**: Ensure switch/server fans are running at appropriate speeds (`rpm`).
2. **Inspect Physical Airflow**: Look for cabling blocking exhaust vents.
3. **Cross-reference Nearby Modules**: If only one module is hot, it's likely a bad module. If *all* are hot, it's an airflow/environment issue.

---

### Link Speed \& State Mismatch

**Alert**: Link is `DOWN` or negotiated speed is lower than expected (e.g., 200G instead of 400G).

#### Common Causes

* **Auto-negotiation Failure**: Settings mismatch between ends.
* **Cable Incompatibility**: Using a 200G cable in a 400G port.
* **Admin Down**: Interface explicitly disabled.


#### Troubleshooting

1. **Check Configuration**: Verify `speed`, `mtu`, and `fec` settings match on both ends.
2. **Toggle Interface**: `shutdown` / `no shutdown` to force re-negotiation.
3. **Swap Cable/Transceiver**: Identify faulty hardware.

---

## Connectivity Validation

### Missing Links (Connectivity)

**Alert**: Actual link count is lower than expected (e.g., `Act: 7, Exp: 8`).

#### Common Causes

* **Cabling Miss**: Technician missed a cable run.
* **Dead Hardware**: Switch or NIC port completely dead (no light).
* **Wrong Wiring**: Cable plugged into wrong port (checked by [Topology Consistency](#topology-consistency)).


#### Troubleshooting

1. **Identify Gap**: Use `fabric_topology.png` or `connections.csv` to find the missing edge.
2. **Physical Audit**: Walk the row and verify the cable presence.
3. **Link Light**: Check if LEDs are active. If not, swap cable.

---

## Routing Validation

### BGP Session Issues

**Alert**: BGP Session `Idle` or `Active` (Not `Established`).

#### Common Causes

* **L3 Connectivity**: Interface IP mismatch or link down.
* **ASN Mismatch**: Local/Remote AS configuration error.
* **Reachability**: Firewall or ACL blocking TCP 179.


#### Troubleshooting

1. **Ping Peer**: `ping <remote_ip>` from the specific VRF/namespace.
2. **Check Config**: Verify `router bgp`, `neighbor <ip> remote-as`.
3. **Check Logs**: `show logging` for BGP notification codes (e.g., OpenConfirm, Bad Peer AS).

---

## Capacity Validation

### Oversubscription (Capacity)

**Alert**: Ratio of Downlink Bandwidth (Hosts) to Uplink Bandwidth (Spines) exceeds design (e.g., > 1:1 or 3:1).

#### Common Causes

* **Architecture**: Intentional design choice for cost savings.
* **Failure**: Loss of uplinks (Spine failures) causing remaining links to carry more load.


#### Troubleshooting

1. **Check Uplink Health**: Are all spine links UP? If typical uplinks are down, fix them to restore bandwidth.
2. **Review Design**: If all links are UP, confirm if the oversubscription is intentional.

---

## Configuration \& consistencies

### QoS \& PFC Consistency

**Alert**: "Host X has different QoS profile" or "PFC enabled in Lossy fabric".

#### Common Causes

* **Config Drift**: Manual changes made to specific nodes.
* **Orchestration Failure**: Ansible playbook failed on subset of hosts.


#### Troubleshooting

1. **Re-run Config Playbooks**: Force re-application of the golden configuration.
    ```bash     ansible-playbook playbooks/network/switch_config.yaml     ```
2. **Diff Config**: `diff` the running config of the outlier against a known good node.

---

### Host Redundancy (Bonding)

**Alert**: Bond has <2 slaves or Mode is not `802.3ad` (LACP).

#### Common Causes

* **Cable Failure**: One leg of the bond is down.
* **Switch Config**: Switch ports not configured as Port-Channel/LACP.


#### Troubleshooting

1. **Check Links**: `ip link show` to see if member interfaces are UP.
2. **Check LACP**: `cat /proc/net/bonding/bond0`. Look for "Aggregator ID" match. If partial, switch side LACP may be misconfigured.

Here is an updated, more comprehensive version of your markdown file, expanded to the same level of detail as the FEC section while keeping your existing structure and voice.

***

# Fabric Troubleshooting Guide

This guide provides comprehensive troubleshooting steps for issues identified by the `fabric_analyzer.py` validation engine.

## Quick Reference Table

| Category | Check | Symptom | Severity |
| :-- | :-- | :-- | :-- |
| **Physical** | [Link Integrity (FEC)](#link-integrity-fec-uncorr) | `FEC Uncorrectable` errors (>15 symbols) | Critical |
| **Physical** | [Bit Error Rate](#symbol--crc-errors) | `RX_SYM` or `RX_CRC` errors | Critical/Warn |
| **Physical** | [Temperature](#transceiver-temperature) | Transceiver Temp > Threshold | Warning |
| **Physical** | [Link Speed/State](#link-speed--state-mismatch) | Speed mismatch or Link Down | Critical |
| **Connectivity** | [Missing Links](#missing-links-connectivity) | Actual link count < Expected | Critical |
| **Routing** | [BGP Sessions](#bgp-session-issues) | Idle or Missing BGP sessions | Critical |
| **Capacity** | [Oversubscription](#oversubscription-capacity) | Bandwidth ratio > 1:1 (or Design Spec) | Info/Warn |
| **Config** | [QoS/PFC Consistency](#qos--pfc-consistency) | Mismatched QoS profiles across hosts | Warning |
| **System** | [Host Redundancy](#host-redundancy-bonding) | Bond interface degraded / Non-LACP | Critical |


***

## Physical Layer Validation

### Link Integrity (FEC Uncorr)

**Forward Error Correction (FEC) uncorrectable errors** occur when the 400GE PHY detects too many bit errors in a received data block (codeword) for its algorithm to fix—typically more than 15 symbol errors per codeword for RS(544,514) KP4-FEC used in 400GE PAM4 links. Though FEC corrects most random bit errors, uncorrectable ones indicate bursts of corruption severe enough to cause packet loss or CRC errors because the affected codeword is dropped once it is flagged as uncorrectable. The link stays up because the overall Symbol Error Rate (SER) has not yet crossed the high-SER threshold that would trigger a link retrain or down event, which often requires multiple consecutive uncorrectable codewords.[^1][^2][^3][^4][^5]

#### Common Causes

- **Physical contamination (most common)**: 400GE uses PAM4 modulation, which is highly sensitive to reduced Signal-to-Noise Ratio (SNR); dust, dirt, oil, or slightly mis-seated connectors introduce loss and reflections that manifest as burst errors FEC cannot repair.[^6][^4][^5][^1]
- **Low optical power**: Receive power operating near the module’s sensitivity floor pushes pre-FEC BER toward the KP4 design limit (around 2.4×10^-4), causing frequent FEC corrections and occasional uncorrectable events.[^2][^3][^7][^8]
- **Fiber/patch cord defects**: Crushed jackets, tight bends, micro-bends, or damaged ferrules intermittently increase attenuation and modal noise, creating sporadic error bursts instead of uniform loss.
- **Transceiver degradation**: Aging lasers, laser clipping near power limits, or internal analog noise inside a QSFP-DD module can distort PAM4 levels and increase lane-specific error density even when DOM looks “in spec.”[^7][^9][^1]
- **Electrical signal issues**: Poor signal integrity or crosstalk on the electrical lanes (SerDes) between the switch/NIC ASIC and the QSFP-DD cage can create correlated symbol errors that overwhelm FEC on one or more lanes.[^4][^8][^1]


#### Recommended Troubleshooting Workflow

1. **Inspect and clean connectors (mandatory first step)**
Use a proper inspection scope and one-click cleaner on both cable connectors and transceiver ports, and only mate “clean to clean” after inspection. Reseating without cleaning can grind contamination into the ferrule and permanently increase insertion loss.
2. **Reseat modules and cables**
Fully remove and firmly reinsert the QSFP-DD module, then reinsert the MPO/LC connector until you feel and hear it click; marginal mechanical contact can cause intermittent loss and error bursts.
3. **Check Digital Optical Monitoring (DOM)**
    - Run `show interface transceiver details` (or equivalent).
    - Verify Rx power is comfortably within the module’s recommended range (for many 400G DR4/FR4 optics, this is typically around -2 to -8 dBm, not merely above the absolute sensitivity limit).[^10][^9][^7]
    - If Rx is hovering near the sensitivity floor (for example, around -10 to -12 dBm depending on optic and vendor spec), suspect dirty patch panels, long runs near budget, or failing fibers upstream.
4. **Isolate the component**
    - **Swap fiber**: Replace the patch cable with a known-good, short, reference cable and recheck FEC and symbol error counters.
    - **Swap transceivers**: Move the optic to a different port, or swap with a spare; if the errors follow the transceiver, the module is likely faulty.
    - **Loopback test**: If supported, run a physical loopback (Tx to Rx on the same module) and generate traffic; persistent uncorrectable errors in loopback strongly implicate the module or port rather than the external fiber plant.
5. **Verify FEC mode and settings**

Ensure both sides use the same FEC type (for example, KP4/RS-FEC for 400GE PAM4) and that FEC is not disabled on one side while enabled on the other. While many mismatches will prevent link-up, misconfigured “auto” modes can occasionally negotiate marginal combinations that stay up but experience high error counts.[^8][^1][^2][^4]
6. **Firmware/driver and platform checks**

If issues persist across multiple known-good cables and modules, check:
    - NIC or switch PHY/SerDes firmware release notes for known PAM4/FEC issues.
    - Driver and OS versions on hosts for bugs related to 400G link stability or statistics reporting.
    - Vendor-recommended settings for pre-emphasis, equalization, and FEC tuning where applicable.[^4][^8]
7. **Monitor trend and thresholds**

Track pre-FEC and post-FEC error counters over time; rising pre-FEC BER with increasing FEC corrections is often an early indicator that a path is slowly degrading and will eventually produce frequent uncorrectables even before the link flaps.[^1][^8][^4]

#### Key Takeaway

FEC uncorrectable errors are an **early** but serious indication that the physical path is operating beyond the safety margin of KP4-FEC, even if the link remains administratively up. Most persistent FEC issues on 400GE PAM4 links ultimately trace back to dirty or marginal optics, poor Rx power, or degraded transceivers rather than upper-layer problems, so always exhaust physical hygiene and DOM validation before chasing higher-layer causes.[^3][^5][^2][^6][^8][^1][^4]

***

### Symbol \& CRC Errors

**Symbol Errors (`RX_SYM`)** indicate corruption detected at or near the PCS/SerDes layer, often representing low-level symbol flips or bursts that FEC had to correct or could not fully repair. **CRC Errors (`RX_CRC`)** represent Ethernet frames whose payload failed the frame check sequence and were discarded by the MAC, usually after the underlying FEC and PCS processing has already flagged uncorrectable conditions.[^8][^4]

In a healthy 400GE PAM4 environment with FEC enabled, a small number of raw symbol errors are expected and should be mostly masked by FEC; sustained growth in CRC errors or rapidly increasing `RX_SYM` counts indicates that the physical link has moved beyond normal operating margins. Symbol and CRC errors are often the visible manifestation of the same underlying SNR, power, or integrity problems that also produce FEC uncorrectables.

#### Common Causes

- **Marginal signal quality**: Dirty optics, low Rx power, and marginal link budgets cause elevated pre-FEC BER and concentrated error bursts that eventually surface as symbol or CRC errors even when FEC is active.[^2][^3][^1][^4]
- **Loose or intermittently seated connections**: Partially inserted MPO/LC connectors or QSFP-DD modules cause micro-interrupts, brief loss-of-signal events, and clusters of symbol errors that may not fully drop the link.
- **Fiber stress or bend radius violations**: Tight bends near the transceiver or in cable management, crushed bundles, or kinked jumpers can introduce time-varying attenuation and reflections that lead to burst errors rather than constant loss.
- **Electrical integrity issues**: Poor signal integrity on host-side electrical lanes (PCB routing, cages, or NIC connectors) manifests as `RX_SYM` increments without clear optical DOM changes.
- **Incompatible or failing optics**: Mismatched vendor-coded optics, modules operating out of spec, or early-life failures can show up first as intermittent CRC errors under load.


#### Troubleshooting

1. **Quantify the error rate**
    - Use `show interfaces counters` plus `watch` or repeated polling to determine how fast `RX_SYM` and `RX_CRC` counters increment under typical load.
    - Correlate with application metrics (packet drops, retransmissions, congestion signals) to judge operational impact.
2. **Clean and reseat**

Apply the same **clean → inspect → reseat** workflow used for FEC issues; many symbol and CRC problems disappear once you remove contamination and restore firm mechanical contact.
3. **Check DOM and link budget**
    - Validate Rx/Tx power, temperature, and voltage.
    - Ensure the optical budget has margin relative to the transceiver’s spec and distance; if the path is at or near budget, consider shorter or higher-grade fiber or reducing the number of intermediate patch panels.[^9][^10][^7]
4. **Replace cable or patch path**

Swap the suspect patch cord with a short, known-good cord; if errors immediately stop, tag and remove the bad jumper from circulation rather than returning it to spares.
5. **Port and module swap**
    - Move the transceiver to another port on the same device, or to a different device if possible.
    - If the error pattern follows the module, replace the optic; if it follows the port regardless of optic, investigate ASIC or cage issues.
6. **Traffic pattern and load checks**

Some marginal links only show errors under high throughput or certain modulation stress patterns; run synthetic line-rate tests (e.g., `iperf`, vendor traffic generator) to validate stability across full utilization.

***

### Transceiver Temperature

**Alert**: Transceiver temperature exceeding threshold (commonly around 65–70°C for commercial QSFP-DD modules).[^10][^7]

Modern 400G optics integrate on-board temperature sensors and thermal protection; when modules approach or exceed their rated operating range, they can increase error rates, throttle performance, or shut down to protect themselves. Even before automatic shutdown, elevated temperatures often correlate with rising FEC, symbol, or CRC error counters.[^7][^10]

#### Common Causes

- **Poor airflow through the chassis**: Blocked intake/exhaust, reversed airflow modules, or dense cabling directly in front of fans increases back-pressure and local hot spots.
- **High ambient temperature**: A hot aisle or rack with insufficient cooling margin can push all modules toward the top of their specified temperature range.
- **Module-specific fault**: A single module drawing abnormal power, with internal component failure or miscalibrated sensors, can run significantly hotter than neighbors in the same environment.


#### Troubleshooting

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

***

### Link Speed \& State Mismatch

**Alert**: Link is `DOWN` or negotiated speed is lower than expected (for example, 200G instead of 400G).

This typically indicates that the two ends could not agree on compatible parameters (speed, FEC, lane mapping) or that the physical media cannot support the requested mode. For modular systems and breakouts, miswiring or unsupported breakout combinations can also result in partial link-up at a lower rate.

#### Common Causes

- **Auto-negotiation or configuration mismatch**: Different `speed`, `fec`, or `autoneg` settings on each end, or mismatched breakout definitions.
- **Cable or transceiver incompatibility**: Using a lower-speed DAC/AOC or an optic that only supports 2×100G or 4×100G modes in a port expecting 1×400G.
- **Administrative shutdown**: Interface set to `shutdown` or disabled by higher-level orchestration.
- **Unsupported mix of FEC and speed modes**: Certain optics require FEC to be enabled at specific speeds and will not link otherwise.[^1][^2][^4][^8]


#### Troubleshooting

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

***

## Connectivity Validation

### Missing Links (Connectivity)

**Alert**: Actual link count is lower than expected (for example, `Act: 7, Exp: 8`).

Missing links reduce available bandwidth and redundancy and can create asymmetric topologies that break equal-cost multipath (ECMP) assumptions in leaf–spine designs. The validation engine cross-checks the discovered topology against the design to flag absent or mis-placed connections.

#### Common Causes

- **Cabling miss or human error**: A planned link was never physically installed, or was left disconnected at one end.
- **Dead or disabled hardware**: A switch or NIC port with no light because it is failed, administratively down, or blocked by hardware policy.
- **Wrong destination port**: Cable patched to the wrong device or wrong port, often discovered by separate topology-consistency checks.


#### Troubleshooting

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

***

## Routing Validation

### BGP Session Issues

**Alert**: BGP session is `Idle` or `Active` instead of `Established`.

A non-established BGP session indicates a failure either at the underlying IP connectivity layer or in the BGP configuration (peering parameters, policies, or security). Because many fabric designs rely on BGP for underlay, unresolved BGP issues can impact large portions of the topology.

#### Common Causes

- **L3 connectivity problems**: Interface or subinterface down, wrong IP address, missing route to the peer, or mismatched subnet mask.
- **ASN or peering parameter mismatch**: Incorrect `remote-as`, wrong neighbor address, or misaligned `update-source` or VRF.
- **Security and policy blocks**: Firewall, ACL, or CoPP policy blocking TCP port 179 or BGP packets from specific neighbors.
- **BGP timers or capability mismatch**: Aggressive timers or unsupported capabilities causing session resets.


#### Troubleshooting

1. **Verify basic IP reachability**
    - From the router or switch VRF/namespace used by the BGP session, `ping <remote_ip>` and, if needed, `traceroute <remote_ip>`.
    - Confirm that the interface toward the peer is `up/up` and has the correct IP and mask.
2. **Check BGP configuration**

```
- Verify `router bgp <asn>` and `neighbor <ip> remote-as <asn>` on both sides.
```

    - Confirm any `update-source`, `ebgp-multihop`, or VRF settings match the design.
3. **Inspect logs and BGP diagnostics**
    - Use `show logging`, `show bgp neighbors`, or vendor equivalent to look for notification codes and reason phrases (for example, "Bad Peer AS", "Hold Timer Expired").
    - Frequent state transitions (Idle ↔ Active ↔ Connect) often indicate reachability or TCP-session issues.
4. **Check ACLs, firewalls, and CoPP**
    - Ensure there is no ACL or firewall blocking TCP port 179 between peers.
    - Review control-plane policing to make sure BGP packets are not being dropped under load.
5. **Stability and convergence testing**

After resolving configuration or reachability issues, flap the session in a controlled window if needed and validate that it converges predictably, with routes learned and installed as expected.

***

## Capacity Validation

### Oversubscription (Capacity)

**Alert**: Ratio of downlink bandwidth (toward hosts) to uplink bandwidth (toward spines) exceeds the configured design target (for example, >1:1 or >3:1).

Oversubscription is not inherently a fault—it is often a deliberate design choice—but unexpected or elevated oversubscription can create congestion, increased latency, and head-of-line blocking, especially in lossless or PFC-enabled fabrics. The analyzer flags conditions where the realized spine–leaf ratio diverges from the documented intent.

#### Common Causes

- **Intentional architecture trade-offs**: Designs that accept 3:1, 4:1, or higher oversubscription to reduce spine count or optics cost.
- **Failed or down uplinks**: Spine or uplink port failures reduce effective uplink capacity, increasing oversubscription beyond the intended ratio without changing the host-facing capacity.
- **Incremental growth without uplink scaling**: Adding more hosts or higher-speed NICs on leaves without adding corresponding spine bandwidth.


#### Troubleshooting

1. **Check uplink health and status**
    - Verify all expected spine-facing links are up and error-free.
    - Resolve any physical or configuration issues causing uplinks to remain down or degraded.
2. **Reconcile with the design**
    - Compare the measured ratio against the documented design intent; if they match, treat the alert as informational and ensure capacity planning accounts for expected congestion.
    - If the ratio is worse than intended, plan remediation such as adding more spines, upgrading spine links, or reducing per-leaf host density.
3. **Observe operational impact**
    - Monitor queue depths, congestion signals (ECN, PFC), and flow completion times during peak load.
    - If oversubscription is intentional but impact is unacceptable, consider revising the design target.

***

## Configuration \& Consistencies

### QoS \& PFC Consistency

**Alert**: Messages such as "Host X has different QoS profile" or "PFC enabled in Lossy fabric."

Mismatched QoS and PFC policies can create asymmetric behavior where some flows see strict priority handling while others are treated as best effort, and misconfigured PFC in a fabric designed to be lossy can cause deadlocks or unexpected pause storms. Consistency is critical for predictable latency and throughput.

#### Common Causes

- **Configuration drift**: Manual changes, emergency fixes, or one-off overrides on select nodes that were never merged back into the golden configuration.
- **Partial orchestration failure**: Ansible or other automation skipped a subset of hosts due to temporary failures, leaving them with outdated profiles.
- **Different hardware or OS capabilities**: Not all devices support the same QoS queue structures or PFC granularity, leading to approximate mappings.


#### Troubleshooting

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

***

### Host Redundancy (Bonding)

**Alert**: Bond has fewer than 2 slaves or mode is not `802.3ad` (LACP) where LACP is expected.

Host link redundancy relies on LAG/bonding to tolerate individual link or transceiver failures without impacting service. A degraded bond reduces resilience and can also distort load balancing across the remaining links.

#### Common Causes

- **Cable or link failure**: One member link is down due to physical issues, causing the bond to operate on a single active leg.
- **Switch port-channel misconfiguration**: Switch ports not configured as LACP members, incorrect LAG ID, or inconsistent hashing policies.
- **Host-side bonding misconfiguration**: Bond mode set to an active–backup or balance mode instead of `802.3ad`, or incorrect LACP parameters.


#### Troubleshooting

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