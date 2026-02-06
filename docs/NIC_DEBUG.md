# NIC Diagnostics & Debug Handbook (NIC_DEBUG)

## Overview

This guide details the diagnostic checks used in `playbooks/debug/nic_debug.yaml` for diagnosing Server Networking issues. It focuses on validating the full stack from the kernel driver up to the RDMA/RoCE protocol layer on Host NICs.

The diagnostics cover:

- **Software Stack**: Driver availability, kernel modules, and libraries (RCCL/UCX).
- **Physical Layer**: PCIe link health, optical signal integrity, and transceiver temperatures.
- **Protocol Layer**: RDMA/RoCE configuration, MTU consistency, and QP health.

---

## Usage - Running NIC Diagnostics

```bash
# Run standard NIC health checks
ansible-playbook playbooks/debug/nic_debug.yaml

# Run specific validation tags
ansible-playbook playbooks/debug/nic_debug.yaml --tags "pcie"
ansible-playbook playbooks/debug/nic_debug.yaml --tags "signal"

# Clear port statistics (start fresh baseline)
ansible-playbook playbooks/debug/nic_debug.yaml --tags "clear_stats"

# Run on specific node group
ansible-playbook playbooks/debug/nic_debug.yaml -l gpu_nodes
```

---

## Insights & Best Practices

Debugging high-speed Ethernet/RoCE fabrics requires a holistic view, treating the network as a system rather than isolated cables and cards.

### Methodology

The diagnostic process follows a logical progression from the physical layer up to the application layer. **Do not skip phases.** A "software" issue is often a physical signal integrity problem in disguise.

### Key Insights & Best Practices by Phase

**Phase 1**: Software Stack & Environment

- **Insight:** "Library missing" errors often mask underlying permission issues or environment variable misconfigurations (`LD_LIBRARY_PATH`).
- **Best Practice:** Ensure the `ionic` driver correctly binds to the PCIe device. `lsmod` only shows the module is loaded, not that it controls the hardware.

**Phase 2**: Host System & PCIe Health

- **Insight:** PCIe errors are silent performance killers. A link training at Gen4 x16 but with high replay rates will cripple RDMA performance.
- **Best Practice:** Always verify PCIe link status (`LnkSta`) matches capabilities (`LnkCap`). Use `lspci -vvv` to check for `Correctable Errors`.

**Phase 3**: RDMA & NIC Configuration

- **Insight:** MTU mismatches are the #1 cause of "black hole" connections where handshakes succeed but data transfers time out.
- **Best Practice:** Verify MTU consistency end-to-end: Host -> NIC -> Switch Port -> Fabric.

**Phase 4**: Performance & Signal Integrity

- **Insight:** In 400G networking, "Zero Errors" is the only acceptable baseline. A single bit error can cause a CRC failure, triggering a retransmission that stalls the entire rail.
- **Best Practice:** Distinguish between _congestion_ (PFC/ECN) and _corruption_ (FCS/FEC errors). Congestion is a tuning problem; corruption is a hardware problem.

**Phase 5**: Resource Health

- **Insight:** "Orphaned" Queue Pairs (QPs) consume NIC resources and can block new jobs from launching.
- **Best Practice:** If a job crashes, check for lingering QPs and force a driver reset if necessary to reclaim resources.

---

## Diagnostic Checks

This table documents all health checks performed by `nic_debug.yaml`, showing mode applicability, commands, validation logic, and pass/warn/fail criteria.

| Check                                                          | Category        | Mode | Description                                                                        | Command                                                        | Expect                                                                                                      |
| -------------------------------------------------------------- | --------------- | ---- | ---------------------------------------------------------------------------------- | -------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| [Software Stack](#software-stack-rcclucx)                      | Software & Env  | Both | Verify required RCCL/UCX shared libraries are present in the search path           | `strings /opt/rocm/lib/librccl.so \| grep RCCL`                | ✓ Required libraries found<br>✗ Libraries missing - install ROCm stack                                      |
| [Ionic Driver](#ionic-driver)                                  | Software & Env  | Both | Verify the `ionic` kernel module is loaded and functioning                         | `lsmod \| grep ionic`                                          | ✓ Driver module loaded<br>✗ Module not loaded - load driver                                                 |
| [TAWK-IPC DKMS](#tawk-ipc-dkms)                                | Software & Env  | Both | Confirm TAWK-IPC kernel module is active for shared memory IPC                     | `dkms status \| grep tawk-ipc`                                 | ✓ DKMS module installed<br>✗ Module not installed - run dkms install                                        |
| [System Ulimits](#system-ulimits)                              | Software & Env  | Both | Ensure `nofile` (descriptors) and `memlock` (DMA memory) user limits are maximized | `ulimit -Sn/-Hn/-Sl/-Hl`                                       | ✓ All limits properly configured<br>✗ Limits insufficient - update /etc/security/limits.conf                |
| [NIC Profile](#verifying-nic-profile-configuration)            | Software & Env  | Both | Detect active NIC profile (UEC vs RDMA) to validate against switch config          | `nicctl show card profile`                                     | ✓ Profile detected<br>ℹ Operating mode identified                                                           |
| [PCIe Link](#pcie-link-health)                                 | Host & PCIe     | Both | Validate PCIe negotiation matches card capabilities (Gen4 x16 @ 16GT/s)            | `lspci -d 1dd8: -vvv`                                          | ✓ All cards at Gen4 x16<br>✗ Degraded link speed or width                                                   |
| [NUMA Balancing](#numa-balancing)                              | Host & PCIe     | Both | Ensure automatic page migration is disabled to prevent latency spikes              | `cat /proc/sys/kernel/numa_balancing`                          | ✓ NUMA balancing disabled<br>✗ NUMA balancing enabled - disable for RDMA                                    |
| [PCIe ACS](#pcie-acs-access-control-services)                  | Host & PCIe     | Both | Verify Access Control Services are disabled to allow direct P2P access             | `lspci -vvv -d 1dd8: \| grep ACSctl`                           | ✓ ACS disabled (no '+' flags)<br>✗ ACS enabled - blocks P2P traffic                                         |
| [CPU Governor](#cpu-frequency-governor)                        | Host & PCIe     | Both | Confirm CPU frequency scaling is set to 'performance' (min latency)                | `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor`    | ✓ All CPUs in performance mode<br>✗ Power-saving mode active - latency impact                               |
| [THP](#transparent-huge-pages-thp)                             | Host & PCIe     | Both | Check Transparent Huge Pages are disabled to prevent compaction stalls             | `cat /sys/kernel/mm/transparent_hugepage/enabled`              | ✓ THP disabled (never)<br>⚠ THP enabled - may cause stalls                                                  |
| [PCIe RO/MPS/MRRS](#pcie-rompsmrrs)                            | Host & PCIe     | Both | Validate PCIe tuning: Relaxed Ordering enabled, MPS >= 256B, MRRS >= 512B          | `lspci -vvv -d 1dd8: \| grep -E "RlxdOrd\|MaxPayload"`         | ✓ PCIe parameters optimal<br>⚠ Suboptimal settings - tune for performance                                   |
| [PCIe ASPM](#pcie-aspm)                                        | Host & PCIe     | Both | Ensure Active State Power Management is disabled (latency/instability risk)        | `lspci -vvv \| grep ASPM`                                      | ✓ ASPM disabled<br>✗ ASPM enabled - disable for stability                                                   |
| [CPU SMT](#cpu-smt)                                            | Host & PCIe     | Both | Verify Simultaneous Multi-Threading is disabled (standard for HPC throughput)      | `cat /sys/devices/system/cpu/smt/control`                      | ✓ SMT disabled (off)<br>⚠ SMT enabled - consider disabling for HPC                                          |
| [NIC Port Links](#nic-port-links)                              | RDMA & NIC      | Both | Confirm physical link status is UP on all ports                                    | `nicctl show port \| grep "Link status"`                       | ✓ All ports link UP<br>✗ One or more ports DOWN - check cabling                                             |
| [NIC Port Speed](#nic-port-speed)                              | RDMA & NIC      | Both | Verify negotiated link speed matches capability (e.g., 400Gbps)                    | `nicctl show port \| grep Speed`                               | ✓ All ports at 400G<br>✗ Speed mismatch - verify negotiation                                                |
| [Ethernet MTU](#ethernet-mtu-jumbo-frames)                     | RDMA & NIC      | Both | Check OS interface MTU is set to Jumbo Frames (9000+) for efficiency               | `cat /sys/class/net/*/mtu`                                     | ✓ All interfaces MTU ≥9000<br>✗ MTU <9000 - configure jumbo frames                                          |
| [RDMA Active MTU](#rdma-active-mtu)                            | RDMA & NIC      | Both | Verify RDMA-level MTU matches fabric configuration (typically 4096)                | `ibv_devinfo \| grep active_mtu`                               | ✓ All devices MTU ≥4096<br>✗ MTU <4096 - fabric misconfiguration                                            |
| [Auto-Negotiation](#auto-negotiation)                          | RDMA & NIC      | Both | Ensure autoneg is disabled to enforce fixed speed/duplex (prevents flapping)       | `ethtool <iface> \| grep Auto-negotiation`                     | ✓ Autonegotiation disabled<br>⚠ Autoneg enabled - may cause instability                                     |
| [RDMA Device State](#rdma-device-state)                        | RDMA & NIC      | Both | Confirm InfiniBand/RDMA verbs layer reports device state as Active                 | `ibstat \| grep State`                                         | ✓ All devices in Active state<br>✗ Devices not active - check subnet manager                                |
| [Firmware Consistency](#firmware-consistency)                  | RDMA & NIC      | Both | Check that all installed NICs are running the same, latest firmware version        | `nicctl show version firmware`                                 | ✓ Single firmware version across all NICs<br>✗ Multiple firmware versions - update for consistency          |
| [Transceiver Temperature](#transceiver-temperature)            | RDMA & NIC      | Both | Monitor optical module temperature (must be <65°C to avoid signal degradation)     | `nicctl show port \| grep -i temperature`                      | ✓ All transceivers <60°C<br>⚠ Temp 60-64°C - monitor closely<br>✗ Temp ≥65°C - increase cooling immediately |
| [PFC Activity (PAUSE)](#pfc-activity-priority-flow-control)    | Perf & Signal   | Both | Monitor Priority Flow Control frames; high counts indicate congestion spreading    | `nicctl show port statistics \| grep PAUSE`                    | ✓ Zero PFC frames (RX=0, TX=0)<br>⚠ PFC frames detected - congestion present                                |
| [Packet Drops (UEC Mode)](#packet-drops-mode-specific)         | Perf & Signal   | UEC  | In UEC mode, check for drops (tolerable) vs errors (intolerable)                   | `nicctl show port statistics \| grep DROP`                     | ✓ Minimal drops acceptable<br>ℹ Drops tolerated in UEC mode<br>⚠ Excessive drops - tune thresholds          |
| [Packet Drops (RDMA Mode)](#packet-drops-mode-specific)        | Perf & Signal   | RDMA | In RDMA/RoCE mode, verify zero interrupts/drops (lossless requirement)             | `nicctl show port statistics \| grep DROP`                     | ✓ Zero drops (lossless)<br>✗ Drops detected - lossless violation                                            |
| [Bad/Truncated Frames](#bad--truncated-frames)                 | Perf & Signal   | Both | Check for CRC errors, runt packets, or truncation indicating physical layer issues | `nicctl show port statistics \| grep -E "BAD\|TRUNCATED"`      | ✓ All counters at zero<br>✗ Frame errors detected - check physical layer                                    |
| [Signal Integrity (FEC)](#signal-integrity-fec-uncorrectable)  | Perf & Signal   | Both | **Critical:** Verify zero uncorrectable Reed-Solomon FEC errors (data corruption)  | `nicctl show port statistics \| grep RSFEC_UNCORRECTABLE_WORD` | ✓ Zero uncorrectable errors<br>✗ FEC errors present - replace cable/optics                                  |
| [PCIe Uncorrectable](#pcie-uncorrectable-errors)               | Perf & Signal   | Both | Scan kernel logs for uncorrectable PCIe bus errors (Advanced Error Reporting)      | `dmesg \| grep -i uncorrectable`                               | ✓ No PCIe errors in logs<br>⚠ PCIe errors detected - check hardware                                         |
| [ECN Activity](#ecn-activity-explicit-congestion-notification) | Perf & Signal   | Both | Monitor ECN marking rates on Queue Pairs to gauge congestion severity              | `nicctl show rdma queue-pair --state active`                   | ✓ Minimal ECN marking<br>⚠ Heavy ECN activity<br>ℹ Expected in UEC mode                                     |
| [Resource Health](#rdma-queue-pair-resource-health)            | Resource Health | Both | Detect orphaned or excessive Queue Pairs (QPs) indicating resource leaks           | `rdma res show qp -d`                                          | ✓ Low QP count (healthy)<br>✗ High/orphaned QPs - resource leak                                             |

**Mode Legend:**

- **Both**: Applies to both UEC and RDMA modes
- **UEC**: UEC mode only (uec: true) - Lossy with packet spray
- **RDMA**: RoCEv2 mode only (uec: false) - Lossless with PFC/DCQCN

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

```text
Profile: rdma
RDMA Enabled: Yes
PFC Enabled: Yes (Priority 3, 4)
DCQCN: Enabled
ECN: Enabled
```

**UEC Mode (uec profile):**

```text
Profile: uec
RDMA Enabled: Yes
PFC Enabled: No
Packet Spray: Enabled
ECN: Enabled
```

### Configuration Mismatch Impact

| NIC Profile | Switch Mode           | Result          | Impact                                                      |
| ----------- | --------------------- | --------------- | ----------------------------------------------------------- |
| `rdma`      | RoCEv2 (`uec: false`) | ✅ **CORRECT**  | Optimal performance                                         |
| `uec`       | UEC (`uec: true`)     | ✅ **CORRECT**  | Optimal performance                                         |
| `rdma`      | UEC (`uec: true`)     | ❌ **MISMATCH** | NIC expects PFC, switch sprays packets → severe packet loss |
| `uec`       | RoCEv2 (`uec: false`) | ❌ **MISMATCH** | Switch expects lossless, NIC drops packets → PFC storms     |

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

### Profile Detection in nic_debug.yaml

The `nic_debug.yaml` playbook automatically detects and validates NIC profile consistency:

**Detection Method:**

```bash
# Executed in Phase 1
nicctl show card profile | grep -oE "(rdma|uec)"
```

**Mode-Specific Validation:**

The playbook sets the `uec_mode` fact and applies mode-specific validation throughout:

| Phase       | Check             | UEC Mode Behavior                      | RDMA Mode Behavior                                  |
| ----------- | ----------------- | -------------------------------------- | --------------------------------------------------- |
| **Phase 1** | Profile Detection | Detect "uec" in nicctl output          | Detect "rdma" in nicctl output (default)            |
| **Phase 4** | PFC Activity      | **FAIL** if any PFC frames detected    | **INFO** if PFC detected (normal under load)        |
| **Phase 4** | Packet Drops      | **INFO** if drops detected (tolerable) | **FAIL** if any drops detected (lossless violation) |
| **Phase 4** | Port Errors       | **FAIL** (both modes)                  | **FAIL** (both modes)                               |

**Example Summary Output:**

```text
Phase 1: NIC Profile Mode: UEC
Phase 4: Port Errors/Drops/PFC (UEC): INFO - drops tolerated in UEC
```

or

```text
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

| Temperature | Status                        | Action                                    |
| ----------- | ----------------------------- | ----------------------------------------- |
| **< 60°C**  | ✅ Optimal - Full reliability | Continue normally                         |
| **60-64°C** | ⚠️ Warning - Monitor closely  | Consider increasing fan speed             |
| **≥ 65°C**  | 🔴 Failure - Immediate action | **STOP** - Increase fan speed immediately |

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

| Count    | Impact                            | Action                                      |
| -------- | --------------------------------- | ------------------------------------------- |
| **0**    | ✅ Healthy link, proceed normally | Continue with diagnostics                   |
| **1-10** | ⚠️ Intermittent data loss         | **STOP** - Must fix before proceeding       |
| **>10**  | 🔴 Severe link degradation        | **STOP** - Replace cable/optics immediately |

**If Any Port Shows Non-Zero**:

- **STOP all other activities**
- See [Why RSFEC_UNCORRECTABLE_WORD Must Be Zero](#why-rsfec_uncorrectable_word-must-be-zero) for comprehensive troubleshooting
- Common fixes: Clean fiber connectors, replace cable, check bend radius, replace optical module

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

## Detailed Troubleshooting

### Software Stack (RCCL/UCX)

**Symptom:** Application fails at startup with "Shared object unavailable" or similar linker errors.

**Description:** Verify RCCL library installation for distributed training

**Command:**

```bash
strings /opt/rocm/lib/librccl.so | grep RCCL
```

**Expect:** PASS: Library found and version string displayed | FAIL: Library missing or not accessible

**Issue:** Missing or corrupted ROcm/RCCL libraries occur when ROCm installation incomplete, library files deleted or corrupted, environment variable LD_LIBRARY_PATH not configured pointing to ROCm libraries, or permission issues preventing user access to library files. RCCL (ROCm Communication Collectives Library) is fundamental for multi-GPU distributed training providing AllReduce and collective operations, without which PyTorch/TensorFlow cannot utilize multiple GPUs.

**Impact:** Training applications crash at initialization before any GPU work begins, distributed training completely blocked preventing multi-GPU or multi-node workloads, and wasted debug time troubleshooting "GPU errors" when root cause is missing libraries. **Severity: Critical** - blocks distributed training.

**Fix:**

1. Check library exists: `ls -la /opt/rocm/lib/librccl.so*`
2. Verify ROCm installation: `apt list --installed | grep rocm`
3. Reinstall if missing: `sudo apt install rocm-libs rccl`
4. Set LD_LIBRARY_PATH: `export LD_LIBRARY_PATH=/opt/rocm/lib:$LD_LIBRARY_PATH`
5. Add to profile: Echo export to ~/.bashrc for persistence
6. Verify training frameworks can find library: `python -c "import torch; print(torch.cuda.is_available())"`

---

### Ionic Driver

**Symptom:** `rdma link` shows no devices; `ibv_devinfo` returns nothing.

**Description:** Verify Pensando Ionic kernel driver is loaded for NIC hardware access

**Command:**

```bash
lsmod | grep ionic
```

**Expect:** PASS: Module loaded, ionic driver present in lsmod output | FAIL: Not loaded, no ionic entry

**Issue:** Kernel driver for Pensando Pollara NIC not loaded occurs when driver module not installed in kernel modules directory, boot-time module loading configuration missing, manual modprobe never executed, or driver installation failed during system setup. Without ionic driver, hardware remains invisible to OS with NIC PCIe device enumerated but not bound to driver, RDMA devices not created, and network interfaces not appearing.

**Impact:** Complete loss of NIC functionality with hardware present but unusable, no network connectivity through NIC ports, RDMA completely unavailable blocking all training, and misleading symptoms where hardware appears healthy in lspci but is inaccessible. **Severity: Critical** - NIC hardware non-functional.

**Fix:**

1. Check if module exists: `find /lib/modules/$(uname -r) -name ionic.ko`
2. Load module manually: `sudo modprobe ionic`
3. Verify loaded: `lsmod | grep ionic` should show module
4. Check for errors: `dmesg | grep ionic` for driver load errors
5. Make persistent: Add "ionic" to `/etc/modules-load.d/ionic.conf`
6. If module missing: Reinstall NIC driver package
7. Verify devices appear: `rdma link` should show ionic devices

---

### TAWK-IPC DKMS

**Symptom:** Driver installation fails or kernel modules are missing after a kernel update.

**Description:** Verify DKMS module for IPC communication is built for current kernel

**Command:**

```bash
dkms status | grep tawk-ipc
```

**Expect:** PASS: Installed for current kernel version | FAIL: Not installed or wrong kernel version

**Issue:** IPC mechanism required by NIC driver not built for current kernel occurs when kernel updated but DKMS auto-rebuild failed, DKMS module never installed initially, or kernel headers missing preventing DKMS from building modules. DKMS (Dynamic Kernel Module Support) automatically rebuilds out-of-tree modules when kernel updates but requires kernel headers and gcc to be present.

**Impact:** NIC driver fails to load after kernel updates causing system to boot without NIC access, silent failures where ionic module loads but functionality is broken, and repeated boot failures after unexpected kernel updates from automatic patching. **Severity: High** - NIC broken after kernel updates.

**Fix:**

1. Check DKMS status: `dkms status` list all modules
2. Install kernel headers: `sudo apt install linux-headers-$(uname -r)`
3. Rebuild DKMS modules: `sudo dkms autoinstall`
4. Verify specific module: `dkms status tawk-ipc`
5. If still missing: Manual DKMS add/install
6. Reboot: `sudo reboot` to load updated modules
7. Verify after boot: `lsmod | grep ionic` confirm driver loaded

---

### System Ulimits

**Symptom:** RDMA applications fail with "Too many open files" or "Cannot lock memory".

**Description:** Verify system resource limits for file descriptors and locked memory

**Command:**

```bash
ulimit -Sn; ulimit -Hn; ulimit -Sl; ulimit -Hl
```

**Expect:** PASS: nofile=1048576, memlock=unlimited | FAIL: Any incorrect limit values

**Issue:** Insufficient system resource limits prevent RDMA operation where high-performance NICs require locking large amounts of RAM for DMA buffers (GBs of pinned memory), default OS limits (64KB locked memory) grossly insufficient for even single GPU training, low file descriptor limits (1024 default) prevent opening thousands of RDMA queue pairs, and RDMA memory registration fails with ENOMEM despite system having free RAM. Memory locking prevents swapping which would corrupt DMA transfers as NIC accesses physical addresses directly.

**Impact:** Training jobs fail with cryptic "Cannot allocate memory" errors despite free RAM, RDMA connection establishment fails limiting scalability, multi-GPU training completely blocked as RDMA cannot register GPU buffers, and intermittent failures depending on job memory requirements creating unreliable system behavior. **Severity: Critical** - blocks RDMA completely.

**Fix:**

1. Check current limits: `ulimit -a` show all limits
2. Edit limits.conf: `sudo vi /etc/security/limits.conf`
3. Add entries:

```text
* soft memlock unlimited
* hard memlock unlimited
* soft nofile 1048576
* hard nofile 1048576
```

4. Reboot or re-login: Limits apply to new sessions only
5. Verify after login: `ulimit -l` should show "unlimited"
6. Test RDMA: Confirm applications can now register memory

---

### PCIe Link Health

**Symptom:** Bandwidth is capped at 50% or 25% of line rate (e.g., 200Gb/s instead of 400Gb/s).

**Description:** Verify PCIe link is training at full Gen4 x16 speed and width

**Command:**

```bash
lspci -s ${BDF} -vvv | grep -E "LnkSta:|LnkCap:"
```

**Expect:** PASS: Speed 16GT/s (Gen4), Width x16 | FAIL: Degraded speed (8GT/s) or width (x8, x4)

**Issue:** PCIe link degradation occurs when physical signal integrity issues prevent full-speed negotiation including poor seating in PCIe slot with insufficient contact pressure, riser card failures degrading signal quality, damaged PCIe traces on motherboard, or excessive PCIe cable length in external configurations. Link trains down to lower speed (Gen3 8GT/s instead of Gen4 16GT/s) or width (x8 instead of x16) as fallback, each step cutting bandwidth in half. Gen4 x16 provides 32GB/s bidirectional which 400G NIC requires for full performance.

**Impact:** Bandwidth capped at 50% (x8) or 75% (Gen3 x16) of NIC capability preventing full 400G utilization, training throughput severely reduced as data cannot flow fast enough between GPU and NIC, multi-GPU scaling broken as PCIe bottleneck limits network, and intermittent link retraining causing random performance drops during workloads. **Severity: High** - major bandwidth reduction.

**Fix:**

1. Check current link: `lspci -s <BDF> -vvv | grep LnkSta`
2. Compare to capability: `lspci -s <BDF> -vvv | grep LnkCap`
3. Reseat NIC: Remove and firmly reinsert in PCIe slot
4. Try different slot: Test in another x16 slot if available
5. Check riser card: Replace if using riser (common failure point)
6. Verify BIOS: Ensure PCIe set to Gen4, not forced to lower gen
7. Check for errors: `lspci -s <BDF> -vvv | grep CorrErr`

---

### NUMA Balancing

**Symptom:** Jitter in high-throughput RDMA transfers.

**Description:** Verify NUMA memory balancing is disabled to prevent page migration during RDMA

**Command:**

```bash
cat /proc/sys/kernel/numa_balancing
```

**Expect:** PASS: 0 (Disabled) | FAIL: 1 (Enabled)

**Issue:** OS kernel automatic NUMA balancing causes severe RDMA disruption where kernel automatically migrates memory pages between NUMA nodes for optimization, but RDMA pins physical memory addresses creating mismatch when kernel moves page to different physical location while NIC still accessing old address, resulting in data corruption or segmentation faults. Migration happens during active transfers causing latency spikes of milliseconds, and frequent page faults as kernel invalidates TLB entries during migration.

**Impact:** Random training job crashes with memory corruption, unpredictable latency spikes during AllReduce operations, data corruption during GPU-to-GPU RDMA as pages migrate mid-transfer, and severe performance variability making benchmarking impossible. **Severity: High** - data corruption and instability.

**Fix:**

1. Disable immediately: `echo 0 | sudo tee /proc/sys/kernel/numa_balancing`
2. Make persistent: Add to `/etc/sysctl.conf`: `kernel.numa_balancing=0`
3. Verify: `cat /proc/sys/kernel/numa_balancing` should show 0
4. Reboot not needed: Takes effect immediately

---

### PCIe ACS (Access Control Services)

**Symptom:** Peer-to-Peer (P2P) GPU transactions fail or fall back to system memory (slow path).

**Description:** Verify PCIe Access Control Services is disabled for direct GPU-to-GPU transfers

**Command:**

```bash
lspci -vvv | grep ACSCtl
```

**Expect:** PASS: All flags showing '-' (e.g., SrcVal- TransBlk-) | FAIL: Any '+' flags (e.g., TransBlk+)

**Issue:** PCIe ACS redirects peer-to-peer traffic through Root Complex killing GPU-direct performance where ACS enforces security isolation preventing direct GPU-to-GPU transfers, forces all P2P traffic through CPU/IOMMU adding massive latency, breaks GPUDirect RDMA requiring NIC to read from GPU memory via CPU, and creates bandwidth bottleneck as all traffic funnels through single root complex instead of direct peer paths. Designed for security in virtualized environments but destroys HPC performance.

**Impact:** GPU-to-GPU bandwidth reduced from 600GB/s NVLink to 32GB/s PCIe through CPU, GPUDirect RDMA broken forcing copies through system memory, training throughput collapse as collective operations slow 10-20x, and multi-GPU workloads show poor scaling efficiency below 30%. **Severity: Critical** - destroys GPU-direct performance.

**Fix:**

1. Check ACS status: `lspci -vvv | grep ACSCtl` on all bridges
2. Disable via BIOS: Look for "ACS" or "Peer-to-Peer" settings
3. Kernel parameter: Add `pcie_acs_override=downstream` to grub (risky)
4. Verify GPUDirect: Test with `perftest` tools
5. **Warning**: Disabling ACS reduces isolation, not for multi-tenant

---

### CPU Frequency Governor

**Symptom:** Inconsistent latency during bursty traffic.

**Description:** Verify CPU governor is set to performance mode for consistent low latency

**Command:**

```bash
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
```

**Expect:** PASS: performance mode on all CPUs | FAIL: powersave, ondemand, or mixed modes

**Issue:** Power-saving CPU governors create performance problems where CPUs downclock to save power during idle periods, interrupt processing latency increases as CPUs must ramp up from low frequency, network stack processing delayed causing packet drops and retransmissions, and frequency transitions take microseconds to milliseconds creating jitter. NIC interrupt handling requires immediate CPU response but governor delays wakeup from low-power states.

**Impact:** Variable network latency from 10-500μs depending on CPU state, packet processing delays cause buffer overflow and drops, training job stuttering as network becomes bottleneck randomly, and poor benchmark reproducibility as performance varies with CPU P-state. **Severity: Medium** - latency variability and packet loss.

**Fix:**

1. Set performance mode: `cpupower frequency-set -g performance`
2. Verify all CPUs: `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort -u`
3. Make persistent: Add to `/etc/default/cpupower` or rc.local
4. Alternative: Disable C-states in BIOS for maximum performance

---

### Transparent Huge Pages (THP)

**Symptom:** Memory allocation spikes during RDMA registration.

**Description:** Verify THP setting - recommend 'never' or 'madvise' for RDMA workloads

**Command:**

```bash
cat /sys/kernel/mm/transparent_hugepage/enabled
```

**Expect:** PASS: [never] or madvise | WARN: [always] - may cause latency spikes

**Issue:** THP compaction creates latency problems where kernel attempts to create 2MB huge pages by defragmenting memory, compaction process can stall CPUs for milliseconds while moving pages, interferes with RDMA memory registration causing delays, and causes unpredictable allocation latency during training startup. 'Always' mode triggers aggressive background compaction consuming CPU cycles.

**Impact:** Training startup delays of seconds to minutes during memory registration, CPU stalls visible as brief freezes in system responsiveness, OOM kills during memory pressure as compaction fails, and interference with realtime requirements of network stack processing. **Severity: Low** - mainly affects startup, not steady-state.

**Fix:**

1. Disable THP: `echo never | sudo tee /sys/kernel/mm/transparent_hugepage/enabled`
2. Make persistent: Add to `/etc/rc.local` or systemd service
3. Alternative: Use 'madvise' for application control
4. Verify: `cat /sys/kernel/mm/transparent_hugepage/enabled` shows [never]

---

### PCIe RO/MPS/MRRS

**Symptom:** Throughput capped below theoretical max (e.g., 25GB/s instead of 50GB/s).

**Description:** Validate PCIe tuning: Relaxed Ordering enabled, MPS >= 256B, MRRS >= 512B

**Command:**

```bash
lspci -vvv -d 1dd8: | grep -E "RlxdOrd|MaxPayload"
```

**Expect:** PASS: RlxdOrd+, MPS 256+, MRRS 512+ | FAIL: RlxdOrd-, or small payloads

**Issue:** Incorrect PCIe parameters limit packet efficiency. "Relaxed Ordering" allows the completion of PCIe transactions out-of-order, preventing head-of-line blocking in the PCIe fabric. MPS (Max Payload Size) and MRRS (Max Read Request Size) determine the size of PCIe TLPs; values too small increase overhead significantly.

**Impact:** 10-30% reduction in peak bandwidth and increased latency for PCIe transactions. **Severity: Medium** - tuning.

**Fix:**

1. BIOS: Enable "Relaxed Ordering" in PCIe settings
2. Boot Log: Check for "MPS limited by bridge" messages
3. Setpci: Can sometimes force settings (advanced/risky)

---

### PCIe ASPM

**Symptom:** Link instability, random high-latency outliers, or device disappearing.

**Description:** Ensure Active State Power Management is disabled to prevent link sleep states

**Command:**

```bash
lspci -vvv | grep ASPM
```

**Expect:** PASS: ASPM Disabled (or "ASPM: Off") | FAIL: ASPM enabled (L1/L0s)

**Issue:** ASPM (Active State Power Management) saves power by putting the PCIe link to sleep during brief idle periods. In HPC, the wakeup latency (microseconds) adds jitter to network packets. Furthermore, some NIC/motherboard combinations have bugs in L1 exit handling, causing link training failures or system hangs.

**Impact:** Latency jitter, potential for link retraining under load. **Severity: Medium** - stability.

**Fix:**

1. Kernel Argument: Add `pcie_aspm=off` to GRUB_CMDLINE_LINUX
2. BIOS: Disable ASPM / "PCIe Power Management"
3. Runtime: `echo performance | tee /sys/module/pcie_aspm/parameters/policy`

---

### CPU SMT

**Symptom:** Inconsistent benchmark results; "noise" in latency histograms.

**Description:** Verify Simultaneous Multi-Threading (Hyperthreading) is disabled

**Command:**

```bash
cat /sys/devices/system/cpu/smt/control
```

**Expect:** PASS: off | WARN: on

**Issue:** SMT (Simultaneous Multi-Threading) allows two threads to share one physical core's execution units. For high-performance networking, if a "noisy neighbor" thread on the same physical core contends for ALUs or cache, the critical RDMA polling loop or interrupt handler can be stalled, creating latency spikes (jitter).

**Impact:** Unpredictable caching behavior and tail latency. **Severity: Low** - tuning for max performance.

**Fix:**

1. Runtime: `echo off | sudo tee /sys/devices/system/cpu/smt/control`
2. BIOS: Disable Hyperthreading / Logical Processor
3. Persistent: Add `nosmt` to kernel boot parameters

---

### NIC Port Links

**Symptom:** Network unreachable; RDMA applications hang indefinitely.

**Description:** Verify all NIC ports show physical link UP status

**Command:**

```bash
nicctl show port | grep "Link status"
```

**Expect:** PASS: Link status: UP on all ports | FAIL: Link status: DOWN on any port

**Issue:** Physical link down prevents all network communication occurring from cable not connected or disconnected, transceiver failure or incompatibility, switch port administratively shutdown or failed, fiber break or damage in cable path, or autonegotiation failure between NIC and switch. Each downed link represents one rail of fabric connectivity lost reducing aggregate bandwidth by 12.5% per port in 8-port configuration.

**Impact:** Complete loss of connectivity on affected rail, multi-rail workloads degraded running on N-1 rails, potential for asymmetric configurations where some nodes have all links up while others are degraded, and misleading performance issues as fabric operates at reduced capacity. **Severity: High** - connectivity loss.

**Fix:**

1. Check all ports: `nicctl show port` verify status
2. Check cable: Physical inspection, reseat both ends
3. Check switch port: `show interfaces status` on switch
4. Verify transceiver: Clean fiber connectors, check compatibility
5. Check autonegotiation: May need to force speed/duplex
6. Replace cable: Swap with known-good to isolate
7. Check port enable: `nicctl set port admin-state up`

---

### NIC Port Speed

**Symptom:** Reduced bandwidth; applications run slow but don't fail.

**Description:** Verify NIC ports negotiated at full 400G speed

**Command:**

```bash
nicctl show port | grep Speed
```

**Expect:** PASS: 400G on all ports | FAIL: 200G, 100G, 50G downgraded

**Issue:** Link speed negotiation failing causes port to train at lower speed from signal quality issues forcing fallback, autonegotiation mismatch where NIC and switch advertise different capabilities, force-speed configuration mismatch, or cable/transceiver limitations not supporting full 400G. Common with long cables or non-spec transceivers.

**Impact:** Bandwidth reduced 50% (200G) or 75% (100G) cutting training throughput proportionally, multi-rail aggregate bandwidth severely reduced, and subtle performance degradation that may go unnoticed initially but accumulates across fleet. **Severity: High** - major bandwidth loss.

**Fix:**

1. Check current speed: `nicctl show port`
2. Force 400G: `nicctl set port speed 400000`
3. Verify cable/transceiver: Confirm 400G rated
4. Check switch: Ensure switch port set to 400G
5. Disable autoneg if needed: `ethtool -s <iface> autoneg off speed 400000`

---

### Ethernet MTU (Jumbo Frames)

**Symptom:** Poor throughput; fragmented packets.

**Description:** Verify jumbo frames enabled (MTU ≥9000) for reduced packet overhead

**Command:**

```bash
cat /sys/class/net/*/mtu
```

**Expect:** PASS: 9000+ on all RDMA interfaces | FAIL: 1500 (standard MTU)

**Issue:** Standard MTU (1500 bytes) creates excessive packet processing overhead where 400Gb/s at 1500 MTU requires 33M packets/sec overwhelming CPU, packet header overhead consumes 5-10% of bandwidth, interrupt rate too high for CPU to handle efficiently, and fragmentation/reassembly adds latency. Jumbo frames (9000 bytes) reduce packet rate 6x improving efficiency dramatically.

**Impact:** Throughput limited to 60-70% of line rate wasting bandwidth, high CPU utilization processing packet headers stealing cycles from training, increased latency from interrupt processing overhead, and poor scaling as CPU becomes bottleneck. **Severity: Medium** - significant performance loss.

**Fix:**

1. Set MTU 9000: `ip link set dev <interface> mtu 9000`
2. Verify end-to-end: Check switch MTU supports 9000+
3. Make persistent: Add to `/etc/network/interfaces` or netplan
4. Test: `ping -M do -s 8972 <dest>` should succeed

---

### RDMA Active MTU

**Symptom:** RDMA performance is 25-50% of expected peak.

**Description:** Verify RDMA path MTU negotiated at maximum 4096 bytes

**Command:**

```bash
ibv_devinfo | grep active_mtu
```

**Expect:** PASS: 4096 (4K) | FAIL: 1024, 256 (degraded MTU)

**Issue:** RDMA path MTU discovery failing causes reduced transfer sizes where subnet manager configured lower MTU value, path MTU discovery failed during connection setup, mixed MTU configuration across fabric, or IB management not running properly. RDMA uses separate MTU from Ethernet MTU requiring both to be configured.

**Impact:** RDMA transfer efficiency reduced by 75% as messages fragmented into smaller chunks, increased CPU overhead from processing more small transfers, higher latency from additional round-trips, and poor scaling of collective operations. **Severity: Medium** - RDMA performance degraded.

**Fix:**

1. Check subnet manager: Verify OpenSM running
2. Configure SM MTU: Set to 4096 in OpenSM config
3. Verify switch config: Ensure ports support 4K MTU
4. Restart RDMA: `systemctl restart rdma`
5. Re-check: `ibv_devinfo | grep active_mtu`

---

### Auto-Negotiation

**Symptom:** Flapping links or speed downgrades.

**Description:** Verify auto-negotiation disabled for consistent 400G operation

**Command:**

```bash
ethtool <iface> | grep Auto-negotiation
```

**Expect:** PASS: Auto-neg off (disabled) | WARN: Auto-neg on (may cause issues)

**Issue:** Autonegotiation can create instability in high-speed fabrics where negotiation process may fail intermittently causing link flaps, different nodes might negotiate different speeds creating heterogeneous fabric, link retraining during failures causes downtime, and race conditions in negotiation create transient states. Manual configuration ensures consistency.

**Impact:** Link flapping causes routing reconvergence disrupting traffic, heterogeneous speeds create bottlenecks and unpredictable performance, training interruptions from brief link downs, and difficult troubleshooting as configuration varies per link. **Severity: Medium** - stability issues.

**Fix:**

1. Disable autoneg: `ethtool -s <iface> autoneg off speed 400000 duplex full`
2. Make persistent: Add to network config or udev rules
3. Verify: `ethtool <iface> | grep Auto`
4. Coordinate with switch: Ensure switch also has autoneg off

---

### RDMA Device State

**Symptom:** RDMA verbs fail to initialize.

**Description:** Verify RDMA devices in Active state, not Down or Init

**Command:**

```bash
ibstat | grep State
```

**Expect:** PASS: State: Active on all devices | FAIL: Down, Init, or missing

**Issue:** RDMA devices not reaching Active state occurs when Subnet Manager not running to bring ports UP, GID (Global Identifier) table not populated, link layer issues preventing state machine progression, or driver initialization incomplete. SM must be running somewhere in fabric to manage port states.

**Impact:** RDMA completely unavailable as connections cannot be established, training jobs fail at initialization, ibv_create_qp returns errors, and network appears down despite physical links UP. **Severity: Critical** - RDMA non-functional.

**Fix:**

1. Check state: `ibstat` on all devices
2. Verify SM running: Check OpenSM service `systemctl status opensm`
3. Start SM if needed: On switch or dedicated management node
4. Check GID table: `show_gids` should show entries
5. Restart RDMA: `systemctl restart rdma`
6. Check logs: `journalctl -u rdma` for errors

---

### Firmware Consistency

**Symptom:** Unpredictable behavior; specific bugs that were fixed in newer FW.

**Description:** Verify all NICs running same firmware version for consistent behavior

**Command:**

```bash
nicctl show version firmware
```

**Expect:** PASS: All versions match expected baseline | FAIL: Version mismatch or outdated

**Issue:** Mixed firmware versions create inconsistent behavior across cluster where different versions have different bugs and fixes, performance characteristics vary between versions, protocol compatibility issues arise, and troubleshotying becomes nightmare as same command produces different results. Fleet-wide consistency critical for reliable operation.

**Impact:** Unpredictable failures that only affect subset of nodes, performance variability making benchmarking meaningless, difficult root cause analysis as behavior non-deterministic, and potential for version-specific bugs affecting training reliability. **Severity: Medium** - operational complexity and reliability.

**Fix:**

1. Check all nodes: `ansible all -m shell -a "nicctl show version firmware"`
2. Identify baseline: Determine target firmware version
3. Flash firmware: `nicctl update firmware --file <fw_bundle.bin>`
4. Verify: Confirm version matches across fleet
5. Reboot if required: Some updates need cold boot

---

### Transceiver Temperature

**Symptom:** Link flaps; high FEC error rates.

**Description:** Monitor transceiver optical module temperatures - must stay below 65°C

**Command:**

```bash
nicctl show port | grep -i temperature
```

**Expect:** PASS: <60°C optimal | WARN: 60-64°C | FAIL: ≥65°C immediate action required

**Issue:** Optical module overheating degrades signal quality where high temperature increases bit error rate exponentially, laser output power degrades at elevated temperatures causing weak signal, receiver sensitivity decreases reducing link margins, and thermal runaway feedback where errors generate more heat. 65°C represents critical threshold where damage begins.

**Impact:** FEC uncorrectable errors increase dramatically, link flapping from thermal-induced signal loss, permanent transceiver damage shortens hardware life to months instead of years, and training job interruptions from link instability. **Severity: High** - hardware damage and reliability.

**Fix:**

1. Check temperatures: `nicctl show port | grep -i temp`
2. Increase fan speed immediately: (see Critical Prerequisites section)
3. Via IPMI: `ipmitool raw 0x30 0x30 0x02 0xff 0x64` (100%)
4. Via Redfish: Set FanMode to FullSpeed
5. Monitor: Watch temps drop 5-10°C within 2-3 minutes
6. Check airflow: Ensure intake not blocked, proper server placement
7. Long-term: Improve datacenter cooling, target <25°C inlet air

---

### PFC Activity (Priority Flow Control)

**Symptom:** **UEC Mode:** Unexpected pauses in a lossy fabric. **RoCE Mode:** Throughput collapses; Head-of-Line blocking.

**Description:** Monitor PFC pause frame activity - behavior differs per mode (UEC vs RoCE)

**Command:**

```bash
nicctl show port statistics | grep PAUSE
```

**Expect:** **UEC:** RX=0, TX=0 strict | **RoCE:** Balanced activity, no storms | FAIL: PFC frames in UEC or excessive storms in RoCE

**Issue:** PFC behavior indicates mode-specific problems where UEC mode any PFC frames represent configuration error (UEC uses lossy transport with packet spray not lossless with PFC), RoCE mode excessive PFC indicates congestion spreading from slow receivers unable to drain buffers, credit starvation in fabric buffers, or Head-of-Line blocking where single congested flow blocks entire priority class. PFC storms propagate backpressure cascading across fabric.

**Impact:** UEC PFC breaks packet spray mechanism defeating congestion control, RoCE PFC storms freeze entire fabric with all ports paused creating deadlock, throughput collapse to near-zero as network becomes unusable, and training jobs timeout from complete network unavailability. **Severity: Critical** - network-wide failure.

**Fix:**

1. For UEC PFC detected:
   - Critical error: Disable PFC on switch `config pfc priority disable`
   - Disable PFC on NIC profile
   - Verify mode consistency across infrastructure
2. For RoCE PFC storm:
   - Identify source: Check which port has highest TX PAUSE count
   - Tune buffer thresholds: Increase WRED min/max
   - Check for slow drainer: Investigate receiver-side bottlenecks
   - Verify PFC watchdog configured

---

### Packet Drops (Mode Specific)

**Symptom:** **RoCE:** Retransmission storms; severe latency spikes.

**Description:** Monitor packet drop counters - interpretation differs by mode

**Command:**

```bash
nicctl show port statistics | grep DROP
```

**Expect:** **UEC Mode:** INFO (Drops expected/tolerated) | **RoCE Mode:** FAIL if >0 (Lossless requires zero drops)

**Issue:** Packet drops have opposite meanings per mode where UEC mode drops are normal congestion signal used by packet spray for load balancing and Swift congestion control relies on drops for feedback so zero drops may indicate broken signaling, while RoCE mode ANY drop violates lossless guarantee causing expensive RDMA retransmissions, buffer overruns exceeded PFC headroom meaning PFC failed to prevent loss, and indicates severe configuration problem as lossless fabric broken.

**Impact:** RoCE drops cause retransmission storms consuming bandwidth, severe latency spikes from retransmit timeout, training job failures as RDMA connections reset, and cascade of errors as retransmissions create more congestion. UEC zero drops may hide congestion control failure. **Severity: RoCE Critical, UEC Info** - mode-dependent.

**Fix:**

1. For RoCE drops (Critical):
   - Increase buffer size: Tune PFC thresholds
   - Lower ECN marking: Trigger DCQCN earlier
   - Check PFC working: Verify PAUSE frames being sent
   - Identify bottleneck: Find congested path
2. For UEC (Informational):
   - Moderate drops normal
   - If zero drops: Verify ECN/WRED configured

---

### Bad / Truncated Frames

**Symptom:** Silent data corruption or application crashes.

**Description:** Check for physical layer corruption (BAD_CRC) or malformed frames

**Command:**

```bash
nicctl show port statistics | grep -E "BAD|TRUNCATED"
```

**Expect:** PASS: 0 on all counters | FAIL: Any >0 indicates corruption

**Issue:** Frame corruption from physical layer degradation where BAD_CRC indicates bit errors that FEC could not correct causing frame checksum failure, TRUNCATED frames come from cut-through switching errors where switch began forwarding before receiving complete frame then aborted on error, both indicate cabling problems or transceiver failures. These represent actual data loss not recoverable.

**Impact:** Silent data corruption in training data or gradients, application crashes from receiving malformed packets, RDMA connection failures, and progressive link degradation leading to complete failure. **Severity: High** - data corruption.

**Fix:**

1. Identify affected port: Note which port showing errors
2. Inspect cable: Physical check for damage
3. Clean connectors: Fiber cleaning tools
4. Check switch mode: Cut-through vs store-and-forward
5. Replace cable: Swap with known-good
6. Replace transceiver: If cable swap doesn't help

---

### Signal Integrity (FEC Uncorrectable)

**Symptom:** Link instability; massive retransmission rates.

**Description:** Critical check - FEC uncorrectable errors indicate data loss on the wire

**Command:**

```bash
nicctl show port statistics | grep RSFEC_UNCORRECTABLE_WORD
```

**Expect:** PASS: 0 strict (see Critical Prerequisites) | FAIL: ANY >0 requires immediate action

**Issue:** Signal degradation exceeds Reed-Solomon FEC correction capability where optical signal quality too degraded for error correction, each uncorrectable error represents lost data block (512 bits), occurs from dirty/damaged fiber connectors, cable bend radius exceeded, transceiver overheating (>65°C), excessive cable length, or failing transceiver laser. This is the single most critical counter as non-zero means actual data loss.

**Impact:** RDMA completely broken as any data loss violates lossless guarantee, training data corruption causing model divergence, retransmission storms consuming all bandwidth, progressive link failure as signal degrades further, and potential for silent data corruption. **Severity: Critical** - immediate action required.

**Fix:**

1. **STOP all workloads** on affected link
2. See detailed guide: [Why RSFEC_UNCORRECTABLE_WORD Must Be Zero](#why-rsfec_uncorrectable_word-must-be-zero)
3. Clean fiber: Proper cleaning procedure
4. Check temperature: Must be <65°C
5. Check cable bend: Minimum radius spec
6. Swap cable: Isolate if cable vs transceiver
7. Replace transceiver: If cable swap doesn't fix
8. Do NOT proceed until counter is zero

---

### PCIe Uncorrectable Errors

**Symptom:** System crash, GPU reset, or NIC falling off the bus.

**Description:** Check kernel logs for PCIe AER uncorrectable errors indicating bus failures

**Command:**

```bash
dmesg | grep -i "uncorrectable"
```

**Expect:** PASS: No output (no uncorrectable errors) | FAIL: "AER: Uncorrectable error" messages present

**Issue:** Physical PCIe bus errors occur from poor card seating with insufficient contact pressure in slot, riser card failure degrading signal quality, signal integrity issues on motherboard PCIe traces, power delivery problems to PCIe slot, or thermal expansion causing intermittent connection. These are hardware-level fatal errors that can cause system crashes.

**Impact:** System crashes requiring reboot, NIC disappearing from OS (falling off bus), data corruption during PCIe transactions, training job failures with kernel panics, and potential for permanent hardware damage. **Severity: Critical** - system stability.

**Fix:**

1. Check logs: `dmesg | grep -iE "aer|pcie.*error"`
2. Reseat NIC: Remove and firmly reinsert
3. Check riser card: Replace if using PCIe riser
4. Try different slot: Test in another PCIe x16 slot
5. Check power: Verify PCIe power connectors secure
6. Update BIOS: May have PCIe compatibility fixes
7. Contact vendor: May indicate motherboard RMA needed

---

### ECN Activity (Explicit Congestion Notification)

**Symptom:** Throughput throttled by DCQCN/CC algorithms.

**Description:** Monitor ECN marking activity - indicates congestion control engagement

**Command:**

```bash
nicctl show rdma queue-pair --state active
```

**Expect:** PASS: Minimal ECN marking | WARN/INFO: High ECN activity indicates congestion

**Issue:** ECN marking indicates fabric congestion where switches mark packets experiencing queue buildup, interpretation differs by mode with RoCE using ECN to prevent drops via DCQCN congestion control algorithm, UEC using ECN to signal path entropy and spraying needs for Swift protocol. High ECN means network core congested from bandwidth oversubscription, hotspot traffic patterns, or background interference.

**Impact:** Throughput throttled as DCQCN reduces sending rate, increased latency from congestion control backoff, reduced effective bandwidth even with links not saturated, and potential training slowdown if congestion chronic. **Severity: Medium** - performance degradation.

**Fix:**

1. For RoCE: ECN normal behavior, prevents drops
2. For UEC: ECN triggers packet spray adjustment
3. If excessive: Evaluate fabric subscription ratios
4. Check for interference: Identify background traffic
5. Review traffic patterns: May need load balancing

---

### Why RSFEC_UNCORRECTABLE_WORD Must Be Zero

**Critical Requirement**: Any non-zero value in `RSFEC_UNCORRECTABLE_WORD` indicates **data loss** and **must be resolved** immediately. Uncorrectable errors occur when the **number of bit errors exceeds FEC's correction capacity**.

**Troubleshooting Process:**

1. **Identify Failing Port**: `nicctl show port statistics`
2. **Inspect Connectors**: Check optical power, clean fiber.
3. **Check Cable**: Bend radius, defects.
4. **Test Components**: Swap cable/transceiver/port.
5. **Clear & Verify**: `nicctl clear port statistics`, wait, check.

---

### Orphaned Processes

**Symptom:** New jobs fail to start or bandwidth is strangely split.

**Description:** Check for orphaned benchmark/test processes consuming NIC resources

**Command:**

```bash
ps -aux | grep -E "ib_write_bw|rccl_perf"
```

**Expect:** PASS: No output (no orphaned processes) | FAIL: Process list returned showing zombie benchmarks

**Issue:** Orphaned RDMA processes from crashed or interrupted benchmark/test jobs continue holding resources where processes failed to cleanup on exit, RDMA Queue Pairs remain allocated consuming NIC memory, network bandwidth split between orphaned and new jobs, and processes may hold locks preventing new connections. Common after Ctrl-C interrupted tests.

**Impact:** New training jobs fail to start with resource allocation errors, available bandwidth reduced as orphans consume share, NIC resource exhaustion blocking new connections, and mysterious performance degradation from hidden background load. **Severity: Medium** - resource exhaustion.

**Fix:**

1. List orphaned processes: `ps -aux | grep -E "ib_write_bw|rccl|perftest"`
2. Kill orphans: `pkill -9 ib_write_bw`
3. Reset RDMA if needed: `systemctl restart rdma`
4. Verify resources freed: `nicctl show rdma queue-pair`
5. For persistent issues: Reboot to fully clear state

---

### RDMA Queue Pair Resource Health

**Symptom:** Slow connection establishment; "Out of memory" errors.

**Description:** Monitor RDMA Queue Pair allocation to detect resource leaks

**Command:**

```bash
rdma res show qp -d
```

**Expect:** PASS: <100 QPs normal operation | FAIL: >100 QPs indicates leak

**Issue:** Resource leak from Queue Pairs not properly destroyed when connections terminate consuming NIC context memory where crashed applications leave QPs allocated, driver bugs prevent cleanup, or orphaned processes maintain allocations. Each QP consumes precious NIC memory limiting new connections.

**Impact:** Slow connection establishment as NIC runs out of contexts, "Out of memory" errors blocking new training jobs, NIC resource exhaustion requiring reboot to clear, and degraded performance as memory pressure affects all operations. **Severity: Medium** - resource exhaustion over time.

**Fix:**

1. Check QP count: `rdma res show qp -d | wc -l`
2. Identify owners: `rdma res show qp` for process IDs
3. Restart RDMA service: `systemctl restart rdma`
4. If persists: Reboot node to fully clear state
5. Monitor for leak: Track QP count over time

---

### Diagnostic Logging Format

All FAIL and WARN conditions generate detailed diagnostics in the `detail_log` file with this consistent structure:

```text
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

| Tool               | Focus Area       | When to Use                                                  |
| ------------------ | ---------------- | ------------------------------------------------------------ |
| `nicctl`           | Hardware/QoS     | Checking for BDF, port stats, and Pollara-specific settings. |
| `ibstat`           | RDMA Layer       | Verifying `ionic_` state is ACTIVE and rate is 400G.         |
| `ib_write_bw`      | Throughput       | Measuring actual point-to-point Gbps performance.            |
| `ethtool -m`       | Cables/EEPROM    | Checking transceiver temperature, vendor, and serials.       |
| `perfquery`        | Signal Integrity | Generic InfiniBand counter check (symbol errors).            |
| `rdma res show qp` | Resource Health  | Checking for stuck queue pairs and connections.              |

---

### Feature Matrix: Functionality & Implementation

The following table maps requested fabric diagnostics features to their implemented equivalents in this toolset.

| Functionality           | Description                                                                  | Status          | Implementation Method                                                     |
| :---------------------- | :--------------------------------------------------------------------------- | :-------------- | :------------------------------------------------------------------------ |
| **Fabric Discovery**    | Sweeps the fabric and collects info from Switches, NICs, and Routers.        | **Implemented** | Distributed LLDP + Global Aggregation (`switch_info` + `fabric_check.py`) |
| **Duplicated GUIDs**    | Checks and reports duplicated Node and Port GUIDs/MACs in the fabric.        | **Implemented** | Global Check of MACs/GUIDs in `fabric_check.py`                           |
| **Link Width/Speed**    | Checks that fabric links are operating at maximum supported speed and width. | **Implemented** | PCIe Gen4x16 & 400G link rate verification in `nic_debug.yaml`.           |
| **Virtualization Info** | Dumps virtualization information (SR-IOV VFs) from channel adaptors.         | **Implemented** | SR-IOV VF Configuration Scan in `nic_debug.yaml`.                         |
| **BER Test**            | Reports links with high Bit Error Rate (BER).                                | **Implemented** | Symbol Error Rate monitoring in `nic_debug.yaml`.                         |
| **Dump PCI Data**       | Dumps PCIe speed, width, and device information from servers.                | **Implemented** | `lspci` validation in `nic_debug.yaml`.                                   |
| **Dump Cable Info**     | Dumps Transceiver EEPROM data (Vendor, Serial, Temp).                        | **Implemented** | `ethtool -m` dump in `nic_debug.yaml`.                                    |
| **Dump PHY Info**       | Dumps physical layer information and signal integrity stats.                 | **Implemented** | `nicctl` and `show interface counters` integration.                       |

---

## Future Enhancements (Missing Features)

The following features require a centralized controller or specific hardware support not currently present:

- [ ] **Routing Correctness / Credit-Loops**: Requires a global routing solver/verifier to analyze switch tables.
- [ ] **SHARP / SHIELD Trees**: Specific to propriety In-Network Computing features; not currently accessible via standard shells.
- [ ] **IB Partition Checks**: P_Key table validation is specific to InfiniBand; equivalent VLAN/VXLAN validation is not yet implemented.
- [ ] **Real-time Event Monitoring**: The current toolset is snapshot-based. A daemonized collector would be needed for real-time traps.
