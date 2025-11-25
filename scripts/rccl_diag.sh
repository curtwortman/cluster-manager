#!/bin/bash
#
# Description:
#   RCCL diagnostics collector that validates system configuration for RDMA and GPU workloads.
#   Generates a comprehensive report with summary table and detailed diagnostic output.
#   Supports AMD (Pensando), Broadcom, and Mellanox/NVIDIA NICs.
#
# Usage:
#   ./rccl_diag.sh [options]
#
# Options:
#   -h, --help    Show this help message
#
# Example:
#   ./rccl_diag.sh
#   sudo ./rccl_diag.sh  # Run with root for additional PCI/driver checks
#

set -euo pipefail

# Parse command line arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help) grep "^# " "$0" | cut -c 3-; exit 0 ;;
    *) echo "ERROR: Unknown option '$1'. Use --help for usage."; exit 1 ;;
  esac
done

PROJECT="rccl_diag"
DATETIME=$(date +"%Y%m%d_%H%M%S")
HOST=$(hostname)
LOG="config.${HOST}.${DATETIME}.txt"
RCCL_PATH=${RCCL_PATH:-"/opt/rocm/lib"}
RCCL_LIB="${RCCL_PATH%/}/librccl.so"
SUMFILE=$(mktemp)
DETAILFILE=$(mktemp)
BORDER=$(printf '=%.0s' {1..119})

# Multi-vendor NIC PCI IDs
# AMD Pensando: 1dd8
# Broadcom: 14e4
# Mellanox/NVIDIA: 15b3
NIC_VENDORS="1dd8 14e4 15b3"
GPU_BDF="1002:" # AMD GPU
NIC_BDF="1dd8:1002" # AMD Pollara 1x400G QSFP112
NIC_DRIVER="ionic" # AMD Pollara driver

# Terminal colors
GREEN=$(tput setaf 2)
YELLOW=$(tput setaf 3)
RESET=$(tput sgr0)

# Add a summary line to the temp summary file
add_summary() {
  local component="$1" status="$2" value="$3"
  printf "%-30s| %-13s | %s\n" "$component" "$status" "$value" >> "$SUMFILE"
}

run_collect() {
  local name="$1" cmd="$2"
  local out summary status color clean_cmd

  # Raw command by stripping all redirections (from first redirection to end)
  raw_cmd=$(echo "$cmd" | sed -E 's/\s[0-9]*>.*//')

  # Run the command and capture full raw output
  out=$(eval "set -x; $raw_cmd" 2>&1 || true)
  summary_out=$(eval "$cmd" 2>&1 || true)
  [[ -n "$out" ]] && summary=$(echo "$summary_out" | head -n1) || summary="Unable to detect"

  # WARN detection regex - more precise to avoid false positives
  if echo "$summary" | grep -qiE "(^|[[:space:]])(error|unable|warn|missing|failed|no such|may impact|mismatch)|not\s+(found|detected|available|set|enabled|loaded|running|installed|at\s+(recommended|max|optimal))"; then
    status="WARN"
    color=$(tput setaf 3)
  else
    status="OK"
    color=$(tput setaf 2)
  fi

  # Log cleaned command string (no redirection) plus raw output
  echo -e "\n===== $name =====\n$out" >> "$DETAILFILE"

  # Save summary line
  printf "%-30s| %-13s | %s\n" "$name" "$status" "$summary" >> "$SUMFILE"

  # Print colorized summary line to terminal
  printf "%-30s| %s%-13s%s | %s\n" "$name" "$color" "$status" "$(tput sgr0)" "$summary"
}

collect_all() {
  # System Information
  run_collect "Host Name" "hostname"
  run_collect "OS Version" "cat /etc/os-release 2>/dev/null | grep PRETTY_NAME | cut -d'=' -f2 | tr -d '\"'"
  run_collect "Linux Kernel Version" "uname -r 2>/dev/null"
  run_collect "Environment Variables" "printenv >/dev/null 2>&1 && echo 'Environment variables in Environment Config section'"

  # ROCm and GPU Information
  run_collect "ROCm Version" "cat /opt/rocm/.info/version 2>/dev/null || echo 'Unable to detect'"
  run_collect "HIP Version" "hipconfig --version 2>/dev/null || echo 'Unable to detect'"j/diab
  run_collect "RCCL Version" "[ -f \"$RCCL_LIB\" ] && strings \"$RCCL_LIB\" | grep 'RCCL version' || echo 'Unable to detect (RCCL_PATH may not be set)'"
  run_collect "RCCL Library Path" "ldconfig -p 2>/dev/null | grep -q librccl && { rccl_path=\$(ldconfig -p | grep librccl | head -1 | awk '{print \$NF}'); echo \"librccl found at \$rccl_path\"; } || echo 'WARN: librccl not in ldconfig cache (set LD_LIBRARY_PATH)'"
  run_collect "Vram Information" "rocm-smi --showmeminfo vram 2>/dev/null | grep VRAM >/dev/null 2>&1 && echo 'Memory Usage is detailed in the Vram Information section' || echo 'Unable to detect'"
  run_collect "DKMS Module Information" "dkms status >/dev/null 2>&1 && echo 'DKMS information is detailed in the DKMS Status section'"
  run_collect "AMD GPU Driver Version" "dkms status amdgpu 2>/dev/null || echo 'Unable to detect or driver missing'"
  run_collect "AMD GPU Status" "gpus=\$(amd-smi list | grep -c 'GPU') && echo \"Found \$gpus GPUs\" || echo 'Unable to detect'"

  # UCX and MPI
  run_collect "UCX Version" "ucx_ver=\$(ucx_info -v | grep 'version'); [ -n \"\$ucx_ver\" ] && echo \"\$ucx_ver\" || echo 'UCX not found on PATH or LD_LIBRARY_PATH'"
  run_collect "MPI Version" "mpi_ver=\$(mpirun --version | head -1); [ -n \"\$mpi_ver\" ] && echo \"\$mpi_ver\" || echo 'MPI not found on PATH or LD_LIBRARY_PATH'"

  # CPU Power Management and Performance
  run_collect "SMT Status" "[ -f /sys/devices/system/cpu/smt/control ] && { smt=\$(cat /sys/devices/system/cpu/smt/control); [ \"\$smt\" = \"on\" ] && echo \"WARN: SMT enabled (recommended: disable for HPC)\" || echo \"SMT: \$smt\"; } || echo 'SMT control not available'"
  run_collect "CPU Frequency Governor" "[ -f /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor ] && { gov=\$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor); [ \"\$gov\" = \"performance\" ] && echo \"Governor: performance\" || echo \"Governor: \$gov (recommended: performance)\"; } || echo 'cpufreq scaling_governor file missing'"
  run_collect "CPU Max Frequency" "[ -f /sys/devices/system/cpu/cpufreq/policy0/cpuinfo_max_freq ] && { max_freq=\$(cat /sys/devices/system/cpu/cpufreq/policy0/cpuinfo_max_freq); echo \"CPU max freq: \$((max_freq/1000)) MHz\"; } || echo 'Unable to detect'"
  run_collect "CPU Idle Driver" "[ -f /sys/devices/system/cpu/cpuidle/current_driver ] && { idle_driver=\$(cat /sys/devices/system/cpu/cpuidle/current_driver); echo \"CPU idle driver: \$idle_driver\"; } || echo 'CPU idle driver info not available'"
  run_collect "CPU C-States" "[ -d /sys/devices/system/cpu/cpu0/cpuidle ] && { states=\$(ls /sys/devices/system/cpu/cpu0/cpuidle/ | grep -c state); disabled=\$(cat /sys/devices/system/cpu/cpu0/cpuidle/state*/disable | grep -c 1); echo \"\$states C-states found, \$disabled disabled (recommended: disable deep C-states for low latency)\"; } || echo 'C-states info not available'"
  run_collect "CPU Boost" "[ -f /sys/devices/system/cpu/cpufreq/boost ] && { boost=\$(cat /sys/devices/system/cpu/cpufreq/boost); [ \"\$boost\" = \"1\" ] && echo 'CPU Boost enabled' || echo 'CPU Boost disabled'; } || echo 'AMD boost control not detected'"

  # Memory and System Settings
  run_collect "NUMA Balancing" "bal=\$(cat /proc/sys/kernel/numa_balancing); [ \"\$bal\" = \"0\" ] && echo 'NUMA balancing disabled for optimal performance' || echo \"NUMA balancing enabled: \$bal (may impact performance)\""
  run_collect "Transparent Hugepages" "[ -f /sys/kernel/mm/transparent_hugepage/enabled ] && { thp=\$(cat /sys/kernel/mm/transparent_hugepage/enabled | grep -o '\\[.*\\]' | tr -d '[]'); [ \"\$thp\" = \"never\" ] && echo 'WARN: THP disabled (recommended for RDMA)' || echo \"THP: \$thp (recommended: never for RDMA)\"; } || echo 'Unable to detect'"
  run_collect "File Descriptor Limits" "ulimit -n | grep -q 1048576 && ulimit -l | grep -q unlimited && echo 'Limits set correctly (nofile: 1048576, memlock: unlimited)' || echo 'Limits not set optimally (check ulimit -n and ulimit -l)'"
  run_collect "Resource Limits Detail" "ulimit -a >/dev/null 2>&1 && echo 'Full output in Resource Limits section'"

  # NUMA Topology
  run_collect "NUMA Topology" "command -v numactl >/dev/null 2>&1 && { nodes=\$(numactl --hardware | grep 'available:' | awk '{print \$2}'); echo \"\$nodes NUMA nodes detected (detailed output in NUMA section)\"; } || echo 'numactl not installed'"
  run_collect "NUMA Memory Distribution" "command -v numactl >/dev/null 2>&1 && { numactl --hardware | grep 'node.*size' | head -n1 >/dev/null && echo 'Per-node memory info in NUMA section' || echo 'Unable to get memory distribution'; } || echo 'numactl not installed'"

  # IRQ and Affinity
  run_collect "IRQ Balance Service" "irq_status=\$(systemctl is-active irqbalance); [ \"\$irq_status\" = \"active\" ] && echo 'irqbalance is ACTIVE (may conflict with manual IRQ tuning)' || echo 'WARN: irqbalance is inactive (recommended for manual tuning)'"

  run_collect "NIC IRQ Affinity" "[ -d /sys/class/infiniband ] && { ib_dev=\$(ls /sys/class/infiniband | head -n1); [ -n \"\$ib_dev\" ] && { irq_count=\$(grep -l \$ib_dev /proc/irq/*/\$NIC_DRIVER* | wc -l); echo \"Found \$irq_count IRQs for \$ib_dev (detailed mapping in IRQ Affinity section)\"; } || echo 'IB devices not found'; } || echo 'No InfiniBand devices'"

  # PCIe Configuration (requires root)
  if [ "$EUID" -eq 0 ]; then
    run_collect "ACS Disabled" "acs_check=\$(lspci -vvv | grep 'SrcValid+'); [ -n \"\$acs_check\" ] && echo 'WARN: ACS has not been disabled (recommended)' || echo 'ACS has been disabled'"
    run_collect "PCIe ASPM" "aspm_check=\$(lspci -vvv | grep 'ASPM Disabled'); [ -n \"\$aspm_check\" ] && echo 'ASPM Disabled' || echo 'WARN: ASPM Enabled (recommended: disable ASPM for low latency)'"
    run_collect "PCIe Uncorrectable Errors" "err_count=\$(dmesg | grep -i uncorrectable | wc -l); [ \$err_count -gt 0 ] && echo \"WARN: \$err_count uncorrectable errors in dmesg\" || echo 'No uncorrectable PCIe transactions'"
    run_collect "GPU Link Speed" "gpu_speed=\$(lspci -d \$GPU_BDF | grep LnkSta: | grep -v '32GT'); [ -n \"\$gpu_speed\" ] && echo 'WARN: One or more GPUs not at recommended 32GT/s link speed' || echo 'All GPUs running at 32GT/s'"
    run_collect "GPU Link Width" "gpu_width=\$(lspci -d \$GPU_BDF | grep LnkSta: | grep -v 'x16'); [ -n \"\$gpu_width\" ] && echo 'WARN: One or more GPUs not at recommended x16 link width' || echo 'All GPUs at x16 link width'"
    run_collect "NIC Link Speed" "nic_speed=\$(lspci -d \$NIC_BDF | grep LnkSta: | grep -v '32GT'); [ -n \"\$nic_speed\" ] && echo 'WARN: One or more NICs not at recommended 32GT/s link speed' || echo 'All NICs running at 32GT/s'"
    run_collect "NIC Link Width" "nic_width=\$(lspci -d \$NIC_BDF | grep LnkSta: | grep -v 'x16'); [ -n \"\$nic_width\" ] && echo 'WARN: One or more NICs not at recommended x16 link width' || echo 'All NICs at x16 link width'"
    run_collect "NIC Max Payload Size" "mps=\$(lspci -d \$NIC_BDF | grep 'MaxPayload' | grep -v 'DevCap' | awk '{print \$2}' | sort -u); [ -n \"\$mps\" ] && echo \"MPS: \$mps bytes\" || echo 'Unable to detect MPS'"
    run_collect "NIC Max Read Request" "mrrs=\$(lspci -d \$NIC_BDF | grep 'MaxReadReq' | grep -v 'DevCap' | awk '{print \$5}' | sort -u); [ -n \"\$mrrs\" ] && echo \"MRRS: \$mrrs bytes\" || echo 'Unable to detect MRRS'"
    run_collect "NIC Relaxed Ordering" "ro=\$(lspci -d \$NIC_BDF | grep 'RlxdOrd+'); [ -n \"\$ro\" ] && echo 'Relaxed Ordering enabled (optimal for RDMA)' || echo 'WARN: Relaxed Ordering not enabled (reduces DMA performance)'"
  else
    run_collect "ACS Status" "echo 'Root access required for ACS check'"
    run_collect "PCIe ASPM" "echo 'Root access required for ASPM check'"
    run_collect "PCIe Uncorrectable Errors" "echo 'Root access required for dmesg access'"
    run_collect "GPU Link Speed" "echo 'Root access required for PCIe checks'"
    run_collect "GPU Link Width" "echo 'Root access required for PCIe checks'"
    run_collect "NIC Link Speed" "echo 'Root access required for PCIe checks'"
    run_collect "NIC Link Width" "echo 'Root access required for PCIe checks'"
    run_collect "NIC Max Payload Size" "echo 'Root access required for PCIe checks'"
    run_collect "NIC Max Read Request" "echo 'Root access required for PCIe checks'"
    run_collect "NIC Relaxed Ordering" "echo 'Root access required for PCIe checks'"
  fi

  # Network Interface Status
  run_collect "IP Address Information" "ip a >/dev/null 2>&1 && echo 'IP address information detailed in IP Addr section'"
  run_collect "IP Link Information" "ip link >/dev/null 2>&1 && echo 'IP link information detailed in IP Link section'"
  run_collect "IP Route Information" "ip route >/dev/null 2>&1 && echo 'IP route information detailed in IP Route section'"
  run_collect "Network Interface Status" "up_count=\$(ip -br addr show | grep UP | wc -l); total_count=\$(ip -br addr show | grep -v lo | wc -l); echo \"\$up_count/\$total_count non-loopback interfaces UP\""
  run_collect "NIC Vendors Detected" "nics=''; for vid in \$NIC_VENDORS; do count=\$(lspci -d \${vid}: | wc -l); [ \$count -gt 0 ] && nics=\"\${nics}\${vid}(\$count) \"; done; [ -n \"\$nics\" ] && echo \"Supported NICs detected: \$nics\" || echo 'Supported NICs not detected (AMD/Broadcom/Mellanox)'"

  # NIC Driver Information
  run_collect "Mellanox Driver" "lsmod | grep -q mlx5_core && { ver=\$(modinfo mlx5_core | grep '^version:' | awk '{print \$2}'); echo \"mlx5_core v\$ver loaded\"; } || lsmod | grep -q mlx4_core && { ver=\$(modinfo mlx4_core | grep '^version:' | awk '{print \$2}'); echo \"mlx4_core v\$ver loaded\"; } || echo 'Mellanox driver not loaded'"
  run_collect "Broadcom Driver" "lsmod | grep -q bnxt_re && { ver=\$(modinfo bnxt_re | grep '^version:' | awk '{print \$2}'); echo \"bnxt_re v\$ver loaded\"; } || echo 'Broadcom driver not loaded'"
  run_collect "AMD Pensando Driver" "lsmod | grep -q ionic_rdma && { ver=\$(modinfo ionic_rdma | grep '^version:' | awk '{print \$2}'); echo \"ionic_rdma v\$ver loaded\"; } || echo 'AMD Pensando driver not loaded'"
  run_collect "TAWK-IPC Module" "lsmod | grep -q tawk_ipc && { ver=\$(dkms status | grep tawk-ipc | awk -F', ' '{print \$2}' | sort -u); echo \"tawk-ipc \$ver loaded\"; } || echo 'WARN: TAWK-IPC module not loaded (required for Pensando NICs)'"

  # NIC Firmware and Configuration (nicctl)
  run_collect "NIC Firmware Version" "fw_info=\$(nicctl show version host-software | tr '\\n' ' --'); [ -n \"\$fw_info\" ] && echo \"\$fw_info\" || echo 'Unable to check'"
  run_collect "NIC Port Status" "ports=\$(nicctl show port | grep -c 'NIC'); [ -n \"\$ports\" ] && echo \"\$ports NIC ports (details in NIC Port section)\" || echo 'Unable to check'"
  run_collect "NIC PAUSE Frames" "pause_count=\$(nicctl show port statistics | grep -i pause | grep -v '0x0' | wc -l); [ \$pause_count -gt 0 ] && echo \"WARN: \$pause_count ports with PAUSE frames (check flow control)\" || echo 'No excessive PAUSE frames detected'"
  run_collect "QoS Configuration" "qos=\$(nicctl show qos | grep -q 'QoS config available'); [ \$qos -gt 0 ] && echo 'QoS config available (details in QoS section)' || echo 'QoS info not available'"
  run_collect "ECN/CNP Activity" "ecn_count=\$(nicctl show rdma queue-pair --state active | grep -i ecn | grep -v '0x0' | wc -l); [ \$ecn_count -gt 0 ] && echo \"WARN: \$ecn_count active QPs with ECN marks\" || echo 'No excessive ECN activity'"

  # NIC Interface Configuration
  run_collect "NIC Auto-negotiation" "bad_intfs=''; for intf in \$(ip -o link show | awk -F': ' '{print \$2}' | grep -v '^lo\$'); do ethtool \$intf | grep -q 'Auto-negotiation: on' && bad_intfs=\"\${bad_intfs}\$intf \"; done; [ -n \"\$bad_intfs\" ] && echo \"WARN: Auto-neg enabled on: \$bad_intfs\" || echo 'Auto-negotiation disabled on all interfaces (recommended)'"

  # RDMA and InfiniBand
  run_collect "RDMA Maximum Link Rate" "rate400=\$(ibstat | grep 'Rate: 400'); [ -n \"\$rate400\" ] && echo 'Maximum speed of 400Gbps detected' || echo 'WARN: 400Gbps not detected'"
  run_collect "RDMA Interfaces" "ls /sys/class/infiniband/ | wc -l | awk '{if(\$1>0) print \$1 \" RDMA interfaces found\"; else print \"No RDMA interfaces found\"}'"
  run_collect "RDMA Link Status" "active=\$(ibstat | grep -c -i 'ACTIVE'); rate=\$(ibstat | grep -i 'rate' | cut -d: -f2 | sort -u | tr -d '[:space:]'); [ \$active -gt 0 ] && echo \"Detected \$active ACTIVE IB devices running at \$rate\" || echo 'Unable to detect'"
  run_collect "RDMA Link Detail" "rdma_link=\$(rdma link); [ -n \"\$rdma_link\" ] && echo 'Detailed RDMA link info in rdma link section' || echo 'rdma not available'"
  run_collect "RDMA Device Info" "ibv_info=\$(ibv_devinfo); [ -n \"\$ibv_info\" ] && echo 'Detailed RDMA device info in IBdevinfo section' || echo 'ibv_devinfo not available'"
  run_collect "RDMA Device GUIDs" "ibv_devs=\$(ibv_devices); [ -n \"\$ibv_devs\" ] && echo 'RDMA device GUIDs in IBdevices section' || echo 'ibv_devices not available'"
  run_collect "RDMA udev Rules" "found=0; for dir in /etc/udev/rules.d/ /lib/udev/rules.d/ /run/udev/rules.d/; do [ -d \"\$dir\" ] && grep -l -i -E 'rdma|infiniband|mlx|ionic|bnxt' \"\$dir\"/*.rules && found=1 || true; done; [ \$found -eq 1 ] && echo 'RDMA udev rules found (details in section)' || echo 'No RDMA udev rules found'"
  run_collect "RDMA udev Device Info" "first_dev=\$(ls /sys/class/infiniband | head -n1); [ -n \"\$first_dev\" ] && { udevadm_out=\$(udevadm info --query=all --path=/sys/class/infiniband/\$first_dev ); [ -n \"\$udevadm_out\" ] && echo 'udev info available (details in section)' || echo 'Unable to query udev'; } || echo 'No RDMA devices'"

  # Active RDMA Resources
  run_collect "Active RDMA Queue Pairs" "command -v rdma >/dev/null 2>&1 && { qp_count=\$(rdma res show qp 2>/dev/null | grep -c 'qpn'); [ \$qp_count -gt 100 ] && echo \"WARN: \$qp_count active QPs (potential resource leak)\" || echo \"\$qp_count active queue pairs\"; } || echo 'rdma tool not available'"
  run_collect "Benchmark Processes" "perf_count=\$(ps aux | grep -E 'ib_write|rccl_perf|all_reduce' | grep -v grep | wc -l); [ \$perf_count -gt 0 ] && echo \"WARN: \$perf_count orphaned benchmark processes found\" || echo 'No orphaned benchmark processes'"

  # Networking Parameters
  run_collect "IP MTU" "mtu=\$(ip -o link show | grep 'state UP' | grep -oP 'mtu \\K[0-9]+' | sort -u); [ -n \"\$mtu\" ] && echo \"mtu: \$mtu\" || echo 'Unable to detect'"
  run_collect "RDMA MTU" "mtu=\$(ibv_devinfo | grep -E 'active_mtu' | sort -u | awk '{print \$2}' | head -1); [ -n \"\$mtu\" ] && echo \"mtu: \$mtu\" || echo 'Unable to detect'"
  run_collect "TCP Read Buffer Sizes" "rmem=\$(sysctl net.ipv4.tcp_rmem | cut -d= -f2 | tr -d ' '); [ -n \"\$rmem\" ] && echo \"tcp_rmem: \$rmem bytes\" || echo 'Unable to detect'"
  run_collect "TCP Write Buffer Sizes" "wmem=\$(sysctl net.ipv4.tcp_wmem | cut -d= -f2 | tr -d ' '); [ -n \"\$wmem\" ] && echo \"tcp_wmem: \$wmem bytes\" || echo 'Unable to detect'"
  run_collect "Max Read Buffer Size" "rmem_max=\$(sysctl net.core.rmem_max | cut -d= -f2); [ -n \"\$rmem_max\" ] && echo \"rmem_max: \$rmem_max\" || echo 'Unable to detect'"
  run_collect "Max Write Buffer Size" "wmem_max=\$(sysctl net.core.wmem_max | cut -d= -f2); [ -n \"\$wmem_max\" ] && echo \"wmem_max: \$wmem_max\" || echo 'Unable to detect'"
  run_collect "Max Queue Backlog" "backlog=\$(sysctl net.core.netdev_max_backlog | cut -d= -f2); [ -n \"\$backlog\" ] && echo \"netdev_max_backlog: \$backlog\" || echo 'Unable to detect'"

}

# Generate detailed sections for specific checks
generate_detailed_sections() {
  echo -e "\n\n===== DETAILED DIAGNOSTIC SECTIONS =====" >> "$DETAILFILE"

  # NUMA Topology Details
  echo -e "\n===== NUMA Topology (numactl --hardware) =====" >> "$DETAILFILE"
  numactl --hardware 2>&1 >> "$DETAILFILE" || echo "numactl not available" >> "$DETAILFILE"

  # CPU Info
  echo -e "\n===== CPU Information (lscpu) =====" >> "$DETAILFILE"
  lscpu 2>&1 >> "$DETAILFILE" || echo "lscpu not available" >> "$DETAILFILE"

  # PCI Info
  echo -e "\n===== PCI Information (lspci -vvv -nn) =====" >> "$DETAILFILE"
  lspci -vvv -nn 2>&1 >> "$DETAILFILE" || echo "lspci not available" >> "$DETAILFILE"

  # C-States Detail
  echo -e "\n===== CPU C-States Detail =====" >> "$DETAILFILE"
  if [ -d /sys/devices/system/cpu/cpu0/cpuidle ]; then
    for cpu in /sys/devices/system/cpu/cpu*/cpuidle; do
      echo "CPU: $(basename $(dirname $cpu))" >> "$DETAILFILE"
      for state in $cpu/state*; do
        if [ -d "$state" ]; then
          name=$(cat $state/name 2>/dev/null || echo "unknown")
          disable=$(cat $state/disable 2>/dev/null || echo "unknown")
          latency=$(cat $state/latency 2>/dev/null || echo "unknown")
          echo "  $(basename $state): $name (disabled=$disable, latency=$latency us)" >> "$DETAILFILE"
        fi
      done
    done 2>&1 >> "$DETAILFILE"
  else
    echo "C-states information not available" >> "$DETAILFILE"
  fi

  # Network Sysctls
  echo -e "\n===== Network Kernel Parameters (sysctl) =====" >> "$DETAILFILE"
  sysctl net.core 2>&1 >> "$DETAILFILE" || echo "sysctl not available" >> "$DETAILFILE"

  # NIC to NUMA Mapping
  echo -e "\n===== NIC to NUMA Node Mapping =====" >> "$DETAILFILE"
  for vid in $NIC_VENDORS; do
    lspci -d ${vid}: 2>/dev/null | while read line; do
      bdf=$(echo "$line" | awk '{print $1}')
      desc=$(echo "$line" | cut -d: -f2-)
      numa=$(cat /sys/bus/pci/devices/0000:${bdf}/numa_node 2>/dev/null || echo "unknown")
      echo "PCI $bdf (NUMA $numa): $desc" >> "$DETAILFILE"
    done
  done

  # GPU to NUMA Mapping
  echo -e "\n===== GPU to NUMA Node Mapping =====" >> "$DETAILFILE"
  lspci -d $GPU_BDF 2>/dev/null | while read line; do
    bdf=$(echo "$line" | awk '{print $1}')
    desc=$(echo "$line" | cut -d: -f2-)
    numa=$(cat /sys/bus/pci/devices/0000:${bdf}/numa_node 2>/dev/null || echo "unknown")
    echo "PCI $bdf (NUMA $numa): $desc" >> "$DETAILFILE"
  done

  # IRQ Affinity Detail
  echo -e "\n===== IRQ Affinity and NUMA Mapping =====" >> "$DETAILFILE"
  if [ -d /sys/class/infiniband ]; then
    for ib_dev in /sys/class/infiniband/*; do
      dev_name=$(basename $ib_dev)
      echo "Device: $dev_name" >> "$DETAILFILE"
      for irq_dir in /proc/irq/*/; do
        irq_num=$(basename $irq_dir)
        if [ -f "$irq_dir/smp_affinity_list" ]; then
          for action_file in $irq_dir/*; do
            if [ -f "$action_file" ] && grep -q "$dev_name" "$action_file" 2>/dev/null; then
              affinity=$(cat $irq_dir/smp_affinity_list 2>/dev/null || echo "unknown")
              affinity_mask=$(cat $irq_dir/smp_affinity 2>/dev/null || echo "unknown")
              # Determine NUMA node from CPU affinity
              first_cpu=$(echo $affinity | cut -d, -f1 | cut -d- -f1)
              numa_node="unknown"
              if [ -f "/sys/devices/system/cpu/cpu${first_cpu}/node"* ] 2>/dev/null; then
                for node_file in /sys/devices/system/cpu/cpu${first_cpu}/node*; do
                  [ -f "$node_file" ] && numa_node=$(basename $(dirname $(readlink -f $node_file 2>/dev/null)) 2>/dev/null | sed 's/node//' || echo "unknown")
                  break
                done
              fi
              echo "  IRQ $irq_num: CPUs=$affinity (mask=$affinity_mask) NUMA~$numa_node" >> "$DETAILFILE"
            fi
          done
        fi
      done
    done
  else
    echo "No InfiniBand devices found" >> "$DETAILFILE"
  fi

  # Mellanox Driver Parameters (mlx4_core or mlx5_core)
  for mlx_driver in mlx5_core mlx4_core; do
    lsmod | grep -q "$mlx_driver" && {
      echo -e "\n===== Mellanox $mlx_driver Driver Parameters =====" >> "$DETAILFILE"
      command -v systool >/dev/null 2>&1 && {
        systool -m "$mlx_driver" -av 2>&1 >> "$DETAILFILE"
      } || {
        echo "systool not available; showing from /sys/module:" >> "$DETAILFILE"
        [ -d "/sys/module/$mlx_driver/parameters" ] && {
          for param in /sys/module/$mlx_driver/parameters/*; do
            pname=$(basename $param)
            pval=$(cat $param 2>/dev/null || echo "unknown")
            echo "$pname = $pval" >> "$DETAILFILE"
          done
        }
      }
    }
  done

  # Broadcom Driver Parameters
  if lsmod | grep -q bnxt_en; then
    echo -e "\n===== Broadcom bnxt_en Driver Parameters =====" >> "$DETAILFILE"
    if [ -d /sys/module/bnxt_en/parameters ]; then
      for param in /sys/module/bnxt_en/parameters/*; do
        pname=$(basename $param)
        pval=$(cat $param 2>/dev/null || echo "unknown")
        echo "$pname = $pval" >> "$DETAILFILE"
      done
    else
      echo "No parameters found in /sys/module/bnxt_en/parameters" >> "$DETAILFILE"
    fi
  fi

  # AMD Pensando Driver Parameters
  if lsmod | grep -q ionic; then
    echo -e "\n===== AMD Pensando ionic Driver Parameters =====" >> "$DETAILFILE"
    if [ -d /sys/module/ionic/parameters ]; then
      for param in /sys/module/ionic/parameters/*; do
        pname=$(basename $param)
        pval=$(cat $param 2>/dev/null || echo "unknown")
        echo "$pname = $pval" >> "$DETAILFILE"
      done
    else
      echo "No parameters found in /sys/module/ionic/parameters" >> "$DETAILFILE"
    fi
  fi

  # NIC Port Configuration (nicctl)
  echo -e "\n===== NIC Port Configuration (nicctl show port) =====" >> "$DETAILFILE"
  command -v nicctl >/dev/null 2>&1 && nicctl show port 2>&1 >> "$DETAILFILE" || echo "nicctl not available" >> "$DETAILFILE"

  # QoS Configuration
  echo -e "\n===== QoS Configuration (nicctl show qos) =====" >> "$DETAILFILE"
  command -v nicctl >/dev/null 2>&1 && nicctl show qos 2>&1 >> "$DETAILFILE" || echo "nicctl not available" >> "$DETAILFILE"

  # NIC Statistics
  echo -e "\n===== NIC Statistics (nicctl show port statistics) =====" >> "$DETAILFILE"
  command -v nicctl >/dev/null 2>&1 && nicctl show port statistics 2>&1 >> "$DETAILFILE" || echo "nicctl not available" >> "$DETAILFILE"

  # Active RDMA Resources
  echo -e "\n===== Active RDMA Queue Pairs (rdma res show qp) =====" >> "$DETAILFILE"
  command -v rdma >/dev/null 2>&1 && rdma res show qp 2>&1 >> "$DETAILFILE" || echo "rdma tool not available" >> "$DETAILFILE"

  # ethtool Settings for RDMA interfaces
  echo -e "\n===== NIC Interface Settings (ethtool) =====" >> "$DETAILFILE"
  for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do
    echo "Interface: $iface" >> "$DETAILFILE"
    ethtool "$iface" 2>&1 >> "$DETAILFILE"
    echo "Ring parameters:" >> "$DETAILFILE"
    ethtool -g "$iface" 2>&1 >> "$DETAILFILE"
    echo "Coalesce parameters:" >> "$DETAILFILE"
    ethtool -c "$iface" 2>&1 >> "$DETAILFILE"
  done

  # PCIe Detailed Info (root only)
  if [ "$EUID" -eq 0 ]; then
    echo -e "\n===== PCIe Device Details (lspci -vvv for NICs) =====" >> "$DETAILFILE"
    for vid in $NIC_VENDORS; do
      lspci -d ${vid}: -vvv 2>&1 >> "$DETAILFILE"
    done

    echo -e "\n===== PCIe Device Details (lspci -vvv for GPUs) =====" >> "$DETAILFILE"
    lspci -d 1002: -vvv 2>&1 >> "$DETAILFILE"
  fi

}

generate_report() {
  # Add detailed sections before generating final report
  generate_detailed_sections

  {
    echo "$BORDER"
    printf "%-30s| %-13s | %s\n" "Component" "Status" "Value"
    echo "$BORDER"
    cat "$SUMFILE"
    echo "$BORDER"
    echo
    echo "Detailed output file is at: $PWD/$LOG"
  } > "$LOG"

  echo -e "\n\nDetailed Output:\n$BORDER" >> "$LOG"
  cat "$DETAILFILE" >> "$LOG"
}

main () {
  echo "$BORDER"
  printf "%-30s| %-13s | %s\n" "Component" "Status" "Value"
  echo "$BORDER"

  collect_all

  echo "$BORDER"
  echo "Detailed output file is at: $PWD/$LOG"

  generate_report
  rm -f "$SUMFILE" "$DETAILFILE"
}

main
