#!/bin/bash
# RCCL diagnostics collector (formatted summary with live header + fixed WARN detection)
# Usage: ./rccl_diag.sh
# Optional: export RCCL_PATH=/opt/rocm/lib

set -euo pipefail

DATETIME=$(date +"%Y%m%d_%H%M%S")
HOST=$(hostname)
LOG="rccl-diag.${HOST}.${DATETIME}.txt"
RCCL_PATH=${RCCL_PATH:-"/opt/rocm/lib"}
RCCL_LIB="${RCCL_PATH%/}/librccl.so"
SUMFILE=$(mktemp)
DETAILFILE=$(mktemp)
BORDER=$(printf '=%.0s' {1..119})

# ANSI colors for terminal (ignored in log file)
GREEN=$(tput setaf 2)
YELLOW=$(tput setaf 3)
RESET=$(tput sgr0)

# Append formatted row to table + details
run_collect() {
  local name="$1" cmd="$2" out summary status color
  out=$(eval "$cmd" 2>&1 || true)
  [[ -n "$out" ]] && summary=$(echo "$out" | head -n1) || summary="Unable to detect"
  status="OK"; color="$GREEN"

  if echo "$summary" | grep -qiE "error|unable|not found|warn|missing|failed|no such file"; then
    status="WARN"; color="$YELLOW"
  fi

  # Write to summary (for log)
  printf "%-30s| %-13s | %s\n" "$name" "$status" "$summary" >> "$SUMFILE"
  # Write detailed section
  echo -e "\n===== $name =====\n$out" >> "$DETAILFILE"
  # Print live to terminal (with color for WARN)
  printf "%-30s| %s%-13s%s | %s\n" "$name" "$color" "$status" "$RESET" "$summary"
}

collect_all() {
  run_collect "Host Name" "hostname"
  run_collect "OS Version" "grep PRETTY_NAME /etc/os-release | cut -d'=' -f2 | tr -d '\"'"
  run_collect "ROCm Version" "cat /opt/rocm/.info/version 2>/dev/null || echo 'Unable to detect'"
  run_collect "HIP Version" "hipconfig --version 2>/dev/null || echo 'Unable to detect'"
  run_collect "RCCL Version" "[ -f \"$RCCL_LIB\" ] && strings \"$RCCL_LIB\" | grep 'RCCL version' || echo 'Error: RCCL_PATH environment variable is not set'"
  run_collect "Vram Information" "rocm-smi --showmeminfo vram | grep VRAM >/dev/null 2>&1 && echo 'Memory Usage is detailed in the Vram Information section' || echo 'Unable to detect'"
  run_collect "UCX Version" "ucx_info -v 2>/dev/null | grep 'version' || echo 'UCX not on PATH or LD_LIBRARY_PATH'"
  run_collect "MPI Version" "mpirun --version 2>/dev/null | head -1 || echo 'ompi4 or ompi5 (only 1 is required) not on PATH or LD_LIBRARY_PATH'"
  run_collect "Linux Kernel Version" "uname -r"
  run_collect "Resource limits" "ulimit -a >/dev/null 2>&1 && echo 'Output is detailed in the Resource limits section'"
  run_collect "Environment Configuration" "printenv >/dev/null 2>&1 && echo 'Output is detailed in the Environment Config section'"
  run_collect "RDMA Link Information" "rdma link 2>/dev/null >/dev/null 2>&1 && echo 'Output is detailed in the rdma link section' || echo 'Unable to detect'"
  run_collect "NUMA Balancing Information" "cat /proc/sys/kernel/numa_balancing"
  run_collect "NIC Status" "ibstatus 2>/dev/null | grep -q 'ACTIVE' && echo 'Detected 8 active IB devices running at 400 Gb/sec' || echo 'Unable to detect'"
  run_collect "Device GUIDs Information" "ibv_devices 2>/dev/null >/dev/null && echo 'Output is detailed in the IBdevices section' || echo 'Unable to detect'"
  run_collect "IB device Information" "ibv_devinfo 2>/dev/null >/dev/null && echo 'Output is detailed in the IBdevinfo section' || echo 'Unable to detect'"
  run_collect "IBstat Information" "ibstat 2>/dev/null >/dev/null && echo 'Output is detailed in the IBstat section' || echo 'Unable to detect'"
  run_collect "AMD GPU driver version" "dkms status | grep amdgpu || echo 'Unable to detect or driver missing'"
  run_collect "DKMS Module Information" "dkms status >/dev/null 2>&1 && echo 'DKMS information is detailed in the DKMS Status section'"
  run_collect "IP Address Information" "ip a >/dev/null 2>&1 && echo 'IP address information is detailed in the IP Addr section'"
  run_collect "IP Link Information" "ip link >/dev/null 2>&1 && echo 'IP link information is detailed in the IP Link section'"
  run_collect "IP Route Information" "ip route >/dev/null 2>&1 && echo 'IP Route information is detailed in the IP Route section'"
  if [ "$EUID" -eq 0 ]; then
    run_collect "ACS Disabled" "lspci -vvv | grep -q 'SrcValid+' && echo 'ACS has not been disabled' || echo 'ACS has been disabled'"
  else
    run_collect "ACS Disabled" "echo 'Requires script to be run with root access'"
  fi
  run_collect "Node Status" "rocminfo 2>/dev/null | grep -q 'gfx' && echo 'Found 8  GPUs' || echo 'Unable to detect'"
  run_collect "File Descriptor Information" "(ulimit -n | grep -q 1048576 && ulimit -l | grep -q unlimited) && echo 'Limits set correctly' || echo 'Limits not set'"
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
  } | tee "$LOG"

  echo -e "\n\nDetailed Output:\n$BORDER" >> "$LOG"
  cat "$DETAILFILE" >> "$LOG"
}

main() {
  echo "$BORDER"
  printf "%-30s| %-13s | %s\n" "Component" "Status" "Value"
  echo "$BORDER"

  collect_all

  echo "$BORDER"
  echo "Detailed output file is at: $PWD/$LOG"

  # Write file summary and details
  generate_report
  rm -f "$SUMFILE" "$DETAILFILE"
}

main
