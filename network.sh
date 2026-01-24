#!/bin/bash
# Usage: ./network.sh [info|discovery|config|metrics|debug|all] [extra-args...] (default: all)
MODE=${1:-all}

# Handle flag-only invocation (default to all)
[[ "$MODE" == -* ]] && MODE="all" || shift

ARGS="$@"

# Category definitions
info="playbooks/network/nic_info.yaml playbooks/network/switch_info.yaml"
discovery="playbooks/network/fabric_discovery.yaml"
config="playbooks/network/switch_config.yaml"
metrics="playbooks/network/switch_metrics.yaml"
debug="playbooks/debug/nic_debug.yaml playbooks/debug/switch_debug.yaml"

LIST="info discovery metrics config debug"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        if [[ "$MODE" == "all" ]]; then
            # In "all" mode, we skip config and debug by default for safety/brevity
            [[ "$r" == "config" || "$r" == "debug" ]] && continue
            for p in ${!r}; do ansible-playbook $p $ARGS; done
        elif [[ "$MODE" == "$r" ]]; then
            for p in ${!r}; do ansible-playbook $p $ARGS; done
        fi
    done
else
    echo "Usage: $0 [${LIST// /|}|all] [extra-args...]"; exit 1
fi
