#!/bin/bash

PROJECT="rcclperf"
DEVICE=${DEVICE:-"rocm"}
[[ -f .env ]] && . .env

VENV=".${PROJECT}-${DEVICE}-venv"
if [[ ! $VIRTUAL_ENV =~ $VENV ]]; then
  . $VENV/bin/activate
fi

# --- Test case definitions ---
declare -A testcase
testcase[default]="NODES: 9; COLLECTIVE: all_reduce; PATTERN: fixed"
testcase[fixed]="NODES: 9; COLLECTIVE: all_reduce; PATTERN: fixed"
testcase[linear]="NODES: 9; COLLECTIVE: all_reduce; PATTERN: linear"
testcase[more]="NODES: 9; COLLECTIVE: all_reduce all_gather reduce_scatter; PATTERN: linear"
testcase[collectives]="NODES: 9; COLLECTIVE: all_reduce alltoall all_gather reduce_scatter broadcast reduce scatter gather alltoallv sendrecv; PATTERN: linear"
testcase[combo]="NODES: 9; COLLECTIVE: all_reduce; PATTERN: combo"
testcase[all]="NODES: 9; COLLECTIVE: all_reduce alltoall all_gather reduce_scatter broadcast reduce scatter gather alltoallv sendrecv; PATTERN: linear; ITERATIONS: 3"

TESTCASES=("${!testcase[@]}")  # Dynamically generate TESTCASES list

# Results and Logging Setup
RESULTS_DIR=${RESULTS_DIR:-"$(git rev-parse --show-toplevel 2>/dev/null || echo "$PWD")/results"}
LOG_DIR=${LOG_DIR:-"$RESULTS_DIR/$PROJECT"}
mkdir -p "$LOG_DIR"

DATETIME=$(date +'%Y%m%d-%H%M%S')
TEST_LOG=$LOG_DIR/rccl-test.${DATETIME}.log

# Compute nodes array
COMPUTE_NODES=(
  "172.30.160.127"
  "172.30.160.126"
  "172.30.160.165"
  "172.30.160.201"
  "172.30.160.131"
  "172.30.160.111"
  "172.30.160.119"
  "172.30.160.193"
  "172.30.160.204"
)

# Generate combinations of nodes
generate_combinations() {
  local arr=("${!1}")
  local n=$2
  local prefix=("${@:3}")
  local i

  if [[ $n -eq 0 ]]; then
    echo "${prefix[*]}"
    return
  fi

  for ((i=0; i<${#arr[@]}; i++)); do
    local new_prefix=("${prefix[@]}" "${arr[i]}")
    local remaining=("${arr[@]:i+1}")
    generate_combinations remaining[@] $((n-1)) "${new_prefix[@]}"
  done
}

pre_test() {
  # Environment Details
  set -x
  # System Information
  hostname
  lscpu
  printenv
  uname -a
  cat /proc/sys/kernel/numa_balancing
  sudo lspci -vvv | grep -i acsctl | grep +
  cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort -u
  hipconfig --version
  amd-smi version
  rocminfo
  dkms status
  sudo lspci -vvv
  # Networking Information
  ip a
  rdma link
  ibstatus
  ibv_devices
  ibv_devinfo
  ibstat
  # AINIC Information
  sudo nicctl show qos
  sudo nicctl show dcqcn
  sudo nicctl show port
  sudo nicctl show version host-software
  sudo nicctl show version firmware
  # Clear statistics
  sudo nicctl clear port statistics
  sudo nicctl clear pipeline internal state
  sudo nicctl clear rdma internal queue-pair
  sudo nicctl show port statistics
}
post_test() {
  sudo nicctl show port statistics
  sudo lspci -vvv
  sudo dmesg
}

# Run tests
run_tests() {
  local t=$1
  IFS=';' read -ra pairs <<< "${testcase[$t]}"
  declare -A params
  for pair in "${pairs[@]}"; do
    IFS=':' read -r key value <<< "$pair"
    key="${key# }"  # Remove leading space
    params[$key]=$value
  done

  NODES=${params[NODES]:-"2"}
  COLLECTIVES=${params[COLLECTIVE]:-"all_reduce"}
  PATTERNS=${params[PATTERN]:-"fixed"}
  ITERATIONS=${params[ITERATIONS]:-"1"}

  echo "=================================================================="
  echo "Testcase: $t"
  echo "=================================================================="
  echo "Date: $DATETIME"
  echo "Nodes: $NODES"
  echo "Collectives: ${COLLECTIVES[*]}"
  echo "Compute Nodes: ${NODES[*]}"

  echo "=================================================================="

  for ((ITERATION=1; ITERATION<=ITERATIONS; ITERATION++)); do
    # Pre-Test Setup
    pre_test >> $TEST_LOG
    for PATTERN in $PATTERNS; do
      for COLLECTIVE in $COLLECTIVES; do
        if [[ "$PATTERN" == "combo" ]]; then
          # Generate all combinations of NODES nodes
          while read -r combo; do
            echo "INFO: Running $COLLECTIVE with nodes: $combo"
            rm -f host.list
            local count=0
            for ip in $combo; do
              echo "$ip slots=8" >> host.list
              ((count++))
            done
            "$(dirname "$0")/run-rccl.sh" -n "$count" -c "$COLLECTIVE"
            rm -f host.list
          done < <(generate_combinations COMPUTE_NODES[@] "$NODES")
        elif [[ "$PATTERN" == "linear" ]]; then
          # Linear progression through nodes 1 to NODES
          for NODE_COUNT in $(seq 1 $NODES); do
            echo "INFO: Running $COLLECTIVE with linear progresssion of $NODE_COUNT nodes"
            "$(dirname "$0")/run-rccl.sh" -n "$NODE_COUNT" -c "$COLLECTIVE"
          done
        elif [[ "$PATTERN" == "walk" ]]; then
          # Walk through N  NODES
          for (( START=0; START<NODES; START++ )); do
            echo "INFO: Running $COLLECTIVE with walk of $NODES nodes, start $START"
            "$(dirname "$0")/run-rccl.sh" -n "$NODES" -c "$COLLECTIVE" -s "$START"
          done
        else
          # Fixed number of nodes
          echo "INFO: Running $COLLECTIVE with $NODES nodes"
          "$(dirname "$0")/run-rccl.sh" -n "$NODES" -c "$COLLECTIVE"
        fi
        echo "=================================================================="
      done
    done
    # Collect information
    post_test >> $TEST_LOG
  done
}

# Main execution loop to handle arguments and run tests
main() {
  TESTCASE="default" # Default test case
  NODES=2
  COLLECTIVE="all_reduce"
  PATTERN="fixed"
  ITERATIONS=1
  ALL=false

  while [[ $# -gt 0 ]]; do
    case "$1" in
      -t|--testcase) TESTCASE="$2"; shift 2 ;;
      -n|--nodes) NODES="$2"; shift 2 ;;
      -c|--collective) COLLECTIVE="$2"; shift 2 ;;
      -p|--pattern) PATTERN="$2"; shift 2 ;;
      -i|--iterations) ITERATIONS="$2"; shift 2 ;;
      -a|--all) ALL="true"; shift 1 ;;
      *) echo "ERROR: Unknown option '$1'. Valid options are -t|--testcase <name>, -n|--nodes <count>, -c|--collective <name>, -p|--pattern <type>, -i|--iterations <num>, -a|--all"; exit 1 ;;
    esac
  done

  if [[ "$ALL" == true ]]; then
    echo "INFO: Running all testcases."
    for t in "${TESTCASES[@]}"; do
      echo "INFO: Testcase '$t'"
      run_tests "$t"
    done
  elif [[ " ${TESTCASES[*]} " =~ " $TESTCASE " ]]; then
    echo "INFO: Running test case '$TESTCASE'."
    run_tests "$TESTCASE"
  elif [[ " ${TESTCASES[*]} " =~ " $COLLECTIVE " ]]; then
    echo "INFO: Running specified collective '$COLLECTIVE'."
    run_tests "$COLLECTIVE"
  else
    echo "ERROR: Unknown collective '$COLLECTIVE' or '$TESTCASE'. Valid options are ${TESTCASES[*]} or 'all'."
    exit 1
  fi
}

main |& tee -a $TEST_LOG

echo "INFO: Test Log: $TEST_LOG"
cp $TEST_LOG $PWD/test.log
