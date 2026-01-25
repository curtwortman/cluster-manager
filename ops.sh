#!/bin/bash
# Usage: ./ops.sh [shell|sync|rsync|scp|reboot|archive|all] (default: all)
MODE=${1:-all}

# Handle flag-only invocation (default to all)
[[ "$MODE" == -* ]] && MODE="all" || shift
ARGS="$@"

# Category definitions
shell="playbooks/ops/shell_command.yaml"
sync="playbooks/ops/sync_files.yaml"
rsync="playbooks/ops/remote_rsync.yaml"
scp="playbooks/ops/scp_command.yaml"
reboot="playbooks/ops/reboot_shutdown.yaml"
archive="playbooks/ops/history_archive.yaml"
ping="playbooks/ops/ping_hostname.yaml"
power="playbooks/ops/ipmi_power.yaml"

LIST="shell sync rsync scp reboot archive ping power"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        if [[ "$MODE" == "all" || "$MODE" == "$r" ]]; then
            # Safety: skip reboot in 'all' mode
            [[ "$MODE" == "all" && "$r" == "reboot" ]] && continue
            for p in ${!r}; do ansible-playbook $p; done
        fi
    done
else
    echo "Usage: $0 [${LIST// /|}|all]"; exit 1
fi
