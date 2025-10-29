#!/bin/bash
set -x

NUM_PROCESS=8 # Number of GPUS
OOB_IF="eno0" # Server Management Interface IP Address
HOST_LIST="10.24.16.109:8" 
NCCL_IB_HCA_LIST=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1
UCX_NET_DEVICE_LIST=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1

RCCL_TESTS=/home/amd/ainic_sw/rccl-tests
COLLECTIVE=all_reduce
START_MSG_SIZE=8
END_MSG_SIZE=256M

/opt/ompi/bin/mpirun --allow-run-as-root -np ${NUM_PROCESS} --bind-to numa \
  -H ${HOST_LIST} \
  --mca oob_tcp_if_include ${OOB_IF} \
  --mca btl_tcp_if_include ${OOB_IF} \
  -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
  -x NCCL_IB_HCA=${NCCL_IB_HCA_LIST} \
  -x UCX_NET_DEVICES=${UCX_NET_DEVICE_LIST} \
  -x PATH=${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH} \
  ${RCCL_TESTS}/build/${COLLECTIVE}_perf -b ${START_MSG_SIZE} -e ${END_MSG_SIZE} -f 2 -g 1
