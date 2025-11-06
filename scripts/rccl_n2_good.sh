#!/bin/bash
set -x
mpirun --np 16 --allow-run-as-root -H 10.24.16.109:8,10.24.16.110:8 --bind-to numa -x NCCL_IB_GID_INDEX=1 -x NCCL_GDR_FLUSH_DISABLE=1 -x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 -x NCCL_GDRCOPY_ENABLE=0 -x PATH=/bin:/bin:/usr/local/bin:/opt/rocm/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin -x LD_LIBRARY_PATH=/opt/rccl/build/release -x NCCL_IB_HCA=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1 -x NCCL_DMABUF_ENABLE=0 --mca oob_tcp_if_include eno0 --mca btl_tcp_if_include eno0 -x NCCL_IB_QPS_PER_CONNECTION=1 -x NCCL_TOPO_DUMP_FILE=/tmp/system_rccl_n2.txt -x HSA_NO_SCRATCH_RECLAIM=1 -x NCCL_IB_TC=104 -x NCCL_IB_FIFO_TC=192 -x NCCL_IGNORE_CPU_AFFINITY=1 -x NCCL_DEBUG=VERSION -x NET_OPTIONAL_RECV_COMPLETION=1 -x NCCL_IB_USE_INLINE=1 -x NCCL_SOCKET_IFNAME=eno0 -x IONIC_LOCKFREE=all -x NCCL_PXN_DISABLE=0 -x RCCL_DISABLE_RAIL_TREES=1 -x NCCL_WORK_FIFO_BYTES=17179869184 /opt/rccl-tests/build/all_reduce_perf -b 8 -e 256M -f 2 -g 1

echo "======= BASELINE ======="
cat << EOF
# Collective test starting: all_reduce_perf
# nThread 1 nGpus 1 minBytes 8 maxBytes 268435456 step: 2(factor) warmup iters: 5 iters: 20 agg iters: 1 validation: 1 graph: 0
#
rccl-tests: Version develop:6405c76
# Using devices
#  Rank  0 Group  0 Pid 640384 on mia1-p01-g01 device  0 [0000:75:00] AMD Instinct MI355X
#  Rank  1 Group  0 Pid 640385 on mia1-p01-g01 device  1 [0000:05:00] AMD Instinct MI355X
#  Rank  2 Group  0 Pid 640386 on mia1-p01-g01 device  2 [0000:65:00] AMD Instinct MI355X
#  Rank  3 Group  0 Pid 640387 on mia1-p01-g01 device  3 [0000:15:00] AMD Instinct MI355X
#  Rank  4 Group  0 Pid 640388 on mia1-p01-g01 device  4 [0000:f5:00] AMD Instinct MI355X
#  Rank  5 Group  0 Pid 640389 on mia1-p01-g01 device  5 [0000:85:00] AMD Instinct MI355X
#  Rank  6 Group  0 Pid 640390 on mia1-p01-g01 device  6 [0000:e5:00] AMD Instinct MI355X
#  Rank  7 Group  0 Pid 640391 on mia1-p01-g01 device  7 [0000:95:00] AMD Instinct MI355X
#  Rank  8 Group  0 Pid 379597 on mia1-p01-g02 device  0 [0000:75:00] AMD Instinct MI355X
#  Rank  9 Group  0 Pid 379598 on mia1-p01-g02 device  1 [0000:05:00] AMD Instinct MI355X
#  Rank 10 Group  0 Pid 379599 on mia1-p01-g02 device  2 [0000:65:00] AMD Instinct MI355X
#  Rank 11 Group  0 Pid 379601 on mia1-p01-g02 device  3 [0000:15:00] AMD Instinct MI355X
#  Rank 12 Group  0 Pid 379602 on mia1-p01-g02 device  4 [0000:f5:00] AMD Instinct MI355X
#  Rank 13 Group  0 Pid 379603 on mia1-p01-g02 device  5 [0000:85:00] AMD Instinct MI355X
#  Rank 14 Group  0 Pid 379604 on mia1-p01-g02 device  6 [0000:e5:00] AMD Instinct MI355X
#  Rank 15 Group  0 Pid 379605 on mia1-p01-g02 device  7 [0000:95:00] AMD Instinct MI355X
RCCL version : 2.26.6-heads/drop/2025-08:e1c03c8
HIP version  : 7.0.51831-a3e329ad8
ROCm version : 7.0.1.0-42-9428210
Hostname     : mia1-p01-g01
Librccl path : /opt/rccl/build/release/librccl.so.1.0
#
#                                                              out-of-place                       in-place
#       size         count      type   redop    root     time   algbw   busbw #wrong     time   algbw   busbw #wrong
#        (B)    (elements)                               (us)  (GB/s)  (GB/s)            (us)  (GB/s)  (GB/s)
           8             2     float     sum      -1    47.19    0.00    0.00      0    45.31    0.00    0.00      0
          16             4     float     sum      -1    45.43    0.00    0.00      0    44.79    0.00    0.00      0
          32             8     float     sum      -1    45.07    0.00    0.00      0    44.80    0.00    0.00      0
          64            16     float     sum      -1    45.28    0.00    0.00      0    47.11    0.00    0.00      0
         128            32     float     sum      -1    13715    0.00    0.00      0    33994    0.00    0.00      0
         256            64     float     sum      -1    30939    0.00    0.00      0    44189    0.00    0.00      0
         512           128     float     sum      -1    47854    0.00    0.00      0    40524    0.00    0.00      0
        1024           256     float     sum      -1    34931    0.00    0.00      0    35567    0.00    0.00      0
        2048           512     float     sum      -1    35977    0.00    0.00      0    27853    0.00    0.00      0
        4096          1024     float     sum      -1    30461    0.00    0.00      0    38592    0.00    0.00      0
        8192          2048     float     sum      -1    33302    0.00    0.00      0    20590    0.00    0.00      0
       16384          4096     float     sum      -1    31758    0.00    0.00      0    31780    0.00    0.00      0
       32768          8192     float     sum      -1    28460    0.00    0.00      0    16818    0.00    0.00      0
       65536         16384     float     sum      -1    31817    0.00    0.00      0    30539    0.00    0.00      0
      131072         32768     float     sum      -1    18523    0.01    0.01      0    69.16    1.90    3.55      0
      262144         65536     float     sum      -1    71.53    3.66    6.87      0    71.23    3.68    6.90      0
      524288        131072     float     sum      -1    74.09    7.08   13.27      0    72.81    7.20   13.50      0
     1048576        262144     float     sum      -1    86.09   12.18   22.84      0    86.29   12.15   22.79      0
     2097152        524288     float     sum      -1    103.8   20.19   37.86      0    104.7   20.03   37.56      0
     4194304       1048576     float     sum      -1    123.2   34.03   63.81      0    123.3   34.01   63.77      0
     8388608       2097152     float     sum      -1    171.1   49.03   91.94      0    168.8   49.71   93.20      0
    16777216       4194304     float     sum      -1    266.3   63.00  118.13      0    264.6   63.40  118.87      0
    33554432       8388608     float     sum      -1    387.7   86.54  162.26      0    387.7   86.54  162.27      0
    67108864      16777216     float     sum      -1    600.5  111.76  209.56      0    599.4  111.97  209.94      0
   134217728      33554432     float     sum      -1   1019.3  131.67  246.89      0   1018.5  131.78  247.09      0
   268435456      67108864     float     sum      -1   1421.6  188.83  354.06      0   1421.9  188.79  353.98      0
# Errors with asterisks indicate errors that have exceeded the maximum threshold.
# Out of bounds values : 0 OK
# Avg bus bandwidth    : 51.1721
#
# Collective test concluded: all_reduce_perf
EOF
