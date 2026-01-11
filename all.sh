#!/bin/bash

ansible ubuntu_servers -i config/inventory.ini -m ping
ansible-playbook playbooks/update_upgrade.yaml
ansible-playbook playbooks/server_setup.yaml
ansible-playbook playbooks/rocm_install.yaml
ansible-playbook playbooks/grub_update.yaml
ansible-playbook playbooks/reboot_shutdown.yaml
ansible-playbook playbooks/packages_install.yaml
ansible-playbook playbooks/metrics_install.yaml
ansible-playbook playbooks/networking_install.yaml
ansible-playbook playbooks/perf_config.yaml
