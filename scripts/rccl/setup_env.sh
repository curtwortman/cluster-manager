#!/bin/bash

# input/test params
COLLECTIVE=${1:-all_reduce}
START_MSG_SIZE=${2:-16}
END_MSG_SIZE=${3:-16G}
NUM_ITER=${4:-20}
NUM_WARMUP=${5:-5}
NUM_GPUS_PER_NODE=8
NUM_CHANNEL=64
NUM_QP_PER_CHANNEL=${6:-1}

# set this to 1 for RCCL over VF, set to 0 for PF
RCCL_OVER_VF=0

# rocm installation dir/paths
ROCM_PATH=/opt/rocm
RCCL_INSTALL_DIR=${ROCM_PATH}
OMPI_INSTALL_DIR=/opt/ompi-5.0.8/install
AINIC_DIR=/opt
RCCL_TESTS=${AINIC_DIR}/rccl-tests

# modify RCCL and plugin home directories
RCCL_HOME_DIR=${AINIC_DIR}/rccl
ANP_HOME_DIR=${AINIC_DIR}/amd-anp

# modify list of AINIC interfaces names
UCX_NET_DEVICE_LIST=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1

# modify list of ROCE interfaces
NCCL_IB_HCA_LIST=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1

# modify NCCL_IB_TC
NCCL_IB_TC=104

# modify NCCL_IB_FIFO_TC
NCCL_IB_FIFO_TC=192

# modify list of compute nodes
COMPUTE_NODES=(
  "10.24.16.109"
  "10.24.16.110"
  "10.24.16.111"
  "10.24.16.112"
  "10.24.16.113"
  "10.24.16.114"
  "10.24.16.115"
  "10.24.16.116"
)

# OOB interface name
OOB_IF=eno0

# collectives to run in the rccl test modify as per the test
COLLECTIVES_LIST=(
  "all_reduce"
  "alltoall"
  "alltoallv"
  "broadcast"
  "reduce_scatter"
  "all_gather"
  "reduce"
  "scatter"
  "gather"
  "sendrecv"
)

# RCCL script type (bash or python) and script name, fix before use
host_str=$(printf "%s," "${COMPUTE_NODES[@]/%/:${NUM_GPUS_PER_NODE}}")
host_str=${host_str%,}
export PATH=${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH}
export LD_LIBRARY_PATH=${OMPI_INSTALL_DIR}/lib:${RCCL_HOME_DIR}/build/release:${ANP_HOME_DIR}/build:${LD_LIBRARY_PATH}
export LD_PRELOAD=${ANP_HOME_DIR}/build/librccl-net.so:${RCCL_HOME_DIR}/build/release/librccl.so.1.0
export NUM_PROCESS=$((NUM_GPUS_PER_NODE*${#COMPUTE_NODES[@]}))
export HOST_LIST=${host_str}
echo "COLLECTIVES_LIST=${COLLECTIVES_LIST[@]}"
echo "COMPUTE_NODES=${COMPUTE_NODES[@]}"
