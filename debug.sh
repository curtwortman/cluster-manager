#!/bin/bash

# 1. Discovery & Information
ansible-playbook playbooks/test/gpu_info.yaml
ansible-playbook playbooks/test/net_info.yaml
ansible-playbook playbooks/test/switch_info.yaml
ansible-playbook playbooks/networking/fabric_discovery.yaml

# 2. Configuration (Commented out by default to prevent accidental changes)
# ansible-playbook playbooks/networking/switch_config.yaml

# 3. Metrics & Monitoring
ansible-playbook playbooks/networking/switch_metrics.yaml

# 4. Debugging (Commented out by default as they produce large output)
ansible-playbook playbooks/networking/net_debug.yaml
ansible-playbook playbooks/networking/switch_debug.yaml
