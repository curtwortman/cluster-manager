#!/bin/bash

# Install Ansible
sudo apt install -y ansible

# Create config directory
mkdir -p config

# Only create inventory.ini if it does not exist
if [ ! -f config/inventory.ini ]; then
    cat > config/inventory.ini << EOF
# inventory.ini - Enhanced Ansible Inventory with Groups and Local Option

# Group for local server (localhost)
[local_server]
localhost ansible_connection=local

# Group for Ubuntu servers
[ubuntu_servers]
localhost ansible_connection=local

[ubuntu_servers:vars]
ansible_user=amd

# Group for AMD GPU monitoring servers
[amd_servers:children]
ubuntu_servers
EOF
fi

# Optionally display contents if file was just created
cat config/inventory.ini

