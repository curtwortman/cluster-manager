#!/bin/bash
set -x

# Default paths
OMPI_INSTALL_DIR=${OMPI_INSTALL_DIR:-"/opt/ompi-5.0.8/install"}
ANP_HOME_DIR=${ANP_HOME_DIR:-"/opt/amd-anp"}
RCCL_HOME_DIR=${RCCL_HOME_DIR:-"/opt/rccl"}
RCCL_TESTS=${RCCL_TESTS:-"/opt/rccl-tests"}
ROCM_PATH=${ROCM_PATH:-"/opt/rocm"}

# Benchmark parameters
START_MSG_SIZE=${START_MSG_SIZE:-8}
END_MSG_SIZE=${END_MSG_SIZE:-16G}
NUM_ITER=${NUM_ITER:-20}
NUM_WARMUP=${NUM_WARMUP:-5}

# Network settings
NCCL_IB_TC=104
NCCL_IB_FIFO_TC=192
NUM_QP_PER_CHANNEL=${NUM_QP_PER_CHANNEL:-1}
GID=1
NCCL_IB_HCA_LIST="ionic_0:$GID,ionic_1:$GID,ionic_2:$GID,ionic_3:$GID,ionic_4:$GID,ionic_5:$GID,ionic_5:$GID,ionic_7:$GID,ionic_8:$GID"
OOB_IF="enp81s0f1np1"

# Compute nodes array
COMPUTE_NODES=(
  "172.30.160.127"
  "172.30.160.126"
  "172.30.160.165"
  "172.30.160.201"
  "172.30.160.131"
  "172.30.160.111"
  "172.30.160.119"
  "172.30.160.193"
  "172.30.160.204"
)

# Parse command line arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -n|--nodes) NODES="$2"; shift 2 ;;
    -c|--collective) COLLECTIVE="$2"; shift 2 ;;
    -s|--start) START_NODE="$2"; shift 2 ;;
    *) echo "ERROR: Unknown option '$1'. Valid options are -n|--nodes <count>, -c|--collective <name>, -s|--start <num>"; exit 1 ;;
  esac
done
# Defaults
COLLECTIVE=${COLLECTIVE:-"all_reduce"}
NODES=${NODES:-8}
START_NODE=${START_NODE:-0}

# Build host string with GPU count
build_host_string_with_gpus() {
  local hosts=""
  local -a ips=("$@")
  for ip in "${ips[@]}"; do
    [[ -z "$hosts" ]] && hosts="${ip}:8" || hosts+=",${ip}:8"
  done
  echo "$hosts"
}

# Main
host_string=$(build_host_string_with_gpus "${COMPUTE_NODES[@]:0:$NODES}")
num_nodes=$NODES
echo "Host strings: $host_string"
echo "Num nodes: $num_nodes"
echo "Running $COLLECTIVE, channels ${NUM_CHANNEL}, qps ${NUM_QP_PER_CHANNEL} ..."

if [[ "$RCCL_OVER_VF" -eq 1 ]]; then
  echo "Running RCCL over VF ..."
fi

PER_NET_PEER_ARG_OPT_STR=""
EXT_STR=""

if [[ "$num_nodes" -eq "2" ]]; then
  if [[ "$COLLECTIVE" == "alltoall" ]] || [[ "$COLLECTIVE" == "alltoallv" ]]; then
    PER_NET_PEER_ARG_OPT_STR="-x RCCL_DISABLE_RAIL_TREES=1"
  fi
fi

if [[ "$COLLECTIVE" == "alltoall" ]]; then
  EXT_STR="-x NCCL_WORK_FIFO_BYTES=17179869184"
else
  EXT_STR="-x RCCL_LL128_FORCE_ENABLE=1"
fi

[[ -f host.list ]] && HOST_STR="--hostfile host.list" || HOST_STR="-H ${host_string}"

# Set environment
PATH="${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH}"
LD_LIBRARY_PATH="${OMPI_INSTALL_DIR}/lib:${RCCL_HOME_DIR}/build/release:${ANP_HOME_DIR}/build:${LD_LIBRARY_PATH}"
LD_PRELOAD="${ANP_HOME_DIR}/build/librccl-net.so:${RCCL_HOME_DIR}/build/release/librccl.so.1.0"

NUM_PROCESS=$(( num_nodes * 8 ))

# Results and Logging Setup
RESULTS_DIR=${RESULTS_DIR:-"$PWD/results"}
LOG_DIR=${LOG_DIR:-"$RESULTS_DIR/rcclperf"}
mkdir -p "$LOG_DIR"

DATETIME=$(date +'%Y%m%d-%H%M%S')
LOG=$LOG_DIR/rccl-test-${COLLECTIVE}-np${NUM_PROCESS}.${DATETIME}.log
JSON_LOG=$LOG_DIR/rccl-test-${COLLECTIVE}-np${NUM_PROCESS}.${DATETIME}.json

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
 ${PER_NET_PEER_ARG_OPT_STR} \
 ${EXT_STR} \
 -x LD_PRELOAD="${LD_PRELOAD}" \
 ${RCCL_TESTS}/build/${COLLECTIVE}_perf -b ${START_MSG_SIZE} -e ${END_MSG_SIZE} -f 2 -g 1 \
 -n ${NUM_ITER} -c 1 -w ${NUM_WARMUP} -Z json -x ${JSON_LOG} \
 |& tee -a ${LOG}

set +x
echo "INFO: Run Log: $LOG"
cp ${LOG} run.log

