#!/bin/bash
#
# Description:
#   RCCL diagnostics collector that validates system configuration for RDMA and GPU workloads.
#   Generates a comprehensive report with summary table and detailed diagnostic output.
#
# Usage:
#   ./rccl_diag.sh [options]
#
# Options:
#   -h, --help    Show this help message
#
# Example:
#   ./rccl_diag.sh
#   sudo ./rccl_diag.sh  # Run with root for additional PCI checks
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
NIC_BDF="1dd8:"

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

  # WARN detection regex
  if echo "$summary" | grep -qiE "error|unable|not[[:space:]]found|warn|missing|failed|no such file|limits not set"; then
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
  run_collect "Host Name" "hostname"
  run_collect "OS Version" "cat /etc/os-release 2>/dev/null | grep PRETTY_NAME | cut -d'=' -f2 | tr -d '\"'"
  run_collect "ROCm Version" "cat /opt/rocm/.info/version 2>/dev/null || echo 'Unable to detect'"
  run_collect "HIP Version" "hipconfig --version 2>/dev/null || echo 'Unable to detect'"
  run_collect "RCCL Version" "[ -f \"$RCCL_LIB\" ] && strings \"$RCCL_LIB\" | grep 'RCCL version' || echo 'Error: RCCL_PATH environment variable is not set'"
  run_collect "Vram Information" "rocm-smi --showmeminfo vram 2>/dev/null | grep VRAM >/dev/null 2>&1 && echo 'Memory Usage is detailed in the Vram Information section' || echo 'Unable to detect'"
  run_collect "UCX Version" "ucx_info -v 2>/dev/null | grep 'version' || echo 'UCX not on PATH or LD_LIBRARY_PATH'"
  run_collect "MPI Version" "mpirun --version 2>/dev/null | head -1 || echo 'ompi4 or ompi5 (only 1 is required) not on PATH or LD_LIBRARY_PATH'"
  run_collect "Linux Kernel Version" "uname -r 2>/dev/null"
  run_collect "Resource limits" "ulimit -a >/dev/null 2>&1 && echo 'Output is detailed in the Resource limits section'"
  run_collect "Environment Configuration" "printenv >/dev/null 2>&1 && echo 'Output is detailed in the Environment Config section'"
  run_collect "AMD GPU Driver Version" "dkms status amdgpu 2>/dev/null || echo 'Unable to detect or driver missing'"
  run_collect "DKMS Module Information" "dkms status >/dev/null 2>&1 && echo 'DKMS information is detailed in the DKMS Status section'"
  run_collect "Node Status" "gpus=\$(amd-smi list | grep -c 'GPU'); [[ \$gpus -gt 0 ]] && echo \"Found \$gpus GPUs\" || echo 'Unable to detect'"
  run_collect "NUMA Balancing Information" "cat /proc/sys/kernel/numa_balancing"
  run_collect "SMT Disabled" "[ -f /sys/devices/system/cpu/smt/control ] && SMT=\$(cat /sys/devices/system/cpu/smt/control) && [[ \"\$SMT\" == \"0\" || \"\$SMT\" == \"off\" ]] && echo 'SMT Disabled' || echo \"SMT Enabled or unable to detect\" || echo 'SMT sysfs control file missing'"
  run_collect "CPU Frequency Governor" "[ -f /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor ] && GOV=\$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor) && [[ \"\$GOV\" == \"performance\" ]] && echo \"Governor is set to performance\" || echo \"Governor configured as \$GOV or unable to detect\" || echo 'cpufreq scaling_governor file missing'"
  run_collect "File Descriptor Information" "(ulimit -n | grep -q 1048576 && ulimit -l | grep -q unlimited) && echo 'Limits set correctly' || echo 'Limits not set'"
  run_collect "Transparent Hugepages" "[ -f /sys/kernel/mm/transparent_hugepage/enabled ] && THP=\$(cat /sys/kernel/mm/transparent_hugepage/enabled) && [[ \"\$THP\" =~ \"never\" ]] && echo 'Disabled (recommended)' || echo \"Enabled: \$THP (may impact RDMA)\" || echo 'Unable to detect'"
  run_collect "IRQ Affinity (RDMA)" "rdma_devs=\$(ls /sys/class/infiniband 2>/dev/null | head -n1); if [ -n \"\$rdma_devs\" ]; then irq_files=\$(find /proc/irq -name \"*\$rdma_devs*\" 2>/dev/null | head -n3); if [ -n \"\$irq_files\" ]; then echo 'IRQ affinity configured (details in section)'; else echo 'Unable to locate IRQ files'; fi; else echo 'No RDMA devices found'; fi"
  if [ "$EUID" -eq 0 ]; then
    run_collect "ACS Disabled" "lspci -vvv | grep -q 'SrcValid+' && echo 'ACS has not been disabled' || echo 'ACS has been disabled'"
    run_collect "GPU Link Speed" "lspci -d 1002: -vvv | grep LnkSta: | grep -v '32GT' && echo 'WARN: One or more GPUs not at 32GT/s link speed' || echo 'All GPUs running at 32GT/s'"
    run_collect "GPU Link Width" "lspci -d 1002: -vvv | grep LnkSta: | grep -v 'x16' && echo 'WARN: One or more GPUs not at x16 link width' || echo 'All GPUs at x16 link width'"
    run_collect "NIC Link Speed" "lspci -d \$NIC_BDF -vvv | grep LnkSta: | grep -v '32GT' && echo 'WARN: One or more GPUs not at 32GT/s link speed' || echo 'All GPUs running at 32GT/s'"
    run_collect "NIC Link Width" "lspci -d \$NIC_BDF -vvv | grep LnkSta: | grep -v 'x16' && echo 'WARN: One or more GPUs not at x16 link width' || echo 'All GPUs at x16 link width'"
    run_collect "Uncorrectable Errors" "dmesg 2>/dev/null | grep uncorrectable > /dev/null && echo 'Uncorrectable found' || echo 'No uncorrectable found'"
  else
    run_collect "ACS Disabled" "echo 'Unable to evaluate. Requires script to be run with root access'"
    run_collect "GPU Link Speed" "echo 'Unable to evaluate. Requires script to be run with root access'"
    run_collect "GPU Link Width" "echo 'Unable to evaluate. Requires script to be run with root access'"
    run_collect "NIC Link Speed" "echo 'Unable to evaluate. Requires script to be run with root access'"
    run_collect "NIC Link Width" "echo 'Unable to evaluate. Requires script to be run with root access'"
    run_collect "Uncorrectable Errors" "echo 'Unable to evaluate. Requires script to be run with root access'"
  fi
  run_collect "IP Address Information" "ip a >/dev/null 2>&1 && echo 'IP address information is detailed in the IP Addr section'"
  run_collect "IP Link Information" "ip link >/dev/null 2>&1 && echo 'IP link information is detailed in the IP Link section'"
  run_collect "IP Route Information" "ip route >/dev/null 2>&1 && echo 'IP Route information is detailed in the IP Route section'"
  run_collect "IP Status" "ip -br addr show 2>/dev/null | grep -q UP && echo 'Network interfaces configured and UP' || echo 'Unable to detect network configuration'"
  run_collect "RDMA Link Information" "rdma link 2>/dev/null >/dev/null 2>&1 && echo 'Output is detailed in the rdma link section' || echo 'Unable to detect'"
  run_collect "RDMA Status" "ibstatus >/dev/null; active=\$(ibstatus 2>/dev/null | grep -c -i 'ACTIVE'); rate=\$(ibstatus 2>/dev/null | grep -i 'rate' | cut -d: -f2 | sort -n | head -1 | tr -d '[:space:]' ); [[ \$active -gt 0 ]] && echo \"Detected \$active ACTIVE IB devices running at \$rate \" || echo 'Unable to detect'"
  run_collect "RDMA GUIDs Information" "ibv_devices 2>/dev/null >/dev/null && echo 'Output is detailed in the IBdevices section' || echo 'Unable to detect'"
  run_collect "RDMA Device Information" "ibv_devinfo 2>/dev/null >/dev/null && echo 'Output is detailed in the IBdevinfo section' || echo 'Unable to detect'"
  run_collect "RDMA Stat Information" "ibstat 2>/dev/null >/dev/null && echo 'Output is detailed in the IBstat section' || echo 'Unable to detect'"
  run_collect "RDMA Interfaces" "ls /sys/class/infiniband/ 2>/dev/null | wc -l | awk '{if(\$1>0) print \$1 \" RDMA interfaces found\"; else print \"No RDMA interfaces found\"}'"
  run_collect "RDMA udev Rules" "found=0; for dir in /etc/udev/rules.d/ /lib/udev/rules.d/ /run/udev/rules.d/; do [ -d \"\$dir\" ] && grep -l -i -E 'rdma|infiniband|mlx|ionic' \"\$dir\"/*.rules 2>/dev/null && found=1 || true; done; [ \$found -eq 1 ] && echo 'RDMA udev rules found (details in section)' || echo 'No RDMA udev rules found'"
  run_collect "RDMA udev Device Info" "first_dev=\$(ls /sys/class/infiniband 2>/dev/null | head -n1); [ -n \"\$first_dev\" ] && udevadm info --query=all --path=/sys/class/infiniband/\$first_dev >/dev/null 2>&1 && echo 'RDMA udev device info available (details in section)' || echo 'Unable to query udev info' || echo 'No RDMA devices found'"
}

generate_report() {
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

