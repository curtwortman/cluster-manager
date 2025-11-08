#!/bin/bash
#
# Copyright(C) Advanced Micro Devices, Inc. All rights reserved.
#
# You may not use this software and documentation (if any) (collectively,
# the "Materials") except in compliance with the terms and conditions of
# the Software License Agreement included with the Materials or otherwise as
# set forth in writing and signed by you and an authorized signatory of AMD.
# If you do not have a copy of the Software License Agreement, contact your
# AMD representative for a copy.
#
# You agree that you will not reverse engineer or decompile the Materials,
# in whole or in part, except as allowed by applicable law.
# THE MATERIALS ARE DISTRIBUTED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OR
# REPRESENTATIONS OF ANY KIND, EITHER EXPRESS OR IMPLIED.
#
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

# set rccl script path accordingly
rccl_script=$(pwd)"/rccl_exec.sh"

# rocm installation dir/paths
ROCM_PATH=/opt/rocm
RCCL_INSTALL_DIR=${ROCM_PATH}
OMPI_INSTALL_DIR=/opt/ompi-5.0.8/install
AINIC_DIR=/opt
RCCL_TESTS=${AINIC_DIR}/rccl-tests

# OOB interface name
OOB_IF=eno0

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

# collectives to run in the rccl test modify as per the test
collectives_list=(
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

# modify list of compute nodes
compute_nodes=(
  "10.24.16.109"
  "10.24.16.110"
  "10.24.16.111"
  "10.24.16.112"
  "10.24.16.113"
  "10.24.16.114"
  "10.24.16.115"
  "10.24.16.116"
)

# RCCL script type (bash or python) and script name, fix before use
rccl_script_type="/bin/bash"
host_str=$(printf "%s," "${compute_nodes[@]/%/:${NUM_GPUS_PER_NODE}}")
host_str=${host_str%,}
export PATH=${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH}
export LD_LIBRARY_PATH=${OMPI_INSTALL_DIR}/lib:${RCCL_HOME_DIR}/build/release:${ANP_HOME_DIR}/build:${LD_LIBRARY_PATH}
export LD_PRELOAD=${ANP_HOME_DIR}/build/librccl-net.so:${RCCL_HOME_DIR}/build/release/librccl.so.1.0
export NUM_PROCESS=$((NUM_GPUS_PER_NODE*${#compute_nodes[@]}))
export HOST_LIST=${host_str}
echo "collectives_list=${collectives_list[@]}"
echo "compute_nodes=${compute_nodes[@]}"
echo "rccl_script_type=$rccl_script_type"
echo "rccl_script=$rccl_script"
echo "node_init_script=$node_init_script"
