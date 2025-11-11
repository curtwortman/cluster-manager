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
testcase[linear]="COLLECTIVE: all_reduce; NODES: 8; COMBINE: false"
testcase[combo]="COLLECTIVE: all_reduce; NODES: 2; COMBINE: true"
testcase[collectives]="COLLECTIVE: all_reduce altoall all_gather reduce_scatter broadcast reduce scatter gather alltoallv sendrecv; NODES: 8; COMBINE: false"
testcase[all]="COLLECTIVE: all_reduce all_gather reduce_scatter; NODES: 8; COMBINE: false"

TESTCASES=("${!testcase[@]}")  # Dynamically generate TESTCASES list

# Results and Logging Setup
RESULTS_DIR=${RESULTS_DIR:-"$PWD/results"}
LOG_DIR=${LOG_DIR:-"$RESULTS_DIR/$PROJECT"}
mkdir -p "$LOG_DIR"

DATETIME=$(date +'%Y%m%d-%H%M%S')
TEST_LOG=$LOG_DIR/rccl-test.${DATETIME}.log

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

  COLLECTIVES=${params[COLLECTIVE]:-"all_reduce"}
  NODES=${params[NODES]:-"2"}
  COMBINE=${params[COMBINE]:-"false"}

  for COLLECTIVE in $COLLECTIVES; do
    if [[ "$COMBINE" == "true" ]]; then
      # Generate all combinations of NODES nodes
      while read -r combo; do
        echo "INFO: Running $COLLECTIVE with nodes: $combo"
        ./run-rccl.sh "$COLLECTIVE" "$combo"
      done < <(generate_combinations compute_nodes[@] "$NODES")
    else
      # Linear walk through nodes 1 to NODES
      for NODE_COUNT in $(seq 1 $NODES); do
        echo "INFO: Running $COLLECTIVE with $NODE_COUNT nodes"
        ./run-rccl.sh "$COLLECTIVE" "$NODE_COUNT"
      done
    fi
  done
}

# Main execution loop to handle arguments and run tests
{
  TESTCASE="linear" # Default test case
  ALL_COLLECTIVES=false
  NODES=2
  COLLECTIVE="all_reduce"
  COMBINE_NODES=false

  while [[ $# -gt 0 ]]; do
    case "$1" in
      -t|--testcase) TESTCASE="$2"; shift 2 ;;
      -a|--all) ALL_COLLECTIVES=true; shift ;;
      -n|--nodes) NODES="$2"; shift 2 ;;
      -c|--collective) COLLECTIVE="$2"; shift 2 ;;
      --combine) COMBINE_NODES=true; shift ;;
      *) echo "ERROR: Unknown option '$1'. Valid options are -t|--testcase <name>, -a|--all, -n|--nodes <count>, -c|--collective <name>, --combine."; exit 1 ;;
    esac
  done

  if [[ "$ALL_COLLECTIVES" == true ]]; then
    echo "INFO: Running all collectives."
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

} |& tee $TEST_LOG

echo "INFO: Test Log: $TEST_LOG"
cp $TEST_LOG $PWD/test.log

