#!/bin/bash
#
# Description:
#   Runs RCCL benchmarks (all_reduce, all_gather, etc.) on a specified set of nodes.
#   Supports configuring collective type, number of nodes, start node, and other parameters.
#
# Usage:
#   ./run-rccl.sh [options]
#
# Options:
#   -n, --nodes <count>       Number of nodes to use (default: 8)
#   -c, --collective <name>   Collective operation to test (default: all_reduce)
#   -s, --start <num>         Starting node index (default: 0)
#   -f, --force               Force rebuild of host.list file
#   -h, --help                Show this help message
#
# Example:
#   ./run-rccl.sh --nodes 4 --collective all_reduce
#

[[ -f .env ]] && source .env

# Default paths
OMPI_INSTALL_DIR=${OMPI_INSTALL_DIR:-"/opt/ompi-4.1.6/install"}
ANP_HOME_DIR=${ANP_HOME_DIR:-"/opt/amd-anp-v1.1.0-5"}
RCCL_HOME_DIR=${RCCL_HOME_DIR:-"/opt/rccl-drop_2025-08"}
RCCL_TESTS=${RCCL_TESTS:-"/opt/rccl-tests"}
ROCM_PATH=${ROCM_PATH:-"/opt/rocm"}

# Benchmark parameters
START_SIZE=${START_SIZE:-1M}
END_SIZE=${END_SIZE:-16G}
NUM_ITER=${NUM_ITER:-20}
NUM_WARMUP=${NUM_WARMUP:-5}

# Network settings
NCCL_IB_TC=${NCCL_IB_TC:-106}
NCCL_IB_FIFO_TC=${NCCL_IB_FIFO_TC:-192}
NUM_QP_PER_CHANNEL=${NUM_QP_PER_CHANNEL:-1}
NUM_CHANNEL=${NUM_CHANNEL:-64}
GID=${GID:-1}
NCCL_IB_HCA_LIST=${NCCL_IB_HCA_LIST:-"gpu0_rdma:$GID,gpu1_rdma:$GID,gpu2_rdma:$GID,gpu3_rdma:$GID,gpu4_rdma:$GID,gpu5_rdma:$GID,gpu6_rdma:$GID,gpu7_rdma:$GID"}
#NCCL_IB_HCA_LIST=${NCCL_IB_HCA_LIST:-"ionic_0:$GID,ionic_1:$GID,ionic_2:$GID,ionic_3:$GID,ionic_4:$GID,ionic_5:$GID,ionic_7:$GID,ionic_8:$GID"}
OOB_IF=${OOB_IF:-"inet_eth"}

# Compute nodes array (when set via env, use space- or comma-separated string; script parses into array)
if [ -z "${COMPUTE_NODES+x}" ]; then
  COMPUTE_NODES=("10.235.224.1" "10.235.224.2" "10.235.224.3" "10.235.224.4" "10.235.224.5" "10.235.224.6" "10.235.224.7" "10.235.224.8" "10.235.224.9" "10.235.224.10" "10.235.224.11" "10.235.224.12" "10.235.224.13" "10.235.224.14" "10.235.224.15" "10.235.224.16")
fi

# When COMPUTE_NODES was passed as a string (e.g. from Ansible: export COMPUTE_NODES="ip1 ip2 ..."), parse into array
if [[ -n "${COMPUTE_NODES[*]}" ]]; then
  CLEAN_NODES=$(echo "${COMPUTE_NODES[*]}" | tr ',' ' ' | tr -d '()""''')
  IFS=' ' read -r -a COMPUTE_NODES <<< "$CLEAN_NODES"
fi

echo "DEBUG: COMPUTE_NODES count: ${#COMPUTE_NODES[@]}"
for node in "${COMPUTE_NODES[@]}"; do
  echo "DEBUG: Node: [$node]"
done

# Defaults
COLLECTIVE=${COLLECTIVE:-"all_reduce"}
NODES=${NODES:-${COMPUTE_NODES[@]}}
START_NODE=${START_NODE:-0}
FORCE_HOST_LIST=${FORCE_HOST_LIST:-0}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -n|--nodes) NODES="$2"; shift 2 ;;
    -c|--collective) COLLECTIVE="$2"; shift 2 ;;
    -s|--start) START_NODE="$2"; shift 2 ;;
    -f|--force) FORCE_HOST_LIST=1; shift 1 ;;
    -h|--help) grep "^# " "$0" | cut -c 3-; exit 0 ;;
    *) echo "ERROR: Unknown option '$1'. Use --help for usage."; exit 1 ;;
  esac
done

NUM_PROCESS=$(( NODES * 8 ))

# Results and Logging Setup
RESULTS_DIR=${RESULTS_DIR:-"$(git rev-parse --show-toplevel 2>/dev/null || echo "$PWD")/results"}
LOG_DIR=${LOG_DIR:-"$RESULTS_DIR/rcclperf"}
mkdir -p "$LOG_DIR"

# Use shared DATETIME from env (e.g. from Ansible) for aggregated runs; RCCL_RUN_INDEX + optional RCCL_RUN_SUFFIX for filenames (.node0, .pair0, etc.)
# LOG is written on the runner (tee below). JSON_LOG is passed to the benchmark; the binary writes
# it on the compute node (rank 0), so the playbook must scp it from that node to the runner.
DATETIME=${DATETIME:-$(date +'%Y%m%d-%H%M%S')}
RUN_SUFFIX="${RCCL_RUN_SUFFIX:-.node}"
ID="${RCCL_RUN_INDEX:+${RUN_SUFFIX}${RCCL_RUN_INDEX}}"
LOG=$LOG_DIR/rccl-test-${COLLECTIVE}-np${NUM_PROCESS}${ID}.${DATETIME}.log
JSON_LOG=$LOG_DIR/rccl-test-${COLLECTIVE}-np${NUM_PROCESS}${ID}.${DATETIME}.json

# Build host string with GPU count
build_host_string_with_gpus() {
  local hosts=""
  local -a ips=("$@")
  for ip in "${ips[@]}"; do
    [[ -z "$hosts" ]] && hosts="${ip}:8" || hosts+=",${ip}:8"
  done
  echo "$hosts"
}

main() {
  local target_nodes=()
  local total_available=${#COMPUTE_NODES[@]}
  for ((i=0; i<NODES; i++)); do
    local idx=$(( (START_NODE + i) % total_available ))
    target_nodes+=("${COMPUTE_NODES[idx]}")
  done
  local host_string=$(build_host_string_with_gpus "${target_nodes[@]}")

  echo "INFO: Host strings: $host_string"
  echo "INFO: Num nodes: $NODES"
  echo "INFO: Running $COLLECTIVE, channels ${NUM_CHANNEL}, qps ${NUM_QP_PER_CHANNEL} ..."

  if [[ "$RCCL_OVER_VF" -eq 1 ]]; then
    echo "INFO: Running RCCL over VF ..."
  fi

  local PER_NET_PEER_ARG_OPT_STR=""
  local EXT_STR=""

  if [[ "$NODES" -eq "2" ]]; then
    if [[ "$COLLECTIVE" == "alltoall" ]] || [[ "$COLLECTIVE" == "alltoallv" ]]; then
      PER_NET_PEER_ARG_OPT_STR="-x RCCL_DISABLE_RAIL_TREES=1"
    fi
  fi

  if [[ "$COLLECTIVE" == "alltoall" ]]; then
    EXT_STR="-x NCCL_WORK_FIFO_BYTES=17179869184"
  else
    EXT_STR="-x RCCL_LL128_FORCE_ENABLE=1"
  fi

  # Always regenerate host.list so each run (e.g. -s 0, -s 1 from master) targets the correct node
  echo "${host_string}" | tr ',' '\n' | sed 's/:\([0-9]*\)/ slots=\1/' > host.list
  HOST_STR="--hostfile host.list"

  set -x

  # Set environment
  PATH="${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH}"
  LD_LIBRARY_PATH="${OMPI_INSTALL_DIR}/lib:${RCCL_HOME_DIR}/build/release:${ANP_HOME_DIR}/build:${LD_LIBRARY_PATH}"
  LD_PRELOAD="${ANP_HOME_DIR}/build/librccl-net.so:${RCCL_HOME_DIR}/build/release/librccl.so.1.0"

  ${OMPI_INSTALL_DIR}/bin/mpirun --np ${NUM_PROCESS} --allow-run-as-root \
   ${HOST_STR} \
   --bind-to numa \
   -x NCCL_IB_GID_INDEX=1 \
   -x NCCL_GDR_FLUSH_DISABLE=1 \
   -x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 \
   -x NCCL_GDRCOPY_ENABLE=0 \
   -x PATH=${PATH} \
   -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
   -x NCCL_IB_HCA=${NCCL_IB_HCA_LIST} \
   --mca btl ^vader,openib \
   --mca oob_tcp_if_include ${OOB_IF} \
   --mca btl_tcp_if_include ${OOB_IF} \
   -x NCCL_IB_QPS_PER_CONNECTION=${NUM_QP_PER_CHANNEL} \
   -x NCCL_TOPO_DUMP_FILE=/tmp/system_run2.txt \
   -x HSA_NO_SCRATCH_RECLAIM=1 \
   -x NCCL_IB_TC=${NCCL_IB_TC} \
   -x NCCL_IB_FIFO_TC=${NCCL_IB_FIFO_TC} \
   -x NCCL_IGNORE_CPU_AFFINITY=1 \
   -x NCCL_DEBUG=VERSION \
   -x NET_OPTIONAL_RECV_COMPLETION=1 \
   -x NCCL_IB_USE_INLINE=1 \
   -x NCCL_SOCKET_IFNAME=${OOB_IF} \
   -x IONIC_LOCKFREE=all \
   -x NCCL_PXN_DISABLE=0 \
   -x NCCL_GRAPH_DUMP_FILE=/tmp/dump_graph.txt \
   ${PER_NET_PEER_ARG_OPT_STR} \
   ${EXT_STR} \
   -x LD_PRELOAD="${LD_PRELOAD}" \
   ${RCCL_TESTS}/build/${COLLECTIVE}_perf -b ${START_SIZE} -e ${END_SIZE} -f 2 -g 1 \
   -n ${NUM_ITER} -c 1 -w ${NUM_WARMUP} -Z json -x ${JSON_LOG}
}

main |& tee -a ${LOG}

echo "INFO: Run Log: $LOG"
cp ${LOG} run.log
