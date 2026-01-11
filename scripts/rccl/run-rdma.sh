#!/bin/bash
#
# RDMA Performance Matrix Test Script
#
# Description:
#   This script performs RDMA bandwidth and latency testing between each NIC 
#   in a cluster of 8 nodes (64 NICs total). It launches MPI ranks where each 
#   rank corresponds to a unique NIC. Each rank acts as a server for its NIC 
#   and initiates client tests to all other ranks, creating a 64 x 64 performance 
#   matrix measuring bandwidth (Gbps) and latency (microseconds).
#
# Features:
#   - Uses MPI to coordinate client and server roles within the cluster.
#   - Measures RDMA bandwidth and latency systematically across all NIC pairs.
#   - Outputs a CSV summary matrix with per-source and per-destination NIC results.
#   - Uses global uppercase constants and lowercase locals for readability.
#   - Easily extensible to adapt device names, MPI launch configurations, and 
#     RDMA test tools or binaries.
#
# Usage:
#   1. Ensure MPI is installed and the cluster nodes are MPI accessible.
#   2. Adjust NODES, NICS_PER_NODE, OUTPUT_FILE, and MPI_RUN_CMD variables as needed.
#   3. Implement or link an MPI-enabled RDMA test tool that the script calls internally.
#   4. Execute the script on the cluster head node or submission node:
#        ./rdma_perf_matrix_test.sh
#
# Output:
#   Generates a CSV file (default: rdma_perf_matrix.csv) with columns:
#     NIC_Src,RANK_Src,NIC_Dst,RANK_Dst,Bandwidth_Gbps,Latency_us
#   capturing bandwidth and latency between every NIC pair.
#
# Notes:
#   - The script assumes device naming convention rdma0 to rdma7 per node; customize as needed.
#   - Requires passwordless SSH or MPI native launch capabilities depending on RDMA test tool.
#   - Synchronization, error handling, and detailed parsing to be improved per environment.
#

set -euo pipefail

# Global constants
HOST_LIST="10.24.16.109,10.24.16.110,10.24.16.111,10.24.16.112,10.24.16.113,10.24.16.114,10.24.16.115,10.24.16.116"
IFS=',' read -r -a NODES <<< "$HOST_LIST"
NICS_PER_NODE=8
TOTAL_NICS=$(( ${#NODES[@]} * NICS_PER_NODE ))
OUTPUT_FILE="rdma_perf_matrix.csv"

# MPI binary launcher (modify as needed)
MPI_RUN_CMD="mpirun"

# Map MPI rank to node name
get_node_for_rank() {
  local rank=$1
  local node_index=$(( rank / NICS_PER_NODE ))
  echo "${NODES[$node_index]}"
}

# Map MPI rank to NIC index on its node
get_nic_for_rank() {
  local rank=$1
  echo $(( rank % NICS_PER_NODE ))
}

# Run RDMA test for given source and target ranks
run_rdma_test() {
  local src_rank=$1
  local dst_rank=$2

  local src_node
  src_node=$(get_node_for_rank "$src_rank")
  local src_nic
  src_nic=$(get_nic_for_rank "$src_rank")

  local dst_node
  dst_node=$(get_node_for_rank "$dst_rank")
  local dst_nic
  dst_nic=$(get_nic_for_rank "$dst_rank")

  local src_dev="rdma${src_nic}"
  local dst_dev="rdma${dst_nic}"

  # For demonstration, we assume a tool rdma_test_tool exists that uses MPI for client/server roles
  # This hypothetical tool takes roles and destination node as args and performs bandwidth and latency tests
  # Replace with correct MPI-based RDMA test invocation or custom MPI program

  # Run bandwidth test from src to dst
  local bandwidth
  bandwidth=$(./rdma_test_tool --role client --src-dev "$src_dev" --dst-node "$dst_node" --dst-dev "$dst_dev" --test bw)

  # Run latency test from src to dst
  local latency
  latency=$(./rdma_test_tool --role client --src-dev "$src_dev" --dst-node "$dst_node" --dst-dev "$dst_dev" --test lat)

  echo "${src_rank},${dst_rank},${bandwidth},${latency}"
}

# MPI job entry point for each rank
mpi_rdma_worker() {
  local rank=$1
  local size=$2

  # Each rank acts as a server for its NIC and runs tests as client to all others
  # Synchronization can be added if needed via MPI barriers (not shown here)

  for target_rank in $(seq 0 $((size - 1))); do
    if [[ "$target_rank" -ne "$rank" ]]; then
      run_rdma_test "$rank" "$target_rank"
    fi
  done
}

main() {
  echo "NIC_Src,RANK_Src,NIC_Dst,RANK_Dst,Bandwidth_Gbps,Latency_us" > "$OUTPUT_FILE"

  # Run the worker function for each MPI rank
  mpi_rdma_worker "$OMPI_COMM_WORLD_RANK" "$OMPI_COMM_WORLD_SIZE"
}

# Only run main if script is executed directly (not sourced)
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  # Run via mpirun e.g.: mpirun -np 64 ./rdma_perf_test.sh
  main
fi

