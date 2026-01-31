#!/bin/bash
# Usage: ./install.sh [update|grub|packages|server|user|rocm|networking|ainic|metrics|perf|rap|all] [extra-args...] (default: all)
MODE=${1:-all}

# Handle flag-only invocation (default to all)
[[ "$MODE" == -* ]] && MODE="all" || shift
ARGS="$@"

# Category definitions (for "all" sequence and group selection)
update="playbooks/install/update_upgrade.yaml"
grub="playbooks/install/grub_update.yaml"
packages="playbooks/install/packages_install.yaml"
server="playbooks/install/server_setup.yaml"
nvme="playbooks/install/nvme_config.yaml"
user="playbooks/install/user_setup.yaml"
rocm="playbooks/install/rocm_install.yaml"
networking="playbooks/network/networking_install.yaml"
ainic="playbooks/install/ainic_upgrade.yaml"
metrics="playbooks/install/metrics_install.yaml"
perf="playbooks/install/perf_config.yaml"
rap="playbooks/install/rap_install.yaml"

LIST="update grub packages server nvme user rocm networking ainic metrics perf rap"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        [[ $MODE == "all" || $MODE == "$r" ]] && ansible-playbook ${!r} $ARGS
    done
else
    echo "Usage: $0 [${LIST// /|}|all] [extra-args...]"; exit 1
fi
