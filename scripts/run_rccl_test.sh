#!/bin/bash

# Notes on variables
# GPUPERNODE: number of GPUs in each server node. The assumption is that we are
#               testing the exact same number of GPUs in each server
# HOSTS_ARR: lists or hostnames or ip addresses of the nodes under test
# ROCE: if it's one the RDMA GID index is 3. Otherwise we let RCCL pick the
#       default for IB.

TIMESTAMP=$(date +"%Y%m%d%H%M%S")
GPUPERNODE=8

# HOSTS_ARR can be set by passing a space-separated list to HOST_LIST or by array definition below
if [[ -z "${HOST_LIST}" ]]; then
    # Default hardcoded array as fallback
    HOSTS_ARR=(300x-pla-u14-03.pla.dcgpu 300x-pla-u14-09.pla.dcgpu 300x-pla-u14-15.pla.dcgpu 300x-pla-u14-33.pla.dcgpu)
else
    read -ra HOSTS_ARR <<< "${HOST_LIST}"
fi

# MPI argument configuration
MPIARGS="-bind-to numa \
-map-by slot \
-x NCCL_ALGO=Ring \
-x NCCL_SOCKET_IFNAME=${OOB_IF} \
-x NCCL_IB_HCA=${NCCL_IB_HCA_LIST} \
-x IB_PCI_RELAXED_ORDERING=1 \
-x NCCL_IB_QPS=2 \
-x HSA_FORCE_FINE_GRAIN_PCIE=1 \
-x NCCL_PROTO=Simple \
-x NCCL_DEBUG=version \
-x NCCL_NET_GDR_LEVEL=3 "
# Optionally: -x NCCL_DEBUG=info

ROCE=0
if [[ ${ROCE} -eq 1 ]]; then
    gid_index="-x NCCL_IB_GID_INDEX=3"
else
    gid_index=""
fi

# Parse the host list and format it into something acceptable by mpirun command
function gethosts() { # argument=<number_of_nodes>
    local num_nodes="$1"
    local hosts=""
    local last_idx=$((num_nodes - 1))
    for i in $(seq 0 $last_idx); do
        hosts="${hosts},${HOSTS_ARR[$i]}:${GPUPERNODE}"
    done
    hosts="${hosts:1}"
    echo "${hosts}"
}

# Runs all rccl-tests benchmark, each one starting from a message size of 8 bytes
# and ending to a message size of 32GB. Note that for odd number of nodes,
# we might get non-optimal bandwidth as 2^X bytes is not always 4-bytes aligned
# for an odd number of nodes.
# Note that for unaligned data, usually higher level libraries (example pytorch)
# handles the alignment by padding extra bytes before actual data.
function run_rccl_tests() { # argument=<number_of_nodes>
    local num_nodes="$1"
    local suts
    suts="$(gethosts "$num_nodes")"
    for bench in all_reduce_perf; do
        local cmd="/opt/ompi/bin/mpirun -np $((num_nodes * GPUPERNODE)) -H ${suts} ${gid_index} ${MPIARGS} --mca pml ucx --mca btl ^openib /opt/rccl-tests/build/${bench} -b 8 -e 16G -f 2 -g 1 -c 1 -n 100"
        local outfile="${TIMESTAMP}_${num_nodes}nodes_${bench}.txt"
        echo "Running '${cmd}'" 2>&1 | tee -a "${outfile}"
        echo "outputfile: '${outfile}'"
        for i in {1..1}; do
            echo "${bench}_run${i}####################" 2>&1 | tee -a "${outfile}"
            eval "${cmd}" 2>&1 | tee -a "${outfile}"
        done
        sleep 5
    done
}

# Run all rccl-tests benchmark. Each benchmark starts from a 4 byte aligned
# message size to improve performance for odd number of nodes.
# The beginning message size will be = 4bytes * num_gpus_pernode * num_nodes
# for instance for 5 nodes each with 8 GPUs the starting message size is 160 bytes
function run_rccl_tests_four_bytes_aligned() { # argument=<number_of_nodes>
    local num_nodes="$1"
    local suts
    suts="$(gethosts "$num_nodes")"
    local small_msg=$((GPUPERNODE * num_nodes * 4)) # 4 bytes aligned
    for bench in all_gather_perf all_reduce_perf alltoall_perf broadcast_perf gather_perf reduce_perf reduce_scatter_perf scatter_perf sendrecv_perf; do
        local cmd="/opt/ompi/bin/mpirun -np $((num_nodes * GPUPERNODE)) -H ${suts} ${gid_index} -x NCCL_DEBUG=version --mca pml ucx --mca btl ^openib /opt/rccl-tests/build/${bench} -b ${small_msg} -e 32G -f 2 -g 1"
        local outfile="${TIMESTAMP}_${num_nodes}nodes_${bench}_4bytes_aligned.txt"
        echo "Running '${cmd}'"
        echo "outputfile: '${outfile}'"
        for i in {1..5}; do
            echo "${bench}_run${i}####################" 2>&1 | tee -a "${outfile}"
            eval "${cmd}" 2>&1 | tee -a "${outfile}"
        done
        sleep 5
    done
}

echo "==========================="
run_rccl_tests 1 # single node test
echo "---------------------------"
#run_rccl_tests 2 # 2 node test
echo "---------------------------"
#run_rccl_tests 4 # 4 node test
echo "---------------------------"
#run_rccl_tests 8 # 8 node test
#echo "==========================="
