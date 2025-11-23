#!/bin/bash
# run-ib.sh with uppercase global parameters

# Global parameters (uppercase)
DEV=${1:-"rdma0"}
SERVER_IP=${2:-"10.24.16.109"}
CLIENT_IP=${3:-"10.24.16.110"}
QP=${4:-"4"}

PERFTEST_DIR=/opt/rdma-perftest/install/bin

run_bandwidth_test() {
  # Local variables (lowercase)
  local port=5001
  local ib_port=1
  local gpu_id=0
  local tclass=96
  local rate=1M
  local duration=60
  local timeout=120

  local results_dir=${RESULTS_DIR:-"$PWD/results"}
  local log_dir=${LOG_DIR:-"$results_dir/$PROJECT"}
  mkdir -p "$log_dir"

  local server_json="ib_write_bw-server-${SERVER_IP}-${DEV}-qp${QP}.json"
  local client_json="ib_write_bw-client-${CLIENT_IP}-${DEV}-qp${QP}.json"

  echo "Starting bandwidth server on $SERVER_IP device $DEV port $port"
  ssh "$SERVER_IP" "$PERFTEST_DIR/ib_write_bw -d $DEV -i $ib_port -D $duration -F -x 1 -q $QP -b --tclass $tclass -s $rate --report_gbits -p $port --out_json --out_json_file=/tmp/$server_json" &
  local server_pid=$!

  sleep 3

  echo "Running bandwidth client on $CLIENT_IP connecting to $SERVER_IP device $DEV port $port"
  mpirun -np 1 -host "$CLIENT_IP" --timeout $timeout \
    $PERFTEST_DIR/ib_write_bw -d $DEV -i $ib_port -D $duration -F -x 1 -q $QP -b --tclass $tclass -s $rate --report_gbits -p $port --out_json --out_json_file=/tmp/$client_json "$SERVER_IP"

  kill $server_pid 2>/dev/null || true

  rsync -avz "${SERVER_IP}:/tmp/${server_json}" "$log_dir/"
  rsync -avz "${CLIENT_IP}:/tmp/${client_json}" "$log_dir/"

  echo "Bandwidth test completed for device $DEV between $SERVER_IP and $CLIENT_IP"
}

run_latency_test() {
  local ib_port=1
  local gpu_id=0
  local timeout=120
  local iterations=5000

  local results_dir=${RESULTS_DIR:-"$PWD/results"}
  local log_dir=${LOG_DIR:-"$results_dir/$PROJECT"}
  mkdir -p "$log_dir"

  local server_json="ib_write_lat-server-${SERVER_IP}-${DEV}.json"
  local client_json="ib_write_lat-client-${CLIENT_IP}-${DEV}.json"

  echo "Starting latency server on $SERVER_IP device $DEV"
  ssh "$SERVER_IP" "$PERFTEST_DIR/ib_write_lat -d $DEV -i $ib_port -n $iterations --out_json --out_json_file=/tmp/$server_json" &
  local server_pid=$!

  sleep 3

  echo "Running latency client on $CLIENT_IP connecting to $SERVER_IP device $DEV"
  mpirun -np 1 -host "$CLIENT_IP" --timeout "$timeout" \
    $PERFTEST_DIR/ib_write_lat -d $DEV -i $ib_port -n $iterations --out_json --out_json_file=/tmp/$client_json "$SERVER_IP"

  kill $server_pid 2>/dev/null || true

  rsync -avz "${SERVER_IP}:/tmp/${server_json}" "$log_dir/"
  rsync -avz "${CLIENT_IP}:/tmp/${client_json}" "$log_dir/"

  echo "Latency test completed for device $DEV between $SERVER_IP and $CLIENT_IP"
}

main() {
  run_bandwidth_test
  run_latency_test
}

main

