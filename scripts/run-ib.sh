#!/bin/bash

PERFTEST_DIR=/opt/rdma-perftest/install/bin
DEVICES=rdma0
DURATION=60
ib_port=1
gpu_id=0
qp=4
tclass=96
port=5001
rate=1M
TIMEOUT=120
#USE_ROCM_STR="--use_rocm=$gpu_id"


# Compute nodes array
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

num_nodes=${#compute_nodes[@]}
for ((i=0; i<num_nodes; i++)); do
  server_ip=${compute_nodes[i]}
  # Client is next node, wrap around at end
  client_idx=$(( (i + 1) % num_nodes ))
  client_ip=${compute_nodes[client_idx]}

  for dev in $DEVICES; do
    echo "Running server on $server_ip device $dev"
    ssh $server_ip "$PERFTEST_DIR/ib_write_bw -d $dev -i $ib_port -D $DURATION -F -x 1 -q $qp -b --tclass $tclass -s $rate --report_gbits -p $port $USE_ROCM_STR --out_json_file=${dev}_srv.json" &
    server_pid=$!

    # Give server time to initialize
    sleep 3

    echo "Running client on $client_ip connecting to $server_ip device $dev"
    mpirun -np 1 -host $client_ip --timeout $TIMEOUT \
      $PERFTEST_DIR/ib_write_bw -d $dev -i $ib_port -D $DURATION -F -x 1 -q $qp -b --tclass $tclass -s $rate --report_gbits -p $port $USE_ROCM_STR --out_json_file=${dev}_cli.json $server_ip

    # Kill server remote process cleanly if possible
    ssh $server_ip "kill $server_pid" 2>/dev/null || true
  done
done

echo "All RDMA node pair tests completed."

