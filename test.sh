#!/bin/bash
# Usage: ./test.sh [cpu|gpu|net|agfhc|ib|rccl|primus|grok|all] [extra-args...] (default: all)
MODE=${1:-all}

# Handle flag-only invocation (default to all)
[[ "$MODE" == -* ]] && MODE="all" || shift
ARGS="$@"

# Category definitions
cpu="playbooks/test/healthcheck_cpu.yaml"
gpu="playbooks/test/healthcheck_gpu.yaml"
net="playbooks/test/healthcheck_net.yaml"
agfhc="playbooks/test/agfhc_test.yaml"
ib="playbooks/test/benchmark_ib.yaml"
rccl="playbooks/test/benchmark_rccl.yaml"
primus="playbooks/test/benchmark_primus.yaml"
grok="playbooks/test/benchmark_grok.yaml"

LIST="cpu gpu net agfhc ib rccl primus grok"

if [[ " $LIST all " =~ " $MODE " ]]; then
    for r in $LIST; do
        if [[ "$MODE" == "all" || "$MODE" == "$r" ]]; then
            if [[ "$r" == "ib" ]]; then
                echo "Running IB benchmarks via orchestration script..."
                ./playbooks/test/run_ib_all.sh
            else
                for p in ${!r}; do
                    echo "Running $p $ARGS ..."
                    ansible-playbook $p $ARGS
                done
            fi
        fi
    done
else
    echo "Usage: $0 [${LIST// /|}|all] [extra-args...]"; exit 1
fi
