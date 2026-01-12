#!/bin/bash


ansible-playbook playbooks/install/sys_info.yaml
ansible-playbook playbooks/install/ipmi_info.yaml
ansible-playbook playbooks/test/gpu_info.yaml
ansible-playbook playbooks/test/net_info.yaml
ansible-playbook playbooks/test/switch_info.yaml
