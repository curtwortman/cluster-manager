#!/usr/bin/bash

# Notes on variables
# GPUPERNODE: number of GPUs in each server node. The assumption is that we are
#               testing the exact same number of GPUs in each server
# HOSTS_ARR: lists or hostnames or ip addresses of the nodes under test
# ROCE: if it's one the RDMA GID index is 3. Otherwise we let RCCL pick the
#       default for IB.

TIMESTAMP=$(date +"%Y%m%d%H%M%S")
GPUPERNODE=8
HOSTS_ARR=(server1 server2)
#HOSTS_ARR=(300x-pla-u14-03.pla.dcgpu 300x-pla-u14-09.pla.dcgpu 300x-pla-u14-15.pla.dcgpu 300x-pla-u14-33.pla.dcgpu)


MPIARGS+="-bind-to numa "
MPIARGS+="-map-by slot "
MPIARGS+="-x NCCL_ALGO=Ring "
MPIARGS+="-x NCCL_SOCKET_IFNAME=${OOB_IF}"
MPIARGS+="-x NCCL_IB_HCA=${NCCL_IB_HCA_LIST}"
MPIARGS+="-x IB_PCI_RELAXED_ORDERING=1 "
MPIARGS+="-x NCCL_IB_QPS=2 "
MPIARGS+="-x HSA_FORCE_FINE_GRAIN_PCIE=1 "
MPIARGS+="-x NCCL_PROTO=Simple "
MPIARGS+="-x NCCL_DEBUG=version "
#MPIARGS+="-x NCCL_DEBUG=info "
MPIARGS+="-x NCCL_NET_GDR_LEVEL=3 "
#MPIARGS+="-x RCCL_ENABLE_INTRANET=1 "

ROCE=0
if [[ ${ROCE} -eq 1 ]]; then
    gid_index="-x NCCL_IB_GID_INDEX=3"
else
    gid_index=""
fi

# Parse the host list and format it into something acceptable by mpirun command
function gethosts() { # argument=<number_of_nodes>
    last_idx=$(($1 - 1))
    for i in $(seq 0 $last_idx); do
        hosts="${hosts},${HOSTS_ARR[$i]}:${GPUPERNODE}"
    done
    hosts=${hosts:1}
    echo "${hosts}"
}

# Runs all rccl-tests benchmark, each one starting from a message size of 8 bytes
# and ending to a message size of 32GB. Note that for odd number of nodes,
# we might get non-optimal bandwidth as 2^X bytes is not always 4-bytes aligned
# for an odd number of nodes.
# Note that for unaligned data, usually higher level libraries (example pytorch)
# handles the alignment by padding extra bytes before actual data.
function run_rccl_tests() { # argument=<number_of_nodes>
    num_nodes=$1
    suts=$(gethosts $num_nodes)
#   for bench in all_gather_perf all_reduce_perf alltoall_perf broadcast_perf gather_perf reduce_perf reduce_scatter_perf scatter_perf sendrecv_perf; do
    for bench in all_reduce_perf; do
        cmd="/opt/ompi/bin/mpirun -np $((num_nodes * GPUPERNODE)) -H ${suts} ${gid_index} ${MPIARGS} --mca pml ucx --mca btl ^openib /opt/rccl-tests/build/${bench} -b 8 -e 16G -f 2 -g 1 -c 1 -n 100"
        outfile=${TIMESTAMP}_${num_nodes}nodes_${bench}.txt
        echo "Running '${cmd}'" 2>&1 | tee -a ${outfile}
        echo "outputfile: '$outfile'"
        for i in {1..1}; do
            echo "${bench}_run${i}####################" 2>&1 | tee -a ${outfile}
            ${cmd} 2>&1 | tee -a ${outfile}
  done
        sleep 5
    done

}

# Run all rccl-tests benchmark. Each benchmark starts from a 4 byte aligned
# message size to improve performance for odd number of nodes.
# The beginning message size will be = 4bytes * num_gpus_pernode * num_nodes
# for instance for 5 nodes each with 8 GPUs the starting message size is 160 bytes
function run_rccl_tests_four_bytes_aligned() { # argument=<number_of_nodes>
    num_nodes=$1
    suts=$(gethosts $num_nodes)
    small_msg=$((GPUPERNODE * num_nodes * 4)) # 4 bytes aligned message
    for bench in all_gather_perf all_reduce_perf alltoall_perf broadcast_perf gather_perf reduce_perf reduce_scatter_perf scatter_perf sendrecv_perf; do
        cmd="/opt/ompi/bin/mpirun -np $((num_nodes * GPUPERNODE)) -H ${suts} ${gid_index} -x NCCL_DEBUG=version  --mca pml ucx --mca btl ^openib /opt/rccl-tests/build/${bench} -b ${small_msg} -e 32G -f 2 -g 1
        outfile=${TIMESTAMP}_${num_nodes}nodes_${bench}_4bytes_aligned.txt
        echo "Running '${cmd}'"
        echo "outputfile: '$outfile'"
        for i in {1..5}; do
            echo "${bench}_run${i}####################" 2>&1 | tee -a ${outfile}
            ${cmd} 2>&1 | tee -a ${outfile}
        done
        sleep 5
    done

}

#run_rccl_tests 1 # single node test
echo "==========================="
run_rccl_tests 2 # 2 node test
echo "==========================="
#run_rccl_tests 4 # 4 node test
echo "==========================="
#run_rccl_tests 8 # 8 node test
#echo "==========================="

