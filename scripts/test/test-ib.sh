#!/bin/bash
#
# Description:
#   Orchestrates multiple InfiniBand tests based on predefined test cases.
#   Supports running default, all, or specific test cases with configurable nodes and devices.
#
# Usage:
#   ./test-ib.sh [options]
#
# Options:
#   -t, --testcase <name>   Test case to run (default: default)
#   -n, --nodes <count>     Number of nodes to use (default: based on testcase)
#   -d, --devices <count>   Number of devices to use (default: based on testcase)
#   -a, --all               Run all test cases
#   -h, --help              Show this help message
#
# Example:
#   ./test-ib.sh --testcase all
#

PROJECT="ibperf"

# --- Test case definitions ---
declare -A testcase
testcase[default]="NODES: 2; DEVICES: 1; QPS: 4"
testcase[all]="NODES: all; DEVICES: 8; QPS: 1 2 4 8 16"

TESTCASES=("${!testcase[@]}")

# Compute nodes array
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

# Results and Logging Setup
RESULTS_DIR="${RESULTS_DIR:-"$(git rev-parse --show-toplevel 2>/dev/null || echo "$PWD")/results"}"
LOG_DIR="${LOG_DIR:-"${RESULTS_DIR}/${PROJECT}"}"
mkdir -p "$LOG_DIR"

DATETIME=$(date +'%Y%m%d-%H%M%S')
TEST_LOG="${LOG_DIR}/ib-test.${DATETIME}.log"

# Derived
NUM_DEVICES=1
DEVICE_LIST=()
DEVICES=($(ibv_devinfo -l | cut -d':' -f2- | sort | tr -d ' '))

run_tests() {
  local t=$1
  IFS=';' read -ra pairs <<< "${testcase[$t]}"
  declare -A params
  for pair in "${pairs[@]}"; do
    IFS=':' read -r key value <<< "$pair"
    key="${key# }"; value="${value# }"
    params[$key]=$value
  done

  NODES=${params[NODES]:-"1"}
  NUM_DEVICES=${params[DEVICES]:-"1"}
  local QPS=(${params[QPS]:-"1 2 4 8 16"})

  DEVICE_LIST=("${DEVICES[@]:0:$NUM_DEVICES}")

  local node_list=()
  if [[ "$NODES" == "all" ]]; then
    node_list=("${COMPUTE_NODES[@]}")
  else
    for ((i=0; i<NODES; i++)); do
      node_list+=("${COMPUTE_NODES[i]}")
    done
  fi

  echo "=================================================================="
  echo "Testcase: $t"
  echo "=================================================================="
  echo "Date: $DATETIME"
  echo "Nodes: $NODES"
  echo "Devices: $NUM_DEVICES (${DEVICE_LIST[*]})"
  echo "QPS: ${QPS[*]}"
  echo "Node IPs: ${node_list[*]}"
  echo "=================================================================="

  for server_ip in "${node_list[@]}"; do
    client_ip="${server_ip}" # Can change this logic if needed for your actual client
    for dev in "${DEVICE_LIST[@]}"; do
      for QP in "${QPS[@]}"; do
        echo "INFO: Running IB test on server $server_ip, client $client_ip, device $dev, qp $QP"
        "$(dirname "$0")/run-ib.sh" --device "$dev" --server "$server_ip" --client "$client_ip" --qp "$QP"
        echo "=================================================================="
      done
    done
  done
}

main () {
  # Array length printout (at script start)
  echo "INFO: Available compute nodes: ${#COMPUTE_NODES[@]} (${COMPUTE_NODES[*]} )"
  echo "INFO: Available IB devices: ${#DEVICES[@]} (${DEVICES[*]})"

  TESTCASE="default"
  while [[ $# -gt 0 ]]; do
    case "$1" in
      -t|--testcase) TESTCASE="$2"; shift 2 ;;
      -n|--nodes) NODES="$2"; shift 2 ;;
      -d|--devices) NUM_DEVICES="$2"; shift 2 ;;
      -a|--all) TESTCASE="all"; shift ;;
      -h|--help)
        grep "^# " "$0" | cut -c 3-
        exit 0
        ;;
      *)
        echo "ERROR: Unknown option '$1'. Use --help for usage."
        exit 1
        ;;
    esac
  done

  if [[ " ${TESTCASES[*]} " =~ " $TESTCASE " ]]; then
    run_tests "$TESTCASE"
  else
    echo "ERROR: Unknown test case '$TESTCASE'. Valid options: ${TESTCASES[*]}"
    exit 1
  fi
}

main |& tee "$TEST_LOG"

echo "INFO: Test log: $TEST_LOG"
cp "$TEST_LOG" "$PWD/test-ib.log"

