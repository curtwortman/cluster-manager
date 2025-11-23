# AINIC_DEBUG.md

## Overview

This document provides guidance for diagnosing AMD Pollara (AINIC) RDMA network performance issues. It includes a high-level summary table for fast field triage followed by detailed sections that explain each check, issue, and fix in depth.

## Troubleshooting Summary Table

| Check Item                | Symptom                                           | Likely Cause                                                   | Diagnostic Command                                 | Typical Fix                                                            |
| :------------------------ | :------------------------------------------------ | :------------------------------------------------------------- | :------------------------------------------------- | :--------------------------------------------------------------------- |
| NUMA/PCIe Topology        | Unstable throughput, high latency                 | NUMA balancing misplacing memory; NIC and GPU not co-located   | `cat /proc/sys/kernel/numa_balancing`              | Disable NUMA balancing and co-locate NIC/GPU on same NUMA node         |
| ACS/IOMMU                 | Intermittent RDMA performance or failures         | PCIe traffic redirected through CPU due to ACS/IOMMU isolation | `lspci -vvv \| grep acsctl`, `dmesg \| grep IOMMU` | Disable IOMMU and ACS via BIOS or kernel boot args                     |
| CPU Performance Mode      | Degraded bandwidth (~30% loss)                    | CPU governor set to powersave/ondemand                         | `cpupower frequency-info \| grep performance`      | Set governor to `performance` via `cpupower`                           |
| Ulimits (File Descriptors)| Job hangs or fails with resource exhaustion       | Default `nofile` limit (1024) too low for RCCL                 | `ulimit -Sn; ulimit -Hn`                           | Increase `nofile` to 1M+, `memlock` to `unlimited`                     |
| Transparent Hugepages     | Unpredictable RDMA performance                    | THP causes memory fragmentation and page faults                | `cat /sys/kernel/mm/transparent_hugepage/enabled`  | Disable THP for consistent RDMA memory access                          |
| IRQ Affinity              | Unbalanced CPU load, degraded throughput          | RDMA interrupts not distributed across CPUs                    | `cat /proc/interrupts \| grep rdma`                | Configure IRQ affinity via `perf-config.sh`                            |
| Firmware \& Host Software | Low link rate or missing NIC telemetry            | Firmware mismatch or outdated NIC host package                 | `sudo nicctl show version host-software`           | Upgrade to validated firmware/host software pair                       |
| NIC Health \& Counters    | Dropped packets, unstable link                    | Link congestion or buffer overflows                            | `nicctl show port statistics \| grep PAUSE`        | Clear counters, inspect switch buffer settings                         |
| ECN/CNP                   | Throughput drops under moderate load              | ECN congestion triggers too frequently                         | `nicctl show rdma queue-pair --state active`       | Tune ECN and switch queue thresholds                                   |
| QoS/PFC Config            | Packet loss, degraded RDMA performance            | Switch/Host QoS mismatch or config lost on reboot              | `nicctl show qos`                                  | Audit and reapply QoS/PFC settings via `nicctl` (compare across nodes) |
| Resource Conflicts        | Repeated hang or degraded performance after tests | Residual queue pairs or tasks consuming RDMA resources         | `rdma res show qp; ps -as \| grep perf`            | Kill tasks and clear NIC internal state                                |
| MPI/RCCL Integration      | Job fails or hangs on launch                      | Mismatched MPI library or UCX versions                         | `ldd $(which mpirun)`                              | Use consistent MPI, rebuild OpenMPI cleanly                            |
| Multi-node Slurm/MPI      | Slot allocation or host mismatch                  | Missing hosts or slot mismatch in MPI config                   | `mpirun --hostfile host.list`                      | Define explicit hostfile with correct slots                            |
| Performance Validation    | Low all_reduce bandwidth                          | GPU processes not NUMA-bound or MPI unoptimized                | `all_reduce_perf -b 1M -e 8G -f 2 -g 8 -n 50`      | Bind to NUMA, rebuild rccl-tests with MPI                              |
| RCCL Library Path         | "rq is empty" or hang before benchmark run        | Missing or mislinked RCCL shared libraries                     | `ldconfig -p \| grep librccl`                      | Set correct `LD_LIBRARY_PATH`, source `setup_env.sh`                   |
| RDMA Connectivity         | Connection refused, resolution failed             | GID mismatch, subnet manager down, or firewall                 | `rping -c -a ${SERVER_IP} -v`                      | Verify IP/GID mapping, check firewalls, restart SM                     |
| Single-Card RDMA          | Loopback test failure (cqe error)                 | Stale QP state or driver hang                                  | `ib_write_bw -d rdma0` (loopback)                  | Clear NIC state, reload driver if needed (loopback test)               |
| TAWK-IPC Conflict         | DKMS build failures, package install errors       | TAWK-IPC module build conflict with other DKMS modules         | `dkms status \| grep tawk-ipc`                     | Remove and cleanly reinstall TAWK-IPC module                           |

---

## Detailed Troubleshooting

### NUMA and PCIe Topology

**Check**

```bash
cat /proc/sys/kernel/numa_balancing
lspci -tv | grep NIC
numactl --hardware
```

**Issue**
NUMA balancing allows the kernel to move pages between nodes to improve general CPU locality but creates instability for DMA buffers used by RDMA. Pages may shift between memory domains, forcing the NIC to perform remote memory access across interconnect links. When NICs and GPUs are placed on different NUMA sockets, data transfers traverse inter-socket paths, adding latency and throttling PCIe throughput.

**Error**
Cross-NUMA memory access or PCIe topology not aligned.

**Fix**
Disable NUMA balancing and co-locate GPU and NIC devices under the same NUMA node. Validate locality using `lstopo` and reboot if BIOS-level reconfiguration is required.

---

### ACS / IOMMU Configuration

**Check**

```bash
sudo lspci -vvv | grep -i acsctl | grep +
sudo dmesg | grep IOMMU
```

**Issue**
ACS (Access Control Services) and IOMMU restrict direct PCIe peer memory transactions, forcing packets to route through the CPU complex or memory controller. This increases memory latency and consumes CPU bandwidth, undermining RDMA’s direct memory semantics. Many workloads experience severe bandwidth loss or fail to enable GPU-direct RDMA paths when these features are active.

**Error**
Excessive PCIe latency or “peer memory mapping not enabled.”

**Fix**
Disable ACS and IOMMU either in BIOS or by adding `amd_iommu=off` to kernel boot arguments. Confirm with `lspci` that ACS bits are disabled.

---

## CPU Performance Mode

**Check**
```bash
cpupower frequency-info | grep "performance"
# or
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort -u
```

**Issue**

If the CPU governor is not set to "performance," bandwidth for workloads like allreduce with 256MB message size can degrade by about 30%. This occurs because lower-performance governors allow CPU frequency scaling that reduces peak compute and memory throughput, negatively impacting RDMA efficiency.

**Error**

Reduced bandwidth or degraded performance in communication-intensive workloads such as allreduce.

**Fix**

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

**Check**

```bash
# Check current soft and hard limits for nofile and memlock
ulimit -Sn  # Soft limit for open files
ulimit -Hn  # Hard limit for open files
ulimit -Sl  # Soft limit for locked memory
ulimit -Hl  # Hard limit for locked memory

# View existing limits.conf entries relevant to memlock and nofile
grep -E "nofile|memlock" /etc/security/limits.conf /etc/security/limits.d/*
```

**Issue**
Default maximum open file descriptors (typically 1024) and locked memory limits are insufficient for RDMA alltoall RCCL benchmarks which open many files/sockets concurrently and pin large amounts of GPU memory. Tests may fail or degrade because processes hit the "too many open files" system limit or cannot lock sufficient memory for RDMA operations, causing IPC and RDMA resource exhaustion.

**Error**
Failures or hangs in collective communication workloads attributed to file/socket limit exhaustion or memory locking failures, with messages about failed resource allocation.

**Fix**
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

### NIC Firmware and Host Software

**Check**

```bash
sudo nicctl show version host-software
sudo nicctl show port
```

**Issue**
RDMA frameworks rely on consistent ABI and feature exposure between NIC firmware and host drivers. If firmware revisions are older than host utilities, expected attributes or queues may not exist, resulting in negotiation mismatches. This can cause degraded throughput, link negotiation instability, or RDMA queue allocation failures.

**Error**
Host and NIC software versions mismatch or missing features.

**Fix**
Reflash or re-install the validated firmware bundle matched to the current driver version. Use `nicctl` post-update to verify compatibility.

---

### NIC Link Health and Counters

**Check**

```bash
rdma link show
sudo nicctl show port statistics | grep -E "PAUSE|ERR|DROP"
```

**Issue**
Excessive PAUSE frames or link resets suggest network congestion, flow control imbalance, or hardware signal issues. When NIC internal buffers stall, RDMA completions delay and latency increases sharply. Long runs can further expose this through climbing PAUSE counters or link renegotiation events.

**Error**
Link not UP, high pause frames, or dropped packets.

**Fix**
Check switch-side flow control policies, transceiver health, and cable quality. Clear counters and re-run load tests to confirm correction.

---

### ECN and CNP Behavior

**Check**

```bash
sudo nicctl show rdma queue-pair --state active | grep -i ECN
sudo nicctl show rdma queue-pair --raw | grep -i "cnp\|ecn" | grep -v "0x0"
```

**Issue**
Excessive ECN or CNP activity introduces premature transmission rate throttling. This can occur when traffic exceeds switch thresholds set for DCTCP queues, or when hardware interprets transient bursts as congestion. Overly sensitive ECN configuration can drop throughput by 20–60 percent in tight loops.

**Error**
Frequent ECN marks and noticeable performance dips.

**Fix**
Adjust ECN marking thresholds on switches, use larger buffer allocations, and ensure Pollara NIC firmware uses adaptive congestion response rather than immediate throttling.

---

### QoS and PFC Configuration Divergence Check

**Check**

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

**Issue**
Mismatch between leaf switch QoS / PFC settings and host NIC QoS/PFC configurations causes degraded RDMA performance and potential packet loss. Newly provisioned nodes (e.g., re-image or reboot) frequently lose modifications made by nicctl, requiring re-application for cluster stability.

**Fix**
Regularly audit QoS/PFC settings using the above script. Reapply nicctl QoS/PFC configurations as needed and work with infrastructure teams to ensure configs persist after reboots or re-images. Persistence of QoS/PFC settings may require coordination with switch/host vendors.

---

### Transparent Hugepages

**Check**

```bash
cat /sys/kernel/mm/transparent_hugepage/enabled
# Or use rccl_diag.sh
./scripts/rccl_diag.sh | grep "Transparent Hugepages"
```

**Issue**
Transparent Hugepages (THP) can cause unpredictable performance for RDMA workloads. While THP aims to improve performance by using larger memory pages, it can introduce memory fragmentation, page faults during critical operations, and unpredictable latency spikes. For RDMA and GPU workloads that require deterministic memory access patterns, THP should typically be disabled.

**Error**
Inconsistent RDMA performance, occasional high-latency spikes, or memory allocation delays.

**Fix**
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

**Check**

```bash
# View interrupt assignments for RDMA devices
cat /proc/interrupts | grep -i rdma
cat /proc/interrupts | grep -i ionic

# Check IRQ affinity for specific interrupt
for irq in $(grep -i rdma /proc/interrupts | awk '{print $1}' | tr -d ':'); do
  echo "IRQ $irq: $(cat /proc/irq/$irq/smp_affinity_list 2>/dev/null || echo 'unavailable')"
done

# Or use rccl_diag.sh
./scripts/rccl_diag.sh | grep "IRQ Affinity"
```

**Issue**
By default, IRQs (interrupts) for RDMA devices may be handled by a single CPU core or poorly distributed across cores. This creates CPU bottlenecks where one core becomes overloaded with interrupt processing while others remain idle. For high-bandwidth RDMA workloads, improper IRQ distribution leads to:
- Unbalanced CPU utilization
- Reduced aggregate throughput
- Increased interrupt latency
- CPU saturation on specific cores

**Error**
Degraded RDMA performance, high CPU usage on specific cores (visible in `top` or `htop`), or reduced aggregate bandwidth in multi-QP workloads.

**Fix**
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

### Active RDMA and System Resource Conflicts

**Check**

```bash
rdma res show qp
ps -as | grep perf
```

**Issue**
Residual queue pairs left from terminated benchmarks block available hardware resources and reduce queue allocation efficiency. RDMA queues are finite, so stale entries prevent new jobs from initializing or cause degraded submission latency. Unchecked background processes can consume CPU cores pinned for RDMA threads, masking performance problems as network limitations.

**Error**
Job hangs or consistently reduced bandwidth after multiple runs.

**Fix**
Terminate orphaned benchmark tasks and clear internal NIC state:

```bash
sudo nicctl clear port statistics
sudo nicctl clear pipeline internal state
```

---

### Performance Benchmark Validation

**Check**

```bash
all_reduce_perf -b 1M -e 8G -f 2 -g 8 -n 50
```

**Issue**
Low or flatlined all_reduce throughput implies poor CPU/GPU binding or incomplete RDMA offload configuration. Often, GPU threads communicate via host memory instead of direct NIC path due to binding misalignment or non-RDMA mode fallback. As the benchmark scales, communication overhead dominates computation time.

**Error**
Below expected GB/s or 0-copy message rates.

**Fix**
Ensure consistent process binding per NUMA node (`--bind-to numa`) and link against MPI libraries compiled with UCX RDMA support.

---

### RCCL and LD_LIBRARY_PATH

**Check**

```bash
sudo ldconfig
ldconfig -p | grep librccl
```

**Issue**
Improper LD_LIBRARY_PATH setups or missing RCCL dependencies break shared object resolution for GPU collectives. As a result, the system falls back to non-RDMA or CPU-based data transfers, drastically lowering throughput. These mislinks typically surface during collective initialization or cause library load-time hangs.

**Error**

```txt
ionic_poll_recv:956: rq is empty 5
```

**Fix**
Set correct paths to `LD_LIBRARY_PATH` and verify the correct librccl build package is called:

```bash
export LD_LIBRARY_PATH=/opt/ompi-5.0.8/install/lib:/opt/rccl/build/release:/opt/amd-anp/build
export NCCL_DEBUG=VERSION
```

Then confirm with `ldd` that librccl and related shared objects link correctly.

---

### RDMA Connectivity Check (rping)

**Check**

```bash
# Server (Node A): sudo rping -s -a ${SERVER_IP} -v
sudo rping -s -a 10.24.16.109 -v

# Client (Node B): sudo rping -c -a ${SERVER_IP} -v
sudo rping -c -a 10.24.16.109 -v
```

**Issue**
The `rping` utility, part of the `rdma-core` package, validates RDMA CM (Connection Manager) connectivity between two endpoints. Failure to establish or complete the connection typically reflects problems in the RDMA stack setup such as missing GID configuration, subnet manager inactivity, or improper RDMA device selection. The issue can also occur when the RDMA-capable interface (e.g., `rdma0`) is not bound to the correct IP address or if RoCE traffic is being filtered by the network.

**Error**
Typical failures include:

```
Connection error: Connection refused
rdma_create_ep failed
rdma_resolve_addr() failed: -113
rping: completion error 10
```

These errors indicate the RDMA CM cannot resolve or establish reliable connection paths between the two nodes.

**Fix**

1. Verify that both nodes list the expected RDMA interfaces:

```bash
rdma link show
```

2. Confirm the IP address-to-GID mapping and active state:

```bash
ibv_devinfo -v | grep -E "hca_id|state|link_layer"
```

3. Ensure that the Subnet Manager (e.g., `opensm`) is active for InfiniBand or that VLAN and PFC settings are correct for RoCE networks.
4. Reconfirm both sides run with matching permissions (root or the same RDMA group) and that `ufw`/`firewalld` is not blocking UDP/TCP ports used for RDMA CM.
5. Retry the test after clearing port statistics:

```bash
sudo nicctl clear port statistics
```

**Expected Result**
When correctly configured, both client and server report:

```
Ping data match!
Connection verified
```

This confirms the RDMA connection manager, QP setup, and CQ completions are functioning normally across the link.

---

### Multi-node MPI Execution

**Check**

```bash
mpirun --host 10.24.16.109 -np 1 hostname
```

**Issue**
Without an explicit hostfile, MPI attempts to auto-allocate ranks based on internal defaults that often mismatch cluster configurations. Missing or inaccurate slot data prevents cross-node RDMA rank registration. This appears as “not enough slots” errors or partial multi-node launches.

**Error**

```txt
There are not enough slots available in the system to satisfy...
```

**Fix**
Create a hostfile listing all participating nodes and slot allocations. Use `--hostfile` for multi-node runs and verify node reachability via `ssh` before launch.

```bash
cat <<EOF > host.list
10.24.16.109 slots=8
10.24.16.110 slots=8
EOF

mpirun --hostfile host.list -np 1 hostname
```

---

### MPI (OpenMPI / RCCL) Integration

**Check**

```bash
which mpirun
ldd $(which mpirun)
```

**Issue**
MPI compatibility with UCX and RCCL is critical; custom or misaligned builds lead to internal RDMA initialization failures. Inconsistent library symbols result in UCX errors during queue pair setup or RDMA device discovery. The effect manifests as failed job launches, crashes, or silently disabled RDMA pathways that degrade communication efficiency.

**Error**

```txt
bash: line 1: /opt/ompi/bin/orted: No such file or directory
rc_iface.c:513  UCX ERROR ibv_create_srq() failed: Operation not supported
```

**Fix**
Align MPI versions across all nodes, and ensure consistent UCX libraries. Prefer `/usr/bin/mpirun` or rebuild OpenMPI against the ROCm environment stack.

---

### Single-Card Single-Host RDMA

**Check**

```bash
PERFTEST_INSTALL_DIR=/opt/perftest/install/bin
$PERFTEST_INSTALL_DIR/ib_write_bw -d rdma0 -F & SERVER_PID=$!
sleep 1
timeout 60 $PERFTEST_INSTALL_DIR/ib_write_bw -d rdma0 --out_json -F 127.0.0.1
kill $SERVER_PID
```

**Issue**
This test measures local loopback RDMA write bandwidth between a single Pollara NIC port and itself. The error

```
ionic_comp_msn:1277: cqe with error 10 for 0x1 (msn), qpid 2048 cqid 2049
```

occurs when the RDMA Queue Pair (QP) completion queue reports a transmission or completion error. It typically indicates a mismatch in QP state transitions between the server and client processes or stale RDMA context not fully reset between tests. This is common when queue states persist from prior failed RDMA runs or when NIC internal states are uncleared.

**Error**
`ionic_comp_msn:1277: cqe with error 10 for 0x1 (msn), qpid 2048 cqid 2049`

**Fix**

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

### Collective Performance

**Check**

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

**Issue**
This test validates multi-host, 8-node, 8-GPU-per-node collective performance across the RDMA fabric. Suboptimal all_reduce throughput or high variation across ranks often indicates congestion, thread affinity misalignment, or incomplete RDMA offload usage by RCCL. The issue may stem from improper NIC binding (different NUMA domains per process), missed `LD_PRELOAD` injection, or incorrect NCCL/RCCL runtime parameters. Using the wrong OpenMPI build or missing UCX optimization flags can also limit transport efficiency.

**Error**
Low aggregate bandwidth (below expected ~394 GB/s per node aggregate) or inconsistent completion times across ranks during `all_reduce_perf`. In severe cases, hangs or premature termination can also occur if collective synchronization fails between GPUs or hosts.

**Fix**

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

## Pollara and TAWK-IPC DKMS Driver Conflict

**Check**

```bash
# Check DKMS status for tawk-ipc
dkms status | grep tawk-ipc

# If tawk-ipc build fails when adding other DKMS modules, check pending dpkg tasks
sudo dpkg --configure -a
```

**Issue**
The Pollara NIC driver stack installed by nicctl depends on the tawk-ipc DKMS module, which has build conflicts when adding new DKMS modules such as amdgpu or vastnfs. The underlying problem is that the tawk-ipc DKMS module fails to build or install cleanly, leaving the system in a partially configured state that interferes with adding or upgrading other DKMS modules.

This conflict stems from kernel module dependencies and package management ordering. Without resolving it, attempts to install or update AMD GPU or NFS-related DKMS modules fail, potentially breaking RDMA capabilities or GPU acceleration.

**Error**
DKMS build errors typically include messages about tawk-ipc failing, and dpkg stuck with partially configured packages. Subsequent kernel or driver updates revert to older states or do not update cleanly.

**Fix**
Removing tawk-ipc first, updating system packages and bootloader, then reinstalling tawk-ipc avoids DKMS conflicts and ensures stable kernel module deployment.

```bash
# Check version and set variable
dkms status | grep tawk-ipc
export TAWK_VERSION="1.117.1.a.63" # Replace with actual version from above command

# Remove tawk-ipc
sudo dkms remove tawk-ipc/${TAWK_VERSION} --all
sudo dpkg --configure -a

# Reinstall grub and regenerate grub configuration
sudo grub-install --target=x86_64-efi --efi-directory=/boot/efi --bootloader-id=ubuntu
sudo update-grub
sudo reboot

# After reboot, rebuild and install tawk-ipc module:
# Ensure TAWK_VERSION is set again after reboot
export TAWK_VERSION="1.117.1.a.63"
sudo dkms build -m tawk-ipc -v ${TAWK_VERSION}
sudo dkms install -m tawk-ipc -v ${TAWK_VERSION}
sudo modprobe tawk-ipc
```

---
