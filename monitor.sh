#!/bin/bash
# Usage: ./monitor.sh [sys|gpu|ipmi|net|switch|logs|all] (default: all)
MODE=${1:-all}

# Category definitions
sys="playbooks/monitor/sys_info.yaml"
gpu="playbooks/monitor/gpu_info.yaml"
ipmi="playbooks/monitor/ipmi_info.yaml"
net="playbooks/network/nic_info.yaml"
switch="playbooks/network/switch_info.yaml"
logs="playbooks/monitor/redfish_all_logs.yaml"

LIST="sys gpu ipmi net switch logs"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        if [[ "$MODE" == "all" || "$MODE" == "$r" ]]; then
            for p in ${!r}; do ansible-playbook $p; done
        fi
    done
else
    echo "Usage: $0 [${LIST// /|}|all]"; exit 1
fi
