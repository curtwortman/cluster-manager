#!/bin/bash
#export HPCX_HOME=/root/hpcx-v2.23-gcc-inbox-ubuntu22.04-cuda12-x86_64
#source $HPCX_HOME/hpcx-init.sh
#hpcx_load

HOSTS=10.24.16.109,10.24.16.110,10.24.16.111,10.24.16.112,10.24.16.113,10.24.16.114,10.24.16.115,10.24.16.116

#ENDING
cleanup() {
        echo "Caught Ctrl+C! Cleaning up..."
        # Add any cleanup commands here
        exit 666
}

# Trap SIGINT (Ctrl+C) and call the cleanup function
trap cleanup SIGINT

IFS=',' read -r -a ip_array <<< "$HOSTS"
NP=$(echo "${ip_array[@]}" | tr ' ' '\n' | sort -u | wc -l)

NEW_NP=$(( NP * 8 ))
NEW_HOSTS=$(echo $HOSTS | sed 's/\([0-9\.]*\)/\1:8/g')
echo NP $NP
echo NEW_NP $NEW_NP
echo HOSTS $HOSTS
echo NEW_HOSTS $NEW_HOSTS

SUBNET="10.12.16.0/24"

#-x NCCL_MIN_CTAS=32 \
#-x NCCL_MAX_CTAS=32 \
#-x NCCL_SOCKET_IFNAME=ens1np0 \
#-x NCCL_MIN_NCHANNELS=16 \ DEFAULT
#-x NCCL_MIN_NCHANNELS=32 \

#-x NCCL_MIN_NCHANNELS=32 \
#-x NCCL_IB_HCA=mlx5_0,mlx5_1,mlx5_2,mlx5_3,mlx5_6,mlx5_7,mlx5_8,mlx5_9 \
#-x NCCL_IB_HCA=mlx5_0,mlx5_1,mlx5_2,mlx5_3 \
#-x NCCL_IB_HCA=mlx5_6,mlx5_7,mlx5_8,mlx5_9 \
#-x NCCL_CROSS_NIC=0 \
#-x NCCL_CUMEM_ENABLE=0 \
#-x NCCL_IB_QPS_PER_CONNECTION=4 \
#-x NCCL_IGNORE_CPU_AFFINITY=1 \
#-x NCCL_IB_GID_INDEX=3 \
#-x NCCL_IB_PCI_RELAXED_ORDERING=2 \
#-x NCCL_IB_TC=96 \
#-x NCCL_IB_DISABLE=0 \
#-x NCCL_PXN_DISABLE=1 \
#-x NCCL_P2P_PXN_LEVEL=0 \
#-x NCCL_IB_TIMEOUT=18 \
#-x NCCL_P2P_NET_CHUNKSIZE=262144 \
#-x NCCL_NVLS_CHUNKSIZE=524288 \
#-x NCCL_IB_HCA=mlx5_0,mlx5_1,mlx5_2,mlx5_3,mlx5_6,mlx5_7,mlx5_8,mlx5_9 \
#-x NCCL_IB_GID_INDEX=3 \
#-x NCCL_NET_GDR_LEVEL=LOC \
#-x NCCL_IB_TIMEOUT=22 \
#-x NCCL_IB_HCA=mlx5_0 \
#set -x
#mpirun --bind-to none --allow-run-as-root \
mpirun --bind-to numa --allow-run-as-root \
--mca btl openib,ofi \
-x NCCL_IB_HCA=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1 \
-x NCCL_CROSS_NIC=1 \
-x NCCL_CUMEM_ENABLE=1 \
-x NCCL_IB_GID_INDEX=1 \
-x NCCL_IB_QPS_PER_CONNECTION=2 \
-x NCCL_IB_SPLIT_DATA_ON_QPS=0 \
-x NCCL_IB_PCI_RELAXED_ORDERING=1 \
-x NCCL_IB_TC=${NCCL_IB_TC} \
-x NCCL_P2P_NET_CHUNKSIZE=2097152 \
-np ${NEW_NP} -H ${NEW_HOSTS} \
/usr/local/bin/all_reduce_perf -g1 -b 1G -f 2 -e 16G

#/mnt/nfs/HPE/bind.nccl.sh /mnt/nfs/HPE/tf-allreduce.sh
#/opt/nccl-tests/build/all_reduce_perf -g1 -b 16M -f 2 -e 16G -N 5
#bash -c 'prlimit --nofile=1048576 -- /root/allreduce.sh'
