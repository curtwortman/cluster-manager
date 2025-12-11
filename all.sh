#!/bin/bash

ansible ubuntu_servers -i config/inventory.ini -m ping
ansible-playbook update_upgrade.yaml
ansible-playbook server_setup.yaml
ansible-playbook rocm_install.yaml
ansible-playbook grub_update.yaml
ansible-playbook reboot_shutdown.yaml
ansible-playbook packages_install.yaml
ansible-playbook metrics_install.yaml
ansible-playbook networking_install.yaml
ansible-playbook perf_config.yaml
