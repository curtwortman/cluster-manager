#!/bin/bash
# RCCL diagnostics collector (Bash version)
# Usage: ./rccl_diag.sh

set -euo pipefail

DATETIME=$(date +"%Y%m%d_%H%M%S")
HOST=$(hostname)
LOG="rccl_diag-${HOST}.${DATETIME}.log"

# Requires RCCL_PATH set in environment (e.g., export RCCL_PATH=/opt/rocm/lib)
RCCL_PATH=${RCCL_PATH:-"/opt/rocm/lib"}
RCCL_LIB="${RCCL_PATH%/}/librccl.so"
SUMFILE=$(mktemp)
DETAILFILE=$(mktemp)

run() {
  local name="$1" cmd="$2"
  local logput status summary

  logput=$(eval "$cmd" 2>&1)
  [[ -n "$logput" ]] && summary=$(echo "$logput" | head -n 1) || summary="Unable to detect"
  status="OK"
  [[ "$summary" =~ "Unable"|"Error"|"not found" ]] && status="WARN"

  printf "%-30s| %-10s | %s\n" "$name" "$status" "$summary" | tee -a "$SUMFILE"
  echo -e "\n===== $name =====\n$logput\n" >> "$DETAILFILE"
}

collect_system_info() {
  run "Host Name" "hostname"
  run "OS Version" "grep PRETTY_NAME /etc/os-release"
  run "Linux Kernel Version" "uname -r"
}

collect_rocm_info() {
  run "ROCm Version" "cat /opt/rocm/.info/version 2>/dev/null"
  run "HIP Version" "hipconfig --version 2>/dev/null"
  run "RCCL Version" "[ -f \"$RCCL_LIB\" ] && (strings \"$RCCL_LIB\" | grep 'RCCL version' | head -1) || echo 'RCCL library not found'"
  run "VRAM Info" "rocm-smi --showmeminfo vram 2>/dev/null"
  run "ROCm Info" "rocminfo | grep -E 'Name:|Compute Unit' | head -n 10"
}

collect_network_info() {
  run "IP Address Info" "ip a"
  run "IP Link Info" "ip link"
  run "IP Route Info" "ip route"
}

collect_ucx_mpi_info() {
  run "UCX Version" "ucx_info -v 2>/dev/null | grep 'Library version' || echo 'UCX not available'"
  run "MPI Version" "mpirun --version 2>/dev/null | head -1 || echo 'MPI not available'"
}

collect_gpu_driver_info() {
  run "GPU Driver" "dkms status | grep amdgpu || echo 'No GPU driver detected'"
  run "DKMS Status" "dkms status"
}

collect_system_settings() {
  run "NUMA Balancing" "cat /proc/sys/kernel/numa_balancing"
  run "Resource limits (ulimit)" "ulimit -a"
  run "Limits File" "grep -E 'nofile|memlock' /etc/security/limits.conf 2>/dev/null || echo 'limits.conf not found'"
  run "Env Vars" "printenv | sort"
}

collect_rdma_info() {
  run "RDMA Link Info" "rdma link 2>/dev/null || echo 'RDMA not configured'"
  run "IB Status" "ibstatus 2>/dev/null || echo 'IB not present'"
  run "IB Devices" "ibv_devices 2>/dev/null"
  run "IB DevInfo" "ibv_devinfo 2>/dev/null | head -n 20"
  run "IBStat Info" "ibstat 2>/dev/null"
}

collect_acs_info() {
  if [ "$EUID" -eq 0 ]; then
    run "ACS Status" "lspci -vvv | grep ACSCtl || echo 'No ACS info available'"
  else
    run "ACS Status" "echo 'Requires sudo privileges (skipped)'"
  fi
}

generate_report() {
  local border
  border=$(printf '=%.0s' {1..119})

  {
    echo "$border"
    printf "%-30s| %-10s | %s\n" "Component" "Status" "Value"
    echo "$border"
    cat "$SUMFILE"
    echo "$border"
  } | tee "$LOG"
  cat "$DETAILFILE" >> "$LOG"
}

cleanup() {
  rm -f "$SUMFILE" "$DETAILFILE"
}

main() {
  echo "==============================================" | tee -a "$LOG"
  echo "Collecting RCCL diagnostics summary and details..." | tee "$LOG"
  echo "System: $HOST, Timestamp: $DATETIME" | tee -a "$LOG"
  echo "==============================================" | tee -a "$LOG"

  collect_system_info
  collect_rocm_info
  collect_ucx_mpi_info
  collect_gpu_driver_info
  collect_system_settings
  collect_network_info
  collect_rdma_info
  collect_acs_info
  generate_report
  cleanup

  echo "Report complete: $PWD/$LOG"
}

main

