# AINIC_DEBUG.md

## Overview

This document provides guidance for diagnosing AMD Pollara (AINIC) RDMA network performance issues. It includes a high-level summary table for fast field triage followed by detailed sections that explain each check, issue, and fix in depth.

## Diagnostics Checks

| Check                                                                                               | Symptom                                               | Likely Cause                                                 | Diagnostic Command                                | Typical Fix                                                            |
| :-------------------------------------------------------------------------------------------------- | :---------------------------------------------------- | :----------------------------------------------------------- | :------------------------------------------------ | :--------------------------------------------------------------------- |
| [NUMA/PCIe Topology](#numa-and-pcie-topology)                                                       | Unstable throughput, high latency                     | NUMA balancing misplacing memory; NIC and GPU not co-located | `cat /proc/sys/kernel/numa_balancing`             | Disable NUMA balancing and co-locate NIC/GPU on same NUMA node         |
| [ACS](#acs-configuration)                                                                           | Intermittent RDMA performance or failures             | PCIe traffic redirected through CPU due to ACS isolation     | `sudo lspci -vvv \| grep -i acsctl`               | Disable ACS via BIOS or kernel boot args                               |
| [CPU Performance Mode](#cpu-performance-mode)                                                       | Degraded bandwidth (~30% loss)                        | CPU governor set to powersave/ondemand                       | `cpupower frequency-info \| grep performance`     | Set governor to `performance` via `cpupower`                           |
| [Ulimits (File Descriptors)](#ulimits-open-file-descriptors-and-locked-memory-for-rccl-performance) | Job hangs or fails with resource exhaustion           | Default `nofile` limit (1024) too low for RCCL               | `ulimit -Sn; ulimit -Hn`                          | Increase `nofile` to 1M+, `memlock` to `unlimited`                     |
| [Transparent Hugepages](#transparent-hugepages)                                                     | Unpredictable RDMA performance                        | THP causes memory fragmentation and page faults              | `cat /sys/kernel/mm/transparent_hugepage/enabled` | Disable THP for consistent RDMA memory access                          |
| [IRQ Affinity](#irq-affinity-for-rdma-devices)                                                      | Unbalanced CPU load, degraded throughput              | RDMA interrupts not distributed across CPUs                  | `cat /proc/interrupts \| grep rdma`               | Configure IRQ affinity via `perf-config.sh`                            |
| [Pollara Ionic Driver](#pollara-ionic-driver-check)                                                 | No RDMA devices found, rdma link empty                | Ionic driver not loaded or blacklisted                       | `lsmod \| grep ionic`                             | Manually load driver via `sudo modprobe ionic`                         |
| [Pollara Ionic Conflict](#pollara-ionic-conflict-check)                                             | ERROR: Failed to uninstall module 'ionic_driver_dkms' | Conflict with amdgpu module                                  | `lsmod \| grep amdgpu`                            | Temporarily disable amdgpu module by `sudo modprobe -r amdgpu`         |
| [TAWK-IPC Conflict](#pollara-and-tawk-ipc-dkms-driver-conflict)                                     | DKMS build failures, package install errors           | TAWK-IPC module build conflict with other DKMS modules       | `dkms status \| grep tawk-ipc`                    | Remove and cleanly reinstall TAWK-IPC module                           |
| [Firmware \& Host Software](#nic-firmware-and-host-software)                                        | Low link rate or missing NIC telemetry                | Firmware mismatch or outdated NIC host package               | `sudo nicctl show version host-software`          | Upgrade to validated firmware/host software pair                       |
| [QoS/PFC Config](#qos-and-pfc-configuration-divergence-check)                                       | Packet loss, degraded RDMA performance                | Switch/Host QoS mismatch or config lost on reboot            | `sudo nicctl show qos`                            | Audit and reapply QoS/PFC settings via `nicctl` (compare across nodes) |
| [PCIe Relaxed Ordering](#pcie-relaxed-ordering)                                                     | Reduced DMA throughput, increased PCIe latency        | Relaxed ordering disabled causes strict transaction ordering | `sudo nicctl show port \| grep "pcie_relaxed"`    | Enable PCIe relaxed ordering via `nicctl` for optimal DMA performance  |
| [NIC Health \& Counters](#nic-link-health-and-counters)                                             | Dropped packets, unstable link                        | Link congestion or buffer overflows                          | `sudo nicctl show port statistics \| grep PAUSE`  | Clear counters, inspect switch buffer settings                         |
| [ECN/CNP](#ecn-and-cnp-behavior)                                                                    | Throughput drops under moderate load                  | ECN congestion triggers too frequently                       | `sudo nicctl show rdma queue-pair --state active` | Tune ECN and switch queue thresholds                                   |
| [NIC Autonegotiation](#nic-autonegotiation)                                                         | Degraded bandwidth, link downgrade to lower rate      | Autoneg allows NIC to negotiate down to slower speeds        | `ethtool ${IFACE} \| grep -E "Auto-negotiation"`  | Disable autoneg and force 200G speed with full duplex                  |
| [MTU Configuration](#maximum-transmission-unit-mtu-configuration)                                   | Reduced throughput, packet fragmentation              | MTU not set to 9000 (jumbo frames disabled)                  | `ip link show ${IFACE} \| grep mtu`               | Set MTU to 9000 for all RDMA interfaces to enable jumbo frames         |
| [RDMA Connectivity](#rdma-connectivity-check-rping)                                                 | Connection refused, resolution failed                 | GID mismatch, subnet manager down, or firewall               | `rping -c -a ${SERVER_IP} -v`                     | Verify IP/GID mapping, check firewalls, restart SM                     |
| [Single-Card RDMA](#single-card-single-host-rdma)                                                   | Loopback test failure (cqe error)                     | Stale QP state or driver hang                                | `ib_write_bw -d rdma0` (loopback)                 | Clear NIC state, reload driver if needed (loopback test)               |
| [RCCL Library Path](#rccl-and-ld_library_path)                                                      | "rq is empty" or hang before benchmark run            | Missing or mislinked RCCL shared libraries                   | `ldconfig -p \| grep librccl`                     | Set correct `LD_LIBRARY_PATH`, source `setup_env.sh`                   |
| [MPI/RCCL Integration](#mpi-openmpi--rccl-integration)                                              | Job fails or hangs on launch                          | Mismatched MPI library or UCX versions                       | `ldd $(which mpirun)`                             | Use consistent MPI, rebuild OpenMPI cleanly                            |
| [Resource Conflicts](#active-rdma-and-system-resource-conflicts)                                    | Repeated hang or degraded performance after tests     | Residual queue pairs or tasks consuming RDMA resources       | `rdma res show qp; ps -as \| grep perf`           | Kill tasks and clear NIC internal state                                |
| [Multi-node Slurm/MPI](#multi-node-mpi-execution)                                                   | Slot allocation or host mismatch                      | Missing hosts or slot mismatch in MPI config                 | `mpirun --hostfile host.list`                     | Define explicit hostfile with correct slots                            |
| [NCCL_IB_HCA_LIST Match](#nccl_ib_hca_list-match)                                                   | RCCL runs but ~2 GB/s bandwidth                       | NCCL_IB_HCA_LIST not matching RDMA devices; fallback to TCP  | `rdma link show`; verify env vs devices           | Set NCCL_IB_HCA_LIST to active RDMA device names (include GID index)   |
| [Collective Performance](#single-node-collective-performance)                                       | Low all_reduce bandwidth within single/multi node     | GPU processes not NUMA-bound or MPI unoptimized              | `all_reduce_perf -b 1M -e 8G -f 2 -g 8 -n 50`     | Bind to NUMA, rebuild rccl-tests with MPI                              |

---

## Detailed Troubleshooting

### NUMA and PCIe Topology

**Command**:

```bash
cat /proc/sys/kernel/numa_balancing
lspci -tv | grep NIC
numactl --hardware
```

**Symptom**:

NUMA balancing allows the kernel to move pages between nodes to improve general CPU locality but creates instability for DMA buffers used by RDMA. Pages may shift between memory domains, forcing the NIC to perform remote memory access across interconnect links. When NICs and GPUs are placed on different NUMA sockets, data transfers traverse inter-socket paths, adding latency and throttling PCIe throughput.

**Issue**:

Cross-NUMA memory access or PCIe topology not aligned.

**Fix**:

Disable NUMA balancing and co-locate GPU and NIC devices under the same NUMA node. Validate locality using `lstopo` and reboot if BIOS-level reconfiguration is required.

```bash
echo 0 | sudo tee /proc/sys/kernel/numa_balancing

# or
# Modify GRUB to include numa_balancing=disable
```

---

### ACS Configuration

**Command**:

```bash
sudo lspci -vvv | grep -i acsctl | grep +
```

**Symptom**:

ACS (Access Control Services) restrict direct PCIe peer memory transactions, forcing packets to route through the CPU complex or memory controller. This increases memory latency and consumes CPU bandwidth, undermining RDMA’s direct memory semantics. Many workloads experience severe bandwidth loss or fail to enable GPU-direct RDMA paths when these features are active. For performance testing with perftest and RCCL, ACS should be disabled for optimal and consistent performance. If virtualization is not needed for this implementation, ACS can be permanently disabled in the BIOS for improved performance. In addition to disabling ACS in BIOS, it can temporarily be disabled in the system via software.

**Issue**:

Excessive PCIe latency or “peer memory mapping not enabled.”

**Fix**:

To temporarily disable ACS, use the script linked at: [https://github.com/ROCm/cluster-networking/blob/main/general_scripts/dis_acs.sh](dis_acs.sh) This change will only take effect on the system until it is rebooted.

Disable ACS either in BIOS or throught the following:

```bash
# Disable ACS for a specific interface
IFACE="rdma0"
BDF=$(ethtool -i ${IFACE} | grep bus-info | awk '{print $2}')
sudo setpci -v -s ${BDF} ECAP_ACS+0x6.w=0000
```

---

### CPU Performance Mode

**Command**:

```bash
cpupower frequency-info | grep "performance"

# or
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort -u
```

**Symptom**:

If the CPU governor is not set to "performance," bandwidth for workloads like allreduce with 256MB message size can degrade by about 30%. This occurs because lower-performance governors allow CPU frequency scaling that reduces peak compute and memory throughput, negatively impacting RDMA efficiency.

**Issue**:

Reduced bandwidth or degraded performance in communication-intensive workloads such as allreduce.

**Fix**:

Set all CPUs to performance governor:

```bash
sudo cpupower frequency-set -r -g performance

# or
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor

# or
echo 'governor="performance"' | sudo tee /etc/sysconfig/cpupower && sudo systemctl enable --now cpupower.service

# or
# Modify GRUB to include cpufreq.default_governor=performance
```

---

### Ulimits: Open File Descriptors and Locked Memory for RCCL Performance

**Command**:

```bash
# Check current soft and hard limits for nofile and memlock
ulimit -Sn  # Soft limit for open files
ulimit -Hn  # Hard limit for open files
ulimit -Sl  # Soft limit for locked memory
ulimit -Hl  # Hard limit for locked memory

# View existing limits.conf entries relevant to memlock and nofile
grep -E "nofile|memlock" /etc/security/limits.conf /etc/security/limits.d/*
```

**Symptom**:

Default maximum open file descriptors (typically 1024) and locked memory limits are insufficient for RDMA alltoall RCCL benchmarks which open many files/sockets concurrently and pin large amounts of GPU memory. Tests may fail or degrade because processes hit the "too many open files" system limit or cannot lock sufficient memory for RDMA operations, causing IPC and RDMA resource exhaustion.

**Issue**:

Failures or hangs in collective communication workloads attributed to file/socket limit exhaustion or memory locking failures, with messages about failed resource allocation.

**Fix**:

Increase both soft and hard limits for `nofile` (open files) to high values (e.g., 1,048,576) and `memlock` (locked memory) to `unlimited` in `/etc/security/limits.conf` or custom files under `/etc/security/limits.d/`. This ensures RDMA and PCIe memory locking can succeed and RCCL alltoall runs without file descriptor exhaustion.

```bash
# Recommended permanent increase for RCCL alltoall tests
cat <<EOF | sudo tee /etc/security/limits.d/99-rdmalimits.conf

*               soft    memlock         unlimited
*               hard    memlock         unlimited
*               soft    nofile          1048576
*               hard    nofile          1048576
root            soft    memlock         unlimited
root            hard    memlock         unlimited
root            soft    nofile          1048576
root            hard    nofile          1048576
EOF

# After applying, re-login or reboot nodes to apply the limits
```

---

### Transparent Hugepages

**Command**:

```bash
cat /sys/kernel/mm/transparent_hugepage/enabled

# Or use rccl_diag.sh
./scripts/test/rccl_diag.sh | grep "Transparent Hugepages"
```

**Symptom**:

Transparent Hugepages (THP) can cause unpredictable performance for RDMA workloads. While THP aims to improve performance by using larger memory pages, it can introduce memory fragmentation, page faults during critical operations, and unpredictable latency spikes. For RDMA and GPU workloads that require deterministic memory access patterns, THP should typically be disabled.

**Issue**:

Inconsistent RDMA performance, occasional high-latency spikes, or memory allocation delays.

**Fix**:

Disable THP for consistent RDMA performance:

```bash
# Temporary disable (until reboot)
echo never | sudo tee /sys/kernel/mm/transparent_hugepage/enabled
echo never | sudo tee /sys/kernel/mm/transparent_hugepage/defrag

# Permanent disable via GRUB
sudo sed -i 's/GRUB_CMDLINE_LINUX="/GRUB_CMDLINE_LINUX="transparent_hugepage=never /' /etc/default/grub
sudo update-grub
sudo reboot
```

---

### IRQ Affinity for RDMA Devices

**Command**:

```bash
# View interrupt assignments for RDMA devices
cat /proc/interrupts | grep -i rdma
cat /proc/interrupts | grep -i ionic

# Check IRQ affinity for specific interrupt
for irq in $(grep -i rdma /proc/interrupts | awk '{print $1}' | tr -d ':'); do
  echo "IRQ $irq: $(cat /proc/irq/$irq/smp_affinity_list 2>/dev/null || echo 'unavailable')"
done

# Or use rccl_diag.sh
./scripts/test/rccl_diag.sh | grep "IRQ Affinity"
```

**Symptom**:

By default, IRQs (interrupts) for RDMA devices may be handled by a single CPU core or poorly distributed across cores. This creates CPU bottlenecks where one core becomes overloaded with interrupt processing while others remain idle. For high-bandwidth RDMA workloads, improper IRQ distribution leads to:

- Unbalanced CPU utilization
- Reduced aggregate throughput
- Increased interrupt latency
- CPU saturation on specific cores

**Issue**:

Degraded RDMA performance, high CPU usage on specific cores (visible in `top` or `htop`), or reduced aggregate bandwidth in multi-QP workloads.

**Fix**:

Distribute RDMA interrupts across CPU cores, ideally on the same NUMA node as the NIC.

```bash
# Manually set IRQ affinity
# Example: Set IRQ 45 to CPU cores 0-7 on NUMA node 0
echo 0-7 | sudo tee /proc/irq/45/smp_affinity_list

# Set for all RDMA device IRQs
for irq in $(grep -i rdma /proc/interrupts | awk '{print $1}' | tr -d ':'); do
  echo 0-7 | sudo tee /proc/irq/$irq/smp_affinity_list
done
```

**Best Practices:**

- Bind IRQs to cores on the same NUMA node as the RDMA device
- Spread IRQs across multiple cores to avoid bottlenecks
- Avoid cores used for critical application threads
- Use `numactl --hardware` to identify NUMA topology
- Consider using `irqbalance` service for automatic distribution (though manual tuning often yields better results)

---

### Pollara Ionic Driver Check

**Command**:

```bash
lsmod | grep -w ionic
modinfo ionic
sudo modprobe -v ionic
```

**Symptom**:

If the Pollara ionic driver (`ionic`) is not loaded, the `rdma link` command will show no RDMA devices, leading to misleading "No RDMA devices found" errors. This often occurs if the driver module was blacklisted or failed to load at boot.

**Issue**:

`rdma link` returns no output or `ibv_devices` fails to find devices.

**Fix**:

Manually load the ionic driver:

```bash
sudo modprobe ionic
```

---

### Pollara Ionic Conflict Check

**Command**:

```bash
lsmod | grep amdgpu
```

**Symptom**:

ERROR: Failed to uninstall module 'ionic_driver_dkms'

**Issue**:

Conflicts between the amdgpu kernel driver and other drivers (often referred to as ionic or conflicting network/system drivers) usually stem from issues with kernel module loading and proprietary software conflicts.

**Fix**:

Temporarily disable the amdgpu module before retrying uninstall or upgrade:

```bash
sudo modprobe -r amdgpu
```

---

### Pollara and TAWK-IPC DKMS Driver Conflict

**Command**:

```bash
# Check DKMS status for tawk-ipc
dkms status | grep tawk-ipc

# If tawk-ipc build fails when adding other DKMS modules, check pending dpkg tasks
sudo dpkg --configure -a
```

**Symptom**:

The Pollara NIC driver stack installed by nicctl depends on the tawk-ipc DKMS module, which has build conflicts when adding new DKMS modules such as amdgpu or vastnfs. The underlying problem is that the tawk-ipc DKMS module fails to build or install cleanly, leaving the system in a partially configured state that interferes with adding or upgrading other DKMS modules.

This conflict stems from kernel module dependencies and package management ordering. Without resolving it, attempts to install or update AMD GPU or NFS-related DKMS modules fail, potentially breaking RDMA capabilities or GPU acceleration.

**Issue**:

DKMS build errors typically include messages about tawk-ipc failing, and dpkg stuck with partially configured packages. Subsequent kernel or driver updates revert to older states or do not update cleanly.

**Fix**:

Removing tawk-ipc first, updating system packages and bootloader, then reinstalling tawk-ipc avoids DKMS conflicts and ensures stable kernel module deployment.

```bash
# Check version and set variable
dkms status | grep tawk-ipc
dkms status | grep pds
export AINIC_VERSION="1.117.5.a.45" # Replace with actual version from above command

# Unistall ainic bundle
sudo ./install.sh --uninstall

# Remove tawk-ipc
sudo dkms remove tawk-ipc/${AINIC_VERSION} --all
sudo dkms remove pds/${AINIC_VERSION} --all

# Reinstall grub and regenerate grub configuration
sudo dpkg --configure -a
sudo grub-install --target=x86_64-efi --efi-directory=/boot/efi --bootloader-id=ubuntu
sudo update-grub
sudo reboot

# After reboot, rebuild and install tawk-ipc module:
# Ensure AINIC_VERSION is set again after reboot
export AINIC_VERSION="1.117.5.a.45" # Replace with actual version from above command
sudo dkms build -m tawk-ipc -v ${AINIC_VERSION}
sudo dkms install -m tawk-ipc -v ${AINIC_VERSION}
sudo modprobe tawk-ipc
```

---

### NIC Firmware and Host Software

**Command**:

```bash
sudo nicctl show version host-software
sudo nicctl show port
```

**Symptom**:

RDMA frameworks rely on consistent ABI and feature exposure between NIC firmware and host drivers. If firmware revisions are older than host utilities, expected attributes or queues may not exist, resulting in negotiation mismatches. This can cause degraded throughput, link negotiation instability, or RDMA queue allocation failures.

**Issue**:

Host and NIC software versions mismatch or missing features.

**Fix**:

Reflash or re-install the validated firmware bundle matched to the current driver version. Use `nicctl` post-update to verify compatibility.

---

### QoS and PFC Configuration Divergence Check

**Command**:

```bash
# Assumes host.list contains cluster hostnames/IPs
HOST_LIST=$(cat host.list); HOST_LIST=${HOST_LIST//$'\n'/,}; HOST_LIST=${HOST_LIST// slots=/\:}; IFS=',' read -ra hosts <<< "$HOST_LIST"

for host_entry in "${hosts[@]}"; do
  host=${host_entry%%:*}
  ssh "$host" "sudo nicctl show qos > /tmp/nicctl_qos.$host"
  rsync -az "$host:/tmp/nicctl_qos.$host" /tmp/
done

# Create baseline signature from server's own QoS output
awk '/NIC/ {bdf=$NF} /DSCP/ {print bdf,$0}' /tmp/nicctl_qos."${host[0]}" | sed -e 's/^[[:space:]]*//' > /tmp/nicctl_qos.baseline

# Generate signature and diff for each client file against baseline with trimmed leading spaces
for file in /tmp/nicctl_qos.*; do
  awk '/NIC/ {bdf=$NF} /DSCP/ {print bdf,$0}' "$file" > "${file}.sig"
  if diff -u /tmp/nicctl_qos.baseline "${file}.sig" | sed -e 's/^[[:space:]]*//' > /dev/null; then
    echo "No diff for $file"
  else
    echo "Diff found for $file"
    diff -u /tmp/nicctl_qos.baseline "${file}.sig"
  fi
done

# Clean up temporary files
rm /tmp/nicctl_qos.*
```

**Symptom**:

Mismatch between leaf switch QoS / PFC settings and host NIC QoS/PFC configurations causes degraded RDMA performance and potential packet loss. Newly provisioned nodes (e.g., re-image or reboot) frequently lose modifications made by nicctl, requiring re-application for cluster stability.

**Fix**:

Regularly audit QoS/PFC settings using the above script. Reapply nicctl QoS/PFC configurations as needed and work with infrastructure teams to ensure configs persist after reboots or re-images. Persistence of QoS/PFC settings may require coordination with switch/host vendors.

---

### PCIe Relaxed Ordering

**Command**:

```bash
# Check PCIe relaxed ordering status for all NICs
sudo nicctl show port | grep -E "NIC|pcie_relaxed_ordering"

# Alternative: Check for specific NIC
sudo nicctl show port | awk '/NIC/{nic=$NF} /pcie_relaxed_ordering/{print nic, $0}'

# Verify via lspci for PCIe device capabilities
for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do
  BDF=$(ethtool -i "$iface" | grep bus-info | awk '{print $2}')
  echo "Interface: $iface (BDF: $BDF)"
  sudo lspci -vvv -s "$BDF" | grep -i "RelaxedOrd"
done
```

**Symptom**:

PCIe Relaxed Ordering (RO) is a critical optimization for high-bandwidth DMA (Direct Memory Access) operations used by RDMA NICs. When relaxed ordering is **disabled**, the PCIe bus enforces strict transaction ordering, meaning each memory write must complete before the next begins. This creates significant performance bottlenecks:

- **Reduced DMA throughput**: Sequential transaction enforcement prevents pipelining of memory operations, limiting PCIe bandwidth utilization
- **Increased latency**: Each transaction waits for previous completions, adding cumulative delays that compound during burst transfers
- **Poor PCIe efficiency**: The PCIe link cannot leverage posted write buffering and out-of-order completion mechanisms
- **RDMA performance degradation**: RDMA write operations rely heavily on efficient DMA, and strict ordering can reduce effective bandwidth by 20-40%

When relaxed ordering is **enabled**, the PCIe controller can reorder transactions for optimal bus efficiency while maintaining memory consistency guarantees required by the software model. This allows:

- Maximum PCIe link utilization through transaction pipelining
- Reduced overall latency for bulk data transfers
- Better alignment with RDMA zero-copy semantics
- Improved GPU-Direct RDMA performance when NICs and GPUs exchange data

For AMD Pollara (AINIC) NICs, relaxed ordering should always be enabled to achieve optimal RDMA performance. Most modern server platforms support RO, but it may be disabled by default in firmware or require explicit driver configuration.

**Issue**:

PCIe relaxed ordering shown as `Disabled` in `nicctl show port` output, or RDMA bandwidth significantly below expected values despite proper network and system configuration.

**Fix**:

Enable PCIe relaxed ordering for each NIC interface:

```bash
# Enable relaxed ordering for all NIC ports
sudo nicctl set port pcie_relaxed_ordering Enabled

# Verify the setting was applied
sudo nicctl show port | grep -E "NIC|pcie_relaxed_ordering"

# Alternatively, enable for a specific NIC by BDF address
# First, identify the BDF address
iface="rdma0"
BDF=$(ethtool -i ${iface} | grep bus-info | awk '{print $2}')

# Then enable relaxed ordering for that specific NIC
sudo nicctl -pci ${BDF} set port pcie_relaxed_ordering Enabled

# Reboot may be required for changes to take full effect
# sudo reboot
```

**Persistence:**
The `nicctl` PCIe relaxed ordering setting should persist across reboots as it modifies NIC firmware configuration. However, firmware updates or NIC resets may revert this setting. To ensure persistence:

```bash
# Add to a post-boot validation script
cat <<'EOF' | sudo tee /usr/local/bin/check-pcie-relaxed-ordering.sh
#!/bin/bash
# Verify and enforce PCIe relaxed ordering for all RDMA NICs
for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do
  BDF=$(ethtool -i "$iface" | grep bus-info | awk '{print $2}')
  STATUS=$(sudo nicctl -pci "$BDF" show port | grep pcie_relaxed_ordering | awk '{print $NF}')

  if [[ "$STATUS" != "Enabled" ]]; then
    echo "Enabling PCIe relaxed ordering for $iface (BDF: $BDF)"
    sudo nicctl -pci "$BDF" set port pcie_relaxed_ordering Enabled
  else
    echo "PCIe relaxed ordering already enabled for $iface (BDF: $BDF)"
  fi
done
EOF

sudo chmod +x /usr/local/bin/check-pcie-relaxed-ordering.sh

# Optionally, create a systemd service to run on boot
sudo tee /etc/systemd/system/pcie-relaxed-ordering.service > /dev/null <<'EOF'
[Unit]
Description=Ensure PCIe Relaxed Ordering is enabled for RDMA NICs
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/check-pcie-relaxed-ordering.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable pcie-relaxed-ordering.service
sudo systemctl start pcie-relaxed-ordering.service
```

---

### NIC Link Health and Counters

**Command**:

```bash
rdma link show
sudo nicctl show port statistics | grep -E "PAUSE|ERR|DROP"
```

**Symptom**:

Excessive PAUSE frames or link resets suggest network congestion, flow control imbalance, or hardware signal issues. When NIC internal buffers stall, RDMA completions delay and latency increases sharply. Long runs can further expose this through climbing PAUSE counters or link renegotiation events.

**Issue**:

Link not UP, high pause frames, or dropped packets.

**Fix**:

Check switch-side flow control policies, transceiver health, and cable quality. Clear counters and re-run load tests to confirm correction.

---

### ECN and CNP Behavior

**Command**:

```bash
sudo nicctl show rdma queue-pair --state active | grep -i ECN
sudo nicctl show rdma queue-pair --raw | grep -i "cnp\|ecn" | grep -v "0x0"
```

**Symptom**:

Excessive ECN or CNP activity introduces premature transmission rate throttling. This can occur when traffic exceeds switch thresholds set for DCTCP queues, or when hardware interprets transient bursts as congestion. Overly sensitive ECN configuration can drop throughput by 20–60 percent in tight loops.

**Issue**:

Frequent ECN marks and noticeable performance dips.

**Fix**:

Adjust ECN marking thresholds on switches, use larger buffer allocations, and ensure Pollara NIC firmware uses adaptive congestion response rather than immediate throttling.

---

### NIC Autonegotiation

**Command**:

```bash
sudo nicctl show port | grep "Auto negotiation"

# or
# Check autonegotiation status for specific interface
ethtool ${IFACE} | grep -E "Auto-negotiation|Speed|Duplex"

# Example for interface rdma0
ethtool rdma0 | grep -E "Auto-negotiation|Speed|Duplex"

# Check all RDMA interfaces
for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do
  echo "Interface: $iface"
  ethtool "$iface" | grep -E "Auto-negotiation|Speed|Duplex"
done
```

**Symptom**:

When autonegotiation is enabled, the NIC may downgrade its link speed from the optimal 400Gb/s to lower rates (e.g., 200Gb/s, 100Gb/s, 50Gb/s, or even 10Gb/s) depending on cable quality, switch negotiation, or environmental factors. This can occur dynamically during operation, leading to unpredictable and degraded RDMA performance. For high-performance RDMA workloads, the link speed must remain fixed at 200G with full duplex to ensure consistent throughput and avoid latency spikes caused by link renegotiation events.

Autonegotiation can also introduce instability during heavy loads, as the link may attempt to renegotiate mid-transfer, potentially causing: Temporary connection drops, Increased latency, Reduced aggregate bandwidth, RDMA timeout errors.

**Issue**:

Reduced link speed (below 400000 Mb/s), inconsistent bandwidth measurements, or autonegotiation shown as "on" in ethtool output.

**Fix**:

Disable autonegotiation and explicitly set the link speed to 200G with full duplex mode:

```bash
# For a specific interface (e.g., rdma0)
iface="rdma0"
sudo ethtool -s "$iface" autoneg off speed 400000 duplex full

# Verify the settings
ethtool "$iface" | grep -E "Auto-negotiation|Speed|Duplex"
```

Or for all RDMA interfaces:

```bash
# Apply to all RDMA interfaces
for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do
  echo "Configuring interface: $iface"
  sudo ethtool -s "$iface" autoneg off speed 400000 duplex full
done
```

**Persistence:**
The ethtool settings are not persistent across reboots. To make them permanent, create a systemd service or add them to network configuration:

```bash
# Create systemd service for persistent ethtool settings
sudo tee /etc/systemd/system/rdma-ethtool.service > /dev/null <<'EOF'
[Unit]
Description=Configure RDMA NIC ethtool settings
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/bash -c 'for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do ethtool -s "$iface" autoneg off speed 400000 duplex full; done'
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

# Enable and start the service
sudo systemctl enable rdma-ethtool.service
sudo systemctl start rdma-ethtool.service
```

---

### Maximum Transmission Unit (MTU) Configuration

**Command**:

```bash
# Check MTU for all interfaces
sudo nicctl show port | grep "MTU"

# Or
# Check MTU for specific interface
ip link show ${IFACE} | grep mtu

# Example for interface rdma0
ip link show rdma0 | grep mtu

# Check all RDMA interfaces
for dir in /sys/class/infiniband/*/device/net/*; do
  iface=$(basename "$dir")
  echo "Interface: $iface"
  ip link show "$iface" | grep mtu
done
```

**Symptom**:

When the Maximum Transmission Unit (MTU) is not set to 9000, the network interface cannot utilize jumbo frames, which significantly improves performance for RDMA workloads. The default MTU is typically 1500 bytes, which causes:

- **Increased packet fragmentation**: Large RDMA messages are split into many small packets, increasing CPU overhead for packet processing
- **Higher protocol overhead**: More packets mean more headers, reducing effective payload bandwidth
- **Reduced throughput**: Smaller packets increase the number of interrupts and DMA operations, limiting aggregate bandwidth
- **Increased latency**: Additional packet processing and reassembly adds latency to RDMA operations

Jumbo frames (MTU 9000) allow network packets up to 9000 bytes, reducing the number of packets needed for large RDMA transfers. This is particularly important for:

- Large message collective operations (e.g., allreduce, alltoall)
- GPU-Direct RDMA transfers between nodes
- High-bandwidth streaming workloads
- Reducing CPU utilization during network transfers

For AMD Pollara (AINIC) NICs operating at 200G or 400G speeds, MTU 9000 is essential to achieve optimal throughput. Without jumbo frames enabled, you may observe 20-40% bandwidth degradation in RDMA benchmarks.

**Issue**:

MTU shown as 1500 in `ip link show` output instead of 9000, or reduced bandwidth in RDMA performance tests despite proper system configuration.

**Fix**:

Set MTU to 9000 for all RDMA interfaces:

```bash
# For a specific interface (e.g., rdma0)
iface="rdma0"
sudo ip link set "$iface" mtu 9000

# Verify the setting
ip link show "$iface" | grep mtu

# Apply to all RDMA interfaces
for dir in /sys/class/infiniband/*/device/net/*; do
  iface=$(basename "$dir")
  echo "Setting MTU 9000 for interface: $iface"
  sudo ip link set "$iface" mtu 9000
done
```

**Persistence:**
The MTU settings are not persistent across reboots. To make them permanent, configure via network manager or systemd:

```bash
# Create systemd service for persistent MTU settings
sudo tee /etc/systemd/system/rdma-mtu.service > /dev/null <<'EOF'
[Unit]
Description=Configure RDMA NIC MTU to 9000
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/bash -c 'for dir in /sys/class/infiniband/*/device/net/*; do ip link set "$(basename $dir)" mtu 9000; done'
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

# Enable and start the service
sudo systemctl enable rdma-mtu.service
sudo systemctl start rdma-mtu.service
```

**Additional Notes:**

- Ensure that your network switches and all intermediate network devices also support and are configured for MTU 9000
- Mismatched MTU settings between hosts and switches can cause packet drops and connectivity issues
- Verify MTU configuration across the entire RDMA fabric for consistent performance

---

### RDMA Connectivity Check (rping)

**Command**:

```bash
# Server (Node A): sudo rping -s -a ${SERVER_IP} -v
sudo rping -s -a 10.24.16.109 -v

# Client (Node B): sudo rping -c -a ${SERVER_IP} -v
sudo rping -c -a 10.24.16.109 -v
```

**Symptom**:

The `rping` utility, part of the `rdma-core` package, validates RDMA CM (Connection Manager) connectivity between two endpoints. Failure to establish or complete the connection typically reflects problems in the RDMA stack setup such as missing GID configuration, subnet manager inactivity, or improper RDMA device selection. The issue can also occur when the RDMA-capable interface (e.g., `rdma0`) is not bound to the correct IP address or if RoCE traffic is being filtered by the network.

**Issue**:

Typical failures include:

```text
Connection error: Connection refused
rdma_create_ep failed
rdma_resolve_addr() failed: -113
rping: completion error 10
```

These errors indicate the RDMA CM cannot resolve or establish reliable connection paths between the two nodes.

**Fix**:

1. Enable RDMA support on the NIC:

```bash
sudo nicctl -pci $address nvm -setoption support_rdma -value 1 scope 0
```

2. Verify that both nodes list the expected RDMA interfaces:

```bash
rdma link show
```

3. Confirm the IP address-to-GID mapping and active state:

```bash
ibv_devinfo -v | grep -E "hca_id|state|link_layer"
```

4. Ensure that the Subnet Manager (e.g., `opensm`) is active for InfiniBand or that VLAN and PFC settings are correct for RoCE networks.

5. Reconfirm both sides run with matching permissions (root or the same RDMA group) and that `ufw`/`firewalld` is not blocking UDP/TCP ports used for RDMA CM.

6. Retry the test after clearing port statistics:

```bash
sudo nicctl clear port statistics
```

**Expected Result**
When correctly configured, both client and server report:

```text

Ping data match!
Connection verified
```

This confirms the RDMA connection manager, QP setup, and CQ completions are functioning normally across the link.

---

### Single-Card Single-Host RDMA

**Command**:

```bash
PERFTEST_INSTALL_DIR=/opt/perftest/install/bin
$PERFTEST_INSTALL_DIR/ib_write_bw -d rdma0 -F & SERVER_PID=$!
sleep 1
timeout 60 $PERFTEST_INSTALL_DIR/ib_write_bw -d rdma0 --out_json -F 127.0.0.1
kill $SERVER_PID
```

**Symptom**:

This test measures local loopback RDMA write bandwidth between a single Pollara NIC port and itself. The error

```

ionic_comp_msn:1277: cqe with error 10 for 0x1 (msn), qpid 2048 cqid 2049
```

occurs when the RDMA Queue Pair (QP) completion queue reports a transmission or completion error. It typically indicates a mismatch in QP state transitions between the server and client processes or stale RDMA context not fully reset between tests. This is common when queue states persist from prior failed RDMA runs or when NIC internal states are uncleared.

**Issue**:

`ionic_comp_msn:1277: cqe with error 10 for 0x1 (msn), qpid 2048 cqid 2049`

**Fix**:

1. Clear all NIC and pipeline states before rerunning:

```bash
sudo nicctl clear port statistics
sudo nicctl clear pipeline internal state
```

2. Verify the RDMA link and device readiness:

```bash
rdma link show
```

3. Restart the `perf` process with a delay to ensure QPs are reinitialized:

```bash
sleep 5; retry
```

If errors persist, unload and reload the RDMA kernel drivers (`modprobe -r irdma` or `modprobe -r ionic_rdma`) before initiating the test to flush hardware state.

---

### RCCL and LD_LIBRARY_PATH

**Command**:

```bash
sudo ldconfig
ldconfig -p | grep librccl
```

**Symptom**:

Improper LD_LIBRARY_PATH setups or missing RCCL dependencies break shared object resolution for GPU collectives. As a result, the system falls back to non-RDMA or CPU-based data transfers, drastically lowering throughput. These mislinks typically surface during collective initialization or cause library load-time hangs.

**Issue**:

```txt

ionic_poll_recv:956: rq is empty 5
```

**Fix**:

Set correct paths to `LD_LIBRARY_PATH` and verify the correct librccl build package is called:

```bash
export LD_LIBRARY_PATH=/opt/ompi-5.0.8/install/lib:/opt/rccl/build/release:/opt/amd-anp/build
export NCCL_DEBUG=VERSION
```

Then confirm with `ldd` that librccl and related shared objects link correctly.

---

### MPI (OpenMPI / RCCL) Integration

**Command**:

```bash
which mpirun
ldd $(which mpirun)
```

**Symptom**:

MPI compatibility with UCX and RCCL is critical; custom or misaligned builds lead to internal RDMA initialization failures. Inconsistent library symbols result in UCX errors during queue pair setup or RDMA device discovery. The effect manifests as failed job launches, crashes, or silently disabled RDMA pathways that degrade communication efficiency.

**Issue**:

```txt

bash: line 1: /opt/ompi/bin/orted: No such file or directory
rc_iface.c:513  UCX ERROR ibv_create_srq() failed: Operation not supported
```

**Fix**:

Align MPI versions across all nodes, and ensure consistent UCX libraries. Prefer `/usr/bin/mpirun` or rebuild OpenMPI against the ROCm environment stack.

---

### Active RDMA and System Resource Conflicts

**Command**:

```bash
rdma res show qp
ps -as | grep perf
```

**Symptom**:

Residual queue pairs left from terminated benchmarks block available hardware resources and reduce queue allocation efficiency. RDMA queues are finite, so stale entries prevent new jobs from initializing or cause degraded submission latency. Unchecked background processes can consume CPU cores pinned for RDMA threads, masking performance problems as network limitations.

**Issue**:

Job hangs or consistently reduced bandwidth after multiple runs.

**Fix**:

Terminate orphaned benchmark tasks and clear internal NIC state:

```bash
sudo nicctl clear port statistics
sudo nicctl clear pipeline internal state
```

---

### Multi-node MPI Execution

**Command**:

```bash
mpirun --host 10.24.16.109 -np 1 hostname
```

**Symptom**:

Without an explicit hostfile, MPI attempts to auto-allocate ranks based on internal defaults that often mismatch cluster configurations. Missing or inaccurate slot data prevents cross-node RDMA rank registration. This appears as “not enough slots” errors or partial multi-node launches.

**Issue**:

```txt

There are not enough slots available in the system to satisfy...
```

**Fix**:

Create a hostfile listing all participating nodes and slot allocations. Use `--hostfile` for multi-node runs and verify node reachability via `ssh` before launch.

```bash
cat <<EOF > host.list
10.24.16.109 slots=8
10.24.16.110 slots=8
EOF

mpirun --hostfile host.list -np 1 hostname
```

---

### NCCL_IB_HCA_LIST Match

**Command**:

```bash
# List RDMA-capable devices and NCCL config
rdma link show
echo "Configured NCCL_IB_HCA_LIST: $NCCL_IB_HCA_LIST"

# Verify that the interfaces in NCCL_IB_HCA_LIST match active RDMA devices
for dev in $(echo $NCCL_IB_HCA_LIST | tr ',' ' '); do
  rdma link show | grep -q "$dev" && echo "OK: $dev present" || echo "MISMATCH: $dev not found in RDMA devices"
done
```

If your list uses `device:gid` format (e.g. `ionic_0:1`), `rdma link show` prints device names without the GID; strip the `:index` part when verifying, e.g. `dev_base="${dev%%:*}"; rdma link show | grep -q "$dev_base"`.

GID (Global Identifier) is a 128-bit IPv6 address stored in each RDMA device's GID table that identifies the RDMA port for RoCE networking. NCCL/RCCL uses it to determine which RoCEv2 GID entry (and thus which IP address) to use for RDMA communication.

- Each RDMA device (e.g., `ionic_0`, `ionic_1`) has multiple GID entries (typically 8+).
- The number after the colon (e.g., `ionic_0:1`) is the **GID index** — it tells NCCL "use GID index 1 from this HCA's GID table."
- That GID index usually maps to your configured IPv4 RoCEv2 address. Setting `NCCL_IB_HCA_LIST="ionic_0:1,ionic_1:1,..."` ensures NCCL uses the correct RoCE port per device.

**Symptom**:

RCCL AllReduce or AllToAll tests execute successfully but achieve only ~2 GB/s or lower bandwidth on multi-GPU runs. No explicit NCCL errors occur, but performance is degraded due to falling back to the TCP path instead of RDMA.

**Issue**:

`NCCL_IB_HCA_LIST` (or `NCCL_IB_HCA` in some environments) is not aligned with the actual RDMA-capable device names (e.g., `roce0`, `mlx5_0`, `ionic_0`, or `p4p1`). When NCCL cannot find a matching HCA, it silently disables RDMA transport and defaults to TCP sockets, drastically reducing communication throughput.

**Fix**:

1. **Identify active RDMA interfaces**:

```bash
rdma link show | awk '/state ACTIVE/ {print $2}' | tr -d ':'
```

2. **Set NCCL_IB_HCA_LIST to match those device names** (include GID index for RoCE; see below):

```bash
export NCCL_IB_HCA_LIST="ionic_0:1,ionic_1:1"   # Example includes the GID index
# Or if your environment uses NCCL_IB_HCA:
export NCCL_IB_HCA="ionic_0:1,ionic_1:1"
```

3. **Verify environment is propagated for all ranks** (e.g., via MPI or Slurm):

```bash
printenv | grep NCCL_IB_HCA
```

Correcting this variable ensures NCCL/RCCL traffic uses the proper RDMA interfaces, restoring expected bandwidth (e.g., >23 GB/s for typical RCCL allreduce tests).

---

### Single-Node Collective Performance

**Command**:

```bash
all_reduce_perf -b 1M -e 8G -f 2 -g 8 -n 50
```

**Symptom**:

Low or flatlined all_reduce throughput implies poor CPU/GPU binding or incomplete RDMA offload configuration. Often, GPU threads communicate via host memory instead of direct NIC path due to binding misalignment or non-RDMA mode fallback. As the benchmark scales, communication overhead dominates computation time.

**Issue**:

Below expected GB/s or 0-copy message rates.

**Fix**:

Ensure consistent process binding per NUMA node (`--bind-to numa`) and link against MPI libraries compiled with UCX RDMA support.

---

### Multi-Node Collective Performance

**Command**:

```bash
export PATH=/opt/ompi-5.0.8/install/bin:/opt/rocm/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin
export LD_LIBRARY_PATH=/opt/ompi-5.0.8/install/lib:/opt/rccl/build/release:/opt/amd-anp/build
export LD_PRELOAD=/opt/amd-anp/build/librccl-net.so:/opt/rccl/build/release/librccl.so.1.0

cat <<EOF > host.list
10.24.16.109 slots=8
10.24.16.110 slots=8
10.24.16.111 slots=8
10.24.16.112 slots=8
10.24.16.113 slots=8
10.24.16.114 slots=8
10.24.16.115 slots=8
10.24.16.116 slots=8
EOF

HOST_LIST=$(<host.list); HOST_LIST=${HOST_LIST//$'\n'/,}; HOST_LIST=${HOST_LIST// slots=/\:}; echo "HOST_LIST=\"$HOST_LIST\""

mpirun -np 64 --allow-run-as-root \
--hostfile host.list \
--bind-to numa \
-x NCCL_IB_GID_INDEX=1 \
-x NCCL_GDR_FLUSH_DISABLE=1 \
-x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 \
-x NCCL_GDRCOPY_ENABLE=0 \
-x PATH=${PATH} \
-x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
-x NCCL_IB_HCA=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1 \
--mca btl ^vader,openib \
--mca btl_tcp_if_include eno0 \
-x NCCL_IB_QPS_PER_CONNECTION=1 \
-x NCCL_TOPO_DUMP_FILE=/tmp/system_run2.txt \
-x HSA_NO_SCRATCH_RECLAIM=1 \
-x NCCL_IB_TC=104 \
-x NCCL_IB_FIFO_TC=192 \
-x NCCL_IGNORE_CPU_AFFINITY=1 \
-x NCCL_DEBUG=VERSION \
-x NET_OPTIONAL_RECV_COMPLETION=1 \
-x NCCL_IB_USE_INLINE=1 \
-x NCCL_SOCKET_IFNAME=eno0 \
-x IONIC_LOCKFREE=all \
-x NCCL_PXN_DISABLE=0 \
-x RCCL_LL128_FORCE_ENABLE=1 \
${PER_NET_PEER_ARG_OPT_STR} \
${EXT_STR} \
-x LD_PRELOAD="${LD_PRELOAD}" \
/opt/rccl-tests/build/all_reduce_perf -b 1K -e 8G -f 2 -g 1 -n 50
```

**Symptom**:

This test validates multi-host, 8-node, 8-GPU-per-node collective performance across the RDMA fabric. Suboptimal all_reduce throughput or high variation across ranks often indicates congestion, thread affinity misalignment, or incomplete RDMA offload usage by RCCL. The issue may stem from improper NIC binding (different NUMA domains per process), missed `LD_PRELOAD` injection, or incorrect NCCL/RCCL runtime parameters. Using the wrong OpenMPI build or missing UCX optimization flags can also limit transport efficiency.

**Issue**:

Low aggregate bandwidth (below expected ~394 GB/s per node aggregate) or inconsistent completion times across ranks during `all_reduce_perf`. In severe cases, hangs or premature termination can also occur if collective synchronization fails between GPUs or hosts.

**Fix**:

1. Verify environment propagation across nodes and ensure all nodes see identical library paths and binaries:

```bash
mpirun --host ${HOST_LIST} -np 8 hostname; env | grep -E "PATH|LD_LIBRARY_PATH|LD_PRELOAD"
```

2. Confirm NIC and GPU NUMA binding alignment using:

```bash
numactl --hardware
```

Processes should be pinned near NIC-local GPUs. 3. Cleanly rebuild RCCL and rccl-tests with the correct MPI version (e.g., OpenMPI 5.0.x compiled against ROCm’s UCX). 4. Re-run the test after clearing NIC pipelines and verifying no residual QPs:

```bash
sudo nicctl clear pipeline internal state
rdma res show qp
```

---
