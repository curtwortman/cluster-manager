# Fabric Troubleshooting Guide

This guide provides comprehensive troubleshooting steps for issues identified by the `fabric_analyzer.py` validation engine.

## Quick Reference Table

| Category         | Check                                               | Symptom                                  | Severity |
| :--------------- | :-------------------------------------------------- | :--------------------------------------- | :------- |
| **Physical**     | [Link Speed/State](#link-speed--state-mismatch)     | Speed mismatch or Link Down              | Critical |
| **Physical**     | [Link Integrity](#link-integrity)                   | `FEC Uncorrectable` errors (>15 symbols) | Critical |
| **Physical**     | [Bit Error Rate](#symbol--crc-errors)               | `RX_SYM` or `RX_CRC` errors              | Warning  |
| **Physical**     | [Rx Lane Health](#rx-lane-health)                   | Rx Power, Loss of Signal, CDR Lock       | Critical |
| **Physical**     | [Tx Lane Health](#tx-lane-health)                   | DOM Tx bias or voltage out of spec       | Warning  |
| **Physical**     | [APC/UPC Cable Type](#apcupc-cable-type)            | Low RX power on 400G optics              | Warning  |
| **Physical**     | [Transceiver Temperature](#transceiver-temperature) | Transceiver Temp > Threshold             | Warning  |
| **Connectivity** | [Missing Links](#missing-links)                     | Actual module count < Expected           | Critical |
| **Connectivity** | [Cable Swap](#cable-swap)                           | Incorrect wiring detected                | Critical |
| **Connectivity** | [LLDP Mismatch](#lldp-mismatch)                     | Neighbor identity/port mismatch          | Critical |
| **Topology**     | [Topology Architecture](#topology-architecture)     | Topology workload architecture mismatch  | Critical |
| **Topology**     | [Topology Consistency](#topology-consistency)       | Topology graph rules violation           | Warning  |
| **Topology**     | [Rail Balance](#rail-balance)                       | Uneven host distribution                 | Warning  |
| **Config**       | [QoS Consistency](#qos-consistency)                 | Mismatched QoS profiles across hosts     | Warning  |
| **Config**       | [DCQCN Config](#dcqcn-config)                       | Inconsistent Congestion Control          | Warning  |
| **Config**       | [PFC Config](#pfc-config)                           | Inconsistent Flow Control                | Critical |
| **Config**       | [Cross-Layer PFC](#cross-layer-pfc)                 | Host-Switch PFC negotiation fail         | Critical |
| **Config**       | [MTU Mismatch](#mtu-mismatch)                       | Frame drops due to MTU variance          | Critical |
| **System**       | [IP Configuration](#ip-configuration)               | Invalid RDMA/BDF/Netplan                 | Critical |
| **System**       | [Leaf-Host IP Pattern](#leaf-host-ip-pattern)       | Subnet/Rack alignment mismatch           | Warning  |
| **System**       | [Host Redundancy](#host-redundancy-bonding)         | Bond interface degraded / Non-LACP       | Critical |
| **System**       | [Buffer Exhaustion](#buffer-exhaustion)             | Queue drops or memory pressure           | Critical |
| **Routing**      | [MAC Flapping](#mac-flapping)                       | Port security violations                 | Critical |
| **Routing**      | [BGP Sessions](#bgp-session-issues)                 | Idle or Missing BGP sessions             | Critical |
| **Routing**      | [ECMP Path Asymmetry](#ecmp-path-asymmetry)         | Unequal path counts across leaves        | Warning  |
| **Capacity**     | [Oversubscription](#oversubscription)               | Bandwidth ratio > 1:1 or Design Spec     | Warning  |
| **Capacity**     | [PFC Deadlock Risk](#pfc-deadlock-risk)             | PFC pause frames > threshold             | Critical |
| **Performance**  | [Congestion Signals](#congestion-signals)           | ECN marks or queue buildup               | Warning  |

---

## Physical Layer Validation

---

### Quantitative Health Thresholds

#### Good / Marginal / Bad Guidance

- **Pre-FEC BER & FEC**:
  - **Marginal**: If FEC correctable counters are climbing quickly or BER exceeds `1e‑12` on a correctly configured 400G link, treat the module or fiber as marginal and plan replacement.
  - **Critical**: Repeated uncorrectables on a single lane (per-lane counters) are a strong replacement signal, even if the aggregate link is technically up.
- **DOM Power & Laser Health**:
  - **Laser Off**: Rx or Tx power reading `0.0001` typically means laser off / no signal; investigate admin state or module fault.
  - **Lane Check**: Perform per-lane TX/RX checks on QSFP-DD when only one lane is failing.

---

### Link Integrity

**Alert**: FEC uncorrectable codeword errors incrementing (>100/hour under load, >10K/hour critical), indicating PAM4 bit error bursts exceeding RS(544,514)-FEC correction capability (15 symbols/codeword limit).

FEC uncorrectables represent packet loss before L3—affected Ethernet frames dropped silently by PHY, causing RCCL retransmits, RDMA sequence errors, and 20-80% bus_bw degradation despite "link up" status.

**Why This Matters**:

- **Pre-FEC BER 1e-4** → 99% codewords correctable ✓
- **Pre-FEC BER 3e-4** → 15% uncorrectable → 15% packet loss → RCCL timeouts

Link stays up until 10+ consecutive uncorrectables → False security

**Common Causes (Priority Order)**:

- **Dirty MPO connectors (70%)**: PAM4 eye closure from 0.2dB contamination.
- **Marginal Rx power (20%)**: -11dBm operation vs -7dBm recommended.
- **Aging transceiver (8%)**: TxBias creep, laser clipping.
- **Fiber macrobend (2%)**: MPO bundle crush in cable tray.

**Recommended Troubleshooting Workflow (15min Standard)**:

1. **Quantify severity**:

   ```bash
   # Error rate diagnosis
   watch -n10 "show interfaces ethernet 1/1/1 counters errors | grep -E 'FEC|symbol|CRC'"

   ```

   - **Acceptable**: <10 uncorrectable/hour idle
   - **ACTION**: >100/hour = Clean immediately
   - **EMERGENCY**: >10K/hour = Replace optic NOW

2. **Clean → Inspect → Reseat (90% resolution)**:

   **MANDATORY SEQUENCE**:
   1. **Fiber scope**: BOTH connector + transceiver ferrule
   2. **One-Click cleaner**: 3x rotations EACH surface
   3. **Re-scope**: IEC PASS (Zone A/B clean only)
   4. **Full optic removal**: firm reinsertion (CLICK)
   5. **Monitor counters**: 5min

3. **DOM validation (Rx power budget)**:

   ```bash
   show interfaces ethernet 1/1/1 transceiver detail

   ```

   **400G DR4/FR4 targets**:
   - **RxPower**: -7 to -2dBm COMFORTABLE
   - **WARNING**: -9 to -10dBm
   - **CRITICAL**: -11dBm+ → CLEAN OR REPLACE
   - **TxBias**: 50-85mA (NOT 95mA+ aging)

4. **Reference cable test (Plant isolation)**:

   ```bash
   # 1m known-good DAC eliminates 85% plant issues
   int eth1/1/1 shut
   # Replace 50m MPO → 1m 400G DAC
   no shut

   ```

   - **Clean reference** = Bad plant/cable
   - **Errors on reference** = Bad port/optic

5. **Hardware isolation matrix**:
   - **Move suspect optic** → adjacent port
     - Errors follow optic → RMA module
     - Errors stay on port → ASIC/cage issue
   - **Loopback plug test (if available)**:
     - Loopback errors = Bad port/optic
     - Clean loopback = External plant confirmed

6. **Load validation**:

   ```bash
   # Stress test reproduces intermittents
   iperf3 -c rack42-host02 -P 8 -u -b 0 -t 300

   ```

   - **Expected**: 0% loss at 395Gbps aggregate

**FEC Action Matrix**:

| Uncorrectables | RxPower   | Fix Time | Root Cause |
| :------------- | :-------- | :------- | :--------- |
| <10/hour       | -7~-2dBm  | Monitor  | Normal     |
| 100-1K/hour    | -9~-10dBm | 15min    | CLEAN      |
| >10K/hour      | Any       | NOW      | REPLACE    |

**Success Criteria**:

✅ **FEC healthy**:

- Uncorrectable <10/hour sustained ✓
- Pre-FEC SER <1e-4 ✓
- RxPower -7~-2dBm stable ✓

✅ **RCCL validated**:

- 64-GPU all-reduce → Full bus_bw ✓
- 0% retransmits ✓

**Key Takeaway**:
FEC uncorrectable = dirty optics 90% of time. Clean → Scope → Reference DAC fixes 9/10 cases. RxPower -11dBm = pre-failure state. Never ignore rising FEC—predicts link death within 24-72hrs. Load test validates true health. Zero uncorrectables = production ready.

---

### Rx Lane Health

**Alert**: Single lane within QSFP-DD 400G link shows disproportionate FEC uncorrectables (>10x other lanes), symbol errors, or Rx power imbalance (>3dB delta across 4 lanes).

400G QSFP-DD uses 4×100G PAM4 electrical lanes multiplexed into one logical link. A single bad lane causes packet loss bursts while aggregate link appears "up/up," creating silent RCCL retransmits and 20-50% bus_bw degradation.

**Focus**: Verifies the actual data path (the 4 parallel lanes of light) is intact and functional over the cable. This corresponds to the "Signal Path".

**Why This Matters**:

- **Lane 0**: RxPower=-10dBm, FEC uncorrectable=50K
- **Lane 1-3**: RxPower=-2dBm, FEC=100 total

Result: 25% lane capacity lost → RCCL ring timeouts → Job stragglers

**Common Causes**:

- **MPO contamination**: Dust on fiber positions 5-8 (edge fibers first).
- **Single VCSEL failure**: One laser in 4-lane array dies, starving paired Rx lane.
- **Polarity flip**: MPO A/B mismatch swaps Tx/Rx fibers between lanes.
- **SerDes crosstalk**: ASIC-to-cage electrical lane 0 affected by PCB routing.

**Recommended Troubleshooting Workflow**:

1. **Per-lane DOM analysis (Pinpoint bad actor)**:

   ```bash
   # Detailed lane-by-lane optics
   show interfaces ethernet 1/1/1 transceiver lanes detail

   # CRITICAL indicators:
   # Lane 0 RxPower: -10dBm (others -2dBm) → Fiber/contamination
   # Lane 0 FEC uncorrectable: 100K (others 50) → VCSEL failure
   # Lane imbalance >3dB → Polarity/orientation
   ```

2. **Lane-specific FEC counters**:

   ```bash
   # Per-lane error stats (platform dependent)
   show platform ethernet 1/1/1 fec statistics lane

   # Broadcom Jericho/Jerboa
   show fec stats interface ethernet 1/1/1 lane

   ```

   **Expected healthy**: All 4 lanes <1K uncorrectables/hour
   **CRITICAL**: Single lane >10K uncorrectables = Isolate NOW

3. **MPO connector inspection (80% fix rate)**:

   **CRITICAL**: Edge fibers (positions 5-8, 13-16) contaminated first
   1. Remove QSFP-DD → Inspect transceiver MPO ferrule
   2. Clean ONE-CLICK → 3x rotations each connector
   3. MPO scope → APC ferrules: IEC Pass Zone A/B only
   4. Reinsert → Monitor lane balance 10min

4. **Polarity/orientation validation**:

   ```bash
   # MPO polarity verification
   show interfaces ethernet 1/1/1 transceiver polarity

   ```

   - **Expected for 400G DR4**: Type B (key-up to key-down)
   - **FAIL**: Type A/C → Flip MPO orientation 180°

5. **Lane swap isolation test**:

   ```bash
   # Move bad lane optic to different port
   int eth1/1/1 shut
   # Move QSFP-DD → eth1/1/2 (adjacent port)
   no shut

   ```

   - **Bad lane follows optic** = Module failure → Replace
   - **Bad lane stays on port 1 lane 0** = Cage/SerDes → RMA switch

6. **Production validation**:

   ```bash
   # Line-rate test ALL lanes (iperf3)
   iperf3 -c rack42-host02 -P 16 -u -b 0 -t 60

   # RCCL lane stress
   NCCL_DEBUG=INFO mpirun -np 8 nccl-tests perf -b 1G -f 4

   ```

**Lane Health Matrix**:

| Symptom   | Lane 0    | Lanes 1-3 | Root Cause    | Fix                |
| :-------- | :-------- | :-------- | :------------ | :----------------- |
| FEC 50K   | 100       | Normal    | VCSEL failure | Replace optic      |
| RxPower   | -10dBm    | -2dBm     | MPO dirty     | Clean ferrules     |
| All lanes | Equal bad | Equal bad | Systemic      | See other sections |

**Success Criteria**:

✅ **Perfect lane balance**:

- RxPower: All 4 lanes ±1dB ✓
- FEC uncorrectable: All <1K/hour ✓
- No single lane outliers ✓

✅ **Capacity validated**:

- iperf3 395Gbps aggregate ✓
- RCCL full bus_bw ✓

**Key Takeaway**:
Single bad lane = invisible 25% capacity loss. `show transceiver lanes detail` first—3dB Rx power delta = dirty MPO 90% of time. Clean edge fibers (5-8, 13-16) first. Lane follows optic = replace module. Never ignore lane outliers—they predict link failure within 24-48 hours.

---

### Tx Lane Health

**Alert**: Transceiver Tx bias current, Tx power, or supply voltage outside module specification thresholds (high/low alarm/warning), detected via `show interfaces transceiver dom thresholds`.

Tx-side DOM anomalies predict intermittent failures under load—aging lasers clip during RCCL bursts, voltage ripple causes PAM4 eye closure, creating FEC uncorrectables that drop 400G links during peak AI training traffic.

**Focus**: Verifies the physical health of the transceiver module components themselves. This corresponds to the "Hardware Engine".

**Why This Matters**:

- **Healthy**: TxBias=65mA → TxPower=-2dBm (PAM4 clean)
- **Degraded**: TxBias=95mA → TxPower=-2dBm (laser clipping)
- **Failed**: TxBias=110mA → TxPower=-8dBm (laser dead)

Result: Burst errors → RCCL timeouts → Job restart

**Common Causes**:

- **Laser aging/degradation**: Tx bias climbs 20-50% over 2 years to maintain target power, eventually clipping PAM4 levels.
- **Supply voltage ripple**: Module VCC < spec (3.0-3.6V) causes laser driver instability, intermittent PAM4 distortion.
- **Thermal runaway**: Tx bias spikes >10% when module temp >70°C, accelerating laser failure.
- **Manufacturing defect**: Early-life bias/Tx power mismatch indicates bad VCSEL/EML array.

**Recommended Troubleshooting Workflow**:

1. **Capture current DOM thresholds vs actual**:

   ```bash
   # Detailed Tx-side DOM with alarms
   show interfaces ethernet 1/1/1 transceiver dom thresholds

   # Focus on CRITICAL Tx parameters:
   # TxBias High Alarm: 90mA ← Current 88mA (WARNING)
   # TxPower Low Alarm: -4dBm ← Current -3.2dBm (OK)
   # Voltage Low Alarm: 2.9V ← Current 3.1V (OK)
   # Per-lane granularity (400G = 4x100G)
   show interfaces ethernet 1/1/1 transceiver detail lane

   ```

2. **Historical trending (Degradation patterns)**:

   ```bash
   # Monitor bias creep over 24h
   for i in {1..24}; do
     show int eth1/1/1 trans dom | grep -E "TxBias|TxPower" >> tx_trend.log;
     sleep 3600;
   done

   ```

   - **CRITICAL**: TxBias rising >5mA/day = Aging laser → Replace
   - **NORMAL**: TxBias stable ±2mA, TxPower stable ±0.5dB

3. **Voltage correlation (Electrical root cause)**:

   ```bash
   # Module supply rails
   show int eth1/1/1 trans dom thresholds | grep -i voltage

   # Expected QSFP-DD: 3.135-3.465V nominal
   # CRITICAL: <3.0V OR >3.6V = PSU/cage issue
   # Chassis-level PSU correlation
   show environment power-supply | grep voltage

   ```

4. **Tx bias vs Tx power decoupling (Laser failure signature)**:

   **HEALTHY**: TxBias 60-80mA → TxPower -2 to -1dBm (stable ratio)
   **AGING**: TxBias 85-95mA → TxPower -2dBm (bias climbing)
   **DYING**: TxBias 95+mA → TxPower -5dBm (decoupled)

   **ACTION**: Bias >90mA OR TxPower < spec → Replace optic NOW

5. **Immediate mitigation + replacement**:

   ```bash
   # Drain traffic (K8s)
   kubectl drain rack42-host01 --ignore-daemonsets

   # Hot-swap procedure
   int eth1/1/1 shut
   rm optic → insert known-good spare
   no shut int eth1/1/1

   ```

6. **Preventive monitoring (Proactive replacement)**:

   ```bash
   # Fabric-wide Tx bias alerting
   ansible leaf_switches -m shell -a "
     show int eth1/1/* trans dom | grep -B1 -A1 'TxBias' |
     awk '/High/{print \$NF > \"/tmp/tx_bias_high\"}'
   " --one-line

   ```

**QSFP-DD 400G Tx DOM Thresholds**:

| Parameter | Normal Range  | Warning | Alarm  | Action   |
| :-------- | :------------ | :------ | :----- | :------- |
| Tx Bias   | 50-85mA/lane  | 90mA    | >100mA | REPLACE  |
| Tx Power  | -2.5 to -1dBm | -3.5dBm | -5dBm  | Replace  |
| Voltage   | 3.1-3.5V      | 2.9V    | <2.8V  | Cage/PSU |
| Temp      | 25-70°C       | 75°C    | >80°C  | Airflow  |

**Success Criteria**:

✅ Healthy Tx DOM:

- ALL optics: TxBias 50-85mA, TxPower -2.5~-1dBm ✓
- 0% high bias/voltage alarms ✓

✅ Load validation:

- RCCL 1hr sustained → Stable FEC counters ✓
- No intermittent drops ✓

**Key Takeaway**:
Tx bias creep = laser death countdown. >90mA bias = replace optic today. `show int trans dom thresholds` daily—high bias alarms predict 400G drops within 7-14 days. Hot-swap spares standing by. Voltage ripple = cage/PSU failure imminent. Clean Tx power trending = healthy optics.

---

### Symbol & CRC Errors

**Alert**: RX_SYM (symbol errors) or RX_CRC (CRC errors) counters incrementing rapidly (>100/minute under load), indicating physical layer corruption post-FEC processing.

Symbol errors flag PCS/SerDes layer corruption (PAM4 symbol flips FEC couldn't fully repair). CRC errors mark Ethernet frames discarded by MAC after uncorrectable FEC codeword drops. Together they signal link operating beyond FEC safety margin, causing RCCL packet loss during AI training bursts.

**Common Causes**:

- **Dirty optics (70%)**: Fingerprint oil, dust on MPO ferrules destroys PAM4 eye height, creating bursty symbol errors.
- **Marginal Rx power**: DOM RxPower near sensitivity floor (-10 to -12dBm) pushes pre-FEC BER > KP4 limit (2.4×10⁻⁴).
- **Intermittent connectors**: Loose QSFP-DD or MPO causing micro-interrupts (symbol bursts without full link loss).
- **Fiber macrobends**: Tight cable bends (>20mm radius) or crushed MPO bundles create time-varying loss/reflections.
- **Electrical crosstalk**: Host NIC cage-to-ASIC SerDes crosstalk affects specific lanes without DOM changes.

**Recommended Troubleshooting Workflow**:

1. **Quantify error severity and trend**:

   ```bash
   # Rate monitoring (critical)
   watch -n1 "show interfaces ethernet 1/1/1 counters errors | grep -E 'symbol|CRC'"

   # Acceptable: <10 RX_SYM/hour idle, <100/minute under load
   # CRITICAL: >1000 RX_SYM/hour OR CRC incrementing → Action NOW
   # Correlate with app impact
   ssh rack42-host01 "dmesg | grep -i drop | tail -5"

   ```

2. **Clean → Inspect → Reseat (90% fix rate)**:

   **EXACT SEQUENCE (don't skip steps)**:
   1. **INSPECT**: Fiber scope → BOTH ends (connector + transceiver ferrule)
   2. **CLEAN**: One-click cleaner → 3x each connector/transceiver port
   3. **SCOPE**: Re-inspect → IEC Pass (Zone A/B clean)
   4. **RESEAT**: Full optic removal → firm reinsertion → MPO click
   5. **MONITOR**: 10min `watch` counters → Clear? → Next step

3. **DOM deep validation (Link budget check)**:

   ```bash
   show interfaces ethernet 1/1/1 transceiver detail

   ```

   **CRITICAL thresholds**:
   - **RxPower**: -8 to -2dBm (NOT -12dBm marginal)
   - **TxPower**: -2.5 to -1dBm
   - **TxBias**: 50-85mA/lane (NOT 95mA+ aging)

   **Per-lane analysis (400G=4x100G)**:
   `show interfaces ethernet 1/1/1 transceiver lanes`
   - **Lane imbalance >3dB** = bad MPO polarity

4. **Patch cord elimination test**:

   ```bash
   # Replace with 1m reference cable (eliminates 80% plant issues)
   int eth1/1/1 shut
   swap 50m MPO → 1m test cable
   no shut

   ```

   - **Errors stop** = Bad patch cord/plant → Tag bad cable OUT
   - **Errors continue** = Port/optic → Next step

5. **Hardware isolation matrix**:

   **TEST SEQUENCE (15min total)**:
   1. **Move optic → adjacent port (same switch)**:
      - Errors follow = Bad optic → Replace
      - Errors stop = Bad port/cage
   2. **Move same optic → different switch**:
      - Errors follow = Bad optic confirmed
      - Errors stop = Original port/cage bad
   3. **Loopback test (optic loopback plug)**:
      - Errors in loopback = Bad port/optic
      - Clean loopback = External plant bad

6. **Load/stress validation (Reproduce intermittent)**:

   ```bash
   # Line-rate stress (exposes marginal links)
   iperf3 -c rack42-host02 -u -b 0 -t 300 -P 8

   # PRBS generator (L1 stress, bypasses Ethernet)
   # Expected: Stable under 100Gbps+ load
   ```

**Symbol/CRC Action Matrix**:

| Rate        | DOM RxPower | Fix Priority | Root Cause         |
| :---------- | :---------- | :----------- | :----------------- |
| <100/hr     | Normal      | Monitor      | Normal FEC         |
| 100-1000/hr | -8 to -3dBm | HIGH         | Clean optics       |
| >1000/hr    | -10dBm+     | CRITICAL     | Replace cord/optic |
| CRC incr    | Any         | EMERGENCY    | Hardware failure   |

**Success Criteria**:

✅ **Link healthy**:

- RX_SYM <10/hour idle, <100/minute load ✓
- RX_CRC = 0 sustained ✓
- DOM RxPower -8 to -3dBm stable ✓

✅ **Load validated**:

- iperf3 100Gbps+ → 0% loss ✓
- RCCL all-reduce → Stable bus_bw ✓

**Key Takeaway**:
Symbol errors = dirty optics 90% of time. Clean → Scope → Reseat fixes 9/10 cases. 1m reference cable test isolates plant vs hardware. RxPower near -12dBm = replace optic NOW. Load test reproduces intermittents. CRC errors = hardware dead. Zero tolerance for production links.

---

### APC/UPC Cable Type

**Alert**: Low RX power on 400G links with normal TX power (RxPower < -12dBm DR4, normal TxPower -2~-1dBm), indicating UPC connectors on APC-required optics.

APC optics expect angled physical contact (8° polish) to minimize reflections (< -60dB return loss). UPC (0° flat polish) on APC ports creates 1-3dB insertion loss + reflections, manifesting as marginal RxPower despite clean ferrules. Link stays up but drops packets under NCCL load.

**Why This Matters**:

- **APC/APC**: Tx -2dBm → Rx -3dBm (0.3dB path loss) ✓
- **UPC/APC**: Tx -2dBm → Rx -10dBm (3dB mismatch loss) ✗

Result: Pre-FEC BER 1e-3 → FEC uncorrectables → NCCL timeouts

**Detection Thresholds (400G Optics)**:

| Optic Type | APC Required | RX Power Threshold | Green Boot |
| :-------- | :----------- | :----------------- | :--------- |
| 400G DR4  | YES          | < -12dBm           | Green      |
| 400G FR4  | YES          | < -15dBm           | Green      |
| 400G SR8  | NO           | N/A (MMF)          | N/A        |
| 400G DAC  | N/A          | N/A                | N/A        |

**Recommended Troubleshooting Workflow**:

1. **NIC diagnostics (RX vs TX delta)**:

   ```bash
   # AMD ROCm NICs (Pollara/MI300X)
   nicctl show techsupport --card mlx5_0 --out-dir /tmp/nic_diag
   grep -A5 -B2 "rx_power\|tx_power\|optical" /tmp/nic_diag/*

   # MLX ConnectX (Linux fallback)
   ethtool -m ens3f0 | grep -i "rx\|tx\|power\|alarm"
   ```

2. **Switch-side DOM confirmation**:

   ```bash
   ssh leaf-r42-1 "show int eth1/1/1 transceiver detail | grep -A3 RxPower"
   # CRITICAL: RxPower -13.2dBm (TxPower -1.8dBm) → APC mismatch
   ```

3. **Physical connector verification**:

   APC IDENTIFICATION:
   1. **GREEN BOOT** on MPO cable (NOT blue UPC)
   2. **APC ferrule inspection**: 8° angled polish (shiny angled ring)
   3. **Patch panel**: Green APC ports (NOT blue UPC)

   CLEANING SEQUENCE:
   1. Fiber scope → BOTH connector + transceiver ferrule
   2. One-Click cleaner → 3x rotations APC-specific tip
   3. Re-scope → IEC PASS Zone A/B

4. **Cable replacement test**:

   ```bash
   # APC reference cable (green boot, confirmed APC-APC)
   int eth1/1/1 shut
   Replace blue UPC → green APC MPO
   no shut
   ```

   Expected: RxPower jumps -13dBm → -4dBm instant fix

5. **Production validation**:

   ```bash
   # Load test confirms stability
   iperf3 -c rack42-host02 -P 8 -u -b 0 -t 60
   # Expected: 0% loss at 395Gbps

   # NCCL stress
   mpirun -np 8 nccl-tests perf -b 1G -f 2 -t 300
   ```

**APC/UPC Mismatch Symptoms**:

| Symptom    | TX Power | RX Power | Root Cause | Fix            |
| :--------- | :------- | :------- | :--------- | :------------- |
| -13dBm RX  | -2dBm    | CRITICAL | UPC→APC    | Green cable    |
| -10dBm RX  | -2dBm    | Dirty MPO | Clean      | One-Click      |
| -13dBm RX  | -8dBm    | Tx failure | Replace optic | -           |

**Success Criteria**:

✅ **APC healthy**:
   Green boots confirmed ✓
   RxPower -8~-3dBm (DR4) ✓
   0 FEC uncorrectables/hour ✓

✅ **Load validated**:
   NCCL 1hr sustained → Stable ✓
   No packet loss under 400G load ✓

**Key Takeaway**:
Low RX + normal TX = APC/UPC mismatch 80% of time. Green boot APC cables only for 400G DR4/FR4. Blue UPC = instant 3dB penalty. Clean APC-specific, never mate APC→UPC. RxPower jumps 5-8dB after green cable swap confirms diagnosis. Scope before clean, clean before blame optics.

---

### Transceiver Temperature

**Alert**: Transceiver temperature exceeding threshold (65-75°C warning, >80°C critical shutdown for commercial QSFP-DD 400G modules).

Elevated transceiver temperatures degrade PAM4 signal integrity, causing laser wavelength drift, Tx bias runaway, and rising FEC/symbol errors that manifest as RCCL packet loss during sustained AI training loads. Modules auto-throttle or shut down above 85°C to protect lasers.

**Common Causes**:

- **Chassis airflow obstruction**: Dense MPO cables blocking front intake, backpressure from rack exhaust, or fan tray obstructions create local hot spots.
- **High rack ambient**: Hot aisle >32°C or insufficient CRAC capacity pushes all modules toward max spec simultaneously.
- **Single module defect**: Failing VCSEL/EML array draws 20-50% excess power, running 10-15°C hotter than adjacent optics.
- **Thermal interface failure**: Dried TIM between QSFP-DD heat spreader and cage causes poor heat transfer.

**Recommended Troubleshooting Workflow**:

1. **Chassis-wide thermal scan**:

   ```bash
   # Global temperature profile
   show environment temperature
   show platform fan | grep -E "speed|status|rpm"

   # Expected: Inlet <32°C, Exhaust <55°C, Fans 70-100% duty
   # CRITICAL: Any fan FAILED or Inlet >35°C
   # Transceiver temp leaderboard
   show interfaces transceiver temperature | sort -k2 -nr | head -10

   ```

2. **Affected module deep dive**:

   ```bash
   # Specific hot module diagnostics
   show interfaces ethernet 1/1/5 transceiver detail | grep -A5 -B5 Temperature

   # Correlate with power draw + errors
   show int eth1/1/5 trans dom thresholds | grep -E "Power|Bias"
   show int eth1/1/5 counters errors | grep -E "FEC|CRC"

   ```

   **CRITICAL patterns**:
   - **Temp 78°C + TxBias 95mA + FEC uncorrectable** = Laser thermal runaway

3. **Local vs systemic discrimination**:
   - **SINGLE MODULE HOT (>10°C above neighbors)**:
     - High power draw (15W vs 12W neighbors)
     - Rising TxBias + stable TxPower = Aging laser
     - **ACTION**: IMMEDIATE replacement
   - **ALL MODULES HOT (systemic)**:
     - Rack inlet >35°C
     - Exhaust fans <60% duty
     - Chassis ambient >50°C
     - **ACTION**: Check cooling infrastructure

4. **Immediate airflow mitigation**:

   ```bash
   # Fan policy override (Arista/Cisco)
   fan-speed-policy high

   ```

   **Physical fixes (rank by impact)**:
   1. Remove MPO bundles blocking front intake (40% temp drop)
   2. Uncoil fiber slack in front of fan trays (20% drop)
   3. Verify front-back airflow (no reversed modules)
   4. **Rack-level**: Open rack doors 15min, check CRAC registers

5. **Hot optic isolation + replacement**:

   ```bash
   # Drain affected host
   kubectl drain rack42-host05 --ignore-daemonsets

   # Hot-swap sequence
   interface ethernet 1/1/5
     shutdown
   # After new optic + clean ferrules:
   no shutdown

   ```

   **Validate new optic**: `show int eth1/1/5 trans | grep Temperature` (<50°C target)

6. **Long-term prevention**:
   - **Proactive alerting**: `snmp-server enable traps transceiver temp-high`
   - **Thermal trending**: `bash -c 'for i in {1..1440}; do show int trans temp | grep -v normal >> /var/log/thermal_trend.log; sleep 60; done'`
   - **DC capacity planning**: `rack_power_W = modules * 15W + hosts * 3kW`. Alert when >80% rack PDU capacity.

**Temperature → Action Matrix**:

| Temp (°C) | All Modules | Single Module | Action              |
| :-------- | :---------- | :------------ | :------------------ |
| <65       | Normal      | Normal        | Monitor             |
| 65-75     | WARNING     | HIGH          | Fan speed + airflow |
| 75-85     | CRITICAL    | REPLACE       | Emergency cooling   |
| >85       | Shutdown    | Shutdown      | RMA batch           |

**Success Criteria**:

✅ **Thermal healthy**:

- Max module temp <65°C sustained ✓
- Chassis inlet <32°C ✓
- Fans 80-100% duty cycle ✓

✅ **Load validated**:

- RCCL 1hr full mesh → Temp rise <10°C ✓
- No thermal throttling ✓

**Key Takeaway**:
Hot optics = FEC death spiral. 75°C+ = laser runaway within 30 days. Rack optics by temp first—single 82°C module = immediate RMA. Fix MPO cable airflow obstruction (40% temp drop). Monitor chassis inlet <32°C religiously. CRAC failure hits before rack sensors.

---

### Link Speed & State Mismatch

**Alert**: Link is DOWN, notconnect, or negotiated at lower speed than expected (200G/100G instead of 400G, partial lanes up).

400G ports failing to negotiate full rate indicates parameter mismatch or unsupported media—ends can't agree on speed/FEC/lane mapping. Partial links (2/4 lanes) create asymmetric capacity and immediate ECMP hash polarization.

**Common Causes**:

- **Speed/FEC autoneg mismatch**: One end auto 400g, other speed forced 200g or no fec.
- **Cable incompatibility**: 100G DAC/AOC in 400G port, or passive DAC >2m (400G length limit).
- **Optic vendor coding**: Third-party optics rejected by platform firmware.
- **Breakout misconfig**: 400G→4x100G expected but straight 400G cable used (or vice versa).
- **Admin state**: Interface shutdown, err-disabled, or blocked by port security.

**Recommended Troubleshooting Workflow**:

1. **Configuration symmetry check (Both ends immediately)**:

   ```bash
   # Leaf side
   show run interface ethernet 1/1/1 | grep -E "speed|fec|auto|breakout"
   show int eth1/1/1 capabilities

   # Expected 400G host port:
   # speed forced 400g
   # fec rs
   # breakout 400g native (NOT 4x100G)
   ```

   ```bash
   # Remote host NIC
   ssh rack42-host01 "ethtool ens3f0 | grep Speed"
   # Expected: Speed: 400Gb/s
   ```

2. **Interface toggle (Clears transient state)**:

   ```bash
   conf t
   int eth1/1/1
     shut
     no shut
   log | grep -E "link|speed|fec|error"

   # Watch negotiation
   watch -n1 "show int eth1/1/1 | grep -E 'speed|state'"

   ```

3. **Media compatibility matrix**:

   ```bash
   # Exact optic/cable identification
   show int eth1/1/1 transceiver detail | grep -E "PN|SN|type"

   ```

   **SUPPORT MATRIX (400G)**:
   - ✓ QSFP-DD DR4/FR4 + MPO-12 A/B polarity (2-7m)
   - ✓ QSFP-DD 400G DAC <2m passive
   - ✗ QSFP28 100G DAC/AOC (wrong form factor)
   - ✗ 400G active cable >5m (signal degrade)

   **Vendor coding check**: `show logging | grep -i "unsupported\|vendor"`

4. **Known-good media swap (Gold standard test)**:

   **2-minute test**:
   1. Shut interface
   2. Swap with 1m reference 400G DAC from spares
   3. No shut → Verify 400G link

   **RESULT**:
   - **Reference works** → Original cable/optic bad
   - **Reference fails** → Port/platform issue

5. **Breakout vs native validation**:

   ```bash
   # Check port breakout mode
   show port breakout

   ```

   - **Host port expected**: Native 400G (NOT 4x100G breakout)
   - **Spine uplink expected**: Native 400G
   - **Breakout mismatch** → recable or reconfigure

6. **Flap pattern analysis (Intermittent negotiation)**:

   ```bash
   # Link flap correlation
   show log | grep -E "link.*down|speed.*change" | tail -20
   show int eth1/1/1 counters errors | grep -E "FEC|symbol"

   ```

   - **Pattern**: 400G→200G flaps + FEC errors = Marginal optics

**400G Speed Negotiation Matrix**:

| Symptom   | Config Match | Media Type  | Fix Priority     |
| :-------- | :----------- | :---------- | :--------------- |
| DOWN      | Yes          | DAC/Optic   | Cable/port       |
| 200G/100G | No           | Correct     | Speed/FEC config |
| DOWN      | No           | Correct     | Autoneg settings |
| 100G      | Breakout     | Native port | Recable breakout |

**Success Criteria**:

✅ **Full 400G negotiation**:

- `show int eth1/1/1` → 400 Full ✓
- LLDP neighbor correct ✓
- FEC KP4/RS enabled ✓

✅ **Capacity validated**:

- `iperf3` line-rate → 395Gbps ✓
- RCCL perf → Full bus_bw ✓

**Key Takeaway**:
400G down = config mismatch 80% of time. `show run int` both ends first—speed/FEC must match exactly. Reference 1m DAC test eliminates cable debates. Breakout ports need explicit config. Autoneg rarely works reliably at 400G—force speed + FEC.

---

### Advanced Optical Validation

**Purpose**: Beyond basic DOM cleaning and FEC troubleshooting, advanced optical testing identifies chronic root causes of 400GE PAM4 bit errors that persist after optics swaps. OTDR isolates dirty patch panels or micro-bends before they cause production outages.

#### Pre-Deployment Baseline (Tier 2 Certification)

Mandatory for new fiber plants—establishes "Day 0" signature to distinguish cable plant defects from transceiver aging.

1. **OTDR Testing (Every fiber run)**:

   REQUIRED per MPO-12 or LC-Duplex:
   - **Pulse width**: 10-100ns (short for connector detail)
   - **Wavelength**: 1310nm (matches 400G DR4/FR4)
   - **Bi-directional**: Test both directions, average results

   **PASS/FAIL criteria**:
   - Total IL: <1.5dB end-to-end (0.3dB/km + 0.5dB/connector)
   - Return Loss: >55dB (clean connectors)
   - NO events >0.3dB (microbends/splices)
   - Fiber end: Sharp Fresnel reflection

2. **Insertion Loss (OLTS) (Verify OTDR)**:

   Source + Power Meter: 1310nm OLTS
   - **PASS**: <0.7dB TX-to-RX (includes BOTH connectors)
   - **FAIL**: Dirty connectors show 1-3dB mystery loss

3. **Visual Inspection (100% connectors)**:

   Fiber scope + IEC Pass/Fail grading:
   - **PASS**: IEC Zone A/B clean (core <2μm defect)
   - **FAIL**: Zone C contamination → 0.5-2dB IL
   - Clean ALL ferrules with one-click + scope verification

4. **Reference Trace Storage**:

   Save OTDR .sor traces + OLTS readings to: `rack42-leaf1-spine1-01.sor`
   - Include: Date, tech initials, IL, events table
   - Compare future troubleshooting against baseline

#### Troubleshooting Chronic FEC/BER Issues

For links failing clean/reseat/swap—isolates plant vs hardware.

1. **Targeted OTDR (Suspect fiber path)**:

   ```bash
   # Problem link: leaf-r42-1 Eth1/1/49 → spine-r01-1 Eth1/1/24
   OTDR from leaf end → Expect clean trace to 50m
   Events >0.3dB = microbends/dirty patch panel

   # Compare to baseline trace
   diff trace_r42_spine01_day0.sor trace_r42_spine01_now.sor

   ```

   New events = plant degradation → Rework fiber

2. **Optical Spectrum Analysis (Laser issues)**:

   400G DR4: 4x 1310nm lanes @ 25.78125Gbaud PAM4
   OSA shows: Lane wavelength drift >0.2nm = Tx failure
   - **Expected**: Clean 4 peaks, equal power (-2dBm total)
   - **BAD**: Missing lane, power imbalance >3dB

3. **BERT/PRBS Stress Testing (Validate under load)**:

   **Layer1 stress (bypass FEC)**:
   - traffic generator → PRBS31 @ 400G line rate
   - Pre-FEC BER < 2.4e-4 = Healthy path
   - BER > 1e-5 = Fiber/connector problem

   **Loopback + BERT validates: port/optic vs plant**:
   - **TX→RX loopback**: Errors = bad port/optic
   - **External loop**: Errors = bad fiber plant

**Actionable Thresholds**:

| Test        | PASS   | WARNING   | FAIL    | Fix                |
| :---------- | :----- | :-------- | :------ | :----------------- |
| OTDR IL     | <1.0dB | 1.0-1.5dB | >1.5dB  | Rework plant       |
| Return Loss | >60dB  | 55-60dB   | <55dB   | Reclean connectors |
| Event Loss  | <0.2dB | 0.2-0.3dB | >0.3dB  | Find/replace       |
| Pre-FEC BER | <1e-5  | 1e-4      | >2.4e-4 | Replace optic      |

**Field Workflow (30min Chronic Case)**:

1. **DOM check** → TxBias creep OR RxPower marginal → Replace optic
2. **Persistent FEC** → OTDR trace → Event table analysis
3. **Single >0.3dB event** → Trace distance → Patch panel rework
4. **Clean trace** → BERT loopback → Isolate port vs plant
5. **PRBS pass** → External loop → Plant confirmed bad
6. **Rework + re-OTDR** → Save new baseline trace

**Key Takeaway**:
OTDR turns "mystery FEC" into "patch panel B12 dirty". Bi-directional Tier 2 certification prevents 90% of Day 2 issues. Save baseline traces—new events = plant failure. PRBS loopback localizes port vs fiber. Reclean before replace.

---

## Connectivity Validation

---

### Missing Links

**Alert**: Actual operational link count falls short of expected topology (e.g., Act: 7, Exp: 8 leaf-spine uplinks or Act: 15, Exp: 16 host-facing links).

Missing links directly reduce fabric capacity and redundancy, creating asymmetric ECMP paths that cause hash polarization during RCCL all-reduce operations. One missing spine link = 12.5% capacity loss on 8-spine designs.

**Why This Matters**:

Design: leaf-r42-1 → 8 spines = 3.2Tbps capacity
Actual: leaf-r42-1 → 7 spines = 2.8Tbps capacity (12.5% lost)

RCCL traffic → Predictably hashes to missing spine → Blackhole

**Common Causes**:

- **Never-cabled links**: Planned connections missing from physical build
- **One-end disconnected**: Cable present but loose/unplugged at patch panel or switch
- **Dead optics/ports**: Failed QSFP-DD, no Rx light, FEC errors preventing link-up
- **Admin-disabled**: Interface shutdown during maintenance, never re-enabled
- **LACP negotiation failure**: Port-channel partial (one member down)

**Recommended Troubleshooting Workflow**:

1. **Pinpoint exact missing edge (Critical first step)**:

   ```bash
   # Fabric analyzer pinpoints missing links
   cat fabric_report.txt | grep "MISSING_LINK" -A5
   # Example: "MISSING: leaf-r42-1 Eth1/1/56 → spine-r08-1 Eth1/1/24"
   # Cross-reference LLDP vs design
   ssh leaf-r42-1 "show lldp neighbors ethernet 1/56 detail"
   # Expected: spine-r08-1
   # BAD: No neighbor OR wrong spine
   ```

2. **Physical presence audit (30 seconds/port)**:

   **VISUAL CHECK leaf-r42-1 Eth1/1/56**:
   1. QSFP-DD inserted? → Green light? → MPO cable connected?
   2. Patch panel: MPO-A1 present in correct cassette?
   3. Opposite end: spine-r08-1 Eth1/1/24 → QSFP inserted?

   **STATUS CODES**:
   - **No cable** → Install missing cable
   - **Cable present, no light** → Dead optics/cable
   - **Light but no LLDP** → Config mismatch

3. **Interface status deep dive**:

   ```bash
   # Both ends of missing link
   ssh leaf-r42-1 "show interfaces ethernet 1/56 status detail"
   ssh spine-r08-1 "show interfaces ethernet 1/24 status detail"

   # Diagnostic flags:
   # SFP not supported → Wrong optic type
   # Link not connected → No Rx light
   # err-disabled → Port security/STP block
   # Admin down → Manual shutdown
   ```

4. **Rapid hardware isolation (2 minutes)**:
   1. **Test 1**: Reseat optics/cables both ends (`int eth1/1/56 shut; no shut`)
   2. **Test 2**: Swap with known-good cable
   3. **Test 3**: Move optic to adjacent port
   4. **Test 4**: Loopback test (if optic supports)
      - Expected: Loopback link-up = port/optic good

5. **Configuration validation (If physical layer good)**:

   ```bash
   # Admin state
   show run interface ethernet 1/56 | grep shutdown

   # LACP member state (port-channel)
   show port-channel 20 summary | grep 1/56

   # STP/VLAN blocks
   show spanning-tree interface ethernet 1/56

   ```

6. **Fabric-wide missing link sweep**:

   ```bash
   # Critical capacity impact check
   ansible leaf_switches -m shell -a "
     missing=\$(show int status eth1/1/49-56 | grep -c 'notconnect');
     echo '\$(hostname): \$missing/8 spine links missing';
   " --one-line | grep -v 0

   ```

   **PRIORITY**: >1 missing link/leaf = Capacity emergency

**Missing Link Impact Matrix**:

| Missing Links/Leaf | Capacity Loss | ECMP Penalty | Priority  |
| :----------------- | :------------ | :----------- | :-------- |
| 1/8 spines         | 12.5%         | Minor        | HIGH      |
| 2/8 spines         | 25%           | Significant  | CRITICAL  |
| 3+/8 spines        | 37.5%+        | Severe       | EMERGENCY |

**Success Criteria**:

✅ Perfect connectivity:

- leaf-r42-1: Act: 8, Exp: 8 ✓
- 0% missing links fabric-wide ✓
- ECMP symmetric: 8/8 spine paths ✓

✅ RCCL healthy:

- Multi-rack perf → Full bus_bw ✓
- Even spine utilization ✓

**Key Takeaway**:
Missing links = instant capacity crisis. 1 missing spine = 12.5% lost, 2 missing = emergency. Physical audit first—no cable beats bad config. Reseat optics before chasing LACP/STP. Fabric analyzer pinpoints exact port pairs. Validate ECMP restoration post-fix. Perfect link count or RCCL stragglers guaranteed.

---

### Cable Swap

**Alert**: Physical cabling mismatches reference topology (e.g., leaf-r42-1 Eth1/1/49 connected to spine-r02-2 Eth1/1/15 instead of spine-r01-1 Eth1/1/49, or wrong spine entirely).

Cable swaps destroy ECMP symmetry and create persistent hash polarization where rack42 traffic always hits spine-r02 instead of load-balancing across all spines, causing 2-4x oversubscription on wrong spine paths during RCCL all-reduce.

**Why This Matters**:

DESIGN: leaf-r42-1 → spines r01,r02,r03 (ports 49,50,51)
ACTUAL: leaf-r42-1 → spines r02,r99,r02 (ports 49,50,51)

Result: Double traffic to spine-r02 → 200% oversub → PFC deadlock

**Common Causes**:

- **Adjacent port error**: Technician used spine-r02-2 port 15 instead of spine-r01-1 port 49
- **Patch panel mislabeling**: MPO cassette labels swapped during rack build
- **Cable management**: Excess slack caused cable to shift in tray to wrong panel
- **Emergency reroute**: Temporary fix during spine failure never corrected
- **Inventory drift**: fabric_topology.png shows design, but physical cabling changed

**Recommended Troubleshooting Workflow**:

1. **LLDP reality vs design mismatch (5 minutes)**:

   ```bash
   # Current physical connections (ground truth)
   ssh leaf-r42-1 "show lldp neighbors interface ethernet 1/49-56 detail"
   # Output example:
   # Eth1/49: spine-r02-2 Eth1/1/15  ← WRONG (should be spine-r01-1)
   # Eth1/50: spine-r99-9 Eth1/1/99  ← WRONG (non-existent spine)
   # Cross-reference design
   grep "leaf-r42-1" fabric_topology.png.txt
   # Expected: Eth1/49 → spine-r01-1 Eth1/1/49
   ```

2. **Systematic cable identification**:

   ```bash
   # Generate swap report
   for port in {49..56}; do
     actual=$(ssh leaf-r42-1 "show lldp neigh eth1/1/$port | grep -o 'spine-r[0-9]*-[0-9]'" || echo "DOWN")
     expected=$(grep "eth1/1/$port" cabling_plan.csv | awk -F, '{print $3}')
     [[ "$actual" != "$expected" ]] && echo "SWAP: Eth1/1/$port $actual → $expected"
   done

   ```

3. **Physical tracing workflow (Per mismatched cable)**:
   - **CABLE leaf-r42-1 Eth1/1/49 → WRONG spine-r02-2 Eth1/1/15:**:
     1. **VISUAL ID**: Find green MPO cable in Eth1/1/49 (leaf side)
     2. **TRACE PATH**: Follow through patch panel → spine rack
     3. **CONFIRM END**: spine-r02-2 Eth1/1/15 (WRONG per design)
     4. **DOCUMENT**: Photo BEFORE → cable label "SWAP-2026-01-26"
     5. **SHUTDOWN**: `int eth1/1/49 shutdown` (both ends)

4. **Rewire to correct destination**:
   - **CORRECT: spine-r01-1 Eth1/1/49 (per fabric_topology.png)**:
     1. **DISCONNECT**: Remove from spine-r02-2 Eth1/1/15
     2. **PATCH PANEL**: Move to spine-r01-1 row → MPO cassette A1
     3. **CONNECT**: spine-r01-1 Eth1/1/49 → hear CLICK
     4. **NO SHUTDOWN**: `int eth1/1/49 no shut` (both ends)
     5. **VERIFY**: `show lldp neigh eth1/1/49` → spine-r01-1 ✓

5. **Full rack validation (Post-swap)**:

   ```bash
   # Verify ALL leaf-spine links correct
   ssh leaf-r42-1 "show lldp neighbors ethernet 1/49-56 | grep spine | wc -l"
   # Expected: 8 spines (full mesh)
   # ECMP symmetry test
   ssh leaf-r42-1 "show ip route 10.1.1.1 | grep -c via"
   # Expected: 8 equal-cost paths ✓
   ```

6. **Fabric-wide sweep (Prevent recurrence)**:

   ```bash
   # Audit ALL leaves against design
   for leaf in leaf-r{42..44}-; do
     ssh $leaf "show lldp neigh eth1/1/49-56 | grep spine | wc -l"
   done | sort | uniq -c
   # Expected: 24 8  (all 24 leaves see 8 spines)
   ```

**Cable Swap Severity Matrix**:

| Mismatch Count  | Impact              | Priority |
| :-------------- | :------------------ | :------- |
| 1-2 cables/rack | Minor ECMP          | Medium   |
| 3-5 cables/rack | Hash polarization   | HIGH     |
| >5 cables/leaf  | Architecture broken | CRITICAL |

**Success Criteria**:

✅ Perfect cabling:

- leaf-r42-1 Eth1/1/49-56 → spines r01-08 correct ports ✓
- 100% leaf-spine links match fabric_topology.png ✓
- ECMP: 8/8 equal-cost spine paths ✓

✅ Performance healthy:

- RCCL all-reduce → even spine utilization ✓
- No PFC storms on any spine ✓

**Key Takeaway**:
Cable swaps = invisible capacity killer. Wrong spine port = instant hash polarization. `show lldp neigh eth1/1/49-56` vs `fabric_topology.png` first—mismatch = immediate physical trace. Label EVERY swapped cable. Validate ECMP paths post-fix. Perfect cabling or RCCL stragglers guaranteed.

---

### LLDP Mismatch

**Alert**: The neighbor discovered via LLDP/CDP on a given port does not match the expected device and/or port in the reference topology (for example, leaf-r42-1 Et1/1/1 reports leaf-r43-2 Et1/1/5 instead of rack42-host01 or spine-r01-1 Et1/1/49).

Even when the link is physically up, a logical mismatch at the LLDP layer can break ECMP assumptions, send traffic to the wrong leaf/spine, create blackholes, or introduce unexpected L2 loops when two switches are inadvertently connected where a host should be.

**Common Causes**:

- **Cable mis-patch**: The cable is plugged into the wrong port or even the wrong switch, so LLDP reports an unexpected neighbor.
- **Config drift**: A port originally defined as a host-facing access port was later reconfigured into a LAG, trunk, or different VRF, but the cabling wasn’t updated.
- **Dual-homing confusion**: A server NIC that should be bonded to a specific leaf pair is instead split across the wrong pair, or a single interface is cabled to an unintended leaf.
- **Re-used ports**: A port previously used for leaf–leaf testing or temporary connections still has leftover configuration or labels that don’t match the current design.
- **Topology updates without documentation**: Changes made during expansions or migrations did not get reflected in `fabric_topology.png` or the cabling spreadsheet.

**Troubleshooting**:

1. **Compare LLDP output to design**:

   On the suspect switch/port, capture LLDP details:

   ```bash
   show lldp neighbors interface ethernet 1/1/1 detail

   ```

   Extract:
   - Neighbor chassis/hostname (e.g., leaf-r43-2, spine-r02-1, rack42-host01).
   - Neighbor port ID (e.g., Ethernet1/1/5, ens3f0).

   Compare this to the expected neighbor from:
   - `fabric_topology.png`.
   - Your cabling or connection CSV/XLS (rack/leaf/port plan).

   If the LLDP neighbor (device or port) does not match the design, treat that link as logically miswired, even if it appears “up/up.”

2. **Check for systemic vs isolated issues**:

   Run LLDP on adjacent ports and other ports in the same role:

   ```bash
   show lldp neighbors

   ```

   Look for patterns:
   - One or two ports wrong → likely single-cable or label issues.
   - Many ports on a leaf reporting the wrong spine or wrong host block → likely patch panel or front-of-rack trunking mistake.

3. **Validate port role vs neighbor type**:

   Confirm the port’s intended role:
   - Host-facing access port (expected neighbor: host NIC).
   - Leaf–spine uplink (expected neighbor: spine switch ports).
   - LAG member, MLAG/port-channel, etc.

   If a host port is seeing another leaf or spine as LLDP neighbor, or a spine uplink is seeing a host, you have a topology role violation.

4. **Physical verification**:

   For each mismatched LLDP entry:
   - Physically trace the cable from the local port to:
     - Patch panel / MPO cassette.
     - Remote chassis and port.
   - Confirm that the physical termination matches the design docs.
   - If the cable arrives at the wrong switch or port, label it as incorrect in-place (for audit), then move it to the correct destination.
   - If labels or panel markings are wrong: fix labels and update documentation to prevent repeat errors.

5. **Re-test LLDP after corrections**:

   After rewiring or reconfiguring:

   ```bash
   clear lldp neighbors
   show lldp neighbors interface ethernet 1/1/1 detail

   ```

   Confirm:
   - Neighbor hostname matches the expected device.
   - Neighbor port matches the expected remote port.
   - Repeat for all previously mismatched links until LLDP output and design are fully aligned.

6. **Check control-plane and data-plane effects**:

   Once LLDP is clean:
   - Verify BGP adjacencies on leaf–spine links (if applicable) are as expected.
   - Run a few targeted pings/traceroutes between host and gateway to ensure paths follow the intended leaf/spine hierarchy.
   - Monitor for disappearance of prior symptoms (ECMP skew, blackholing, or loops).

**Key Takeaway**:
LLDP mismatches are a high-signal indicator that the live fabric no longer matches the documented topology. Treat every unexpected LLDP neighbor as either a cabling error or a configuration drift until proven otherwise, and do not rely on “link up” alone as evidence of correctness.

---

## Topology Validation

---

### Topology Architecture

**Alert**: Fabric topology deviates from intended workload-specific reference design (missing spine planes, wrong leaf-to-spine ratio, or incomplete rail topology).

All topologies valid for different workloads—no universal "correct" architecture:

**Workload-Optimized Topologies**:

| Transport   | Workload      | Recommended        | Acceptable     | Avoid      |
| :---------- | :------------ | :----------------- | :------------- | :--------- |
| **RoCEv2**  | AI Training   | Rail-Optimized 1:1 | Split-Rail 3:1 | Fat-Tree   |
| **RoCEv2**  | Inference     | Split-Rail         | Rail-Optimized | Fat-Tree   |
| **RoCEv2**  | HPC/Storage   | Fat-Tree           | Rail-Optimized | Split-Rail |
| **UEC/UET** | AI Training   | Rail-Optimized 1:1 | Fat-Tree       | -          |
| **UEC/UET** | All workloads | Any topology       | -              | -          |

**Why Each Topology Exists**:

```text

RAIL-OPTIMIZED (RoCE Training):
• NVLink rail → leaf pair → 8 spines (1:1)
• 50% fewer switches vs fat-tree
• NCCL/RCCL rail-aware collectives
• PFC storm risk requires perfect balance

FAT-TREE (Universal):
• Full bisection bandwidth
• Predictable latency regardless of pattern
• RoCE risky (PFC storms), UEC excellent
• Highest switch count/cost

SPLIT-RAIL (Inference):
• Each NVLink rail → independent leaf
• No cross-rail switching capacity waste
• RoCE inference workloads only
• Rack-local optimization
```

**Recommended Troubleshooting Workflow**:

**1. Detect transport + workload**:

```bash
# Transport detection
if pfctl | grep -q PFC; then echo "RoCEv2"; else echo "UEC"; fi

# Workload pattern
NCCL_DEBUG=INFO mpirun -np 16 nccl-tests perf -b 1G -t 60 | grep pattern
```

**2. Validate against workload requirements**:

```bash
# RoCE AI Training → MUST be rail-optimized
ansible leaf_switches -m shell -a "
  spines=$(show lldp neigh eth1/1/49-56 | grep -c spine);
  echo '$(hostname): $spines spines';
" | grep -v 8  # FAIL if not 8

# UEC → Documented design OK
cat cluster_design.md | grep topology
```

**3. Topology-specific validation**:

```text

ROCE AI TRAINING:
CRITICAL: leaf-r42-1=8 ✓ leaf-r42-2=8 ✓

ROCE INFERENCE:
OK: leaf-r42-1=4 (independent) ✓

UEC ANY WORKLOAD:
OK: Any symmetric topology ✓
```

**4. Collective validation**:

```bash
# RoCE requires rail_optimized
NCCL_DEBUG=INFO mpirun -np 16 nccl-tests topology

# Expected: "rail_optimized" (RoCE Training)
# UEC more flexible
export NCCL_PROTO=Simple  # UEC mode
mpirun -np 128 nccl-tests topology
```

**Success Criteria (Workload-Specific)**:

```text

ROCE AI TRAINING:
✅ Rail-optimized 1:1 ✓
✅ NCCL: "rail_optimized" ✓
✅ 8 spines/leaf pair ✓

ROCE INFERENCE:
✅ Split-rail independence ✓
✅ Rack-local NCCL perf ✓

UEC (Any workload):
✅ Matches documented design ✓
✅ RCCL validation passes ✓
✅ No spine hotspots ✓
```

**Key Takeaway**:

```text

RoCE AI Training → RAIL-OPTIMIZED MANDATORY
RoCE Inference → SPLIT-RAIL PREFERRED
RoCE HPC → FAT-TREE REQUIRED
UEC → FLEXIBLE (all topologies viable)
```

**DETECT workload + transport → validate specific requirements**:
Wrong topology = guaranteed NCCL/RCCL stragglers
Right topology + wrong validation = missed capacity issues
Action: `cat cluster_design.md` → confirm intended topology → validate current matches workload needs. RoCE Training demands rail-optimized perfection. UEC forgives topology sins via packet spraying.

---

### Topology Consistency

**Alert**: Fabric topology violates graph theoretical rules for intended reference design (detected: leaf-to-leaf links, disconnected components, or non-standard connectivity for workload/transport).

RoCE requires **STRICT** bipartite graph (leaves→spines only). UEC is more tolerant but still rejects loops/polarization. Violations create forwarding loops, ECMP asymmetry, and RCCL/NCCL topology-aware failures.

**Why This Matters**:

```text

RoCEv2: Leaf→Spine→Leaf (3-hop) STRICTLY REQUIRED
UEC: Same topology PREFERRED (packet spraying tolerance)

VIOLATIONS impact:

- STP blocks legitimate paths
- ECMP hash polarization → NCCL/RCCL stragglers
- RoCE PFC storms (loops), UEC reduced spraying efficiency
```

**Transport-Specific Strictness**:

| Transport   | Bipartite Required | Leaf-Leaf Tolerance | Topology Validation |
| :---------- | :----------------- | :------------------ | :------------------ |
| **RoCEv2**  | MANDATORY          | ZERO                | NCCL rail_optimized |
| **UEC/UET** | PREFERRED          | LOW                 | RCCL uec\_\*        |

**Common Causes**:

- **Testing cables left connected**: Temporary leaf-leaf diagnostics never removed.
- **Cabling errors**: Technician plugged leaf-to-leaf instead of leaf-spine.
- **Partial rack deployment**: Orphan leaf switches (no spines).
- **Emergency bypass**: Direct host→spine cabling to avoid failed leaf.
- **Mislabelled patch panels**: Wrong spine port during rack build.

**Recommended Troubleshooting Workflow**:

**1. Detect transport first**:

```bash
# RoCE (PFC) vs UEC (lossy)
ansible leaf_switches -m shell -a "
  if show qos | grep -q PFC; then echo 'RoCE'; else echo 'UEC'; fi
" --one-line
```

**2. Discover actual topology**:

```bash
# LLDP ground truth vs design
ansible leaf_switches,spine_switches -m shell -a "
  echo '=== $(hostname) ===';
  show lldp neighbors | grep -E 'leaf|spine' | awk '{print \$NF}' | sort | uniq -c
" --one-line > discovered_topology.txt

diff discovered_topology.txt expected_topology.txt
```

**3. Pinpoint violations**:

```bash
# CRITICAL RoCE: Leaf-to-leaf = IMMEDIATE action
ansible leaf_switches -m shell -a "
  leaf_neighbors=$(show lldp neighbors | grep -c leaf);
  echo '$(hostname): $leaf_neighbors leaf neighbors';
" --one-line | grep -v 0

# Disconnected leaves
ansible leaf_switches -m shell -a "
  spine_count=$(show lldp neighbors | grep -c spine || echo 0);
  echo '$(hostname): $spine_count spines';
" --one-line | grep -w 0
```

**4. Physical cabling audit**:

```text

For rogue leaf-r42-1 Eth1/1/49 → leaf-r43-1 Eth1/1/10:

1. Document source→destination
2. Trace patch panel path
3. Photo BEFORE removal
4. Label: "ROGUE-[date] DISCONNECTED"
```

**5. RoCE emergency fix**:

```bash
# RoCE PFC fragility requires IMMEDIATE action
kubectl drain rack42-hosts
int eth1/1/49 shutdown  # Both ends

# Disconnect rogue cable
# Connect correct spine port
# Verify clean
show lldp neigh int eth1/1/49  # spine-r01-1 ✓
```

**6. STP emergency check (RoCE critical)**:

```bash
show spanning-tree detail | grep -i blocked  # 0 expected
clear spanning-tree detected-protocols
```

**7. Transport-specific validation**:

```bash
# RoCE NCCL (strict)
NCCL_DEBUG=INFO mpirun -np 16 nccl-tests topology

# Expected: "rail_optimized"
# UEC RCCL (tolerant)
export NCCL_PROTO=Simple
mpirun -np 128 nccl-tests topology

# Expected: "uec_*"
```

**Valid Topology Rules**:

```text

✅ VALID (both transports):
Leaf-r42-1 → spines only ✓
Spine-r01 → leaves only ✓

❌ INVALID (RoCE CRITICAL):
Leaf-r42-1 → leaf-r43-1 (L2 loop) ✗
Leaf → disconnected (no spines) ✗
Host → spine (bypasses leaf) ✗
```

**Success Criteria**:

```text

ROCEv2:
✅ 0 leaf-leaf links ✓
✅ All leaves 4-8 spines ✓
✅ NCCL "rail_optimized" ✓

UEC/UET:
✅ No loops/blocked STP ✓
✅ ECMP symmetric ✓
✅ RCCL validation passes ✓
```

**Key Takeaway**:

RoCE leaf-leaf = routing emergency (PFC storm imminent). UEC tolerates minor violations (packet spraying). `show lldp neigh | grep leaf` first—any leaf neighbors = immediate cable removal. RoCE requires perfect bipartite graph. UEC forgives but still hates loops. NCCL/RCCL topology validation confirms fix.

---

### Rail Balance

**Alert**: Uneven host distribution across leaf switches within the same rack/rail (e.g., leaf-r42-1 serves 10/16 hosts, leaf-r42-2 serves 6/16 hosts), creating capacity imbalance.

Rail-optimized fabrics require precise 50/50 host distribution across leaf pair to ensure symmetric ECMP, buffer utilization, and all-reduce performance. Unbalanced rails cause RCCL operations to wait for the slower leaf path, creating persistent training stragglers.

**Why This Matters**:

Rack42 All-reduce timing:
Leaf-r42-1: 10 hosts → 400G spine uplinks = 40G/host → 2.5μs latency
Leaf-r42-2: 6 hosts → 400G spine uplinks = 66G/host → 1.8μs latency

Result: Job waits for Leaf1 straggler → 30% total bus_bw penalty

**Common Causes**:

- **Incremental deployment**: Hosts added rack-by-rack without balancing leaf uplinks
- **Cabling convenience**: Technicians connect to nearest/open leaf port regardless of rail assignment
- **Rack density variance**: Half-rack deployment where one leaf serves entire partial rack
- **Failure recovery**: One leaf's hosts not redistributed after outage recovery
- **Inventory drift**: Ansible/host inventory doesn't reflect physical cabling changes

**Recommended Troubleshooting Workflow**:

1. **Current rail utilization baseline**:

   ```bash
   # Fabric analyzer output → rack:leaf distribution
   cat fabric_report.txt | grep "RAIL_BALANCE" -A20
   # Example: Rack42: leaf-r42-1=10hosts, leaf-r42-2=6hosts (UNBALANCED)
   # Real-time inventory
   ansible leaf_switches -m shell -a "
     echo '=== $(hostname) ===';
     show lldp neighbors | grep -c 'rack42\|gpu' || echo 0
   " --one-line | sort

   ```

2. **Physical cabling audit (Ground truth)**:

   For each unbalanced rack:
   1. Document CURRENT: Host → Leaf1/Leaf2 port mapping
   2. Target: 8/8 hosts per leaf (16-host rack) OR 4/4 (8-host rack)
   3. Plan cable swaps: Move 2 hosts from Leaf1 → Leaf2 equivalent ports

3. **Balanced cabling pattern (Rail-optimized standard)**:

   Rack42 (16 GPU hosts):
   Host01-08 → leaf-r42-1 ports 1/1/1-8
   Host09-16 → leaf-r42-2 ports 1/1/1-8

   LACP bonds: Host01 bond → leaf-r42-1 ports 1-2
   Host09 bond → leaf-r42-2 ports 1-2

4. **Physical rebalancing (30-60 minutes per rack)**:

   ```bash
   # Pre-swap checklist
   1. Identify over-utilized leaf ports (10+ hosts)
   2. Match under-utilized leaf ports (6 hosts → target 8)
   3. Cross-reference patch panel → host labels
   4. Plan: Swap X host cables from Leaf1 → Leaf2

   # During swap (per host):
   drain node rack42-host01  # Cordon/drain K8s pods
   shutdown host (graceful)
   swap ens3f0 cables → leaf-r42-2 ports 1/1/7-8
   boot host → verify LLDP neighbor = leaf-r42-2
   uncordon rack42-host01

   ```

5. **Post-rebalance validation**:

   ```bash
   # Verify new distribution
   ansible leaf_switches -m shell -a "
     hostname; show lldp neighbors | grep -c rack42 || echo 0
   " --one-line | sort

   # Expected: leaf-r42-1=8, leaf-r42-2=8 ✓
   # LACP bond verification
   ansible rack42-nodes -m shell -a "
     cat /proc/net/bonding/bond0 | grep 'Aggregator ID'
   " --one-line | sort | uniq -c
   # Expected: All hosts show identical Aggregator ID per leaf ✓
   ```

6. **RCCL performance validation (Critical)**:

   ```bash
   # Pre/post bus_bw comparison
   mpirun -np 16 -hostfile rack42-hosts nccl-tests perf -b 1G -e bus_bw -f 2

   # Expected improvement: >20% bus_bw after rebalance
   # Before: 85Gbps avg (straggler penalty)
   # After: 105Gbps avg (balanced rail)
   ```

**Rail Balance Targets**:

| Rack Size | Hosts/Leaf Target | Acceptable Variance |
| :-------- | :---------------- | :------------------ |
| 8 GPUs    | 4/4               | ±1 host             |
| 16 GPUs   | 8/8               | ±1 host             |
| 32 GPUs   | 16/16             | ±2 hosts            |

**Success Criteria**:

✅ Perfect balance:
leaf-r42-1: 8/16 hosts ✓ leaf-r42-2: 8/16 hosts ✓
All LACP bonds → correct leaf aggregator ✓

✅ Performance validation:
RCCL bus_bw variance <5% across ranks ✓
No single leaf >80% spine uplink utilization ✓

**Key Takeaway**:
Rail imbalance = guaranteed RCCL stragglers. 10vs6 host split creates 30% all-reduce penalty. Physically audit cabling—cable labels lie, port counts don't. Target exact 50/50 split per rack. Validate with RCCL perf test—bus_bw improvement confirms success. Automation can't fix bad cables.

---

## Routing Validation

---

### BGP Session Issues

**Alert**: BGP session stuck in Idle, Active, Connect, or OpenSent instead of stable Established state (critical for leaf-spine underlay routing).

Non-established BGP sessions break fabric-wide ECMP reachability, causing rack-local hosts to lose spine anycast gateway paths and creating blackholes or suboptimal routing during AI training when RCCL traffic needs symmetric multi-path forwarding.

**Why This Matters**:

Leaf-r42-1 BGP to spine-r03 DOWN → Missing 1/8 ECMP paths
Rack42 RCCL traffic → Hashes only to 7 spines → spine-r03 idle (14% capacity lost)

Result: Hash polarization → PFC storms → Job timeouts

**Common Causes**:

- **L3 reachability failure (80% of cases)**: Underlay interface down, wrong IP/mask, ARP resolution failure
- **Physical layer marginality**: FEC uncorrectables or CRC errors causing TCP 179 resets
- **BGP config mismatch**: Wrong remote-as, update-source loopback mismatch, VRF wrong
- **Control plane policing**: CoPP/ACL drops TCP 179 under load or from specific peers
- **MTU fragmentation**: Jumbo frames (9216) cause TCP 179 MSS negotiation failure

**Recommended Troubleshooting Workflow**:

1. **Verify L3 reachability (Most common root cause)**:

   ```bash
   # From leaf → specific spine (vrf underlay context)
   ping vrf underlay 10.1.3.3 source Loopback0 count 5  # Spine-r03 loopback
   # Expected: 0% loss, 1 hop
   # BAD: No route/timeout → Fix L3 first
   # Check underlay interface
   show ip interface brief vrf underlay | grep spine-r03
   # Expected: Port-channel10 → up/up, IP 10.42.255.1/30
   ```

2. **BGP neighbor detailed diagnostics**:

   ```bash
   # Session state + failure reason
   show bgp neighbors 10.1.3.3
   # Key fields:
   # BGP state = Idle → No route to peer
   # BGP state = Active → TCP 179 can't connect (firewall/reachability)
   # BGP state = Connect → TCP handshake timeout
   # Last read/write → Stuck >60s = dead session
   # Event log
   show logging | grep -i bgp | tail -20
   # Common: "Holdtime expired", "Notification sent: Cease(AdminReset)"
   ```

3. **Configuration symmetry check (Both ends)**:

   ```bash
   # Leaf side
   show run | section router bgp
   # Expected:
   # router bgp 65042
   #  neighbor 10.1.3.3 remote-as 65003
   #  neighbor 10.1.3.3 update-source Loopback0
   # Spine side (ssh spine-r03)
   show run | grep "neighbor 10.42.255.1"  # Leaf loopback

   ```

4. **Physical/optical validation (Silent killer)**:

   ```bash
   # Check FEC/symbol errors on underlay LACP bundle
   show interfaces port-channel 10 counters errors
   show interfaces ethernet 1/49-52 transceiver detail | grep RxPower

   # BAD: FEC uncorrectable >10 → TCP resets → BGP flaps
   # Fix: Clean optics (see FEC section)
   ```

5. **Control plane protection check**:

   ```bash
   # ACL blocking TCP 179?
   show access-lists | include 179
   show ip accounting  # BGP packet drops

   # CoPP rate limiting
   show platform copp statistics | grep bgp

   ```

6. **Emergency session reset (After fixing root cause)**:

   ```bash
   # Soft reset (no traffic impact)
   clear bgp 10.1.3.3 soft

   # Hard reset (brief convergence ~5s)
   clear bgp 10.1.3.3

   # Verify convergence
   show bgp summary | grep 10.1.3.3  # Established + PfxRcv

   ```

7. **ECMP restoration validation**:

   ```bash
   # Confirm symmetric spine reachability
   show ip route 10.1.1.1  # Anycast gateway
   # Expected: 8 equal-cost paths to all spines
   # Fabric-wide check
   for leaf in leaf-r{42..44}-; do
     ssh $leaf "show bgp sum | grep -c Established | grep spine"
   done | sort | uniq -c  # All leaves = 8/8 spines

   ```

**BGP State → Root Cause Matrix**:

| State        | Likely Cause          | Fix Priority    |
| :----------- | :-------------------- | :-------------- |
| Idle         | No route to peer      | L3 interface/IP |
| Active       | TCP 179 blocked       | Firewall/ACL    |
| Connect      | TCP timeout/handshake | MTU/FEC errors  |
| OpenSent     | AS mismatch           | Config          |
| Estab → Idle | Hold timer expiry     | Physical layer  |

**Success Criteria**:

✅ All leaf-spine sessions healthy:

- show bgp sum → 100% spines Established ✓
- All leaves see identical spine count (8/8) ✓

✅ ECMP restored:

- show ip route 10.1.1.1 → 8 equal-cost paths ✓
- RCCL traffic → even spine utilization ✓

**Key Takeaway**:
BGP Idle = physical problem 80% of time. Run `ping vrf underlay spine_loopback` first—no ping = no BGP. Fix L3 before config. FEC errors silently kill TCP 179. Clear optics before `clear bgp`. Validate ECMP symmetry post-fix. One missing spine = 12.5% capacity lost.

---

### ECMP Path Asymmetry

**Alert**: Leaf-to-spine paths show unequal ECMP path counts across leaves (e.g., Leaf-r42-1 sees 4/6 spines, Leaf-r42-2 sees 6/6 spines) or missing equal-cost paths to anycast spine gateways.

Uneven ECMP paths cause hash polarization where multiple GPU flows from the same rack hash to the same subset of spines, creating 2-4x oversubscription on some spine uplinks while starving others. This kills AI training throughput as RCCL all-reduce operations wait for the congested spine paths.

**Common Causes**:

- **Selective BGP session failure**: Individual leaf-spine BGP sessions stuck in Idle/Active while others remain Established, breaking symmetric anycast gateway reachability.
- **BGP route filtering**: Prefix-list, route-map, or community mismatches filtering spine loopbacks from specific leaf-spine pairs.
- **Interface/VLAN state**: Leaf-spine underlay interfaces down, VLAN trunking issues, or VRF misconfiguration blocking specific paths.
- **Metric asymmetry**: OSPF/IS-IS costs or BGP multi-exit discriminator (MED) causing suboptimal path selection instead of true ECMP.
- **Anycast gateway drift**: Spine loopback IPs not properly advertised or filtered, creating inconsistent next-hop sets across leaves.

**Recommended Troubleshooting Workflow**:

1. **Verify BGP neighbor state symmetry across all leaves**:

   ```bash
   # On each leaf switch - baseline expected spines (typically 4-8)
   show bgp summary | grep -E "spine|routing" | grep Established | wc -l
   # Expected: ALL leaves show identical spine count (e.g., 6/6)
   # Detailed neighbor status
   show bgp neighbors | grep -E "Idle|Active|Established" | grep -v Established

   ```

2. **Validate equal-cost paths to spine anycast gateway**:

   ```bash
   # Test anycast spine loopback (typically 10.1.1.1)
   show ip route 10.1.1.1
   # Expected: [ECMP_COUNT]/48 [64/0] via X.X.X.X, Y.Y.Y.Y... (equal AD, metric)
   # BAD: Only 3/6 spines listed OR metric variance >10%
   # Check per-leaf spine reachability
   for leaf in leaf-r{42..44}-*; do
     ssh $leaf "show ip route 10.1.1.1 | grep -c via" | grep -v 6
   done

   ```

3. **Pinpoint missing spine paths**:

   ```bash
   # Leaf missing spine-r03 connectivity
   show bgp neighbors 10.1.3.3  # Spine-r03 loopback
   # Look for: ConnectRetrans, HoldTimerExpired, or PrefixLimit
   # Check underlay interface to that spine
   show ip interface brief | grep -A5 spine-r03

   ```

4. **Cross-check underlay L3 connectivity**:

   ```bash
   # From problematic leaf → missing spine
   ping vrf underlay 10.1.3.3 source 10.42.1.1 count 10
   traceroute vrf underlay 10.1.3.3 source 10.42.1.1

   # Expected: 1-hop direct connected path
   # BAD: >1 hop (routed via other spines) OR packet loss
   ```

5. **BGP route validation**:

   ```bash
   # Verify spine loopback prefixes received
   show bgp vrf underlay 10.1.1.1
   # Expected: nexthop 10.1.3.3 valid, path-count matches ECMP
   # Check for filtering
   show bgp neighbors 10.1.3.3 received-routes | grep 10.1.3.3
   show bgp neighbors 10.1.3.3 routes | grep 10.1.3.3
   # BAD: Received but NOT in Loc-RIB = inbound policy drop
   ```

6. **Physical layer + LACP validation (Most common)**:

   ```bash
   # Verify leaf-spine LACP bundle fully operational
   show port-channel 10 detail | grep spine-r03  # Port-channel to spine
   show lacp 10 neighbors | grep spine-r03

   # Check FEC/symbol errors on individual members
   show interfaces port-channel 10 members | grep -v U

   ```

7. **ECMP hash polarization test (Production impact validation)**:

   ```bash
   # From multiple rack42 hosts → same spine anycast
   for host in rack42-{01..08}; do
     ssh $host "iperf3 -c 10.1.1.1 -t3 -P1 --bind-src-port 5001" 2>&1 | grep "next-hop" &
   done

   # Expected: Even distribution across all spines
   # BAD: All hosts → same 2-3 spines = hash polarization confirmed
   ```

**Quick Fix Priority**:

1. Fix BGP session (99% of cases) → `clear bgp 10.1.3.3`
2. Check LACP bundle → reseat cables/clean optics
3. Verify inbound route-policy → `show route-map`
4. Restart BGP process → `restart bgp`

**Success Criteria**:

✅ ALL leaves show identical spine count:
leaf-r42-1: 6/6 spines Established ✓
leaf-r42-2: 6/6 spines Established ✓
show ip route 10.1.1.1 → 6 equal-cost paths ✓

✅ Traffic validation:
Rack42 → spine-anycast → even spine utilization ✓
No single spine >1.2x average utilization ✓

**Key Takeaway**:
ECMP asymmetry = BGP session failure 95% of time. One missing spine path creates 33% fabric capacity loss via hash polarization. Run `show bgp summary | wc -l` on ALL leaves first—symmetric Established counts across every leaf is the only healthy state. Fix BGP before buffer tuning; uneven spines kill AI training before congestion even starts.

---

## Capacity Validation

---

### Oversubscription

**Alert**: Measured ratio of downlink bandwidth (host-facing leaf ports) to uplink bandwidth (leaf-spine uplinks) exceeds target design ratio (e.g., measured 3.5:1 vs target 1:1 or 3:1).

Oversubscription is often intentional for cost savings, but unexpected increases (due to spine failures or incremental growth) create congestion hotspots during RCCL all-reduce microbursts, causing PFC storms and AI training job timeouts.

**Why This Matters**:

1:1 Design → 16×400G hosts = 6.4Tbps → 16×400G spines = 6.4Tbps ✓
3:1 Measured → 16×400G hosts = 6.4Tbps → 6×400G spines = 2.4Tbps → 2.6:1 ✗

Result: RCCL microburst → spine saturation → 60% packet loss

**Common Causes**:

- **Spine link failures**: 2/8 spine uplinks down → 8:1 oversubscription
- **Incomplete spine deployment**: Only 4/8 spines racked → instant 2:1 oversub
- **Host growth without spine scaling**: Added 400G NICs without spine expansion
- **Intentional 3:1 design**: Cost-optimized but requires buffer/ECN tuning
- **Unbalanced cabling**: Some leaves have full spine connectivity, others partial

**Recommended Troubleshooting Workflow**:

1. **Calculate current vs target oversubscription**:

   ```bash
   # Fabric analyzer output
   cat fabric_report.txt | grep OVERSUBSCRIPTION
   # Example: "CRITICAL: Rack42 3.5:1 (target 1:1)"
   # Manual calculation per leaf
   ssh leaf-r42-1 "
     host_ports=\$(show int status | grep -c '400G.*connected' | grep -E '1/1/[1-48]');
     spine_links=\$(show lldp neigh eth1/1/49-56 | grep -c spine);
     echo scale=1; echo \"\$host_ports*400 / (\$spine_links*400)\" | bc
   "

   ```

2. **Validate spine uplink health (Most common issue)**:

   ```bash
   # Check ALL leaf-spine links up/error-free
   for leaf in leaf-r{42..44}-; do
     ssh \$leaf "
       down_links=\$(show int status eth1/1/49-56 | grep -c 'down');
       fec_err=\$(show int eth1/1/49-56 counters errors | grep -c 'FEC\\|CRC.*[1-9]');
       echo '\$leaf: \$down_links down, \$fec_err errors';
     "
   done
   # Expected: 0 down links, 0 FEC/CRC errors across ALL spines
   ```

3. **Spine tier completeness check**:

   ```bash
   # Verify full spine mesh
   ansible leaf_switches -m shell -a "
     spine_count=\$(show lldp neigh eth1/1/49-56 | grep -c spine);
     echo '\$(hostname): \$spine_count/8 spines';
   " --one-line | sort
   # Target 1:1: All leaves show 8/8 spines
   # Target 3:1: All leaves show 4-6 spines consistently
   ```

4. **Design intent reconciliation**:

   ```text

   DESIGN DOC TARGETS:
   1:1 AI Training → 16 host ports = 16 spine links per leaf
   3:1 Inference  → 16 host ports = 4-6 spine links per leaf

   ACTION MATRIX:
   Measured=1.5:1, Target=1:1  → Add 2 spines/leaf
   Measured=3:1, Target=3:1    → INFO: Design compliant
   Measured=8:1, Target=1:1    → CRITICAL: Fix 6/8 spine links

   ```

5. **Immediate capacity restoration (Broken links)**:
   1. **Physical**: Clean optics, reseat QSFP-DD, swap cables
   2. **LACP**: Verify port-channel members active
   3. **BGP**: Clear stuck sessions: `clear bgp 10.1.X.X`
   4. **Validate**: `show bgp sum | grep Established`

6. **Long-term capacity planning (Intentional oversub)**:

   ```bash
   # For 3:1 designs - REQUIRED tuning:
   qos lossless-profile ai-inference
    queue 3 alpha 5 rp-percent 40  # Extra headroom
    queue 4 alpha 5 rp-percent 40

   # Monitor spine utilization
   watch "show int eth1/1/49-56 | grep utilization | grep -v 0%"
   # ALERT >80% sustained → Add spines regardless of design
   ```

**Oversubscription Action Matrix**:

| Measured | Target | Status   | Action           |
| :------- | :----- | :------- | :--------------- |
| 1.2:1    | 1:1    | WARNING  | Monitor          |
| 3:1      | 3:1    | INFO     | Tune buffers     |
| 4:1+     | 1:1    | CRITICAL | Fix spines NOW   |
| 8:1      | 3:1    | CRITICAL | Half spines DOWN |

**Success Criteria**:

✅ Capacity healthy:

- All leaves: Target spine count (8/8 or 4/4) ✓
- 0% spine links down/FEC errors ✓
- Measured oversub = Design target ✓

✅ RCCL validation:

- Multi-rack all-reduce → even spine utilization ✓
- No PFC storms during peak load ✓

**Key Takeaway**:
Oversubscription spikes = spine failures 90% of time. Run spine link inventory first—missing 2/8 spines = instant 2:1 oversub. Fix BGP/FEC before buffer tuning. 3:1 designs need aggressive Alpha=5 buffers. Monitor spine ports >80% = add hardware regardless of "design intent". RCCL perf confirms true capacity.

---

### PFC Deadlock Risk

**Alert**: PFC pause frames transmitted or received exceed threshold (>1000 frames/5min per port, or sustained PFC on priorities 3,4), indicating imminent congestion risk or active head-of-line blocking.

PFC storms create catastrophic fabric deadlocks where lossless traffic classes pause indefinitely, starving RCCL all-reduce operations and halting AI training jobs across entire racks or fabrics until manual intervention or watchdog timeout.

**Why This Matters**:

PFC Pause Frame → Lossless queue PAUSED → RoCE traffic HALTED
Upstream queues fill → More PFC frames → Recursive deadlock

Result: RCCL timeouts → Job OOM/abort → Hours of training lost

**Common Causes**:

- **Congestion hotspot**: Leaf-spine uplinks oversubscribed during GPU all-reduce microbursts (200Gbps spikes on 400G links)
- **PFC asymmetry**: Host NIC sends PFC frames but downstream switch drops them (PFC disabled)
- **Misconfigured priorities**: RoCE traffic mapped to lossy queue but configured for lossless PFC
- **ECMP hash polarization**: Multiple GPU flows hash to same spine path → single uplink saturation
- **Buffer starvation**: Insufficient shared pool headroom for sustained microbursts

**Recommended Troubleshooting Workflow**:

1. **Pinpoint PFC storm scope and priority (Critical first step)**:

   ```bash
   # Fabric-wide PFC frame rates
   for leaf in leaf-r{42..44}-; do
     ssh $leaf "show interface pfc statistics ethernet 1/1/{1..48} | grep -E 'TX: [3,4]' | grep -v 0"
   done

   # Expected: PFC_TX <100 frames/5min per port
   # CRITICAL: PFC_TX >1000 OR PFC_RX sustained → imminent deadlock
   ```

2. **Identify affected ports and queues**:

   ```bash
   # Hotspot detection - top PFC offenders
   show interface pfc statistics ethernet 1/1/1-48 | sort -k5 -nr

   # Queue depth correlation
   show queuing interface ethernet 1/1/10 q-depth | grep -E "prio[3-4]"
   # BAD: Q_DEPTH >80% + PFC_TX incrementing = active HOL blocking
   ```

3. **Upstream congestion source analysis**:

   ```bash
   # Leaf-spine uplink saturation (most common)
   show interface ethernet 1/49-52 counters  # Spine uplinks
   # Look for: TX utilization >95% + PFC_TX on spine-facing ports
   # Host downlink ports
   show interface ethernet 1/1/1-10 pfc statistics

   ```

4. **PFC asymmetry validation (Cross-layer mismatch)**:

   ```bash
   # Switch port PFC config
   show running-config | grep "priority-flow-control.*[3,4]"

   # Host NIC PFC (problematic rack)
   ansible rack42-nodes -m shell -a "dcbtool sc ens3f0 pfc" -o
   # Expected: BOTH ends PFC e:3,4
   ```

5. **Emergency mitigation (Immediate action required)**:

   ```bash
   # Option 1: PFC Watchdog (prevents total deadlock)
   interface ethernet 1/1/10
    priority-flow-control watchdog timeout 15 action shutdown

   # Option 2: Selective PFC disable (risky - breaks RoCE lossless)
   interface ethernet 1/1/10
    no priority-flow-control mode on {3,4}

   # Option 3: Drain congested queues
   clear counters ethernet 1/1/10

   ```

6. **Root cause elimination**:

   ```bash
   # Fix hash polarization (80% of PFC storms)
   show bgp nexthops  # Verify ECMP symmetry across spines
   # Missing spines → Fix BGP first (see ECMP section)
   # Increase buffer headroom for lossless queues
   qos lossless-profile ai-training
    queue 3 alpha 4 rp-percent 50
    queue 4 alpha 4 rp-percent 50

   ```

**PFC Storm Severity Matrix**:

| PFC_TX Rate        | Queue Depth | Action         | Risk     |
| :----------------- | :---------- | :------------- | :------- |
| <100/5min          | <30%        | Monitor        | Low      |
| 100-1000/5min      | 30-70%      | Tune buffers   | Medium   |
| >1000/5min         | >70%        | EMERGENCY      | CRITICAL |
| PFC sustained 30s+ | 90%+        | Watchdog/Drain | DEADLOCK |

**Success Criteria**:

✅ PFC storm resolved:
PFC_TX frames drop to <100/5min across ALL ports ✓
Queue depths <50% sustained ✓
RoCE iperf3 congestion test → PFC frames only, no drops ✓

✅ Root cause fixed:
Leaf-spine ECMP symmetric (6/6 spines) ✓
RCCL all-reduce → stable bus_bw, no timeouts ✓

**Key Takeaway**:
PFC storms = fabric emergency. >1000 PFC frames/5min = 5 minutes from total deadlock. Check spine uplinks first—90% trace to ECMP asymmetry + GPU microbursts. Deploy PFC Watchdog on ALL lossless ports. Fix BGP before buffer tuning. Test with RoCE iperf3 congestion before declaring resolved.

---

## Configuration & Consistencies

---

### QoS Consistency

**Alert**: Fabric analyzer detects QoS profile drift across nodes ("Host X has different QoS profile") or PFC enabled on lossy fabric paths ("PFC enabled in Lossy fabric").

Mismatched QoS/PFC policies create the most insidious performance issues: some RoCE flows get lossless treatment while others experience silent drops, causing RCCL timeouts, stragglers, and 2-5x job completion variance during AI training. Fabric-wide consistency is non-negotiable.

**Why This Matters**:

Rack42-Host01: DSCP=46→PFC=3 (Lossless) → RoCE success
Rack42-Host02: DSCP=46→Lossy queue → Silent drops → RCCL timeout

Result: Job waits for slowest host → Training straggler penalty

**Common Causes**:

- **Configuration drift**: Manual `no pfc` changes during troubleshooting, emergency buffer tuning, or hotfixes never rolled back to golden config
- **Partial Ansible failure**: Playbook skipped nodes due to SSH timeout, inventory drift, or playbook syntax errors
- **Hardware capability mismatch**: Older leaf switches lack full 8-queue PFC granularity or different ASIC buffer models
- **Access vs trunk mismatch**: Host-facing access ports lossy, inter-switch trunks lossless (or vice versa)
- **DCBX override**: Host NICs negotiating different PFC maps than switch policy

**Recommended Troubleshooting Workflow**:

1. **Fabric-wide QoS/PFC inventory (Critical first step)**:

   ```bash
   # All leaf switches - current QoS profile snapshot
   ansible leaf_switches -m shell -a "
     echo '=== $(hostname) ===';
     show running-config | grep -E 'qos|priority-flow-control|dcbx' | head -10;
     echo 'PFC ports:'; show int status | grep -c PFC;
   " --one-line > qos_inventory.txt

   # Expected: IDENTICAL output across ALL leaves
   ```

2. **Golden config diff analysis**:

   ```bash
   # Compare outlier vs reference leaf (leaf-r42-1 = known good)
   diff <(ssh leaf-r42-1 "show run | grep -A5 -B2 ethernet 1/1/") \
        <(ssh leaf-r43-2 "show run | grep -A5 -B2 ethernet 1/1/") | head -20

   # Focus on:
   # - `priority-flow-control mode on {3,4}`
   # - `qos trust dscp` vs `qos trust cos`
   # - `dcbx mode ieee`
   ```

3. **Host-to-leaf DCBX map validation**:

   ```bash
   # Host NIC QoS policy (must match switch)
   ansible rack42-nodes -m shell -a "
     echo '=== $(hostname) ===';
     dcbtool sc ens3f0 pfc; dcbtool sc ens3f0 app:3;
     mlnx_qos -i mlx5_0 --dcb show 2>/dev/null | grep -E 'PFC|PG'
   " -o

   # Expected mapping:
   # DSCP 46→COS 3→PFC 3 (Lossless RoCEv2)
   # DSCP 48→COS 4→PFC 4 (Lossless RoCEv2)
   ```

4. **Force golden configuration (Immediate fix)**:

   ```bash
   # Ansible playbook with force/validate
   ansible-playbook playbooks/network/switch_config.yaml \
     --limit leaf_switches \
     --check --diff \
     --tags qos,pfc

   # Verify deployment
   ansible leaf_switches -m shell -a "
     show run | grep -c 'priority-flow-control.*{3,4}'
   " --one-line | sort | uniq -c
   # Expected: 48  (one count per leaf port)
   ```

5. **End-to-end QoS validation (Production test)**:

   ```bash
   # DSCP-marked RoCE flow test
   iperf3 -s --set-fec 0x3 -p 4791 -B 10.42.1.1  # Spine anycast

   # 8x rack42 hosts → DSCP 46 (RoCE lossless)
   ansible rack42-nodes -m shell -a "
     iperf3 -c 10.42.1.1 -u -b 0 -t 120 -P 1 \\
       --set-fec 0x3 -p 4791 --tos 0xb8  # DSCP=46
     " &

   # Validate: PFC frames incrementing, 0% drops on ALL paths
   ssh leaf-r42-1 "show int pfc stats ethernet 1/1/1-10"

   ```

**Golden QoS/PFC Profile (AI Fabric Standard)**:

**Leaf Host Ports (1/1/1-48)**:

```text

interface ethernet 1/1/1-48
 qos trust dscp
 priority-flow-control mode on {3,4}
 priority-flow-control willing
 lldp transmit dcbx-mode ieee
```

**Leaf-Spine Trunks (1/49-52)**:

```text

interface ethernet 1/49-52
 qos trust dscp
 priority-flow-control mode on {3,4}
```

**Host NIC (ConnectX-6/7)**:

```text

dcbtool sc ens3f0 app:3 e:roce_ipv4
dcbtool sc ens3f0 pfc e:3,4
mlnx_qos --pfc 3,4=1 --trust dcbx manual
```

**Quick Diagnostic Patterns**:

| Symptom         | Leaf PFC  | Host PFC  | Traffic Class | Fix                     |
| :-------------- | :-------- | :-------- | :------------ | :---------------------- |
| RCCL timeouts   | {3,4}     | {3}       | RoCE prio 4   | Host: `dcbtool pfc e:4` |
| Random drops    | {3}       | {3,4}     | RoCE prio 3   | Leaf: `pfc on {3,4}`    |
| Asymmetric perf | dcbx ieee | dcbx auto | All           | Both: `dcbx manual`     |

**Success Criteria**:

✅ Configuration uniform:
100% leaf ports: `pfc on {3,4}` + `dcbx ieee` ✓
100% GPU NICs: `dcbtool pfc e:3,4` ✓

✅ Traffic validation:
DSCP=46 RoCE → lossless E2E (PFC frames only) ✓
RCCL perf → <5% bus_bw variance across ranks ✓

**Key Takeaway**:
QoS drift kills AI training silently. One leaf with no pfc 4 drops half your RoCE traffic. Run Ansible --diff --check first, then --limit outliers. Test with DSCP-marked RoCE iperf3—any drops means QoS maps still misaligned. Golden config must be identical across 100% of ports/NICs.

---

### DCQCN Config

**Alert**: Inconsistent Data Center Quantized Congestion Notification (DCQCN) parameters across RoCEv2 devices (CNP generation thresholds, Alpha scaling, Beta damping, Reaction Point, or notification point mismatch between hosts and switches).

DCQCN parameter drift causes oscillatory congestion control where some NICs over-react to ECN marks (rate crash → TCP slow-start recovery) while others under-react (persistent queue buildup → PFC storms), killing AI training job stability.

**Why This Matters**:

Host A: RP=25μs (aggressive) → rate drops 50% on first ECN
Host B: RP=100μs (conservative) → fills queues → PFC deadlock

Result: RCCL all-reduce stragglers, 2-5x job completion variance

**Common Causes**:

- **Partial firmware update**: Some NICs on old DCQCN profile, others updated
- **Ansible inventory drift**: Different host groups get different config templates
- **Vendor mix**: NVIDIA/Mellanox NICs default to different Alpha/Beta than Intel/Broadcom ToR
- **Manual override**: Emergency tuning during one job not rolled back
- **Switch ECN threshold mismatch**: ToR marks ECN at 20% queue depth, NIC expects 50%

**Recommended Troubleshooting Workflow**:

1. **Fabric-wide DCQCN inventory (Critical baseline)**:

   ```bash
   # All GPU hosts - current DCQCN profile
   ansible gpu-nodes -m shell -a "
     echo '=== $(hostname) ===';
     cat /sys/class/net/ens3f0/queues/rx-0/rps_cpus;
     rdmaecm show config | grep -E 'RP|Alpha|Beta|NP';
     mlnx_qos -i mlx5_0 --dcqcn show 2>/dev/null || echo 'non-MLNX'
   " -o

   # Expected baseline (RoCEv2 AI standard):
   # RP=50us, NP=5us, Alpha=2, Beta=2, Kai=2, Kp_min=0, Kp_max=30
   ```

2. **Switch ECN marking thresholds**:

   ```bash
   # Leaf switches - ECN config must match host DCQCN expectations
   show queuing ecn profile
   # Expected: Mark at 30-50% queue depth for lossless prio 3,4
   # BAD: Switch marks at 10% → NIC over-reacts
   ```

3. **Validate reaction consistency under load**:

   ```bash
   # Deploy test workload across multiple racks
   ansible gpu-nodes -m shell -a "
     nccl-tests -b 1G -e bus_bw -g 1 -n 8 -f 2 --network=socket2
   " &

   # Monitor rate oscillation patterns
   watch -n0.1 "ansible gpu-nodes -m shell -a 'rdmaecm show rate' -o"
   # BAD: Some hosts drop → 10Gbps, others stay → 90Gbps
   ```

4. **Golden DCQCN profile deployment**:

   ```yaml

   # Ansible template for NVIDIA ConnectX-6/7 NICs
   - name: Standardize DCQCN across all GPU NICs
     copy:
       content: |
         mlnx_qos -i mlx5_0 --dcqcn set rpg_ai_rp_50us rpg_ai_np_5us \
           rpg_kp_max_30 rpg_kp_min_0 rpg_kai_2 rpg_ki_2 rpg_gd_20us
       dest: /tmp/dcqcn_std.sh
     register: dcqcn_config

   - name: Apply DCQCN standard
     shell: /tmp/dcqcn_std.sh
     become: yes

   ```

5. **End-to-end congestion validation**:

   ```bash
   # Multi-rack RoCEv2 stress test
   iperf3 -s --set-fec 0x3 -p 4791  # RoCEv2 server on spine anycast

   for rack in rack{42..44}; do
     ansible ${rack}-nodes -m shell -a "
       iperf3 -c 10.1.1.1 -u -b 0 -t 300 -P 4 --set-fec 0x3 -p 4791
     " &
   done

   # Monitor: Stable 95G+ on ALL hosts = DCQCN healthy
   ```

**Standard DCQCN Parameters (AI/ML Fabric)**:

| Parameter | Value | Purpose                                |
| :-------- | :---- | :------------------------------------- |
| RP        | 50μs  | Reaction Point (ECN→rate change delay) |
| NP        | 5μs   | Notification Point (queue→ECN delay)   |
| Alpha     | 2     | Rate increase scaling factor           |
| Beta      | 2     | Rate decrease scaling factor           |
| Kai       | 2     | Integral gain (steady-state)           |
| Kp_max    | 30    | Max proportional gain                  |
| GD        | 20μs  | Gain damping                           |

**Quick Diagnostic Patterns**:

**HEALTHY (all hosts identical)**:
RP=50us NP=5us Alpha=2 Beta=2 → Stable 95Gbps sustained

**BROKEN PATTERNS**:

- HostA: RP=25us → Rate crash on first ECN → 10Gbps
- HostB: RP=200us → Queue buildup → PFC storm → 0Gbps
- Switch: ECN@10% → Over-aggressive marking

**Success Criteria**:

✅ Uniform across 100% GPU NICs:
rdmaecm show config → Identical RP/NP/Alpha/Beta ✓

✅ Congestion response consistent:
Multi-rack iperf3 RoCE → <5% rate variance ✓
RCCL bus_bw stable across ranks ✓
No PFC storms during 200G microbursts ✓

**Key Takeaway**:
DCQCN drift = invisible job killer. One rack with RP=25μs starves the fabric while others flood spines. Deploy `mlnx_qos --dcqcn set rpg_ai_rp_50us` fabric-wide via Ansible. Test with multi-rack RoCE iperf3—variance >10% means DCQCN profiles still drift. Standard parameters eliminate 90% of RCCL instability.

---

### PFC Config

**Alert**: Priority Flow Control (PFC) enabled inconsistently across fabric ports or priorities (e.g., some leaf ports have PFC on 3,4 while others only have 3, or spine ports lack PFC entirely).

PFC asymmetry across the fabric creates head-of-line blocking where lossless traffic on one port pauses correctly, but lossy ports drop the same priority, causing silent RoCE packet loss and RCCL timeouts during AI training microbursts.

**Why This Matters**:

PFC=3 enabled → Lossless traffic class 3
PFC=4 disabled → Lossy traffic class 4 (drops under congestion)

Result: RoCEv2 traffic on prio 4 gets dropped → RCCL "connection reset"

**Common Causes**:

- **Partial Ansible playbook failure**: PFC config applied to half the leaf ports
- **Manual port overrides**: Emergency changes during troubleshooting not rolled back
- **Spine-leaf mismatch**: Leaves configured lossless, spines remain lossy (blocks end-to-end)
- **Priority mapping drift**: Some ports PFC on 3,4; others on 3,5 or 7
- **Port profile inconsistency**: Access vs trunk ports using different PFC maps

**Recommended Troubleshooting Workflow**:

1. **Fabric-wide PFC inventory (Critical first step)**:

   ```bash
   # All leaf switches - PFC status by port range
   for leaf in leaf-r{42..44}-; do
     ssh $leaf "show running-config | grep 'priority-flow-control' | wc -l"
     ssh $leaf "show interface pfc statistics ethernet 1/1/{1..48} | grep -c 'mode on'"
   done

   # Expected: ALL leaf ports 1/1/1-48 → PFC mode on {3,4}
   ```

2. **Per-port, per-priority PFC map validation**:

   ```bash
   # Detailed PFC config per port range
   show running-config | section interface ethernet 1/1/1-48
   # Look for:
   # ✓ interface ethernet 1/1/1-48
   #    priority-flow-control mode on {3,4}
   # ✗ interface ethernet 1/1/5
   #    priority-flow-control mode on {3}  # Missing prio 4!
   ```

3. **Validate buffer profile alignment (PFC requires headroom)**:

   ```bash
   # Check lossless queue buffer allocation
   show platform buffer profile ethernet 1/1/1
   # Expected for PFC=3,4:
   #   Queue 3: Alpha=3, RP=50us, headroom=2x lossy queues
   #   Queue 4: Alpha=3, RP=50us, headroom=2x lossy queues
   ```

4. **Spine-leaf end-to-end consistency**:

   ```bash
   # Spines MUST match leaf PFC config for E2E lossless
   ssh spine-r01 "show run | grep 'priority-flow-control'"
   # Expected: Same PFC {3,4} on ALL spine downlinks to leaves
   ```

5. **Force fabric-wide PFC standardization**:

   ```yaml

   # Ansible playbook (GOLDEN CONFIG)
   - name: Standardize PFC across fabric
     platform_cli:
       commands:
         - command: "configure"
         - command: "interface ethernet 1/1/1-48"
         - command: "priority-flow-control mode on {3,4}"
         - command: "priority-flow-control willing"
         - command: "write memory"
     hosts: leaf_switches

   ```

   ```bash
   # Verify
   ansible leaf_switches -m shell -a "show int status | grep PFC" --one-line

   ```

6. **PFC statistics baseline (Post-fix validation)**:

   ```bash
   # Clear counters, stress test, verify PFC behavior
   clear counters ethernet 1/1/1-48
   iperf3 -s --set-fec 0x3  # RoCE server

   # Generate congestion → expect PFC frames, NO drops
   for i in {1..8}; do iperf3 -c <server> -u -b0 -t60 -p4791 --set-fec 0x3 & done

   show interface pfc statistics ethernet 1/1/1-10
   # Expected: PFC_TX incrementing, DROPS=0
   ```

**Quick Diagnostic Matrix**:

| Port Count | PFC Prios | Status             | Fix            |
| :--------- | :-------- | :----------------- | :------------- |
| 48/48      | {3,4}     | ✅ Healthy         | None           |
| 24/48      | {3,4}     | ❌ Half-configured | Re-run Ansible |
| 48/48      | {3}       | ❌ Missing prio 4  | `pfc on {3,4}` |
| 0/48       | None      | ❌ All lossy       | Full playbook  |

**Success Criteria**:

✅ Fabric uniform:
ALL leaf ports: PFC mode on {3,4}, willing ✓
ALL spine downlinks: PFC mode on {3,4} ✓
Buffer profile: Lossless queues 2x headroom ✓

✅ Congestion test:
RoCE iperf3 → PFC frames incrementing ✓
Packet drops = 0 ✓
RCCL all-reduce → stable bus_bw ✓

**Key Takeaway**:
PFC must be identical across ALL fabric ports—no exceptions. Half-configured leaves create mysterious RoCE drops during training. `show run | grep pfc | wc -l` should return identical counts across every leaf switch. Standardize via Ansible, test with RoCE iperf3 congestion, never trust "link up" without PFC frame validation.

---

### Cross-Layer PFC

**Alert**: Host NIC expects Lossless PFC (Priority Flow Control) on traffic class 3/4 but switch port configured as Lossy, or vice versa. DCBX negotiation fails or shows partial agreement.

PFC mismatches create the worst failure mode in RoCE fabrics: hosts transmit expecting no drops while switches drop aggressively, causing silent packet loss, RCCL timeouts, and AI training job failures with "connection reset" errors.

**Why This Matters**:

Host NIC: PFC=3,4 ENABLED → "No drops expected, keep transmitting"
Switch Port: PFC=3,4 DISABLED → "Lossy, drop when congested"

Result: Host floods switch → tail drops → RoCE timeouts → job OOM/abort

**Common Causes**:

- **DCBX negotiation failure**: LLDP/DCBX exchange blocked or version mismatch (IEEE 802.1Qaz vs CEE)
- **Config drift**: Manual switch port changes or partial Ansible playbook failures
- **Willing bit mismatch**: Switch won't accept host-proposed PFC config
- **Priority mismatch**: Host enables PFC on 3/4, switch only on 5 or different mapping
- **Firmware incompatibility**: NIC firmware rejects switch-proposed lossless config

**Recommended Troubleshooting Workflow**:

1. **Verify DCBX negotiation state (Root cause 90% of cases)**:

   ```bash
   # Switch side (Arista/Cisco)
   show lldp neighbors interface ethernet 1/1/1 detail | grep -A20 DCBX
   show dcbx interface ethernet 1/1/1

   # Expected: DCBX=Enabled, Willing=Yes, PFC=3,4 Enabled
   # BAD: DCBX=Disabled OR Willing=No OR PFC bitmap mismatch
   ```

2. **Host NIC DCB status**:

   ```bash
   # Mellanox/NVIDIA ConnectX (Linux)
   dcbtool sc ens3f0 pfc e:3,4  # Expected: enabled
   dcbtool sc ens3f0 app:3 e:roce_ipv4  # RoCEv2 lossless mapping

   # DCBX state
   mlnx_qos -i mlx5_0 --dcb show
   # Expected: DCBX=Enabled, Local=Lossless prio 3,4
   ```

3. **LLDP/DCBX packet capture (When negotiation fails)**:

   ```bash
   # Switch SPAN for DCBX TLVs
   monitor session 1 source int eth1/1/1 both
   monitor session 1 dest int eth1/48/1
   tcpdump -i eth1/48/1 -nnvv -e ether[14:4]==0x0180c200 ether dst 01:80:c2:00:00:0e

   # Look for: DCBX TLVs with PFC Willing bit, ETS/PFC priority maps
   ```

4. **Force PFC config alignment**:

   ```bash
   # Switch: Enable PFC on correct priorities (RoCE standard: 3,4)
   interface ethernet 1/1/1-48
    priority-flow-control mode on {3,4}
    priority-flow-control willing
    lldp transmit dcbx-mode ieee

   # Host NIC: Match switch exactly
   mlnx_qos -i mlx5_0 --pfc 3,4=1 --trust dcbx manual

   ```

5. **Validate end-to-end lossless**:

   ```bash
   # iperf3 RoCE test with congestion simulation
   iperf3 -s --set-fec 0x3 -p 4791  # RoCEv2 UDP port

   # Multiple clients → verify no drops, PFC frames only
   iperf3 -c <server> -u -b 0 -t 300 -P 8 --set-fec 0x3

   ```

6. **PFC watchdog timeout (Prevents deadlock)**:

   ```bash
   # Switch: PFC Watchdog detects stuck lossless queues
   pfc watchdog timeout 10  # 10s → port flap
   pfc watchdog action errdisable

   # Host NIC
   mlnx_qos -i mlx5_0 --pfc_watchdog timeout 10 action warn

   ```

**Quick Diagnostic Table**:

| Symptom           | Switch PFC | Host PFC | Fix Priority               |
| :---------------- | :--------- | :------- | :------------------------- |
| No drops expected | Lossy      | Lossless | SWITCH: pfc on {3,4}       |
| Unexpected drops  | Lossless   | Lossy    | HOST: dcbtool pfc e:3,4    |
| DCBX Disabled     | N/A        | N/A      | Enable LLDP/DCBX both ends |
| Willing=No        | Lossless   | Lossless | Switch: dcbx willing       |

**Success Criteria**:

✅ DCBX negotiation complete:
Switch: `show dcbx` → PFC=3,4 enabled, Willing=Yes ✓
Host: `dcbtool sc` → PFC e:3,4, DCBX=Enabled ✓

✅ No drops under congestion:
iperf3 RoCE → 0% packet loss, PFC frames OK ✓
RCCL test → bus_bw stable, no timeouts ✓

**Key Takeaway**:
PFC mismatch = silent RoCE killer. Host "thinks" lossless, switch drops → RCCL timeouts. Check `dcbx willing` first on switch ports—if disabled, no amount of host tuning works. Standardize on PFC priorities 3,4 fabric-wide via Ansible. Test with iperf3 RoCE before declaring fixed.

---

### MTU Mismatch

**Alert**: Jumbo frame size mismatch detected across fabric (typical: hosts 9216, leaf switches 9234, spines 9198, or NICs 9000), causing silent frame drops on large RCCL transfers.

MTU mismatches kill AI/ML training throughput—RCCL all-reduce sends 1GB+ frames that fragment or drop at the smallest MTU in path, creating 50-90% bus_bw penalty and "connection reset by peer" errors.

**Why This Matters**:

RCCL sends 64K frame → Path MTU=9000 → Fragments to 9K → Reassembly timeout
Result: RoCE timeouts → Job stragglers → Hours of training lost

**Common Causes**:

- **Default OS vs switch mismatch**: Ubuntu 9000, RHEL 9216, Arista 9234, Cisco 9198
- **VXLAN/VRF overhead**: Leaf-spine encapsulation needs 50-150 byte headroom
- **NIC driver defaults**: ConnectX-6/7 or Pollara defaults 4096 until explicitly set
- **Config drift**: Manual MTU changes during troubleshooting not rolled back
- **Bond/LACP overhead**: Some LACP implementations add 4-8 bytes encapsulation

**Recommended Troubleshooting Workflow**:

1. **End-to-end path MTU discovery (Critical first step)**:

   ```bash
   # Test maximum safe MTU between rack42 hosts (don't fragment)
   for size in 9000 9050 9100 9150 9216 9234; do
     ping -c3 -s $((size-28)) -M do -i 0.2 10.42.10.22
   done | grep "bytes from"
   # First failure = path MTU. Typical result: 8972 = 9000 MTU
   ```

2. **Fabric-wide MTU inventory**:

   ```bash
   # Hosts (NIC level)
   ansible gpu-nodes -m shell -a "
     for i in ens3f0 ens3f1 bond0; do
       ip link show $i | grep mtu || echo '$i: UNKNOWN';
     done
   " --one-line | sort | uniq -c

   # Leaf switches
   ansible leaf_switches -m shell -a "
     show int status | grep -E 'eth1/1/[1-9]' | grep -o 'MTU [0-9]*' | sort | uniq -c
   " --one-line

   # Spines
   ansible spine_switches -m shell -a "show int status | grep MTU | sort | uniq -c"

   ```

3. **Pinpoint mismatch bottleneck**:

   ```bash
   # Most restrictive device = problem
   Expected AI fabric: **9216 END-TO-END** (9000 safe payload)
   - Host NICs: 9216
   - Host bonds: 9216
   - Leaf host ports: 9216
   - Leaf-spine trunks: 9216 (+50B VXLAN headroom)
   - Spine ports: 9216

   # Common offenders:
   ssh rack42-host01 "ip link show ens3f0"  # 4096? → Fix NIC
   ssh leaf-r42-1 "show int eth1/1/1"       # 9000? → Fix switch

   ```

4. **Standardize to 9216 fabric-wide (Golden config)**:

   ```bash
   # Hosts (Netplan/Permanent)
   ansible gpu-nodes -m shell -a "
     ip link set ens3f0:0 ens3f1:0 bond0 mtu 9216 up;
     echo 'network: { bonds: { bond0: { mtu: 9216 } } }' | sudo tee -a /etc/netplan/01-fabric.yaml;
     sudo netplan apply
   " -b

   # Leaf switches
   ansible leaf_switches -m shell -a "
     conf t;
     int eth1/1/1-52; mtu 9216; exit;
     write mem
   "

   # Verify convergence
   ansible all -m shell -a "ip link show | grep mtu | grep 9216" --one-line

   ```

5. **Production validation (RCCL scale test)**:

   ```bash
   # Verify large frame success
   ping -c3 -s 9000 -M do 10.42.10.22  # 9000B payload = 9216 frame

   # RCCL large message test (1GB transfers)
   mpirun -np 16 nccl-tests perf -b 1G -e bus_bw -f 2 -g 1
   # Expected: >95Gbps sustained (vs 40-60Gbps with MTU mismatch)
   ```

**MTU Standardization Matrix**:

| Device       | Recommended      | Safe Payload | Notes                        |
| :----------- | :--------------- | :----------- | :--------------------------- |
| Host NIC     | 9216             | 9000B        | ConnectX-6/7/Pollara default |
| Host Bond    | 9216             | 9000B        | LACP overhead safe           |
| Leaf Ports   | 9216             | 9000B        | Host + spine trunk           |
| Spine Trunks | 9216             | 9000B        | +50B VXLAN safe              |
| **AVOID**    | 9000, 9198, 4096 |              | Fragmentation risk           |

**Success Criteria**:

✅ Uniform fabric:

- 100% devices: MTU=9216
- ping -s 9000 -M do → 0% loss E2E

✅ RCCL performance:

- Large message perf → >95Gbps sustained
- No "connection reset" errors
- Job completion variance <5%

**Key Takeaway**:
MTU mismatch = silent RCCL killer. 9216 vs 9000 drops 64K frames during all-reduce. Run `ping -s 9000 -M do` first—any failure = immediate standardization required. Deploy 9216 fabric-wide via Ansible. Validate with RCCL 1GB perf test. Never trust "link up" with MTU drift.

---

## System Health Sections

---

### IP Configuration

**Alert**: Invalid IP/Subnet assignment, BDF mismatch, or RDMA interface misconfiguration on host NICs (e.g., rack42 host01 shows ens3f0: 10.37.15.22/24 instead of expected 10.42.10.21/24, wrong gateway, or mlx5 VF bound to vfio-pci instead of mlx5_core).

IP/BDF misconfigurations break rail-local L3 reachability and RDMA fabric connectivity, causing RCCL "no route to host", RDMA timeouts, and complete training job failure across affected racks.

**Why This Matters**:

Rack42 design: ens3f0 → 10.42.10.21/24 → gw 10.42.1.1 (1 hop)
Broken: ens3f0 → 10.37.15.22/24 → gw 10.37.1.1 (3 hops via spines)

Result: RCCL ring-allreduce → MPI fallback → 70% bus_bw loss

**Common Causes**:

- **Netplan subnet drift**: Wrong rack prefix (10.37 vs 10.42) or gateway
- **DHCP serving wrong pools**: Rack42 hosts get rack37 leases
- **SR-IOV VF unbound**: VFs stuck on vfio-pci, not mlx5_core → no RDMA
- **Bond misconfig**: bond0 serves wrong rail's subnet
- **Post-rack-move failure**: Host relocated but netplan unchanged

**Recommended Troubleshooting Workflow**:

1. **Rack-subnet alignment check (Immediate diagnosis)**:

   ```bash
   # Validate IP follows rack_id.XXX.XXX pattern
   ansible gpu-nodes -m shell -a "
     rack_id=\$(hostname -s | grep -o 'r[0-9]*' | sed 's/r//');
     ip3rd_octet=\$(ip -4 addr show ens3f0 | grep 'inet ' | awk '{print \$2}' | cut -d. -f3);
     echo \"\$(hostname): rack=\$rack_id ip3rd=\$ip3rd_octet\";
     ip route | grep default
   " --one-line | tee ip_audit.txt

   ```

   - **Expected**: rack=42 ip3rd=42 ✓
   - **CRITICAL**: rack=42 ip3rd=37 → Wrong subnet!

2. **Gateway reachability validation (1 hop only)**:

   ```bash
   # Rack-local gateway MUST be 1 hop (no spine routing)
   ansible rack42-nodes -m shell -a "
     gw=\$(ip route | grep default | awk '{print \$3}' | head -1);
     hops=\$(traceroute -n -m1 \$gw 2>/dev/null | tail -1 | grep -o '[0-9]* hop' | head -1);
     echo \"\$(hostname): gw=\$gw \$hops\"
   " --one-line | grep -v "1 hop"

   ```

   - **FAIL**: Anything >1 hop = wrong rail gateway

3. **BDF/RDMA binding verification**:

   ```bash
   # SR-IOV VFs must bind mlx5_core (not vfio-pci)
   ansible gpu-nodes -m shell -a "
     echo '=== \$(hostname) ===';
     lspci -nnk -d 15b3: | grep -A3 mlx5 | grep 'Kernel driver';
     ibv_devices | grep mlx5; ibv_devinfo | grep mlx5_0 | grep state
   " --one-line

   ```

   - **Expected**: mlx5_core ✓ PORT_ACTIVE
   - **BAD**: vfio-pci → No RDMA

4. **Netplan correction (Static IP fix via template)**:

   ```yaml

   # Golden /etc/netplan/01-rack42.yaml
   network:
     version: 2
     renderer: networkd
     ethernets:
       ens3f0:
         dhcp4: false
         mtu: 9216
     bonds:
       bond0:
         interfaces: [ens3f0, ens3f1]
         parameters:
           mode: 802.3ad
           lacp-rate: fast
           mii-mon: 100ms
         dhcp4: false
         addresses: [10.42.10.21/24]
         gateway4: 10.42.1.1
         nameservers:
           addresses: [10.42.1.1]

   ```

   ```bash
   # Deploy + validate
   sudo netplan generate  # Syntax check
   sudo netplan try       # 120s auto-rollback
   sudo netplan apply     # Permanent

   ip addr show bond0 | grep 10.42.10.21
   ping -c3 10.42.1.1    # 1 hop only

   ```

5. **SR-IOV BDF repair (RDMA DOWN)**:

   ```bash
   # Unbind VFs from vfio-pci
   echo "0000:0f:00.1" > /sys/bus/pci/drivers/vfio-pci/unbind
   echo "15b3 1018" > /sys/bus/pci/drivers/mlx5_core/new_id  # VF device ID

   # Verify RDMA restored
   ibv_devinfo | grep mlx5_0 | grep "state: PORT_ACTIVE"
   ibv_rc_pingpong -d mlx5_0 rack42-host02  # Test connectivity

   ```

6. **RCCL fabric validation**:

   ```bash
   # Ring connectivity test
   mpirun -np 8 -hostfile rack42-hosts nccl-tests perf -b 64K -e bus_bw -f 2

   ```

   - **Expected**: >95Gbps, 0 timeouts

**Diagnostic Decision Tree**:

```text

ip addr ens3f0 → 10.37.X.X? ─→ Wrong rack subnet → Fix Netplan
       ↓
ping gw → >1 hop? ───────→ Wrong rail gateway → Fix cabling+IP
       ↓
ibv_devinfo → DOWN? ──────→ VF unbound → Rebind mlx5_core
       ↓
nccl-tests → Timeouts? ───→ RDMA broken → Full stack retest
```

**Success Criteria**:

✅ **Rail-perfect IPs**:

- rack42-host01: 10.42.10.21/24 → gw 10.42.1.1 (1 hop) ✓
- 100% hosts match rack_id.XXX.XXX pattern ✓

✅ **RDMA fabric**:

- mlx5_0: 8 VFs mlx5_core → PORT_ACTIVE ✓
- ibv_rc_pingpong → 8M iters <1μs ✓

✅ **RCCL scale**:

- 128-rank all-reduce → Stable bus_bw ✓

**Key Takeaway**:
Wrong IP kills RCCL rings instantly. Rack42 MUST be 10.42.X.X → 10.42.1.1 gateway (1 hop verified). `netplan try` before `apply`. SR-IOV VFs on `vfio-pci` = no RDMA. Validate with `ibv_rc_pingpong` first, RCCL perf second. One wrong subnet = entire rack offline.

---

### Leaf-Host IP Pattern

**Alert**: Host IP address does not match the Rack/Leaf subnet pattern (e.g., Host in Rack 5 has IP from Rack 3's subnet: 10.5.10.50/24 when it should be 10.3.10.50/24).

#### Why This Matters

In rail-optimized AI/ML fabrics, each rack/leaf switch serves a dedicated /24 subnet for optimal ECMP hashing, local ARP resolution, and failure domain isolation. Misaligned IPs cause:

- **Hash polarization**: Flows from one rack hash to wrong leaf spines, creating hotspots
- **ARP flooding**: Cross-rack ARP requests overwhelm switches
- **Training stragglers**: All-reduce operations wait for misaligned nodes
- **Failure to converge**: BGP anycast gateways don't match local leaf-to-host L3 paths

### Validation Methods

#### Method 1: Subnet-to-Rack Mapping Table

```text

Expected Pattern: 10.<rack_id>.X.Y/24 where:

- rack_id = 1-255 (Rack 1 = 10.1.X.Y, Rack 42 = 10.42.X.Y)
- Leaf switch hostname contains rack_id (leaf-r42-1, leaf-r42-2)
- Gateway IPs: .1 (primary), .2 (secondary/VLT peer)
```

#### Quick Audit Commands

```bash
# On fabric_analyzer host - generate rack:IP mapping
ansible all -m shell -a "ip -4 addr show dev ens3f0 | grep 'inet ' | awk '{print \$2}'" \
  --one-line | sort > host_ips.txt

# Cross-reference with rack mapping spreadsheet
python3 validate_ip_alignment.py --expected-rack-subnets rack_mapping.csv
```

#### Method 2: Leaf ARP Table Validation

```bash
# On each leaf switch
show ip arp | grep -E "10\.[1-9]" | awk '{print $2" "$1}' | \
  sort -k2 -V | uniq -c | awk '$1>1 {print "DUPE:",$0}'

# Expected: Each /24 subnet appears only on its designated leaf pair
```

#### Method 3: End-to-End Ping + Traceroute

```bash
# From host, verify local leaf is gateway (1 hop)
ping -c3 -I ens3f0 10.<rack_id>.1.1  # Primary leaf gateway
traceroute -n -m1 10.<rack_id>.1.1   # Should show 1 hop to gateway

# Cross-rack ping should route through spines (3-5 hops)
ping -c3 10.<other_rack>.1.1         # Should NOT be 1 hop
```

#### Common Causes

- **Wiring cross-connect**: Host in Rack 5 cabled to Rack 3 leaf switches
- **Netplan/DHCP misconfig**: Static IPs or DHCP pools assigned wrong rack prefixes
- **Rack relocation**: Server moved between racks but IP unchanged
- **Automation failure**: Ansible inventory rack_id drifted from physical location
- **Multi-homed confusion**: Bond0 split across leaf pairs from different racks

#### Comprehensive Troubleshooting Workflow

**1. Map Current State (5 minutes)**:

```bash
# Generate current host->rack mapping
ansible hosts -m shell -a "
  echo \$(hostname -s).$(ip -4 addr show ens3f0 | grep inet | awk '{print \$2}' | cut -d/ -f1)
" --one-line | tee host_rack_mapping.txt

# Extract leaf neighbor per host
ansible hosts -m shell -a "
  cat /sys/class/net/ens3f0/device/uevent | grep HOSTNAME || echo 'no-lldp'
" --one-line | tee host_leaf_mapping.txt
```

**2. Validate Against Design (3 minutes)**:

```text

Expected: hostname=r42n01 → IP=10.42.X.Y → leaf=r42-
Mismatch examples:
❌ r42n01 → 10.37.15.22 → leaf-r37-1  (Wrong rack wiring)
❌ r42n01 → 10.42.15.22 → leaf-r41-2  (Wrong leaf for rack)
✅ r42n01 → 10.42.15.22 → leaf-r42-1  (Correct alignment)
```

**3. Physical Wiring Audit (15-30 minutes)**:

```text

For each mismatch:

1. Trace ens3f0 cables from host → verify leaf rack labeling
2. Check leaf port → rack/host labeling on patch panels
3. Document: Host Rack # → Leaf Rack # → Correct? Y/N
```

**4. IP Assignment Correction (Immediate)**:

**Option A: Static Netplan Fix (Recommended for AI clusters)**:

```text

# /etc/netplan/01-fabric.yaml - WRONG

addresses: [10.37.15.22/24]  # Wrong rack prefix!
gateway4: 10.37.1.1

# CORRECT for rack 42

addresses: [10.42.15.22/24]
gateway4: 10.42.1.1
nameservers:
  addresses: [10.42.1.1, 10.42.1.2]
```

```bash
sudo netplan apply
```

**Option B: DHCP Pool Fix**:

```bash
# On DHCP server - ensure rack-specific pools
pool rack42-pool {
  range 10.42.10.10 10.42.15.254;
  option routers 10.42.1.1,10.42.1.2;
  option subnet-mask 255.255.255.0;
}
```

**Automated Validation Script (Deploy once fixed)**:

```python
# validate_ip_alignment.py - run daily from fabric_analyzer
#!/usr/bin/env python3
import subprocess, re

rack_map = {
    'r42': '10.42.0.0/16', 'r37': '10.37.0.0/16', # etc
}

def check_host_alignment(host):
    ip = subprocess.check_output(['ansible', host, '-m', 'shell',
                                '-a', 'ip addr show ens3f0 | grep inet'])
    leaf = subprocess.check_output(['ansible', host, '-m', 'shell',
                                 '-a', 'lldpcli show neighbors | head -1'])
    # Validate rack_id matches IP prefix and leaf hostname
    return validate(rack_map, ip, leaf)

# Alert on mismatches
```

**Prevent Recurrence** (Ansible Inventory Best Practice):

```text
# inventory/rack42.yml

all:
  children:
    rack42:
      hosts:
        r42n01:
          ansible_host: 10.42.10.21
          rack_id: 42
        r42n02:
          ansible_host: 10.42.10.22
          rack_id: 42

# Playbook auto-generates correct netplan from inventory

- name: Deploy rack-correct IPs
  template:
    src: netplan-rack.yaml.j2
    dest: /etc/netplan/01-fabric.yaml
  vars:
    host_ip: "{{ ansible_default_ipv4.address }}"
    rack_gw: "10.{{ ansible_facts.rack_id }}.1.1"
```

**Validation Success Criteria**:

```text

✅ ALL hosts pass:
  Host rack_id == IP 3rd octet == Leaf hostname rack_id
  Gateway reachable in 1 hop (local leaf)
  Cross-rack traffic routes through spines (3-5 hops)

✅ Fabric healthy when:
  noip_misalign: 0/128 hosts
  local_arp_hits: 99%+ (no cross-rack ARP storms)
```

**Key Takeaway**:

IP alignment is the foundation of rail-optimized fabrics. A single rack's IP misalignment creates fabric-wide ECMP imbalance and training stragglers. Always validate: Host Location → Leaf Location → IP Subnet → Gateway. Fix wiring first, then IP assignments. Deploy automation to catch drift before it impacts production jobs.

---

### Host Redundancy (Bonding)

**Alert**: Bond has fewer than 2 slaves or mode is not `802.3ad` (LACP) where LACP is expected.

Host link redundancy relies on LAG/bonding to tolerate individual link or transceiver failures without impacting service. A degraded bond reduces resilience and can also distort load balancing across the remaining links.

**Common Causes**:

- **Cable or link failure**: One member link is down due to physical issues, causing the bond to operate on a single active leg.
- **Switch port-channel misconfiguration**: Switch ports not configured as LACP members, incorrect LAG ID, or inconsistent hashing policies.
- **Host-side bonding misconfiguration**: Bond mode set to an active–backup or balance mode instead of `802.3ad`, or incorrect LACP parameters.

**Troubleshooting**:

1. **Check member interface status on the host**:
   - Use `ip link show` or equivalent to verify that all expected slave interfaces are `UP`.
   - Confirm that the bond interface itself is up and passing traffic.

2. **Inspect LACP state**:
   - On Linux, examine `/proc/net/bonding/bond0` (or appropriate bond name) to verify that each slave is in the correct aggregator and in `ACTIVE` state.
   - Look for consistent “Aggregator ID” values; if one leg is in a different aggregator or shows `standby`, the switch side may be misconfigured.

3. **Validate switch-side port-channel configuration**:
   - Confirm that all member ports are in the same port-channel, using LACP where required, and that they are not err-disabled.
   - Ensure hashing algorithms and VLAN/tenant configurations are consistent across all members.

4. **End-to-end functional test**:
   - Pass traffic over the bond and manually disable one leg at a time to confirm that failover is lossless or within acceptable convergence bounds.
   - If failover results in noticeable disruption, investigate both host and switch logs for LACP and link events.

---

### Buffer Exhaustion

**Alert**: Hardware queue drops (TX_DROP, RX_DROP), shared buffer pool exhaustion (>90% utilization), or tail drops observed during load testing or production RCCL all-reduce traffic.

Buffer exhaustion silently destroys sustained throughput during AI/ML microbursts (10-100μs spikes at 200Gbps+), where GPU collectives overwhelm leaf spine uplinks before ECMP can balance load across the fabric.

**Common Causes**:

- **Microburst traffic**: RCCL Ring/BTree all-reduce creates 50-200Gbps spikes on 400G leaf-spine links, exhausting per-port VOQ headroom.
- **VOQ imbalance**: Destination-based Virtual Output Queue starvation when RCCL flows hash to same spine/uplink queue (poor 5-tuple entropy).
- **ASIC shared pool exhaustion**: Dynamic buffers consumed by PFC pause recovery or multicast replication, never freed.
- **Buffer profile misconfig**: Lossless RoCE queues (PFC=3,4) allocated insufficient headroom vs. bursty best-effort traffic.
- **UEC Superiority**: Unlike RoCE, UEC/UET packet spraying minimizes per-queue pressure, significantly reducing the likelihood of systemic buffer exhaustion.

**Recommended Troubleshooting Workflow**:

1. **Pinpoint drop location and magnitude**:

   ```bash
   # Leaf switches - per-port, per-queue drops
   show queuing interface ethernet 1/1/* drop-statistics

   # Focus on PFC-enabled queues (3,4) during RCCL load
   # CRITICAL: TX_DROP incrementing + TX_QLEN >0 = active tail drops
   # Global shared pool status
   show platform buffer usage
   # ALERT: SharedPool>90% OR DynamicPool>80% = systemic exhaustion
   ```

2. **Queue depth heatmap by priority/port**:

   ```bash
   # Queue occupancy trends
   show queuing class-map interface ethernet 1/1/1-48

   # Broadcom ASIC specific (Tomahawk/Trident)
   show cgnv3 queue-stats ethernet 1/1/*

   # Expected healthy: Lossless queues <50% sustained depth
   # CRITICAL: PFC queues >80% + drops = HOL blocking
   ```

3. **Capture microburst patterns (AI workload smoking gun)**:

   ```bash
   # SPAN leaf spine uplinks during RCCL test
   monitor session 1 source interface ethernet 1/49-56 both direction both
   monitor session 1 destination interface ethernet 1/64/1

   # Generate RCCL microbursts
   mpirun -np 64 nccl-tests perf -b 1G -e bus_bw -f 2

   # Analyzer shows: 10μs bursts >400Gbps line rate → buffer exhaustion confirmed
   ```

4. **Correlate with RCCL topology/traffic patterns**:

   ```bash
   # Host-side RCCL ring/tree patterns
   nvidia-smi topo -m  # GPU topology
   NCCL_DEBUG=INFO mpirun -np 8 nccl-tests topology

   # Cross-reference: RCCL rings → same spine hash → VOQ exhaustion
   ```

5. **Immediate mitigation (Stop the bleeding)**:

   ```bash
   # Increase lossless queue headroom (Alpha scaling)
   configure
   qos lossless-profile ai-training-microburst
    queue 3 alpha 5 rp-percent 40
    queue 4 alpha 5 rp-percent 40
   interface ethernet 1/1/1-48
    qos lossless-profile ai-training-microburst

   # Enable PFC watchdog (prevents deadlock)
   priority-flow-control watchdog timeout 15 action errdisable

   ```

6. **Root cause elimination**:

   **PATHWAY 1: Hash polarization (60% cases)**:
   - Fix ECMP symmetry (see BGP section)
   - Validate RCCL 5-tuple entropy

   **PATHWAY 2: Insufficient headroom (30% cases)**:
   - Alpha=5 lossless queues
   - Shared pool monitoring/alerting

   **PATHWAY 3: ASIC bug (10% cases)**:
   - Check release notes: "buffer leak" "PFC recovery"
   - Upgrade to validated firmware

**Buffer Health Matrix**:

| Symptom    | Shared Pool | Lossless Q Depth | Action                 |
| :--------- | :---------- | :--------------- | :--------------------- |
| Drops      | <70%        | <50%             | RCCL hash polarization |
| PFC storms | >90%        | >80%             | ALPHA=5 + WATCHDOG     |
| No drops   | >95%        | >90%             | FIRMWARE UPGRADE       |

**Success Criteria**:

✅ Buffers healthy:

- SharedPool <70% sustained ✓
- Lossless queues <50% depth ✓
- 0 TX_DROP during RCCL load ✓

✅ RCCL scale validated:

- 128-GPU all-reduce → Stable 95Gbps+ ✓
- No PFC storms during 200G microbursts ✓

**Key Takeaway**:
AI microbursts eat buffers alive. RCCL Ring all-reduce creates 400G+ 10μs spikes that shallow buffers can't absorb. RoCE requires perfect alpha tuning and PFC Watchdogs to survive these spikes. UEC/UET fabrics are significantly more resilient to buffer exhaustion via hardware-level packet spraying. SPAN spine uplinks during RCCL test first—line-rate bursts confirm diagnosis. Fix ECMP before buffer tuning. RCCL perf validates true buffer health.

---

## Security Validation

---

### MAC Flapping

**Alert**: MAC address instability detected (>5 moves/minute), %SW_MATM-MACFLAP_NOTIF logs, or port-security violations across LACP bond members.

MAC flapping destroys L2 forwarding stability by forcing constant MAC table thrashing, causing temporary blackholing (5-30s), CAM exhaustion, and CPU spikes during relearning—critical during RCCL traffic when host MACs must remain stable on specific leaf ports.

**Why This Matters**:

Host MAC aa:bb:cc:dd:ee:ff flaps between:
Eth1/1/1 → Eth1/1/2 (LACP bond members)

Switch floods unknown unicast → ARP storms → RCCL timeouts → Job restart

**Common Causes**:

- **LACP bond instability (70%)**: One bond member silently flapping (FEC/symbol errors) while LACP holds aggregate up, MAC flips between ports.
- **Physical layer marginality**: 400G optics with intermittent FEC uncorrectables (<high-SER threshold) causing micro-interrupts.
- **Spanning Tree loops**: Mis-cabled redundant paths between leaf switches or within rack creating broadcast storms.
- **Duplicate MACs**: SR-IOV VF migration, vNIC cloning, or config error assigning same MAC to multiple hosts.
- **Silent port flaps**: Admin state changes, errdisable recovery, or power glitches moving MAC between ports.

**Recommended Troubleshooting Workflow**:

1. **Pinpoint flapping MACs and ports (Immediate diagnosis)**:

   ```bash
   # Identify active flaps
   show mac address-table dynamic count | watch -n1
   show logging | grep -i "mac.*move\|flap\|duplicate" | tail -20

   # Detailed flapping stats (Arista/Cisco Nexus)
   show macmove summary
   show system internal l2fm event-history mac-move

   # Cisco specific: MAC move notification with ports
   # %SW_MATM-4-MACFLAP_NOTIF: Host aa:bb:cc:dd:ee:ff in vlan 42 is flapping between port Eth1/1/1 and Eth1/1/2
   ```

2. **Map flapping MAC to physical endpoints**:

   ```bash
   # Find which host owns the MAC
   ansible gpu-nodes -m shell -a "ip link | grep -B1 aa:bb:cc:dd:ee:ff" --one-line

   # Current port learning
   show mac address-table address aa:bb:cc:dd:ee:ff dynamic

   # Both flapping ports (check LACP membership)
   show port-channel summary | grep -E "1/1/1|1/1/2"

   ```

3. **LACP bond health check (Most common cause)**:

   ```bash
   # Host side
   ssh rack42-host01 "cat /proc/net/bonding/bond0"
   # Look for: MII Status: one link up/down, Aggregator ID mismatch
   # Switch side
   show port-channel 42 detail | grep LACP
   # Expected: All members Active, same Actor/Partner System ID
   # BAD: Rx/Tx timeouts, one member Collecting:No
   ```

4. **Physical layer correlation (Silent FEC killer)**:

   ```bash
   # FEC/symbol errors on flapping ports
   show interfaces ethernet 1/1/1 counters errors | grep -E "FEC|CRC|symbol"
   show interfaces ethernet 1/1/1 transceiver detail | grep RxPower

   ```

   **CRITICAL**: FEC uncorrectable >10 → Clean optics IMMEDIATELY

5. **Loop detection (STP blocks)**:

   ```bash
   # Spanning Tree inconsistencies
   show spanning-tree inconsistentports
   show spanning-tree detail | grep -i "blocked\|loop"

   # Broadcast storm indicators
   show interface ethernet 1/1/1 counters | grep -E "broadcast|multicast"

   ```

6. **Immediate stabilization**:

   ```bash
   # Isolate flapping ports
   interface range ethernet 1/1/1-2
    shutdown  # 30s both ends

   # Fix root cause (clean optics, fix LACP, remove loop)
   # Errdisable recovery (prevents recurrence)
   errdisable recovery cause mac-flap
   errdisable recovery interval 60

   ```

7. **Production validation**:

   ```bash
   # Monitor resolution
   watch -n5 "show mac address-table dynamic count | grep Flapping"

   # RCCL stability test
   mpirun -np 8 nccl-tests perf -b 1G -t 300  # 5min sustained

   ```

**MAC Flap Root Cause Matrix**:

| Flapping Ports       | MAC Owner      | Root Cause        | Fix          |
| :------------------- | :------------- | :---------------- | :----------- |
| LACP bond members    | Single host    | FEC/symbol errors | Clean optics |
| Same rack leaf ports | Multiple hosts | STP loop          | Cable audit  |
| Cross-rack ports     | Single MAC     | Duplicate MAC     | SR-IOV fix   |
| Random ports         | Broadcast      | Loop storm        | STP blocks   |

**Success Criteria**:

✅ Forwarding stable:

- `show macmove summary` → 0 flaps ✓
- No `%SW_MATM-MACFLAP_NOTIF` logs ✓

✅ LACP healthy:

- All bond members Active/Collecting ✓
- Stable MAC learning per host ✓

✅ RCCL validated:

- 64-rank sustained perf → No timeouts ✓

**Key Takeaway**:
MAC flapping = LACP instability 80% of time. `show port-channel detail` first—one member down = MAC flip. Clean FEC-bad optics before STP chasing. Enable `errdisable recovery mac-flap`. Validate with 5min RCCL perf test. Stable MAC table = healthy fabric.

---

## Performance Validation

---

### Congestion Signals

**Alert**: ECN-marked packets (>1% of RoCE traffic), sustained queue depths >50% on lossless priorities, or CNP (Congestion Notification Packet) storms detected.

Early congestion signals predict buffer exhaustion → PFC deadlock cascades that halt RCCL all-reduce operations across racks, causing AI training jobs to timeout or OOM during peak microburst phases.

**Why This Matters**:

- **RoCE (ECN mark)** → **DCQCN rate reduction** → **Healthy backpressure**:
- **RoCE (No ECN + growing queues)** → **Tail drops** → **RoCE timeouts** → **Job failure**:
- **UEC (Packet Spraying)** → **Multi-path distribution** → **Inherent Resilience**:

RoCE depends on ECN to prevent the "cliff" where 1ms queue buildup → full PFC storm. UEC avoids this cliff by spraying packets across all available paths, preventing single-path hotspots.

**Common Causes**:

- **Leaf-spine hotspot**: Rack-local RCCL traffic saturates one leaf's spine uplinks before ECMP balances across fabric.
- **Elephant flows**: Single RCCL rank-pair sustains >15% link utilization, starving micro-flows (RPC, heartbeats).
- **ECMP hash polarization**: Poor 5-tuple entropy sends 8 GPU flows from same rack to identical spine path.
- **DCQCN reaction point mismatch**: RP=25μs over-reacts vs RP=200μs under-reacts → oscillatory chaos.

**Recommended Troubleshooting Workflow**:

1. **Quantify congestion scope (Immediate severity check)**:

   ```bash
   # ECN marks by class/port (early warning)
   show queuing ecn statistics interface ethernet 1/1/1-48

   # PFC frame rates (imminent danger)
   show interface pfc statistics ethernet 1/1/1-48 | grep -E "prio[3-4]"

   # Queue depth trends (active congestion)
   show queuing interface ethernet 1/1/* q-depth | grep -v 0 | grep -E "3|4"

   ```

   **CRITICAL THRESHOLDS**: ECN>1%, Queue>50%, PFC_TX>1000/5min = Active intervention required.

2. **Hunt elephant flows (>10% link utilization)**:

   ```bash
   # Hardware flow telemetry
   show flowspec active elephant
   show sflow top-talkers

   # Quick-and-dirty spine utilization scan
   for spine in spine-r{01..08}-; do
     ssh $spine "show int eth1/1/* | grep utilization | grep -v 0%"
    done | sort -nr

   ```

   **Expected**: No single flow >15% spine capacity sustained.

3. **ECMP hash polarization test (RCCL smoking gun)**:

   ```bash
   # Identical 5-tuple from multiple rack42 hosts
   for host in rack42-{01..08}; do
     ssh $host "iperf3 -c 10.1.1.1 -t3 -P1 --bind-src-port 5001 -i1" &
   done

   # Check spine path distribution
   ssh leaf-r42-1 "show ip route 10.1.1.1 | grep via | wc -l"

   ```

   - **Expected**: 8 spines evenly utilized
   - **BAD**: Same 2-3 spines → Polarization confirmed

4. **DCQCN reaction validation**:

   ```bash
   # Host NIC congestion response consistency
   ansible gpu-nodes -m shell -a "
     rdmaecm show config | grep -E 'RP|Alpha|Beta';
     cat /sys/class/infiniband/mlx5_0/ports/1/cm_id_stats/cnp_received
   " --one-line

   ```

   **Expected uniform**: RP=50us, Alpha=2, Beta=2 across ALL NICs.

5. **Root cause elimination**:

   **PATHWAY 1: Hash polarization (60%)**:
   - Fix BGP/ECMP symmetry (8/8 spines)
   - RCCL ring diversity testing

   **PATHWAY 2: Elephant flows (25%)**:
   - Flow-aware ECMP hash seed rotation
   - DCQCN CNP rate limiting

   **PATHWAY 3: DCQCN tuning (15%)**:
   - Standardize RP=50us, NP=5us fabric-wide

**Congestion Action Matrix**:

| Signal    | Queue Depth | Spine Util | Priority     | Fix          |
| :-------- | :---------- | :--------- | :----------- | :----------- |
| ECN 0.5%  | <30%        | <60%       | Monitor      | None         |
| ECN >1%   | 30-60%      | 60-80%     | HIGH         | ECMP check   |
| ECN >5%   | >60%        | >80%       | CRITICAL     | Emergency    |
| CNP storm | >80%        | 90%+       | PFC imminent | Watchdog NOW |

**Success Criteria**:

✅ **Congestion controlled**:

- ECN marks <0.5% sustained ✓
- Lossless queues <40% depth ✓
- CNP rates stable <1000/sec ✓

✅ **RCCL healthy under load**:

- 128-GPU all-reduce → <5% bus_bw variance ✓
- No timeouts during 1hr sustained run ✓

**Key Takeaway**:
ECN marks = congestion canary for RoCE. >1% ECN on RoCE traffic predicts PFC deadlock within 60s. UEC fabrics are significantly more resilient to congestion hotspots due to hardware-level packet spraying. For RoCE, fix hash polarization before DCQCN tuning. Validate with 8-host identical 5-tuple iperf3 test. Stable ECN <0.5% (RoCE) or <0.1% (UEC) = healthy fabric.
