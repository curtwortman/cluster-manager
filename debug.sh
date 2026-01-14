#!/bin/bash
# Usage: ./debug.sh [gpu|net|switch|all] (default: all)
MODE=${1:-all}

# Category definitions
gpu="playbooks/debug/gpu_debug.yaml"
net="playbooks/debug/net_debug.yaml"
switch="playbooks/debug/switch_debug.yaml"

LIST="gpu net switch"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        if [[ "$MODE" == "all" || "$MODE" == "$r" ]]; then
            for p in ${!r}; do ansible-playbook $p; done
        fi
    done
else
    echo "Usage: $0 [${LIST// /|}|all]"; exit 1
fi
