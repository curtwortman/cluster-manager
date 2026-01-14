#!/bin/bash
# Usage: ./info.sh [ping|sys|ipmi|gpu|net|switch|all] (default: all)
MODE=${1:-all}

# Playbook paths and descriptions
ping="playbooks/install/ping_info.yaml"
sys="playbooks/install/sys_info.yaml"    # OS, CPU, Memory, and Kernel details
ipmi="playbooks/install/ipmi_info.yaml"  # BMC/IPMI hardware status and sensors
gpu="playbooks/test/gpu_info.yaml"       # AMD GPU (ROCm) topology and health
net="playbooks/test/net_info.yaml"       # Host-side network interface stats
switch="playbooks/test/switch_info.yaml" # Switch-side port and fabric metrics

LIST="ping sys ipmi gpu net switch"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        [[ $MODE == "all" || $MODE == "$r" ]] && ansible-playbook "${!r}"
    done
else
    echo "Usage: $0 [${LIST// /|}|all]"; exit 1
fi
