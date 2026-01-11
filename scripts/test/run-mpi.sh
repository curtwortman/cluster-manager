#!/bin/bash
#
# Description:
#   Runs a simple MPI connectivity test using 'hostname' across specified nodes.
#   Useful for verifying MPI setup, SSH passwordless access, and basic connectivity.
#
# Usage:
#   ./run-mpi.sh [options]
#
# Options:
#   -H, --hosts <list>    Comma-separated list of hosts (e.g., 10.1.1.1,10.1.1.2)
#   -f, --hostfile <file> Path to a hostfile
#   -c, --command <cmd>   Command to run (default: hostname)
#   -n, --np <num>        Number of processes (default: number of hosts or 1 per host)
#   -h, --help            Show this help message
#
# Example:
#   ./run-mpi.sh --hosts 10.24.16.109,10.24.16.110
#   ./run-mpi.sh --hostfile host.list --command "uptime"
#

# Default parameters
HOSTS=""
HOSTFILE=""
CMD="hostname"
NP=""

# Parse command line arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -H|--hosts) HOSTS="$2"; shift 2 ;;
    -f|--hostfile) HOSTFILE="$2"; shift 2 ;;
    -c|--command) CMD="$2"; shift 2 ;;
    -n|--np) NP="$2"; shift 2 ;;
    -h|--help) grep "^# " "$0" | cut -c 3-; exit 0 ;;
    *) echo "ERROR: Unknown option '$1'. Use --help for usage."; exit 1 ;;
  esac
done

# Validate inputs
if [[ -z "$HOSTS" && -z "$HOSTFILE" ]]; then
  echo "ERROR: Must specify target hosts via --hosts or --hostfile."
  exit 1
fi

if [[ -n "$HOSTS" && -n "$HOSTFILE" ]]; then
  echo "WARNING: Both --hosts and --hostfile specified. Using --hosts."
  HOSTFILE=""
fi

run_mpi_test() {
  local mpi_opts=""
  
  if [[ -n "$HOSTS" ]]; then
    mpi_opts="--host $HOSTS"
    # Auto-calculate NP if not set: count commas + 1
    if [[ -z "$NP" ]]; then
        NP=$(echo "$HOSTS" | tr -cd ',' | wc -c)
        NP=$((NP + 1))
    fi
  elif [[ -n "$HOSTFILE" ]]; then
    if [[ ! -f "$HOSTFILE" ]]; then
        echo "ERROR: Hostfile '$HOSTFILE' not found."
        exit 1
    fi
    mpi_opts="--hostfile $HOSTFILE"
    # Auto-calculate NP if not set: line count of hostfile (approx)
    if [[ -z "$NP" ]]; then
        NP=$(wc -l < "$HOSTFILE")
    fi
  fi

  # Default to 1 process if calculation failed or zero
  [[ -z "$NP" || "$NP" -eq 0 ]] && NP=1

  echo "INFO: Running MPI command '$CMD' with $NP processes..."
  set -x
  mpirun -np "$NP" --allow-run-as-root $mpi_opts $CMD
  set +x
  
  if [ $? -eq 0 ]; then
    echo "INFO: MPI test completed successfully."
  else
    echo "ERROR: MPI test failed."
    exit 1
  fi
}

main() {
  run_mpi_test
}

main
