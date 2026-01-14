#!/bin/bash
# Usage: ./networking.sh [info|discovery|config|metrics|debug|all] (default: all)
MODE=${1:-all}

# Category definitions
info="playbooks/networking/net_info.yaml playbooks/networking/switch_info.yaml"
discovery="playbooks/networking/fabric_discovery.yaml"
config="playbooks/networking/switch_config.yaml"
metrics="playbooks/networking/switch_metrics.yaml"
debug="playbooks/networking/net_debug.yaml playbooks/networking/switch_debug.yaml"

LIST="info discovery metrics config debug"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        if [[ "$MODE" == "all" ]]; then
            # In "all" mode, we skip config and debug by default for safety/brevity
            [[ "$r" == "config" || "$r" == "debug" ]] && continue
            for p in ${!r}; do ansible-playbook $p; done
        elif [[ "$MODE" == "$r" ]]; then
            for p in ${!r}; do ansible-playbook $p; done
        fi
    done
else
    echo "Usage: $0 [${LIST// /|}|all]"; exit 1
fi
