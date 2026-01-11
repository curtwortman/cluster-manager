#!/bin/bash

# 1. System Updates & Essential Packages (Pre-requisites)
ansible-playbook playbooks/install/update_upgrade.yaml
ansible-playbook playbooks/install/packages_install.yaml

# 2. Server Configuration (Users, Docker, Storage)
# Note: create_user.yaml is available but requires '-e user=...'
# ansible-playbook playbooks/install/create_user.yaml -e user=amd
ansible-playbook playbooks/install/server_setup.yaml

# 3. Hardware Stack (ROCm & AI-NIC)
ansible-playbook playbooks/install/rocm_install.yaml
# Note: ainic_upgrade.yaml handles AI-NIC Driver/Firmware installation/upgrade
ansible-playbook playbooks/install/ainic_upgrade.yaml

# 4. Networking Stack (UCX, OMPI, RCCL)
# Note: networking_install.yaml supersedes the ad-hoc ainic_install.yaml
ansible-playbook playbooks/install/networking_install.yaml
# Note: networking_config.yaml configures IPs/Routes but requires manual inventory/vars configuration (e.g. host_a vs host_b)
# ansible-playbook playbooks/install/networking_config.yaml

# 5. Configuration & Tuning
ansible-playbook playbooks/install/grub_update.yaml
ansible-playbook playbooks/install/perf_config.yaml
ansible-playbook playbooks/install/metrics_install.yaml

# 6. Reboot (Recommended to perform manually or at end of full run)
# ansible-playbook playbooks/install/reboot_shutdown.yaml
