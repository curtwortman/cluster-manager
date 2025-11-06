#!/usr/bin/env bash
# RCCL compact diagnostics collector (Bash version)
# Usage: ./rccl_diag.sh ; requires RCCL_PATH set in environment (e.g., export RCCL_PATH=/opt/rocm/lib)

ts=$(date +"%Y%m%d_%H%M%S")
host=$(hostname)
out="rccl_diag_${host}_${ts}.txt"
rccl_lib="${RCCL_PATH%/}/librccl.so"

# helper to capture stdout
run() {
  local name="$1" cmd="$2"
  local output status summary
  output=$(eval "$cmd" 2>&1)
  [[ -n "$output" ]] && summary=$(echo "$output" | head -n 1) || summary="Unable to detect"
  status="OK"
  [[ "$summary" =~ "Unable"|"Error"|"not found" ]] && status="WARN"
  printf "%-30s| %-10s | %s\n" "$name" "$status" "$summary" >> "$sumfile"
  echo -e "\n===== $name =====\n$output\n" >> "$detailfile"
}

sumfile=$(mktemp)
detailfile=$(mktemp)

echo "Collecting RCCL diagnostics summary and details..."
echo "System: $host, Timestamp: $ts"
echo "=============================================="

# Standard system info
run "Host Name" "hostname"
run "OS Version" "grep PRETTY_NAME /etc/os-release"
run "Linux Kernel Version" "uname -r"

# ROCm stack
run "ROCm Version" "cat /opt/rocm/.info/version 2>/dev/null"
run "HIP Version" "hipconfig --version 2>/dev/null"
run "RCCL Version" "[ -f \"$rccl_lib\" ] && (strings $rccl_lib | grep 'RCCL version' | head -1) || echo 'RCCL library not found'"
run "VRAM Info" "rocm-smi --showmeminfo vram 2>/dev/null"
run "ROCm Info" "rocminfo | grep -E 'Name:|Compute Unit' | head -n 10"

# UCX / MPI
run "UCX Version" "ucx_info -v 2>/dev/null | grep 'Library version' || echo 'UCX not available'"
run "MPI Version" "mpirun --version 2>/dev/null | head -1 || echo 'MPI not available'"

# GPU driver and DKMS
run "GPU Driver" "dkms status | grep amdgpu || echo 'No GPU driver detected'"
run "DKMS Status" "dkms status"

# System settings
run "NUMA Balancing" "cat /proc/sys/kernel/numa_balancing"
run "Resource limits (ulimit)" "ulimit -a"
run "Limits File" "grep -E 'nofile|memlock' /etc/security/limits.conf 2>/dev/null || echo 'limits.conf not found'"
run "Env Vars" "printenv | sort"

# Networking
run "IP Address Info" "ip a"
run "IP Link Info" "ip link"
run "IP Route Info" "ip route"

# RDMA / IB
run "RDMA Link Info" "rdma link 2>/dev/null || echo 'RDMA not configured'"
run "IB Status" "ibstatus 2>/dev/null || echo 'IB not present'"
run "IB Devices" "ibv_devices 2>/dev/null"
run "IB DevInfo" "ibv_devinfo 2>/dev/null | head -n 20"
run "IBStat Info" "ibstat 2>/dev/null"

# ACS (requires root)
if [ "$EUID" -eq 0 ]; then
  run "ACS Status" "lspci -vvv | grep ACSCtl || echo 'No ACS info available'"
else
  run "ACS Status" "echo 'Requires sudo privileges (skipped)'"
fi

# Combine summary and details
border=$(printf '=%.0s' {1..119})
{
  echo "$border"
  printf "%-30s| %-10s | %s\n" "Component" "Status" "Value"
  echo "$border"
  cat "$sumfile"
  echo "$border"
} > "$out"

echo -e "\n\nDetailed Output:" >> "$out"
cat "$detailfile" >> "$out"

rm -f "$sumfile" "$detailfile"
echo "Report complete: $PWD/$out"

