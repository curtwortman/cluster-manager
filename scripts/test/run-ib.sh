#!/bin/bash
#
# Description:
#   Runs InfiniBand bandwidth and latency tests between two nodes using standard perftest tools.
#   Supports specifying server, client, device, and queue pair count.
#
# Usage:
#   ./run-ib.sh [options]
#
# Options:
#   -d, --device <dev>    IB device to use (default: rdma0)
#   -s, --server <ip>     Server IP address (default: 10.24.16.109)
#   -c, --client <ip>     Client IP address (default: 10.24.16.110)
#   -q, --qp <num>        Number of Queue Pairs (default: 4)
#   -h, --help            Show this help message
#
# Example:
#   ./run-ib.sh --device rdma0 --server 10.24.16.109 --client 10.24.16.110 --qp 4
#

# Default parameters
DEV=${DEV:-"ionic_1"}
SERVER_IP=${SERVER_IP:-"10.235.58.246"}
CLIENT_IP=${CLIENT_IP:-"10.235.58.227"}
QP=${QP:-"4"}
PERFTEST_DIR=${PERFTEST_DIR:-"/usr/bin"}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -d|--device) DEV="$2"; shift 2 ;;
    -s|--server) SERVER_IP="$2"; shift 2 ;;
    -c|--client) CLIENT_IP="$2"; shift 2 ;;
    -q|--qp) QP="$2"; shift 2 ;;
    -h|--help) grep "^# " "$0" | cut -c 3-; exit 0 ;;
    *) echo "ERROR: Unknown option '$1'. Use --help for usage."; exit 1 ;;
  esac
done

run_bandwidth_test() {
  # Local variables
  local port=5001
  local ib_port=1
  local GID=0
  local tclass=96
  local rate=1M
  local duration=60
  local timeout=120

  local results_dir=${RESULTS_DIR:-"$(git rev-parse --show-toplevel 2>/dev/null || echo "$PWD")/results"}
  local log_dir=${LOG_DIR:-"$results_dir/ibperf"}
  local server_json="ib_write_bw-server-${SERVER_IP}-${DEV}-qp${QP}.json"
  local client_json="ib_write_bw-client-${CLIENT_IP}-${DEV}-qp${QP}.json"
  mkdir -p "$log_dir"

  set -x

  echo "INFO: Starting bandwidth server on $SERVER_IP device $DEV port $port"
  ssh "$SERVER_IP" "$PERFTEST_DIR/ib_write_bw -d $DEV -i $ib_port -D $duration -F -x 1 -q $QP -b --tclass $tclass -s $rate --report_gbits -p $port --out_json --out_json_file=/tmp/$server_json" &
  local server_pid=$!

  sleep 3

  echo "INFO: Running bandwidth client on $CLIENT_IP connecting to $SERVER_IP device $DEV port $port"
  echo "INFO: Duration: $duration seconds"
  echo "INFO: Timeout: $timeout seconds"
  mpirun -np 1 -host "$CLIENT_IP" --timeout $timeout \
    $PERFTEST_DIR/ib_write_bw -d $DEV -i $ib_port -D $duration -F -x 1 -q $QP -b --tclass $tclass -s $rate --report_gbits -p $port --out_json --out_json_file=/tmp/$client_json "$SERVER_IP"

  kill $server_pid 2>/dev/null || true

  rsync -avz "${SERVER_IP}:/tmp/${server_json}" "$log_dir/"
  rsync -avz "${CLIENT_IP}:/tmp/${client_json}" "$log_dir/"

  echo "INFO: Bandwidth test completed for device $DEV between $SERVER_IP and $CLIENT_IP"
}

run_latency_test() {
  local ib_port=1
  local GID=0
  local iterations=5000
  local timeout=120

  local results_dir=${RESULTS_DIR:-"$(git rev-parse --show-toplevel 2>/dev/null || echo "$PWD")/results"}
  local log_dir=${LOG_DIR:-"$results_dir/ibperf"}
  local server_json="ib_write_lat-server-${SERVER_IP}-${DEV}.json"
  local client_json="ib_write_lat-client-${CLIENT_IP}-${DEV}.json"
  mkdir -p "$log_dir"

  set -x

  echo "INFO: Starting latency server on $SERVER_IP device $DEV"
  ssh "$SERVER_IP" "$PERFTEST_DIR/ib_write_lat -d $DEV -i $ib_port -n $iterations --out_json --out_json_file=/tmp/$server_json" &
  local server_pid=$!

  sleep 3

  echo "INFO: Running latency client on $CLIENT_IP connecting to $SERVER_IP device $DEV"
  echo "INFO: Duration: $duration seconds"
  echo "INFO: Timeout: $timeout seconds"
  mpirun -np 1 -host "$CLIENT_IP" --timeout "$timeout" \
    $PERFTEST_DIR/ib_write_lat -d $DEV -i $ib_port -n $iterations --out_json --out_json_file=/tmp/$client_json "$SERVER_IP"

  kill $server_pid 2>/dev/null || true

  rsync -avz "${SERVER_IP}:/tmp/${server_json}" "$log_dir/"
  rsync -avz "${CLIENT_IP}:/tmp/${client_json}" "$log_dir/"

  echo "INFO: Latency test completed for device $DEV between $SERVER_IP and $CLIENT_IP"
}

main() {
  run_bandwidth_test
  run_latency_test
}

main
