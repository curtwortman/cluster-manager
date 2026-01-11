# Scaleout Utilities

A comprehensive collection of Ansible playbooks and scripts for efficiently installing, configuring, validating, and benchmarking AMD ROCm and AI-NIC (Pollara) clusters.

## 🚀 Quick Start

### 1. Initialize Environment
Run the setup script to create a Python virtual environment, install dependencies, and generate the initial configuration.

```bash
./setup.sh
source .scaleout-utils-venv/bin/activate
```

### 2. Configure Inventory
The setup script generates a default inventory at `config/inventory.ini`. Edit this file to add your target servers.

**Note:** The primary group for managed nodes is `[node_servers]`.

```ini
[node_servers]
# Add your servers here
server1 ansible_host=192.168.1.101 ansible_user=ubuntu
server2 ansible_host=192.168.1.102 ansible_user=ubuntu
```

### 3. Verify Connectivity
Ensure you can reach all nodes:

```bash
ansible node_servers -m ping
```

---

## 🛠️ Usage

This repository provides three main "runner" scripts to orchestrate common workflows.

### 1. Installation (`install.sh`)
Automates the full deployment stack in a logical order:
1.  **System**: Updates & essential packages (`update_upgrade`, `packages_install`).
2.  **Config**: Server setup (users, docker) (`server_setup`).
3.  **Hardware**: ROCm stack & AI-NIC drivers/firmware (`rocm_install`, `ainic_upgrade`).
4.  **Networking**: Builds UCX, OpenMPI, RCCL (`networking_install`).
5.  **Tuning**: GRUB, performance settings, and metrics exporters (`perf_config`, `metrics_install`).

```bash
./install.sh
```

### 2. Networking (`networking.sh`)
Manages networking discovery, monitoring, and switch configuration.
- **Discovery**: `net_info`, `fabric_discovery`.
- **Metrics**: `switch_metrics`.
- **Debug**: Detailed debug logging (commented out by default).

```bash
./networking.sh
```

### 3. Validation & Testing (`test.sh`)
Runs health checks and benchmarks to validate the cluster.
- **Health Checks**: CPU, GPU, Network, and Fabric (`healthcheck_*`).
- **Benchmarks**: InfiniBand, RCCL, Primus, Grok (commented out by default).

```bash
./test.sh
```

### Playbook Details & Tags
For detailed information on a specific playbook, including its available **tags**, **variables**, and detailed **description**, please refer to the header comments inside each YAML file.

Example:
```yaml
# Playbook: rocm_install.yaml
# Description: Installs AMD ROCm stack...
# Tags:
#   - install: Installs packages
#   - check: Verifies installation
```

## 📂 Project Structure

```
scaleout-utils/
├── playbooks/              # Ansible playbooks
│   ├── install/            # Installation & Setup (ROCm, AI-NIC, Tools)
│   ├── networking/         # Fabric Discovery, Switch Config, Debug
│   └── test/               # Benchmarks & Health Checks
├── scripts/                # Python support scripts
├── results/                # Standardized output directory for logs/reports
├── config/                 # Inventory and configuration files
├── setup.sh                # Environment initialization script
├── install.sh              # Installation workflow runner
├── networking.sh           # Networking workflow runner
└── test.sh                 # Testing/Validation workflow runner
```

## ⚙️ Configuration & Tips

### Virtual Environment
Always ensure the virtual environment is active before running scripts manually:
```bash
source .scaleout-utils-venv/bin/activate
```

### Inventory Groups
- `[node_servers]`: Your compute/AI nodes (was `ubuntu_servers`).
- `[switch_servers]`: Managed switches (if applicable).
- `[amd_servers]`: Alias often utilized for GPU monitoring tasks.

### Result Standardization
All playbooks are configured to output logs and results to the `results/` directory at the project root. This ensures you can easily find logs for any operation:
- `results/networking/`
- `results/test/`
- `results/switch_config/`

### Proxy Handling
If you are behind a jump host or proxy, configure your inventory variables:

```ini
[node_servers:vars]
ansible_ssh_common_args='-o ProxyCommand="ssh -W %h:%p -q user@jumpbox"'
```
