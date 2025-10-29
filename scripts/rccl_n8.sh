#!/bin/bash
set -x

NUM_PROCESS=64 # Number of GPUS
OOB_IF="eno0" # Server Management Interface IP Address
NCCL_IB_HCA_LIST=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1
UCX_NET_DEVICE_LIST=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1

HOST_LIST="10.24.16.109:8,10.24.16.110:8,10.24.16.111:8,10.24.16.112:8,10.24.16.113:8,10.24.16.114:8,10.24.16.115:8,10.24.16.116:8" 
RCCL_TESTS=/home/amd/ainic_sw/rccl-tests
COLLECTIVE=all_reduce
START_MSG_SIZE=8
END_MSG_SIZE=256M

/home/amd/ainic_sw/ompi-4.1.6/install/bin/mpirun --np ${NUM_PROCESS} --allow-run-as-root -H ${HOST_LIST} --bind-to numa \
  -x NCCL_IB_GID_INDEX=1 \
  -x NCCL_GDR_FLUSH_DISABLE=1 \
  -x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 \
  -x NCCL_GDRCOPY_ENABLE=0 \
  -x PATH=${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH} \
  -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
  -x NCCL_IB_HCA=${NCCL_IB_HCA_LIST} \
  -x NCCL_DMABUF_ENABLE=0 \
  --mca oob_tcp_if_include ${OOB_IF} \
  --mca btl_tcp_if_include ${OOB_IF} \
  -x NCCL_IB_QPS_PER_CONNECTION=1 \
  -x NCCL_TOPO_DUMP_FILE=/tmp/system_rccl_n2.txt \
  -x HSA_NO_SCRATCH_RECLAIM=1 \
  -x NCCL_IB_TC=104 \
  -x NCCL_IB_FIFO_TC=192 \
  -x NCCL_IGNORE_CPU_AFFINITY=1 \
  -x NCCL_DEBUG=VERSION \
  -x NET_OPTIONAL_RECV_COMPLETION=1 \
  -x NCCL_IB_USE_INLINE=1 \
  -x NCCL_SOCKET_IFNAME=${OOB_IF} \
  -x IONIC_LOCKFREE=all \
  -x NCCL_PXN_DISABLE=0 \
  -x RCCL_DISABLE_RAIL_TREES=1 \
  -x NCCL_WORK_FIFO_BYTES=17179869184 \
  ${RCCL_TESTS}/build/${COLLECTIVE}_perf -b ${START_MSG_SIZE} -e ${END_MSG_SIZE} -f 2 -g 1
  #/opt/rccl-tests/build/alltoall_perf -b 16 -e 16G -f 2 -g 1 -n 20 -c 1 -w 5
