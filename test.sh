#!/bin/bash

# Usage: ./test.sh [extra-args...]
ARGS="$@"

# 1. Component Health Checks
ansible-playbook playbooks/test/healthcheck_cpu.yaml $ARGS
ansible-playbook playbooks/test/healthcheck_gpu.yaml $ARGS
ansible-playbook playbooks/test/healthcheck_net.yaml $ARGS
ansible-playbook playbooks/test/agfhc_test.yaml $ARGS

# 2. Benchmarks (Commented out by default as they are long-running)
# ansible-playbook playbooks/test/benchmark_ib.yaml
# ansible-playbook playbooks/test/benchmark_rccl.yaml
# ansible-playbook playbooks/test/benchmark_primus.yaml
# ansible-playbook playbooks/test/benchmark_grok.yaml
