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
- **`scripts/networking/fabric_check.py`**: Global Analysis Tool to find duplicates and verify topology consistency.

---

## ⚠️ CRITICAL: Fundamental Prerequisites for Network Health

**Before proceeding with any advanced diagnostics, configuration, or performance tuning, you MUST establish three fundamental requirements:**

### 🔴 Requirement 1: All Links UP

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

---

### 🔴 Requirement 2: Transceiver Temperature < 65°C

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

---

### 🔴 Requirement 3: Zero Uncorrectable FEC Errors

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

---

### ✅ Verification Checklist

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

## NIC Operating Mode: UEC vs RoCEv2 (ROCE + DCQCN)

The 400G Pollara NICs support two distinct operating modes that fundamentally change how the network stack handles congestion and reliability:

### Mode Selection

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

### Verifying NIC Profile Configuration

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

### Expected Output Examples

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

### Configuration Mismatch Impact

| NIC Profile | Switch Mode | Result | Impact |
|-------------|-------------|--------|--------|
| `rdma` | RoCEv2 (`uec: false`) | ✅ **CORRECT** | Optimal performance |
| `uec` | UEC (`uec: true`) | ✅ **CORRECT** | Optimal performance |
| `rdma` | UEC (`uec: true`) | ❌ **MISMATCH** | NIC expects PFC, switch sprays packets → severe packet loss |
| `uec` | RoCEv2 (`uec: false`) | ❌ **MISMATCH** | Switch expects lossless, NIC drops packets → PFC storms |

### Validation Steps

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

### Changing NIC Profile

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

### Profile Detection in net_debug.yaml

The `net_debug.yaml` playbook automatically detects and validates NIC profile consistency:

```yaml
- name: Check NIC Profile Consistency
  shell: nicctl show card profile | grep -oE "(rdma|uec)"
  register: nic_profile
  failed_when: false

- name: Validate Profile Matches Expected Mode
  assert:
    that:
      - "(uec_mode and nic_profile.stdout == 'uec') or (not uec_mode and nic_profile.stdout == 'rdma')"
    fail_msg: "NIC profile mismatch: Found {{ nic_profile.stdout }}, expected {{ 'uec' if uec_mode else 'rdma' }}"
```

### Profile Detection in net_debug.yaml

The `net_debug.yaml` playbook automatically detects and validates NIC profile consistency:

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

## Usage

### 1. Collect Data (Distributed Phase)
Run the playbooks against your inventory.

```bash
# 1. Root Cause Switches (Summary Output + Detailed Diagnostics)
ansible-playbook switch_debug.yaml

# 2. Root Cause Servers (Summary Output + Detailed Diagnostics)
ansible-playbook net_debug.yaml

# 3. Collect Detailed Fabric State (for fabric_check.py)
ansible-playbook playbooks/networking/switch_info.yaml --tags detailed
ansible-playbook playbooks/networking/net_info.yaml --tags detailed

# 4. Clear Port Statistics (for fresh baseline)
ansible-playbook playbooks/networking/net_debug.yaml --tags phase4ar
```

### 2. Analyze Fabric (Global Phase)
Run the aggregation script to check for global issues.

```bash
# Standard Check (Duplicates + Topology)
python3 scripts/networking/fabric_check.py --results ./results

# Fast Check (Compare against cached topology)
python3 scripts/networking/fabric_check.py --results ./results --fast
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
| **Transceiver Temperature** | < 60°C (WARN: 60-64°C, FAIL: ≥65°C) | Reduced lifespan, increased bit errors, potential failure |

### Example Summary Output
```
Phase 3: NIC Port Links (UP): PASS
Phase 3: NIC Port Speed (400G): PASS
Phase 3: Ethernet MTU (>= 9000): PASS
Phase 3: RDMA Active MTU (>= 4096): FAIL - active_mtu < 4096, check RDMA config
Phase 3: Auto-Negotiation (Disabled): PASS
Phase 3: RDMA Device State (Active): PASS
Phase 3: Firmware Consistency: FAIL - firmware mismatch, upgrade all NICs
Phase 3: Transceiver Temperature: PASS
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

# Check Transceiver Temperature
nicctl show port | grep -i temperature

# Verify Firmware Versions
nicctl show version firmware

# Check Auto-Negotiation (Should be off)
ethtool <interface> | grep "Auto-negotiation"
```

### Detailed Diagnostic Example (Transceiver Temperature)

```
=== FAIL DIAGNOSTIC: Transceiver Temperature Too High ===
Expected: Temperature < 65°C
Found: One or more transceivers at or above 65°C
Problem: Excessive optical module temperature
Impact: Increased bit errors, reduced transceiver lifespan, potential failure
Port Temperatures:
  Port 0 Temperature: 67°C
  Port 1 Temperature: 64°C
  Port 2 Temperature: 66°C
  Port 3 Temperature: 68°C
Recommended Actions:
  1. Increase chassis fan speed immediately
  2. Check data center cooling and inlet air temperature
  3. Verify proper airflow (no blocked vents)
  4. Check if GPU workload is generating excessive heat
  5. Monitor temperature: watch nicctl show port | grep -i temperature
  6. Target: < 60°C for optimal reliability
  7. Note: 65°C limit provides 10°C margin for inlet temp changes and GPU load
```

**Understanding Transceiver Temperature Thresholds:**

- **< 60°C (Optimal)**: Full reliability, maximum lifespan
- **60-64°C (Warning)**: Acceptable under load, but monitor trends
- **≥ 65°C (Failure)**: Too hot - immediate action required

**Why 65°C is the Limit:**

The 65°C threshold provides a **10°C safety margin** above typical operating temperatures to account for:

1. **Inlet Air Temperature Fluctuations**: Data center cooling can vary by ±5°C during peak loads or HVAC adjustments
2. **GPU Compute Workloads**: When GPUs run at full utilization, chassis internal temperature rises significantly
3. **Thermal Coupling**: Heat from adjacent components (GPUs, CPUs) radiates to nearby transceivers
4. **Aging & Degradation**: Over time, cooling efficiency decreases due to dust accumulation and fan wear

**Thermal Management:**

Optical module temperature can be effectively controlled by **increasing chassis fan speed**:

```bash
# Method 1: Redfish API (preferred for Supermicro servers)
curl -X PATCH \
  -k \
  -u "<BMC_USERNAME>:<BMC_PASSWORD>" \
  -H "Content-Type: application/json" \
  -d '{"Mode": "FullSpeed"}' \
  "https://<BMC_IP>/redfish/v1/Managers/1/Oem/Supermicro/FanMode"

# Method 2: ipmitool (alternative)
ipmitool sensor | grep -i fan  # Check current fan speed
ipmitool raw 0x30 0x30 0x02 0xff 0x64  # Set fans to 100%

# Monitor temperature reduction
watch 'nicctl show port | grep -i temperature'
```

**References**:
- **Redfish API**: [DMTF Redfish Specification](https://www.dmtf.org/standards/redfish) | [Supermicro Redfish API Guide](https://www.supermicro.com/en/solutions/management-software/redfish)
- **IPMI Commands**: [Supermicro IPMI User Guide](https://www.supermicro.com/manuals/other/IPMI_Users_Guide.pdf) | [IPMI v2.0 Specification](https://www.intel.com/content/www/us/en/servers/ipmi/ipmi-v2-0-spec-update.html) (vendor-neutral standard)

**Expected Results After Fan Speed Increase:**
- Temperature should drop by 5-10°C within 2-3 minutes
- Sustained operation below 60°C indicates adequate cooling
- If temperature remains > 60°C even at max fan speed, check:
  - Data center ambient temperature (should be ≤ 25°C)
  - Airflow obstructions (cables blocking vents)
  - Failed fans or clogged filters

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

**Goal**: Detect physical layer or signal quality issues with mode-aware validation.

### Checks Performed

| Check | UEC Mode Expected | RDMA Mode Expected | Impact if Failed |
|-------|-------------------|-------------------|------------------|
| **PFC Activity (PAUSE)** | Zero PFC frames (WARN if detected) | Zero PFC frames (WARN if detected) | Warning in both modes - indicates flow control activity |
| **Packet Drops** | Tolerated (lossy transport) | Zero drops required | UEC: Info only / RDMA: Lossless violation |
| **Bad/Truncated Frames** | Zero (both modes) | Zero (both modes) | Physical layer errors, frame corruption |
| **Signal Integrity (FEC)** | Zero uncorrectable errors | Zero uncorrectable errors | Data corruption, packet loss |
| **PCIe Uncorrectable Errors** | No errors in dmesg | No errors in dmesg | Potential data corruption (WARN) |
| **ECN Activity** | Expected (congestion signal) | Minimal ECN marks | Performance degraded by congestion (WARN) |

### Example Summary Output

**UEC Mode:**
```
Phase 1: NIC Profile Mode: UEC
Phase 4: Port Errors/Drops/PFC (UEC): WARN - PFC activity in UEC mode
Phase 4: Bad/Truncated Frames (BAD/TRUNCATED): PASS
Phase 4: Signal Integrity (FEC): PASS
Phase 4: PCIe Uncorrectable Errors (dmesg): PASS
Phase 4: ECN Activity (Active QPs): WARN - ECN marks detected, normal in UEC
```

**RDMA Mode:**
```
Phase 1: NIC Profile Mode: RDMA
Phase 4: Port Errors/Drops/PFC (RDMA): WARN - PFC activity in RDMA mode
Phase 4: Bad/Truncated Frames (BAD/TRUNCATED): PASS
Phase 4: Signal Integrity (FEC): PASS
Phase 4: PCIe Uncorrectable Errors (dmesg): PASS
Phase 4: ECN Activity (Active QPs): WARN - ECN marks detected, check congestion
```

### Manual Verification
```bash
# Check Port Counters for PAUSE/Drops/Bad Frames
nicctl show port statistics | grep -E "PAUSE|DROP|BAD|TRUNCATED"

# Check Signal Integrity (FEC)
nicctl show port statistics | grep -E "RSFEC_CH_SYMBOL_ERR_CNT|RSFEC_UNCORRECTABLE_WORD"

# Check PCIe Errors
dmesg | grep "Uncorrectable"

# Check ECN Activity
nicctl show rdma queue-pair --state active | grep -i ecn
```

### Detailed Diagnostic Example (PFC Warning - Both Modes)
```
=== WARN DIAGNOSTIC: PFC Activity in UEC Mode ===
Recommended: Zero PFC frames (RX=0, TX=0) in UEC mode
Found: PFC frames detected
Warning: UEC mode uses lossy transport, PFC should be disabled
Impact: Configuration mismatch, unexpected backpressure
RX_PAUSE: 1234
TX_PAUSE: 567
Recommended Actions:
  1. Verify NIC profile: nicctl show card profile (should show 'uec')
  2. Check switch mode: ansible-playbook switch_debug.yaml --tags phase5
  3. Verify QoS config: nicctl show qos
  4. Ensure PFC disabled on switch side
  5. Check for profile mismatch with switch
```

### Detailed Diagnostic Example (RDMA Mode - Drops Failure)
```
=== FAIL DIAGNOSTIC: Packet Drops in RDMA Mode ===
Expected: Zero drops in lossless RDMA mode
Found: Packet drops detected
Problem: Lossless guarantee violated
Impact: RDMA operation failures, retransmissions
DROP Counters:
  RX_DROP: 56
  TX_DROP: 12
Recommended Actions:
  1. Check PFC is functioning: nicctl show port statistics | grep PAUSE
  2. Verify buffer configuration on switch
  3. Check for buffer overruns: nicctl show port statistics | grep OVR
  4. Review QoS policy: nicctl show qos
  5. Verify profile is RDMA: nicctl show card profile
```

### Detailed Diagnostic Example (Bad/Truncated Frames - Both Modes)

```
=== FAIL DIAGNOSTIC: Bad/Truncated Frame Counters Detected ===
Expected: Zero RX_BAD, TX_BAD, RX_TRUNCATED, TX_TRUNCATED counters
Found: Non-zero bad or truncated frame counters
Problem: Physical layer errors or link quality issues
Impact: Frame corruption, potential data loss
Summary: RX_BAD=12 TX_BAD=5 RX_TRUNCATED=3 TX_TRUNCATED=0
Bad/Truncated Frame Counters:
  RX_BAD: 12
  TX_BAD: 5
  RX_TRUNCATED: 3
  TX_TRUNCATED: 0
Recommended Actions:
  1. Check cable quality and connections
  2. Verify transceiver compatibility
  3. Clean fiber optic connectors
  4. Check for electromagnetic interference
  5. Verify FEC is enabled and working
  6. Test with known-good cable/transceiver
  7. Check switch port for errors
```

### Detailed Diagnostic Example (FEC Failures - Both Modes)

```
=== FAIL DIAGNOSTIC: FEC Uncorrectable Errors ===
Expected: Zero uncorrectable FEC words
Found: Non-zero RSFEC_UNCORRECTABLE_WORD count
Problem: Severe signal integrity issues
Impact: Data corruption, packet loss
FEC Status:
  RSFEC_CH_SYMBOL_ERR_CNT: 789 (info only, not an error)
  RSFEC_UNCORRECTABLE_WORD: 56
Recommended Actions:
  1. Check cable quality and seating
  2. Clean fiber optic connectors
  3. Verify transceiver is compatible
  4. Test with known-good cable
  5. Check switch port for errors
  6. Replace cable/transceiver if persistent
```

### Understanding FEC Symbol Errors (RSFEC_CH_SYMBOL_ERR_CNT)

**Why Symbol Errors Are Normal and Expected:**

Optical transceivers inherently have a non-zero Bit Error Rate (BER) due to the physics of optical transmission. This is **expected and normal** behavior, not a sign of failure.

**Typical Optical Module BER:**
- **Industry Standard**: ~10⁻¹² (1 error per trillion bits)
- **400G Link**: Transmits ~400 Gbps = 400 billion bits/second
- **Expected Errors**: ~0.4 errors per second under perfect conditions
- **Real-World**: Environmental factors (temperature, vibration, aging) increase this rate

**How RS-FEC (Reed-Solomon Forward Error Correction) Works:**

1. **Symbol Errors (RSFEC_CH_SYMBOL_ERR_CNT)**:
   - Counts errors **detected and corrected** by FEC
   - These are **normal** and demonstrate FEC is working as designed
   - Non-zero values are **expected** in any high-speed optical link
   - FEC can correct up to a certain threshold of errors

2. **Uncorrectable Errors (RSFEC_UNCORRECTABLE_WORD)**:
   - Counts errors **FEC could not correct** (too many errors in a codeword)
   - These indicate **severe signal integrity problems**
   - Should always be **zero** in a healthy link
   - Any non-zero value requires immediate investigation

**Analogy**: Think of FEC like spell-check:
- **Symbol Errors**: Typos that spell-check finds and fixes (expected, normal)
- **Uncorrectable Errors**: Gibberish that can't be corrected (problem, data lost)

**Example Healthy Link:**
```
RSFEC_CH_SYMBOL_ERR_CNT:     1,234,567  ← Normal, FEC correcting expected errors
RSFEC_UNCORRECTABLE_WORD:    0          ← Good! No data loss
```

**Example Degraded Link:**
```
RSFEC_CH_SYMBOL_ERR_CNT:     98,765,432 ← High but still being corrected
RSFEC_UNCORRECTABLE_WORD:    56         ← BAD! FEC overwhelmed, data loss occurring
```

**When to Worry:**
- ✅ **Symbol errors**: Normal operation, shows FEC is working
- ⚠️ **Very high symbol errors** (millions per second): Link degradation, monitor closely
- ❌ **Any uncorrectable errors**: Link failure, immediate action required

**Bottom Line**: The playbook correctly treats only `RSFEC_UNCORRECTABLE_WORD` as an error. Symbol error counts are informational to help assess link quality trends over time.

### Why RSFEC_UNCORRECTABLE_WORD Must Be Zero

**Critical Requirement**: Any non-zero value in `RSFEC_UNCORRECTABLE_WORD` indicates **data loss** and **must be resolved** immediately.

**Why Zero Is Required:**

1. **Data Integrity**: Uncorrectable errors mean corrupted data reached the application layer
2. **RDMA Reliability**: RDMA operations assume perfect data integrity; corruption causes silent data corruption or connection failures
3. **Performance Impact**: Even rare uncorrectable errors trigger retransmissions and slow down the entire fabric
4. **Cascade Effect**: One bad link can degrade performance across the entire cluster due to congestion and retries

**What Causes Uncorrectable FEC Errors:**

Uncorrectable errors occur when the **number of bit errors exceeds FEC's correction capacity**. This happens when:

- **Dirty/Damaged Fiber Connectors**: Dust, oil, scratches on fiber end-faces
- **Poor Quality Cables**: Damaged fiber, manufacturing defects, wrong cable type
- **Optical Module Issues**: Failing transceiver, incorrect wavelength, power levels out of spec
- **Physical Stress**: Tight bends (< minimum bend radius), pinched cables, excessive tension
- **Environmental**: High temperature, vibration, EMI near cable runs
- **Incompatibility**: Mismatched transceivers, wrong cable length, incorrect fiber type (SMF vs MMF)

**Troubleshooting Process to Achieve Zero Count:**

When you see non-zero `RSFEC_UNCORRECTABLE_WORD`, follow this systematic approach:

**Step 1: Identify the Failing Port**
```bash
# Show which port(s) have uncorrectable errors
nicctl show port statistics | grep -A 1 RSFEC_UNCORRECTABLE_WORD | grep -v "0x0\|^0$"

# Check both ends of the link (run on both server and switch)
```

**Step 2: Inspect Fiber Connectors**
```bash
# Check transceiver optical power levels
ethtool -m <interface>  # Look for Rx Power and Tx Power

# Expected values (example for 400G QSFP-DD):
#   Tx Power: -2 to +3 dBm
#   Rx Power: -10 to 0 dBm
# Values outside this range indicate problems
```

**Physical Inspection**:
- Remove both ends of the fiber cable
- Inspect fiber end-faces with a fiber scope (if available)
- Look for: dust, scratches, cracks, oil contamination
- **Clean with proper fiber cleaning supplies** (lint-free wipes, fiber cleaning pen)
- Re-inspect to confirm cleanliness

**Step 3: Check Cable Physical Condition**
- **Bend Radius**: Ensure no bends tighter than manufacturer spec (typically ≥30mm for standard fiber)
- **Kinks/Pinches**: Look for crushed sections, especially where cable passes through cable management
- **Routing**: Avoid running fiber parallel to power cables (EMI risk)
- **Stress Relief**: Ensure no excessive pulling or tension on connectors

**Step 4: Verify Cable Specifications**
```bash
# Check cable EEPROM for length and type
ethtool -m <interface> | grep -E "length|type|vendor"

# Verify:
#   - Correct cable type (e.g., AOC, DAC, fiber)
#   - Length matches installation (1m, 3m, 10m, etc.)
#   - Vendor is reputable
```

**Step 5: Test with Known-Good Components**

If cleaning doesn't resolve the issue:

1. **Swap Cable**: Replace with a known-good cable of the same type and length
2. **Swap Port**: Move cable to a different port on the same NIC
3. **Swap Transceiver** (if using separate optics): Replace optical module
4. **Cross-Test**: Test suspected bad cable on a different link to confirm

**Step 6: Clear Counters and Verify**
```bash
# Clear all port statistics to get a fresh baseline
nicctl clear port statistics

# Wait 60 seconds for traffic
sleep 60

# Check again - should be ZERO
nicctl show port statistics | grep RSFEC_UNCORRECTABLE_WORD

# If still non-zero, component replacement required
```

**Step 7: Replace Failing Components**

If uncorrectable errors persist after cleaning and reseating:

| Component | Action | Priority |
|-----------|--------|----------|
| **Fiber Cable** | Replace with new cable, same spec | **HIGH** - Most common cause |
| **Optical Module** | Replace transceiver (both ends if needed) | **MEDIUM** - If cable replacement didn't help |
| **Switch Port** | Move to different switch port | **LOW** - Rare, but possible |
| **NIC Port** | Move to different NIC port | **LOW** - Very rare |

**Step 8: Document and Monitor**

After achieving zero uncorrectable errors:

```bash
# Record baseline for trending
nicctl show port statistics | grep -E "RSFEC" > baseline_fec_stats.txt

# Monitor periodically (weekly)
watch -n 300 'nicctl show port statistics | grep RSFEC_UNCORRECTABLE_WORD'
```

**Success Criteria:**
- ✅ `RSFEC_UNCORRECTABLE_WORD` = **0** across all ports
- ✅ `RSFEC_CH_SYMBOL_ERR_CNT` = Low, stable values (correctable errors are OK)
- ✅ Optical power levels within spec
- ✅ No increase over 24-48 hours of monitoring

**Never Accept Non-Zero Uncorrectable Errors**: Even a low rate (1-2 per hour) will cause problems in production. The goal is **zero**, and it is achievable with proper cabling and maintenance.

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

## 26 Comprehensive Health Checks (Mode-Aware)

The `net_debug.yaml` playbook performs **26 comprehensive checks** across 5 phases, with automatic mode detection and validation:

### ✅ Phase 1: Software Stack & Environment (5 checks)
1. Software Stack (RCCL/UCX) - Both modes
2. Ionic Driver Loaded - Both modes
3. TAWK-IPC DKMS Installed - Both modes
4. System Ulimits - Both modes
5. **NIC Profile Detection (UEC vs RDMA)** - (NEW) Both modes

### ✅ Phase 2: Host System & PCIe Health (9 checks)
6. PCIe Link (Gen4 x16) - Both modes
7. NUMA Balancing - Both modes
8. PCIe ACS - Both modes
9. CPU Governor - Both modes
10. Transparent Huge Pages - Both modes
11. PCIe Advanced (Relaxed Ordering) - Both modes
12. PCIe Advanced (MPS/MRRS) - Both modes
13. PCIe ASPM - Both modes
14. CPU SMT - Both modes

### ✅ Phase 3: RDMA & NIC Configuration (8 checks)
15. NIC Port Links - Both modes
16. NIC Port Speed - Both modes
17. Ethernet MTU - Both modes
18. RDMA Active MTU - Both modes
19. Auto-Negotiation - Both modes
20. RDMA Device State - Both modes
21. Firmware Consistency - Both modes
22. **Transceiver Temperature** - (NEW) Both modes

### ✅ Phase 4: Performance & Signal Integrity (5 checks - Mode-Aware)
23. **Port Errors/Drops/PFC** - (UPDATED) Mode-aware validation
    - PAUSE: Always warning in both modes
    - Drops: UEC=tolerated (info), RDMA=failure
24. **Bad/Truncated Frames** - (NEW) Both modes - Always error
    - Checks: RX_BAD, TX_BAD, RX_TRUNCATED, TX_TRUNCATED
25. Signal Integrity (FEC) - Both modes
26. PCIe Uncorrectable Errors - Both modes
27. ECN Activity - Both modes

### ✅ Phase 5: Resource Health (1 check)
28. Resource Health (QP/Orphans) - Both modes

## Comprehensive Health Check Matrix

This table documents all health checks performed by `net_debug.yaml`, showing mode applicability, commands, validation logic, and pass/warn/fail criteria.

| Mode | Phase | Check | Command | Logic | Pass/Warn/Fail Criteria |
|------|-------|-------|---------|-------|------------------------|
| Both | 1 | Software Stack | `strings /opt/rocm/lib/librccl.so \| grep RCCL` | Verify RCCL present | PASS: Library found<br>FAIL: Library missing |
| Both | 1 | Ionic Driver | `lsmod \| grep ionic` | Verify driver loaded | PASS: Module loaded<br>FAIL: Not loaded |
| Both | 1 | TAWK-IPC DKMS | `dkms status \| grep tawk-ipc` | Verify module installed | PASS: Installed<br>FAIL: Not installed |
| Both | 1 | System Ulimits | `ulimit -Sn/-Hn/-Sl/-Hl` | Check nofile=1048576, memlock=unlimited | PASS: All correct<br>FAIL: Any incorrect |
| Both | 1 | **NIC Profile** | `nicctl show card profile` | Detect UEC or RDMA mode | PASS: Detected<br>INFO: Mode reported |
| Both | 2 | PCIe Link | `lspci -d 1dd8: -vvv` | Verify Gen4 (16GT/s) x16 | PASS: All Gen4 x16<br>FAIL: Not Gen4 x16 |
| Both | 2 | NUMA Balancing | `cat /proc/sys/kernel/numa_balancing` | Check disabled (0) | PASS: Disabled<br>FAIL: Enabled |
| Both | 2 | PCIe ACS | `lspci -vvv -d 1dd8: \| grep ACSctl` | Check ACS disabled | PASS: No '+' flags<br>FAIL: ACS enabled |
| Both | 2 | CPU Governor | `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor` | Verify 'performance' | PASS: All performance<br>FAIL: Not performance |
| Both | 2 | THP | `cat /sys/kernel/mm/transparent_hugepage/enabled` | Check [never] | PASS: Never<br>WARN: Enabled |
| Both | 2 | PCIe RO/MPS/MRRS | `lspci -vvv -d 1dd8: \| grep -E "RlxdOrd\|MaxPayload"` | Check RO+, MPS≥256, MRRS≥512 | PASS: All optimal<br>WARN: Suboptimal |
| Both | 2 | PCIe ASPM | `lspci -vvv \| grep ASPM` | Check disabled | PASS: Disabled<br>FAIL: Enabled |
| Both | 2 | CPU SMT | `cat /sys/devices/system/cpu/smt/control` | Check off (HPC) | PASS: Off<br>WARN: On |
| Both | 3 | NIC Port Links | `nicctl show port \| grep "Link status"` | Verify UP | PASS: All UP<br>FAIL: Any DOWN |
| Both | 3 | NIC Port Speed | `nicctl show port \| grep Speed` | Verify 400G | PASS: All 400G<br>FAIL: Mismatch |
| Both | 3 | Ethernet MTU | `cat /sys/class/net/*/mtu` | Check ≥9000 | PASS: All ≥9000<br>FAIL: <9000 |
| Both | 3 | RDMA Active MTU | `ibv_devinfo \| grep active_mtu` | Check ≥4096 | PASS: All ≥4096<br>FAIL: <4096 |
| Both | 3 | Auto-Negotiation | `ethtool <iface> \| grep Auto-negotiation` | Check off | PASS: Off<br>WARN: On |
| Both | 3 | RDMA Device State | `ibstat \| grep State` | Verify Active | PASS: All Active<br>FAIL: Not Active |
| Both | 3 | Firmware Consistency | `nicctl show version firmware` | Check same version | PASS: 1 version<br>FAIL: Multiple versions |
| Both | 3 | **Transceiver Temperature** | `nicctl show port \| grep -i temperature` | Check temperature < 60°C (WARN: 60-64°C, FAIL: ≥65°C) | PASS: < 60°C<br>WARN: 60-64°C<br>FAIL: ≥ 65°C |
| **Both** | 4 | **PFC Activity (PAUSE)** | `nicctl show port statistics \| grep PAUSE` | **PAUSE always warning in both modes** | **PASS: RX=0, TX=0<br>WARN: Any PFC detected** |
| **UEC** | 4 | **Packet Drops** | `nicctl show port statistics \| grep DROP` | **Drops tolerable (lossy)** | **PASS/INFO: Drops OK<br>WARN: Excessive** |
| **RDMA** | 4 | **Packet Drops** | `nicctl show port statistics \| grep DROP` | **Zero drops required** | **PASS: Zero drops<br>FAIL: Any drops** |
| Both | 4 | **Bad/Truncated Frames** | `nicctl show port statistics \| grep -E "BAD\|TRUNCATED"` | Zero RX_BAD, TX_BAD, RX_TRUNCATED, TX_TRUNCATED | PASS: All zero<br>FAIL: Any detected |
| Both | 4 | Signal Integrity (FEC) | `nicctl show port statistics \| grep RSFEC_UNCORRECTABLE_WORD` | Zero uncorrectable FEC errors (RSFEC_CH_SYMBOL_ERR_CNT is info only) | PASS: Zero<br>FAIL: Errors detected |
| Both | 4 | PCIe Uncorrectable | `dmesg \| grep -i uncorrectable` | No PCIe errors | PASS: None<br>WARN: Errors |
| Both | 4 | ECN Activity | `nicctl show rdma queue-pair --state active` | ECN marks check | PASS: Minimal<br>WARN: Heavy (UEC: expected) |
| Both | 5 | Resource Health | `rdma res show qp -d` | Check QP count <100 | PASS: Low QP count<br>FAIL: High/orphaned |

**Mode Legend:**
- **Both**: Applies to both UEC and RDMA modes
- **UEC**: UEC mode only (uec: true) - Lossy with packet spray
- **RDMA**: RoCEv2 mode only (uec: false) - Lossless with PFC/DCQCN

**Total Checks:** 28 (21 core + 7 mode-specific/enhanced validations)

**(NEW)** indicates checks added for UEC mode support and enhanced validation.

**Every check provides:**
- Concise PASS/FAIL/WARN/INFO summary
- Detailed diagnostic information for failures
- Specific remediation steps with exact commands

---

## Future Enhancements (Missing Features)

The following features require a centralized controller or specific hardware support not currently present:

- [ ] **Routing Correctness / Credit-Loops**: Requires a global routing solver/verifier to analyze switch tables.
- [ ] **SHARP / SHIELD Trees**: Specific to propriety In-Network Computing features; not currently accessible via standard shells.
- [ ] **IB Partition Checks**: P_Key table validation is specific to InfiniBand; equivalent VLAN/VXLAN validation is not yet implemented.
- [ ] **Real-time Event Monitoring**: The current toolset is snapshot-based. A daemonized collector would be needed for real-time traps.
