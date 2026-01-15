# NIC Diagnostics & Debug Handbook (NIC_DEBUG)

## Overview

This toolset provides a comprehensive solution for discovering, diagnosing, and validating large-scale Ethernet/RoCE fabrics. Unlike traditional centralized Subnet Managers, this solution uses a **Distributed Discovery** model:

1.  **Distributed Collection**: Ansible playbooks run in parallel across all nodes (Switches and Servers) to collect local state (neighbors, counters, config).
2.  **Centralized Aggregation**: A post-processing script (`fabric_check.py`) aggregates these local logs to build a global view of the fabric, checking for consistency, duplicates, and topology changes.

### Components

- **`sys_info.yaml`**: System Information Collecion (Kernel, NUMA, CPU, Environment).
- **`gpu_info.yaml`**: GPU Information Collection (AMD-SMI, ROCm, P2P Topology).
- **`nic_info.yaml`**: Network Interface Controller (NIC) Information Collection
- **`switch_info.yaml`**: SONiC Switch Information Collection (Neighbors, BGP, detailed tables).
- **`nic_debug.yaml`**: NIC Root Cause Analysis (RCA) diagnostics tool for Servers. Phased PASS/FAIL check (Software Stack -> PCIe -> RDMA/NIC -> Signal Integrity -> Resource Health).
- **`switch_debug.yaml`**: SONiC Switch Root Cause Analysis (RCA) diagnostics tool for Switches. Phased PASS/FAIL check (Physical -> Routing -> Congestion -> QoS Optimization).
- **`scripts/networking/fabric_check.py`**: Global Analysis Tool to find duplicates and verify topology consistency.

---

## Diagnostic Checks

This table documents all health checks performed by `nic_debug.yaml`, showing mode applicability, commands, validation logic, and pass/warn/fail criteria.

| # | Check | Category | Mode | Description | Command | Pass/Warn/Fail Criteria |
|---|---|---|---|---|---|---|
| 1 | [Software Stack](#software-stack-rcclucx) | Software & Env | Both | Verify required RCCL/UCX shared libraries are present in the search path | `strings /opt/rocm/lib/librccl.so \| grep RCCL` | PASS: Library found<br>FAIL: Library missing |
| 2 | [Ionic Driver](#ionic-driver) | Software & Env | Both | Verify the `ionic` kernel module is loaded and functioning | `lsmod \| grep ionic` | PASS: Module loaded<br>FAIL: Not loaded |
| 3 | [TAWK-IPC DKMS](#tawk-ipc-dkms) | Software & Env | Both | Confirm TAWK-IPC kernel module is active for shared memory IPC | `dkms status \| grep tawk-ipc` | PASS: Installed<br>FAIL: Not installed |
| 4 | [System Ulimits](#system-ulimits) | Software & Env | Both | Ensure `nofile` (descriptors) and `memlock` (DMA memory) user limits are maximized | `ulimit -Sn/-Hn/-Sl/-Hl` | PASS: All correct<br>FAIL: Any incorrect |
| 5 | [NIC Profile](#verifying-nic-profile-configuration) | Software & Env | Both | Detect active NIC profile (UEC vs RDMA) to validate against switch config | `nicctl show card profile` | PASS: Detected<br>INFO: Mode reported |
| 6 | [PCIe Link](#pcie-link-health) | Host & PCIe | Both | Validate PCIe negotiation matches card capabilities (Gen4 x16 @ 16GT/s) | `lspci -d 1dd8: -vvv` | PASS: All Gen4 x16<br>FAIL: Not Gen4 x16 |
| 7 | [NUMA Balancing](#numa-balancing) | Host & PCIe | Both | Ensure automatic page migration is disabled to prevent latency spikes | `cat /proc/sys/kernel/numa_balancing` | PASS: Disabled<br>FAIL: Enabled |
| 8 | [PCIe ACS](#pcie-acs-access-control-services) | Host & PCIe | Both | Verify Access Control Services are disabled to allow direct P2P access | `lspci -vvv -d 1dd8: \| grep ACSctl` | PASS: No '+' flags<br>FAIL: ACS enabled |
| 9 | [CPU Governor](#cpu-frequency-governor) | Host & PCIe | Both | Confirm CPU frequency scaling is set to 'performance' (min latency) | `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor` | PASS: All performance<br>FAIL: Not performance |
| 10 | [THP](#transparent-huge-pages-thp) | Host & PCIe | Both | Check Transparent Huge Pages are disabled to prevent compaction stalls | `cat /sys/kernel/mm/transparent_hugepage/enabled` | PASS: Never<br>WARN: Enabled |
| 11 | PCIe RO/MPS/MRRS | Host & PCIe | Both | Validate PCIe tuning: Relaxed Ordering enabled, MPS >= 256B, MRRS >= 512B | `lspci -vvv -d 1dd8: \| grep -E "RlxdOrd\|MaxPayload"` | PASS: All optimal<br>WARN: Suboptimal |
| 12 | PCIe ASPM | Host & PCIe | Both | Ensure Active State Power Management is disabled (latency/instability risk) | `lspci -vvv \| grep ASPM` | PASS: Disabled<br>FAIL: Enabled |
| 13 | CPU SMT | Host & PCIe | Both | Verify Simultaneous Multi-Threading is disabled (standard for HPC throughput) | `cat /sys/devices/system/cpu/smt/control` | PASS: Off<br>WARN: On |
| 14 | [NIC Port Links](#nic-port-links) | RDMA & NIC | Both | Confirm physical link status is UP on all ports | `nicctl show port \| grep "Link status"` | PASS: All UP<br>FAIL: Any DOWN |
| 15 | [NIC Port Speed](#nic-port-speed) | RDMA & NIC | Both | Verify negotiated link speed matches capability (e.g., 400Gbps) | `nicctl show port \| grep Speed` | PASS: All 400G<br>FAIL: Mismatch |
| 16 | [Ethernet MTU](#ethernet-mtu-jumbo-frames) | RDMA & NIC | Both | Check OS interface MTU is set to Jumbo Frames (9000+) for efficiency | `cat /sys/class/net/*/mtu` | PASS: All ≥9000<br>FAIL: <9000 |
| 17 | [RDMA Active MTU](#rdma-active-mtu) | RDMA & NIC | Both | Verify RDMA-level MTU matches fabric configuration (typically 4096) | `ibv_devinfo \| grep active_mtu` | PASS: All ≥4096<br>FAIL: <4096 |
| 18 | [Auto-Negotiation](#auto-negotiation) | RDMA & NIC | Both | Ensure autoneg is disabled to enforce fixed speed/duplex (prevents flapping) | `ethtool <iface> \| grep Auto-negotiation` | PASS: Off<br>WARN: On |
| 19 | [RDMA Device State](#rdma-device-state) | RDMA & NIC | Both | Confirm InfiniBand/RDMA verbs layer reports device state as Active | `ibstat \| grep State` | PASS: All Active<br>FAIL: Not Active |
| 20 | [Firmware Consistency](#firmware-consistency) | RDMA & NIC | Both | Check that all installed NICs are running the same, latest firmware version | `nicctl show version firmware` | PASS: 1 version<br>FAIL: Multiple versions |
| 21 | [Transceiver Temperature](#transceiver-temperature) | RDMA & NIC | Both | Monitor optical module temperature (must be <65°C to avoid signal degradation) | `nicctl show port \| grep -i temperature` | PASS: < 60°C<br>WARN: 60-64°C<br>FAIL: ≥ 65°C |
| 22 | [PFC Activity (PAUSE)](#pfc-activity-priority-flow-control) | Perf & Signal | Both | Monitor Priority Flow Control frames; high counts indicate congestion spreading | `nicctl show port statistics \| grep PAUSE` | PASS: RX=0, TX=0<br>WARN: Any PFC detected |
| 23 | [Packet Drops (UEC Mode)](#packet-drops-mode-specific) | Perf & Signal | UEC | In UEC mode, check for drops (tolerable) vs errors (intolerable) | `nicctl show port statistics \| grep DROP` | PASS/INFO: Drops OK<br>WARN: Excessive |
| 24 | [Packet Drops (RDMA Mode)](#packet-drops-mode-specific) | Perf & Signal | RDMA | In RDMA/RoCE mode, verify zero interrupts/drops (lossless requirement) | `nicctl show port statistics \| grep DROP` | PASS: Zero drops<br>FAIL: Any drops |
| 25 | [Bad/Truncated Frames](#bad--truncated-frames) | Perf & Signal | Both | Check for CRC errors, runt packets, or truncation indicating physical layer issues | `nicctl show port statistics \| grep -E "BAD\|TRUNCATED"` | PASS: All zero<br>FAIL: Any detected |
| 26 | [Signal Integrity (FEC)](#signal-integrity-fec-uncorrectable) | Perf & Signal | Both | **Critical:** Verify zero uncorrectable Reed-Solomon FEC errors (data corruption) | `nicctl show port statistics \| grep RSFEC_UNCORRECTABLE_WORD` | PASS: Zero<br>FAIL: Errors detected |
| 27 | [PCIe Uncorrectable](#pcie-uncorrectable-errors) | Perf & Signal | Both | Scan kernel logs for uncorrectable PCIe bus errors (Advanced Error Reporting) | `dmesg \| grep -i uncorrectable` | PASS: None<br>WARN: Errors |
| 28 | [ECN Activity](#ecn-activity-explicit-congestion-notification) | Perf & Signal | Both | Monitor ECN marking rates on Queue Pairs to gauge congestion severity | `nicctl show rdma queue-pair --state active` | PASS: Minimal<br>WARN: Heavy (UEC: expected) |
| 29 | [Resource Health](#active-queue-pairs-qps) | Resource Health | Both | Detect orphaned or excessive Queue Pairs (QPs) indicating resource leaks | `rdma res show qp -d` | PASS: Low QP count<br>FAIL: High/orphaned |

**Mode Legend:**
- **Both**: Applies to both UEC and RDMA modes
- **UEC**: UEC mode only (uec: true) - Lossy with packet spray
- **RDMA**: RoCEv2 mode only (uec: false) - Lossless with PFC/DCQCN

---

## Insights & Best Practices

Debugging high-speed Ethernet/RoCE fabrics requires a holistic view, treating the network as a system rather than isolated cables and cards.

### Methodology
The diagnostic process follows a logical progression from the physical layer up to the application layer. **Do not skip phases.** A "software" issue is often a physical signal integrity problem in disguise.

### Key Insights & Best Practices by Phase

#### Phase 1: Software Stack & Environment
*   **Insight:** "Library missing" errors often mask underlying permission issues or environment variable misconfigurations (`LD_LIBRARY_PATH`).
*   **Best Practice:** Ensure the `ionic` driver correctly binds to the PCIe device. `lsmod` only shows the module is loaded, not that it controls the hardware.

#### Phase 2: Host System & PCIe Health
*   **Insight:** PCIe errors are silent performance killers. A link training at Gen4 x16 but with high replay rates will cripple RDMA performance.
*   **Best Practice:** Always verify PCIe link status (`LnkSta`) matches capabilities (`LnkCap`). Use `lspci -vvv` to check for `Correctable Errors`.

#### Phase 3: RDMA & NIC Configuration
*   **Insight:** MTU mismatches are the #1 cause of "black hole" connections where handshakes succeed but data transfers time out.
*   **Best Practice:** Verify MTU consistency end-to-end: Host -> NIC -> Switch Port -> Fabric.

#### Phase 4: Performance & Signal Integrity
*   **Insight:** In 400G networking, "Zero Errors" is the only acceptable baseline. A single bit error can cause a CRC failure, triggering a retransmission that stalls the entire rail.
*   **Best Practice:** Distinguish between *congestion* (PFC/ECN) and *corruption* (FCS/FEC errors). Congestion is a tuning problem; corruption is a hardware problem.

#### Phase 5: Resource Health
*   **Insight:** "Orphaned" Queue Pairs (QPs) consume NIC resources and can block new jobs from launching.
*   **Best Practice:** If a job crashes, check for lingering QPs and force a driver reset if necessary to reclaim resources.

---

## Detailed Troubleshooting

### ⚠️ CRITICAL: Fundamental Prerequisites for Network Health

**Before proceeding with any advanced diagnostics, configuration, or performance tuning, you MUST establish three fundamental requirements:**

#### 🔴 Requirement 1: All Links UP

**Status**: All network ports must show **LinkUp** / **Active** state.

```bash
# Verify all NIC ports are UP
nicctl show port | grep "Link status"
# Expected: All ports show "UP"

# Verify all RDMA devices are Active
ibstat | grep State
# Expected: All show "State: Active"
```

**Why This Matters**:
- No network traffic is possible without physical link establishment
- Down links indicate cabling, transceiver, or port hardware issues
- Must be resolved before any software/configuration troubleshooting

**If Any Links Are Down**: See [Phase 3: NIC Port Links](#phase-3-rdma--nic-configuration) for detailed diagnostics.

#### 🔴 Requirement 2: Transceiver Temperature < 65°C

**Status**: All optical module temperatures **MUST be below 65°C** (target: < 60°C for optimal reliability).

```bash
# Check transceiver temperatures (MUST show all < 65°C)
nicctl show port | grep -i temperature

# Expected output for healthy transceivers:
# Port 0 Temperature: 52°C
# Port 1 Temperature: 54°C
# Port 2 Temperature: 53°C
# ...
```

**Why This Matters**:
- **High Temperature = Increased Bit Errors**: Thermal stress causes optical signal degradation
- **Reduced Lifespan**: Operating > 65°C significantly shortens transceiver life
- **Thermal Runaway Risk**: Heat accelerates further degradation in a feedback loop
- **Performance Degradation**: Hot transceivers have higher error rates requiring FEC correction

**Temperature Thresholds**:
| Temperature | Status | Action |
|-------------|--------|--------|
| **< 60°C** | ✅ Optimal - Full reliability | Continue normally |
| **60-64°C** | ⚠️ Warning - Monitor closely | Consider increasing fan speed |
| **≥ 65°C** | 🔴 Failure - Immediate action | **STOP** - Increase fan speed immediately |

**If Any Port Shows ≥ 65°C**:
- **Increase chassis fan speed immediately** (see [Transceiver Temperature](#detailed-diagnostic-example-transceiver-temperature))
- Check data center inlet air temperature (should be ≤ 25°C)
- Verify adequate airflow (no blocked vents)
- Monitor during GPU workloads (transceivers heat up when GPUs run hot)
- **Note**: 65°C limit provides 10°C margin for inlet temperature changes and heavy GPU compute loads

**Quick Fix**:
```bash
# Increase fan speed to maximum using Redfish API or through webgui
curl -X PATCH \
  -k \
  -u "<BMC_USERNAME>:<BMC_PASSWORD>" \
  -H "Content-Type: application/json" \
  -d '{"Mode": "FullSpeed"}' \
  "https://<BMC_IP>/redfish/v1/Managers/1/Oem/Supermicro/FanMode"

# Alternative: Using ipmitool (if Redfish API not available)
ipmitool raw 0x30 0x30 0x02 0xff 0x64  # Set fans to 100%

# Monitor temperature drop (should see 5-10°C reduction within 2-3 minutes)
watch 'nicctl show port | grep -i temperature'
```

**References**:
- **Redfish API**: [DMTF Redfish Specification](https://www.dmtf.org/standards/redfish) | [Supermicro Redfish API Guide](https://www.supermicro.com/en/solutions/management-software/redfish)
- **IPMI Commands**: [IPMI v2.0 Specification](https://www.intel.com/content/www/us/en/servers/ipmi/ipmi-v2-0-spec-update.html) | [Supermicro IPMI User Guide](https://www.supermicro.com/manuals/other/IPMI_Users_Guide.pdf)

#### 🔴 Requirement 3: Zero Uncorrectable FEC Errors

**Status**: `RSFEC_UNCORRECTABLE_WORD` counter **MUST be exactly zero** on all ports.

```bash
# Check for uncorrectable FEC errors (MUST show all zeros)
nicctl show port statistics | grep RSFEC_UNCORRECTABLE_WORD

# Expected output for healthy links:
# Port 0: RSFEC_UNCORRECTABLE_WORD: 0
# Port 1: RSFEC_UNCORRECTABLE_WORD: 0
# ...
```

**Why This Matters**:
- **Non-zero = Data Corruption**: Each uncorrectable error represents lost or corrupted data
- **RDMA Cannot Function**: RDMA assumes perfect data integrity; any corruption causes failures
- **Performance Cascade**: One bad link degrades the entire fabric through retransmissions
- **Silent Data Corruption**: Application may receive corrupted data without detection

**Impact if Non-Zero**:
| Count | Impact | Action |
|-------|--------|--------|
| **0** | ✅ Healthy link, proceed normally | Continue with diagnostics |
| **1-10** | ⚠️ Intermittent data loss | **STOP** - Must fix before proceeding |
| **>10** | 🔴 Severe link degradation | **STOP** - Replace cable/optics immediately |

**If Any Port Shows Non-Zero**:
- **STOP all other activities**
- See [Why RSFEC_UNCORRECTABLE_WORD Must Be Zero](#why-rsfec_uncorrectable_word-must-be-zero) for comprehensive troubleshooting
- Common fixes: Clean fiber connectors, replace cable, check bend radius, replace optical module

#### ✅ Verification Checklist

**Complete this checklist BEFORE proceeding with the rest of this handbook:**

- [ ] **All NIC ports show "Link UP"** (`nicctl show port`)
- [ ] **All RDMA devices show "State: Active"** (`ibstat`)
- [ ] **All transceiver temperatures < 65°C** (target: < 60°C) (`nicctl show port | grep -i temperature`)
- [ ] **All ports show RSFEC_UNCORRECTABLE_WORD = 0** (`nicctl show port statistics`)
- [ ] **Optical power levels within specification** (`ethtool -m <interface>`)
- [ ] **No physical cable damage or tight bends**
- [ ] **Clean fiber connectors (if using fiber optics)**

**Only when ALL items above are checked can you proceed to:**
- Software stack configuration (Phase 1)
- Host system tuning (Phase 2)
- Advanced NIC configuration (Phase 3)
- Performance optimization (Phase 4)
- Application deployment

**Remember**:
> **"No amount of software tuning can fix a broken physical layer."**
>
> Establishing clean, error-free links with proper thermal management is not optional—it is the foundation upon which all high-performance RDMA networking is built.

---

### NIC Operating Mode: UEC vs RoCEv2 (ROCE + DCQCN)

The 400G Pollara NICs support two distinct operating modes that fundamentally change how the network stack handles congestion and reliability:

#### Mode Selection

**RoCEv2 Mode (ROCE + DCQCN):**
- **Profile**: `rdma` (default for lossless Ethernet)
- **Transport**: Lossless with Priority Flow Control (PFC)
- **Congestion Control**: DCQCN (Data Center Quantized Congestion Notification) with ECN
- **Use Case**: Traditional RoCEv2 deployments requiring zero packet loss
- **QoS**: Strict lossless queues (UC3), deep buffers, ECN marking at 256/1024 cells

**UEC Mode (Ultra Ethernet Consortium):**
- **Profile**: `uec` (next-gen lossy transport)
- **Transport**: Lossy with packet spraying and adaptive routing
- **Congestion Control**: Swift congestion response with shallow queues and ECN
- **Use Case**: Modern AI/ML fabrics with adaptive load balancing
- **QoS**: Shallow buffers (64/256 cells), packet spray via DLB, tolerable drops

#### Verifying NIC Profile Configuration

The NIC profile **must match** the switch configuration mode. Mismatched profiles will cause severe performance degradation or complete traffic loss.

```bash
# Check current NIC profile (should show either 'rdma' or 'uec')
sudo nicctl show card profile | grep rdma
sudo nicctl show card profile | grep uec

# Verify all NICs are using consistent profile
for nic in /sys/class/infiniband/ionic_*; do
    echo "Checking $(basename $nic)..."
    sudo nicctl show card profile -d $(basename $nic) | grep -E "(rdma|uec)"
done
```

#### Expected Output Examples

**RoCEv2 Mode (rdma profile):**
```
Profile: rdma
RDMA Enabled: Yes
PFC Enabled: Yes (Priority 3, 4)
DCQCN: Enabled
ECN: Enabled
```

**UEC Mode (uec profile):**
```
Profile: uec
RDMA Enabled: Yes
PFC Enabled: No
Packet Spray: Enabled
ECN: Enabled
```

#### Configuration Mismatch Impact

| NIC Profile | Switch Mode | Result | Impact |
|-------------|-------------|--------|--------|
| `rdma` | RoCEv2 (`uec: false`) | ✅ **CORRECT** | Optimal performance |
| `uec` | UEC (`uec: true`) | ✅ **CORRECT** | Optimal performance |
| `rdma` | UEC (`uec: true`) | ❌ **MISMATCH** | NIC expects PFC, switch sprays packets → severe packet loss |
| `uec` | RoCEv2 (`uec: false`) | ❌ **MISMATCH** | Switch expects lossless, NIC drops packets → PFC storms |

#### Validation Steps

1. **Check Switch Mode:**
   ```bash
   # On SONiC switches
   show ars  # Should show 'flowlet-quality' (RoCE) or 'packet-spray' (UEC)
   show pfc priority  # Should show [3,4] (RoCE) or empty (UEC)
   ```

2. **Check NIC Profile:**
   ```bash
   # On GPU nodes
   sudo nicctl show card profile | grep -E "(rdma|uec)"
   ```

3. **Verify Consistency:**
   - All NICs on same node: **Same profile**
   - All nodes in cluster: **Same profile**
   - All switches: **Same mode** (controlled by `ansible-playbook switch_debug.yaml -e "uec=true|false"`)

#### Changing NIC Profile

⚠️ **WARNING**: Changing NIC profile requires coordination with switch configuration changes. Do NOT change profiles independently.

```bash
# Set NIC to RoCEv2 mode (rdma profile)
sudo nicctl set card profile rdma

# Set NIC to UEC mode (uec profile)
sudo nicctl set card profile uec

# Verify change
sudo nicctl show card profile

# Restart RDMA services
sudo systemctl restart rdma
```

#### Profile Detection in nic_debug.yaml

The `nic_debug.yaml` playbook automatically detects and validates NIC profile consistency:

**Detection Method:**
```bash
# Executed in Phase 1
nicctl show card profile | grep -oE "(rdma|uec)"
```

**Mode-Specific Validation:**

The playbook sets the `uec_mode` fact and applies mode-specific validation throughout:

| Phase | Check | UEC Mode Behavior | RDMA Mode Behavior |
|-------|-------|-------------------|-------------------|
| **Phase 1** | Profile Detection | Detect "uec" in nicctl output | Detect "rdma" in nicctl output (default) |
| **Phase 4** | PFC Activity | **FAIL** if any PFC frames detected | **INFO** if PFC detected (normal under load) |
| **Phase 4** | Packet Drops | **INFO** if drops detected (tolerable) | **FAIL** if any drops detected (lossless violation) |
| **Phase 4** | Port Errors | **FAIL** (both modes) | **FAIL** (both modes) |

**Example Summary Output:**

```
Phase 1: NIC Profile Mode: UEC
Phase 4: Port Errors/Drops/PFC (UEC): INFO - drops tolerated in UEC
```

or

```
Phase 1: NIC Profile Mode: RDMA
Phase 4: Port Errors/Drops/PFC (RDMA): INFO - PFC activity normal in RDMA
```

**Diagnostic Details:**

For each mode-specific condition, detailed diagnostics explain the expected behavior:

- **UEC PFC Failure**: "UEC mode uses lossy transport, PFC should be disabled"
- **UEC Drops Info**: "UEC uses lossy transport, drops are tolerable"
- **RDMA Drops Failure**: "Lossless guarantee violated"
- **RDMA PFC Info**: "Modest PFC activity normal under load"

**See Also:**
- Switch-side configuration: [SWITCH_DEBUG.md - Phase 5: Mode Selection](SWITCH_DEBUG.md#mode-selection)
- Switch validation: `ansible-playbook switch_debug.yaml --tags phase5`

---

### Usage

#### 1. Collect Data (Distributed Phase)
Run the playbooks against your inventory.

```bash
# 1. Root Cause Switches (Summary Output + Detailed Diagnostics)
ansible-playbook switch_debug.yaml

# 2. Root Cause Servers (Summary Output + Detailed Diagnostics)
ansible-playbook nic_debug.yaml

# 3. Collect Detailed Fabric State (for fabric_check.py)
ansible-playbook playbooks/networking/switch_info.yaml --tags detailed
ansible-playbook playbooks/networking/nic_info.yaml --tags detailed

# 4. Clear Port Statistics (for fresh baseline)
ansible-playbook playbooks/networking/nic_debug.yaml --tags phase4ar
```

#### 2. Analyze Fabric (Global Phase)
Run the aggregation script to check for global issues.

```bash
# Standard Check (Duplicates + Topology)
python3 scripts/networking/fabric_check.py --results ./results

# Fast Check (Compare against cached topology)
python3 scripts/networking/fabric_check.py --results ./results --fast
```

#### 3. Output Files

Each playbook generates two types of output:

**Summary (Console Output):**
- Concise PASS/FAIL/WARN status for each check
- Quick assessment of system health
- Location of detailed diagnostic logs

**Detailed Diagnostics (`results/nic_debug/<hostname>/nic_debug_details.<timestamp>.log`):**
- Comprehensive diagnostic information for every FAIL/WARN condition
- Expected vs. Found states
- Problem descriptions and impact analysis
- Specific troubleshooting actions with exact commands

---

### Phase 1: Software Stack & Environment

#### Software Stack (RCCL/UCX)

 #### Command:
 ```bash
 strings /opt/rocm/lib/librccl.so | grep RCCL
 ```

 #### Status:
 PASS: Library found
 FAIL: Library missing

 #### Symptom:
 Application fails at startup with "Shared object unavailable" or similar linker errors.

 #### Issue:
 Missing or corrupted ROCm/RCCL libraries prevent RDMA applications from initializing.

 #### Proposed Fix:
 Reinstall the ROCm stack or ensure the library path is in `LD_LIBRARY_PATH`.

 ---

 #### Ionic Driver

 #### Command:
 ```bash
 lsmod | grep ionic
 ```

 #### Status:
 PASS: Module loaded
 FAIL: Not loaded

 #### Symptom:
 `rdma link` shows no devices; `ibv_devinfo` returns nothing.

 #### Issue:
 The kernel driver for the Pollara NIC is not loaded, making the hardware inaccessible.

 #### Proposed Fix:
 ```bash
 sudo modprobe ionic
 ```

 ---

 #### TAWK-IPC DKMS

 #### Command:
 ```bash
 dkms status | grep tawk-ipc
 ```

 #### Status:
 PASS: Installed
 FAIL: Not installed

 #### Symptom:
 Driver installation fails or kernel modules are missing after a kernel update.

 #### Issue:
 The IPC mechanism required by the NIC driver is not built for the current kernel.

 #### Proposed Fix:
 Rebuild the DKMS module:
 ```bash
 sudo dkms autoinstall
 ```

 ---

 #### System Ulimits

 #### Command:
 ```bash
 ulimit -Sn; ulimit -Hn; ulimit -Sl; ulimit -Hl
 ```

 #### Status:
 PASS: nofile=1048576, memlock=unlimited
 FAIL: Any incorrect

 #### Symptom:
 RDMA applications fail with "Too many open files" or "Cannot lock memory".

 #### Issue:
 High-performance NICs require locking large amounts of memory (RAM) for DMA buffers. Default OS limits (64KB) are insufficient.

 #### Proposed Fix:
 Update `/etc/security/limits.conf`:
 ```text
 * soft memlock unlimited
 * hard memlock unlimited
 * soft nofile 1048576
 * hard nofile 1048576
 ```



---

### Phase 2: Host System & PCIe Health

#### PCIe Link Health

 #### Command:
 ```bash
 lspci -s ${BDF} -vvv | grep -E "LnkSta:|LnkCap:"
 ```

 #### Status:
 PASS: Speed 16GT/s (Gen4), Width x16
 FAIL: Degraded speed (8GT/s) or width (x8, x4)

 #### Symptom:
 Bandwidth is capped at 50% or 25% of line rate (e.g., 200Gb/s instead of 400Gb/s).

 #### Issue:
 Physical PCIe signal integrity issues or riser card failures caused the link to train down.

 #### Proposed Fix:
 Reseat the NIC card in the PCIe slot or replace the riser card.

 ---

 #### NUMA Balancing

 #### Command:
 ```bash
 cat /proc/sys/kernel/numa_balancing
 ```

 #### Status:
 PASS: 0 (Disabled)
 FAIL: 1 (Enabled)

 #### Symptom:
 Jitter in high-throughput RDMA transfers.

 #### Issue:
 The OS kernel automatically moves memory pages between NUMA nodes, causing latency spikes for pinned RDMA buffers.

 #### Proposed Fix:
 ```bash
 echo 0 | sudo tee /proc/sys/kernel/numa_balancing
 ```

 ---

 #### PCIe ACS (Access Control Services)

 #### Command:
 ```bash
 lspci -vvv | grep ACSCtl
 ```

 #### Status:
 PASS: All flags showing '-' (e.g., SrcVal- TransBlk-)
 FAIL: Any '+' flags (e.g., TransBlk+)

 #### Symptom:
 Peer-to-Peer (P2P) GPU transactions fail or fall back to system memory (slow path).

 #### Issue:
 ACS redirects P2P traffic through the Root Complex (IOMMU), killing performance.

 #### Proposed Fix:
 Disable ACS via BIOS settings or kernel patch (not recommended for production).

 ---

 #### CPU Frequency Governor

 #### Command:
 ```bash
 cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
 ```

 #### Status:
 PASS: performance
 FAIL: powersave, ondemand

 #### Symptom:
 Inconsistent latency during bursty traffic.

 #### Issue:
 CPUs downclock to save power, increasing interrupt processing latency.

 #### Proposed Fix:
 ```bash
 cpupower frequency-set -g performance
 ```

 ---

 #### Transparent Huge Pages (THP)

 #### Command:
 ```bash
 cat /sys/kernel/mm/transparent_hugepage/enabled
 ```

 #### Status:
 PASS: always or [never]
 WARN: [always] or madvise

 #### Symptom:
 Memory allocation spikes during RDMA registration.

 #### Issue:
 THP compaction can stall the CPU while coalescing pages, interfering with latency-sensitive apps.

 #### Proposed Fix:
 ```bash
 echo never | sudo tee /sys/kernel/mm/transparent_hugepage/enabled
 ```



---

### Phase 3: RDMA & NIC Configuration

#### NIC Port Links

 #### Command:
 ```bash
 nicctl show port | grep "Link status"
 ```

 #### Status:
 PASS: Link status: UP
 FAIL: Link status: DOWN

 #### Symptom:
 Network unreachable; RDMA applications hang independently.

 #### Issue:
 Physical link down due to cable, transceiver, or switch port disabled.

 #### Proposed Fix:
 Reseat cable, check switch port status (`show interfaces status`), or replace optical module.

 ---

 #### NIC Port Speed

 #### Command:
 ```bash
 nicctl show port | grep Speed
 ```

 #### Status:
 PASS: 400G
 FAIL: 200G, 100G, 50G

 #### Symptom:
 Reduced bandwidth; applications run slow but don't fail.

 #### Issue:
 Link trained at lower speed due to signal quality issues or autonegotiation mismatch.

 #### Proposed Fix:
 Force speed on both ends or replace cable.
 ```bash
 nicctl set port speed 400000
 ```

 ---

 #### Ethernet MTU (Jumbo Frames)

 #### Command:
 ```bash
 cat /sys/class/net/*/mtu
 ```

 #### Status:
 PASS: 9000+
 FAIL: 1500

 #### Symptom:
 Poor throughput; fragmented packets.

 #### Issue:
 Standard MTU (1500) causes excessive packet processing overhead for high-speed flows.

 #### Proposed Fix:
 ```bash
 ip link set dev <interface> mtu 9000
 ```

 ---

 #### RDMA Active MTU

 #### Command:
 ```bash
 ibv_devinfo | grep active_mtu
 ```

 #### Status:
 PASS: 4096 (4K)
 FAIL: 1024, 256

 #### Symptom:
 RDMA performance is 25-50% of expected peak.

 #### Issue:
 Path MTU discovery failed or subnet manager configured lower MTU.

 #### Proposed Fix:
 Check OpenSM/Switch MTU configuration.

 ---

 #### Auto-Negotiation

 #### Command:
 ```bash
 ethtool <iface> | grep Auto-negotiation
 ```

 #### Status:
 PASS: off
 WARN: on

 #### Symptom:
 Flapping links or speed downgrades.

 #### Issue:
 Autonegotiation can result in heterogeneous link speeds across the fabric.

 #### Proposed Fix:
 ```bash
 ethtool -s <iface> autoneg off speed 400000 duplex full
 ```

 ---

 #### RDMA Device State

 #### Command:
 ```bash
 ibstat | grep State
 ```

 #### Status:
 PASS: Active
 FAIL: Down, Init

 #### Symptom:
 RDMA verbs fail to initialize.

 #### Issue:
 Subnet Manager (SM) not running or GID table issue.

 #### Proposed Fix:
 Ensure Subnet Manager is running on the switch or fabric management node.

 ---

 #### Firmware Consistency

 #### Command:
 ```bash
 nicctl show version firmware
 ```

 #### Status:
 PASS: All versions match expected baseline.
 FAIL: Mismatch or old version.

 #### Symptom:
 Unpredictable behavior; specific bugs that were fixed in newer FW.

 #### Issue:
 Mixed firmware versions cause inconsistent behavior across the cluster.

 #### Proposed Fix:
 Flash the correct firmware bundle:
 ```bash
 nicctl update firmware --file <fw_bundle.bin>
 ```

 ---

 #### Transceiver Temperature

 #### Command:
 ```bash
 nicctl show port | grep -i temperature
 ```

 #### Status:
 PASS: < 60°C
 WARN: 60-64°C
 FAIL: ≥ 65°C

 #### Symptom:
 Link flaps; high FEC error rates.

 #### Issue:
 Optical modules overheat, causing signal degradation and permanent damage.

 #### Proposed Fix:
 Increase chassis fan speeds immediately.
 ```bash
 ipmitool raw 0x30 0x30 0x02 0xff 0x64
 ```



---

### Phase 4: Performance & Signal Integrity

#### PFC Activity (Priority Flow Control)

 #### Command:
 ```bash
 nicctl show port statistics | grep PAUSE
 ```

 #### Status:
 PASS: RX=0, TX=0 (Ideal for UEC; Balanced for RoCE)
 WARN: Any PFC frames (UEC) or Excessive storms (RoCE)

 #### Symptom:
 **UEC Mode:** Unexpected pauses in a lossy fabric.
 **RoCE Mode:** Throughput collapses; Head-of-Line blocking.

 #### Issue:
 **UEC:** Misconfigured switch/NIC treating signaling as connection-oriented.
 **RoCE:** Congestion spreading due to slow receivers or credit starvation.

 #### Proposed Fix:
 **UEC:** Disable PFC on switch/NIC.
 **RoCE:** Tune buffer thresholds; investigate slow drainers.

 ---

 #### Packet Drops (Mode Specific)

 #### Command:
 ```bash
 nicctl show port statistics | grep DROP
 ```

 #### Status:
 **UEC Mode:** INFO (Drops are expected/tolerated)
 **RoCE Mode:** FAIL (Lossless fabric requires 0 drops)

 #### Symptom:
 **RoCE:** Retransmission storms; severe latency spikes.

 #### Issue:
 **RoCE:** Buffer overruns exceeded PFC headroom, causing packet loss in a protocol depending on lossless delivery.

 #### Proposed Fix:
 Increase buffer size/PFC headroom or tune ECN thresholds to trigger earlier.

 ---

 #### Bad / Truncated Frames

 #### Command:
 ```bash
 nicctl show port statistics | grep -E "BAD|TRUNCATED"
 ```

 #### Status:
 PASS: 0
 FAIL: > 0

 #### Symptom:
 Silent data corruption or application crashes.

 #### Issue:
 Physical layer corruption (Bad CRC) or cut-through switching errors (Truncated).

 #### Proposed Fix:
 Inspect cabling and switch store-and-forward status.

 ---

 #### Signal Integrity (FEC Uncorrectable)

 #### Command:
 ```bash
 nicctl show port statistics | grep RSFEC_UNCORRECTABLE_WORD
 ```

 #### Status:
 PASS: 0
 FAIL: > 0

 #### Symptom:
 Link instability; massive retransmission rates.

 #### Issue:
 Signal degradation exceeds the Reed-Solomon Forward Error Correction capability. Data is being lost on the wire.

 #### Proposed Fix:
 **CRITICAL:** Replace cable or transceiver immediately. Clean fiber endpoints.

 ---

 #### PCIe Uncorrectable Errors

 #### Command:
 ```bash
 dmesg | grep -i "uncorrectable"
 ```

 #### Status:
 PASS: No output
 FAIL: "AER: Uncorrectable error"

 #### Symptom:
 System crash, GPU reset, or NIC falling off the bus.

 #### Issue:
 Physical PCIe bus errors usually due to poor seating, riser card failure, or signal integrity issues on the motherboard.

 #### Proposed Fix:
 Reseat card; replace riser; check specific PCIe lane health.

 ---

 #### ECN Activity (Explicit Congestion Notification)

 #### Command:
 ```bash
 nicctl show rdma queue-pair --state active
 ```

 #### Status:
 PASS: Minimal ECN marking.
 WARN/INFO: High ECN activity.

 #### Symptom:
 Throughput throttled by DCQCN/CC algorithms.

 #### Issue:
 Network core is congested.
 **RoCE:** ECN prevents drops.
 **UEC:** ECN signals path entropy/spraying needs.

 #### Proposed Fix:
 Evaluate fabric subscription ratios or background interference.

 ---

#### Why RSFEC_UNCORRECTABLE_WORD Must Be Zero

**Critical Requirement**: Any non-zero value in `RSFEC_UNCORRECTABLE_WORD` indicates **data loss** and **must be resolved** immediately. Uncorrectable errors occur when the **number of bit errors exceeds FEC's correction capacity**.

**Troubleshooting Process:**
1. **Identify Failing Port**: `nicctl show port statistics`
2. **Inspect Connectors**: Check optical power, clean fiber.
3. **Check Cable**: Bend radius, defects.
4. **Test Components**: Swap cable/transceiver/port.
5. **Clear & Verify**: `nicctl clear port statistics`, wait, check.

---

### Phase 5: Resource Health & Cleanup

#### Orphaned Processes

 #### Command:
 ```bash
 ps -aux | grep -E "ib_write_bw|rccl_perf"
 ```

 #### Status:
 PASS: No output
 FAIL: Process list returned

 #### Symptom:
 New jobs fail to start or bandwidth is strangely split.

 #### Issue:
 Previous benchmark runs crashed or were not terminated, holding onto RDMA resources and ports.

 #### Proposed Fix:
 ```bash
 pkill -9 ib_write_bw; pkill -9 rccl_perf
 ```

 ---

 #### Active Queue Pairs (QPs)

 #### Command:
 ```bash
 rdma res show qp -d
 ```

 #### Status:
 PASS: < 100 QPs
 FAIL: > 100 QPs

 #### Symptom:
 Slow connection establishment; "Out of memory" errors.

 #### Issue:
 Resource leak (QPs not destroyed) consumes NIC context memory.

 #### Proposed Fix:
 Restart RDMA service or reboot node.
 ```bash
 systemctl restart rdma
 ```








---

### Diagnostic Logging Format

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

---

### Automated Performance Testing

#### 1. "Rail-Optimized" Benchmarking Script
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

#### 2. Summary of Host Debug Tools

| Tool | Focus Area | When to Use |
|---|---|---|
| `nicctl` | Hardware/QoS | Checking for BDF, port stats, and Pollara-specific settings. |
| `ibstat` | RDMA Layer | Verifying `ionic_` state is ACTIVE and rate is 400G. |
| `ib_write_bw` | Throughput | Measuring actual point-to-point Gbps performance. |
| `ethtool -m` | Cables/EEPROM | Checking transceiver temperature, vendor, and serials. |
| `perfquery` | Signal Integrity | Generic InfiniBand counter check (symbol errors). |
| `rdma res show qp` | Resource Health | Checking for stuck queue pairs and connections. |

---

### Feature Matrix: Functionality & Implementation

The following table maps requested fabric diagnostics features to their implemented equivalents in this toolset.

| Functionality | Description | Status | Implementation Method |
| :--- | :--- | :--- | :--- |
| **Fabric Discovery** | Sweeps the fabric and collects info from Switches, NICs, and Routers. | **Implemented** | Distributed LLDP + Global Aggregation (`switch_info` + `fabric_check.py`) |
| **Duplicated GUIDs** | Checks and reports duplicated Node and Port GUIDs/MACs in the fabric. | **Implemented** | Global Check of MACs/GUIDs in `fabric_check.py` |
| **Link Width/Speed** | Checks that fabric links are operating at maximum supported speed and width. | **Implemented** | PCIe Gen4x16 & 400G link rate verification in `nic_debug.yaml`. |
| **Virtualization Info** | Dumps virtualization information (SR-IOV VFs) from channel adaptors. | **Implemented** | SR-IOV VF Configuration Scan in `nic_debug.yaml`. |
| **BER Test** | Reports links with high Bit Error Rate (BER). | **Implemented** | Symbol Error Rate monitoring in `nic_debug.yaml`. |
| **Dump PCI Data** | Dumps PCIe speed, width, and device information from servers. | **Implemented** | `lspci` validation in `nic_debug.yaml`. |
| **Dump Cable Info** | Dumps Transceiver EEPROM data (Vendor, Serial, Temp). | **Implemented** | `ethtool -m` dump in `nic_debug.yaml`. |
| **Dump PHY Info** | Dumps physical layer information and signal integrity stats. | **Implemented** | `nicctl` and `show interface counters` integration. |

---

## Future Enhancements (Missing Features)

The following features require a centralized controller or specific hardware support not currently present:

- [ ] **Routing Correctness / Credit-Loops**: Requires a global routing solver/verifier to analyze switch tables.
- [ ] **SHARP / SHIELD Trees**: Specific to propriety In-Network Computing features; not currently accessible via standard shells.
- [ ] **IB Partition Checks**: P_Key table validation is specific to InfiniBand; equivalent VLAN/VXLAN validation is not yet implemented.
- [ ] **Real-time Event Monitoring**: The current toolset is snapshot-based. A daemonized collector would be needed for real-time traps.
