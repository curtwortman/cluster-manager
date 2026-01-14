#!/bin/bash
# Usage: ./debug.sh [gpu|net|switch|all] (default: all)
MODE=${1:-all}

# Category definitions
gpu="playbooks/install/gpu_debug.yaml"
net="playbooks/networking/net_debug.yaml"
switch="playbooks/networking/switch_debug.yaml"

LIST="gpu net switch"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        [[ $MODE == "all" || $MODE == "$r" ]] && ansible-playbook ${!r}
    done
else
    echo "Usage: $0 [${LIST// /|}|all]"; exit 1
fi
