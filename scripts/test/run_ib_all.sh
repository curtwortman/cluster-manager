#!/bin/bash
# Script to run IB benchmark on all nodes pairwise

INVENTORY=${1:-/etc/ansible/hosts}
PLAYBOOK="playbooks/test/benchmark_ib.yaml"

# Get list of hosts (assuming they are under 'node_servers' group or similar, generic approach: list all)
# Using ansible-inventory to get JSON and jq to parse is robust, but for simplicity/speed/dependency
# we might parse the output of ansible --list-hosts.
# Better: Just use a static list or parse ansible --list-hosts all

if ! command -v ansible >/dev/null; then
    echo "Ansible not found."
    exit 1
fi

echo "Detecting hosts..."
HOSTS=$(ansible node_servers --list-hosts | sed '1d' |  awk '{print $1}')
HOST_ARRAY=($HOSTS)
NUM_HOSTS=${#HOST_ARRAY[@]}

echo "Found $NUM_HOSTS hosts: ${HOST_ARRAY[*]}"

if [ "$NUM_HOSTS" -lt 2 ]; then
    echo "Need at least 2 hosts to run benchmarks."
    exit 1
fi

# Ensure all pair runs fetch into the same results dir (repo root), so aggregate summary sees everything
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
export RESULTS_DIR="${RESULTS_DIR:-$REPO_ROOT/results}"

# Record run start so aggregation includes all pairs from this run (file_dt >= RUN_START_DATETIME)
RUN_START_DATETIME=$(date +'%Y%m%d_%H%M%S')

RESULTS_BENCH="${RESULTS_DIR}/benchmark_ib"
mkdir -p "$RESULTS_BENCH"
EXPECTED_PAIRS_FILE="$RESULTS_BENCH/expected_pairs.txt"
: > "$EXPECTED_PAIRS_FILE"
for ((i=0; i<$NUM_HOSTS; i+=2)); do
    SERVER=${HOST_ARRAY[$i]}
    CLIENT=${HOST_ARRAY[$i+1]}
    [ -z "$CLIENT" ] && break
    echo "$CLIENT $SERVER" >> "$EXPECTED_PAIRS_FILE"
done

# Iterate pairwise: (0,1), (2,3), ...
for ((i=0; i<$NUM_HOSTS; i+=2)); do
    SERVER=${HOST_ARRAY[$i]}
    CLIENT=${HOST_ARRAY[$i+1]}

    if [ -z "$CLIENT" ]; then
        echo "Odd number of hosts, skipping last host $SERVER (needs a pair)."
        break
    fi

    echo "============================================================"
    echo "Running benchmark pair: Server=$SERVER <-> Client=$CLIENT"
    echo "============================================================"

    # Run the playbook limited to this pair
    # We pass role explicitly via extra vars to ensure correct assignment if we wanted,
    # but the playbook logic `if inventory_hostname == play_hosts[0]` handles it
    # as long as we pass -l server,client WITHOUT random sorting.
    # Ansible -l preserves order usually? No, it might not.
    # Safe bet: The playbook auto-config logic uses play_hosts[0] as server.
    # play_hosts is usually sorted alphabetically by Ansible unless order: inventory is set.
    # To be strictly deterministic, we should ideally set the role var explicitly per host?
    # But the playbook "Auto-configure roles" uses play_hosts.
    # Let's rely on -l and verify.

    # Ansible process:
    ansible-playbook "$PLAYBOOK" -l "$SERVER,$CLIENT"

    RET=$?
    if [ $RET -ne 0 ]; then
        echo "Benchmark failed for pair $SERVER-$CLIENT"
        # Optional: exit 1 or continue? Continue allows seeing other results.
    fi
done

echo "All pairs completed."

# Generate aggregated summary: include all results from this run (datetime >= RUN_START_DATETIME)
DATETIME=$(date +'%Y%m%d_%H%M%S')
echo "Generating aggregated summary in $RESULTS_BENCH (run started $RUN_START_DATETIME)..."
"$SCRIPT_DIR/ib_summary.sh" "$RESULTS_BENCH" "benchmark_ib" "$DATETIME" "*" "$RUN_START_DATETIME"
