# Ansible

To initiate and configure Ansible for managing your Linux Ubuntu 22.04 servers, follow these steps:

## 1. Install Ansible on the Control Node

The control node is the machine from which you will run Ansible commands and playbooks.

For Ubuntu 22.04 (or similar Debian-based systems):

```bash
sudo apt update
sudo apt install ansible -y
```

Verify installation by running:

```bash
ansible --version
```

## 2. Configure SSH Access to Managed Nodes

Ensure passwordless SSH access from the control node to all managed servers using SSH keys. This is essential for Ansible to work seamlessly.

- Install SSH server daemon on managed nodes if not already done:

```bash
sudo apt install openssh-server -y
```

- Generate SSH key on control node if not already done:

```bash
ssh-keygen
```

- Copy the public key to each managed node:

```bash
ssh-copy-id -f -i ~/.ssh/id_rsa.pub user@managed-node-ip
```

## 3. Create Ansible Inventory File

Create an inventory file (e.g., `inventory.ini`) listing your managed hosts and group them, e.g., under `ubuntu_servers`:

```yaml
[ubuntu_servers]
server1 ansible_host=192.168.1.101 ansible_user=ubuntu
server2 ansible_host=192.168.1.102 ansible_user=ubuntu
# Add other servers similarly
```

## 4. Set up Ansible Configuration (Optional)

You can create an `ansible.cfg` file in your project directory or `$HOME/.ansible.cfg` to configure default behaviors such as inventory path, SSH options, or disabling host key checking:

Example `ansible.cfg`:

```ini
[defaults]
inventory = ./inventory.ini
host_key_checking = False
remote_user = ubuntu
```

Note that `inventory.ini` will contain a list of servers. Groups of children and vars reduce duplication.

```ini
# Group for AMD GPU monitoring servers
[amd_servers:children]
local_server
ubuntu_servers

# Group for local server (localhost)
[local_server]
localhost ansible_connection=local

# Group for Ubuntu servers
[ubuntu_servers]
amd-k11 ansible_host=amd-k11
localhost ansible_connection=local

[ubuntu_servers:vars]
ansible_user=amd
```

## 5. Test Ansible Connectivity

Run a simple ping test to check connectivity to your managed hosts:

```bash
ansible ubuntu_servers -m ping
```

If successful, it should respond with `pong` from each node.

## 6. Run Playbooks

Allow for sudo access by adding --ask-become-pass:

```bash
ansible-playbook playbooks/user_access.yaml --tags visudo --ask-become-pass
```

Upgrade the server using:

```bash
ansible-playbook playbooks/update_upgrade.yaml --tags upgrade
```

Install packages using:

```bash
ansible-playbook playbooks/packages_installation.yaml
```

## 7. Running on Specific Hosts

To run on a specific host without modifying the playbook, the simplest way is:

```bash
ansible-playbook -i server1, playbooks/playbook.yaml
```

To run on a host defined in your inventory but limit to one host:

```bash
ansible-playbook playbooks/playbook.yaml --limit server1
# or using the short notation
ansible-playbook playbooks/playbook.yaml -l server1
# or multiple targets separated by a comma with no space
ansible-playbook playbooks/playbook.yaml -l server1,server2
```

## 8. Handling proxies

Synchronization with proxies required additional handling you need include rsync_opts in the sync path.
Using ```--rsh``` with the proper quotations is critical as -e ssh does not work.
This is an example of using ini with the ansible task.

```ini
[proxy]
1.2.3.4

[ubuntu_servers]
5.6.7.8

[ubuntu_servers:vars]
ansible_ssh_common_args='-o ProxyCommand="ssh -i ~/.ssh/key.pem -W %h:%p -q user@1.2.3.4"'
ansible_ssh_private_key_file="~/.ssh/key.pem"
ansible_rsync_opts="--rsh='ssh -o ProxyCommand=\"ssh -W %h:%p user@1.2.3.4\"'"
ansible_ssh_user=user
ansible_user=user
ansible_group=users
```

```yaml
    - name: Synchronize results directory from benchmark to controller
      ansible.builtin.synchronize:
        src: "{{ repo_dest }}/results/"
        dest: "{{ local_results_dir }}/{{ ansible_hostname }}/results"
        mode: pull
        recursive: yes
        rsync_opts: "{{ ansible_rsync_opts | default([]) }}"
      tags: [fetch]
```

## 9. Troubleshooting

- Do not use $HOME in the synchronize or fetch and must be replaced with ~ or more preferably using absolute path
