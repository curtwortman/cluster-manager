#!/bin/bash
set -x

# Constants
RCCL_TESTS=/opt/rccl-tests
COLLECTIVE=all_reduce
START_MSG_SIZE=8
END_MSG_SIZE=256M
NUM_ITER=${NUM_ITER:-20}
NUM_WARMUP=${NUM_WARMUP:-5}

HOST_LIST="10.24.16.109,10.24.16.110,10.24.16.111,10.24.16.112,10.24.16.113,10.24.16.114,10.24.16.115,10.24.16.116"
NCCL_IB_HCA_LIST="rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1"
OOB_IF="eno0"
NUM_QP_PER_CHANNEL=${NUM_QP_PER_CHANNEL:-1}
NCCL_IB_TC=104
NCCL_IB_FIFO_TC=192

OMPI_INSTALL_DIR=${OMPI_INSTALL_DIR:-"/opt/ompi-4.1.6/install"}
ANP_HOME_DIR=${ANP_HOME_DIR:-"/opt/amd-anp"}
RCCL_HOME_DIR=${ROCM_HOME_DIR:-"/opt/rccl"}
RCCL_TESTS=${RCCL_TESTS:-"/opt/rccl-tests"}

parse_args() {
  NODES=2  # default 2 nodes minimum, since we fix first host
  COMBINATIONS=1
  while [[ $# -gt 0 ]]; do
    case "$1" in
      -n|--nodes) NODES="$2"; shift 2 ;;
      -c|--combinations) COMBINATIONS="$2"; shift 2 ;;
      *) echo "Unknown option: $1"; exit 1 ;;
    esac
  done

  if (( NODES < 2 || NODES > 8 )); then
    echo "Error: -n must be between 2 and 8"
    exit 1
  fi
}

build_host_string_with_gpus() {
  local -n ips=$1
  local hosts=""
  for ip in "${ips[@]}"; do
    [[ -z "$hosts" ]] && hosts="${ip}:8" || hosts+=",${ip}:8"
  done
  echo "$hosts"
}

run_rccl() {
  local hosts_csv="$1"
  local num_hosts=$(( $(grep -o "," <<< "$hosts_csv" | wc -l) + 1 ))
  local num_process=$(( num_hosts * 8 ))

  echo "Running mpirun with hosts: $hosts_csv and NUM_PROCESS=$num_process"

  echo "Running ${COLLECTIVE}, channels ${NUM_CHANNEL}, qps ${NUM_QP_PER_CHANNEL} ..."

  if [[ "$RCCL_OVER_VF" -eq 1 ]]; then
    echo "Running RCCL over VF ..."
  fi

  PER_NET_PEER_ARG_OPT_STR="" EXT_STR=""

  # Get the size of the list
  num_nodes=${#compute_nodes[@]}
  echo "Num nodes: $num_nodes"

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

  PATH=${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH}
  LD_LIBRARY_PATH=${RCCL_HOME_DIR}/build/release:${ANP_HOME_DIR}/build:${OMPI_INSTALL_DIR}/lib:${LD_LIBRARY_PATH}
  LD_PRELOAD=${ANP_HOME_DIR}/build/librccl-net.so:${RCCL_HOME_DIR}/build/release/librccl.so.1.0

  ${OMPI_INSTALL_DIR}/bin/mpirun --np ${num_process} --allow-run-as-root \
  -H "${hosts_csv}" \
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
    \
    -x LD_PRELOAD=${LD_PRELOAD} \
    ${RCCL_TESTS}/build/${COLLECTIVE}_perf -b ${START_MSG_SIZE} -e ${END_MSG_SIZE} -f 2 -g 1 -n ${NUM_ITER} -c 1 -w ${NUM_WARMUP}

    #-x NCCL_TOPO_FILE=/home/amd/topo.xml \
    #-x NCCL_WORK_FIFO_BYTES=17179869184 \
    #-x RCCL_DISABLE_RAIL_TREES=1 \
    #-x NCCL_DMABUF_ENABLE=0 \
}


generate_combinations() {
  local arr_name=$1
  local comb_name=$2
  local start=$3
  local comb_len=$4
  local comb_target_size=$5

  declare -n __arr_ref=$arr_name
  declare -n __comb_ref=$comb_name

  if (( comb_len == comb_target_size )); then
    local hostlist
    hostlist=$(build_host_string_with_gpus __comb_ref)
    timeout 60s run_rccl "$hostlist"
    return
  fi

  for ((i = start; i < ${#__arr_ref[@]}; i++)); do
    __comb_ref[comb_len]=${__arr_ref[i]}
    generate_combinations "$arr_name" "$comb_name" $((i + 1)) $((comb_len + 1)) "$comb_target_size"
  done
}

main() {
  parse_args "$@"

  IFS=',' read -r -a ALL_HOSTS <<< "$HOST_LIST"
  FIRST_HOST="${ALL_HOSTS[0]}"
  REMAINING_HOSTS=("${ALL_HOSTS[@]:1}")

  # Number of hosts to combine with the first fixed host
  COMB_SIZE=$(( NODES - 1 ))

  # Limit COMBINATIONS to COMB_SIZE
  if (( COMBINATIONS > COMB_SIZE )); then
    COMBINATIONS=$COMB_SIZE
  fi

  declare -a comb=()

  generate_combinations_wrapper() {
    local arr_name=$1
    local comb_name=$2
    local comb_size=$3

    declare -n __arr=$arr_name
    local -a temp_comb=()

    generate_combinations_inner() {
      local start_idx=$1
      local comb_len=$2

      if (( comb_len == comb_size )); then
        local full_combo=("$FIRST_HOST" "${temp_comb[@]}")
        run_rccl "$(build_host_string_with_gpus full_combo)"
        return
      fi

      for ((i = start_idx; i < ${#__arr[@]}; i++)); do
        temp_comb[comb_len]=${__arr[i]}
        generate_combinations_inner $((i + 1)) $((comb_len + 1))
      done
    }

    generate_combinations_inner 0 0
  }

  for size in $(seq 1 $COMBINATIONS); do
    generate_combinations_wrapper REMAINING_HOSTS comb $size
  done
}

main "$@"

