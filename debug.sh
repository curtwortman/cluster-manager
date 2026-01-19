#!/bin/bash
# Usage: ./debug.sh [cpu|gpu|nic|switch|all] (default: all)
MODE=${1:-all}

# Category definitions
cpu="playbooks/debug/cpu_debug.yaml"
gpu="playbooks/debug/gpu_debug.yaml"
nic="playbooks/debug/nic_debug.yaml"
switch="playbooks/debug/switch_debug.yaml"
fabric="playbooks/network/fabric_discovery.yaml"

LIST="cpu gpu nic switch fabric"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        if [[ "$MODE" == "all" || "$MODE" == "$r" ]]; then
            for p in ${!r}; do ansible-playbook $p; done
        fi
    done
else
    echo "Usage: $0 [${LIST// /|}|all]"; exit 1
fi
