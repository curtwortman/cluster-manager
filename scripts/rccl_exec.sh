#!/bin/bash
source $(pwd)/setup_env.sh > /dev/null

echo "Running $COLLECTIVE, channels ${NUM_CHANNEL}, qps ${NUM_QP_PER_CHANNEL} ..."

if [[ "$RCCL_OVER_VF" -eq 1 ]]; then
        echo "Running RCCL over VF ..."
fi

PER_NET_PEER_ARG_OPT_STR=""
EXT_STR=""

# Get the size of the list
num_nodes=${#compute_nodes[@]}
echo "Num nodes: $num_nodes"

if [[ "$num_nodes" -eq "2" ]]; then
        if [[ "$COLLECTIVE" == "alltoall" ]] || [[ "$COLLECTIVE" == "alltoallv" ]]; then
                PER_NET_PEER_ARG_OPT_STR="
-x RCCL_DISABLE_RAIL_TREES=1"
        fi
fi

if [[ "$COLLECTIVE" == "alltoall" ]]; then
        EXT_STR="
-x NCCL_WORK_FIFO_BYTES=17179869184"
else
        EXT_STR="
-x RCCL_LL128_FORCE_ENABLE=1"
fi

set -x

/usr/bin/mpirun --np ${NUM_PROCESS} --allow-run-as-root \
        -H ${HOST_LIST} \
        --bind-to numa \
        -x NCCL_IB_GID_INDEX=1 \
        -x NCCL_GDR_FLUSH_DISABLE=1 \
        -x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 \
        -x NCCL_GDRCOPY_ENABLE=0 \
        -x PATH=${PATH} \
        -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
        -x NCCL_IB_HCA=${NCCL_IB_HCA_LIST} \
        --mca oob_tcp_if_include ${OOB_IF} \
        --mca btl_tcp_if_include ${OOB_IF} \
        -x NCCL_IB_QPS_PER_CONNECTION=${NUM_QP_PER_CHANNEL} \
        -x NCCL_TOPO_DUMP_FILE=/tmp/system_run2.txt \
        -x HSA_NO_SCRATCH_RECLAIM=1 \
        -x NCCL_IB_TC=104 \
        -x NCCL_IB_FIFO_TC=192 \
        -x NCCL_IGNORE_CPU_AFFINITY=1 \
        -x NCCL_DEBUG=VERSION \
        -x NET_OPTIONAL_RECV_COMPLETION=1 \
        -x NCCL_IB_USE_INLINE=1 \
        -x NCCL_SOCKET_IFNAME=${OOB_IF} \
        -x rdmaLOCKFREE=all \
        -x NCCL_PXN_DISABLE=0 \
        ${PER_NET_PEER_ARG_OPT_STR} \
        ${EXT_STR} \
        \
        -x LD_PRELOAD="${ANP_HOME_DIR}/build/librccl-net.so:${RCCL_HOME_DIR}/build/release/librccl.so.1.0" \
        ${RCCL_TESTS}/build/${COLLECTIVE}_perf -b ${START_MSG_SIZE} -e ${END_MSG_SIZE} -f 2 -g 1 -n ${NUM_ITER} -c 1 -w ${NUM_WARMUP}
