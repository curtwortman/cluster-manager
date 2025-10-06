#!/bin/bash

ansible ubuntu_servers -i inventory.ini -m ping
ansible-playbook -i inventory.ini update_upgrade.yaml
