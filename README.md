# Scaleout Utilities

A comprehensive collection of Ansible playbooks and scripts for efficiently installing, configuring, validating, and benchmarking AMD ROCm and AI-NIC (Pollara) clusters.

## Overview

The **Scaleout Utilities** suite is a production-ready automation toolkit designed for high-performance AI clusters.

- **Motivation**: Managing large-scale AMD GPU and Pollara AI-NIC clusters involves complex, multi-layered configurations. Manual setup is error-prone and difficult to reproduce.
- **Objective**: To provide a unified, repeatable, and scalable framework that automates the entire cluster lifecycle—from initial "bare-metal" provisioning to deep-dive fabric diagnostics and performance benchmarking.
- **Benefits**: Reduces deployment time while ensuring configuration consistency and providing deep visibility into hardware and fabric health.

## Key Features

- **End-to-End Automation**: Full-stack deployment including BIOS tuning, OS optimization, ROCm installation, and AI-NIC driver management.
- **Smart Orchestration**: Centralized runner scripts and the `ap` smart-alias ensure consistent execution across all cluster nodes.
- **Phased Diagnostics**: Proactive troubleshooting tools for PCIe link health, RDMA configuration, and GPU interconnect stability.
- **Unified Observability**: All logs and performance results are aggregated into a standardized directory structure for easy analysis.
- **Performance Verification**: Standardized benchmarking for collective communication (RCCL) and point-to-point RDMA (perftest).
- **Deep Fabric Insights**: Automated fabric discovery, topology mapping, and SONiC/Mellanox switch configuration at scale.

---

## Usage

This repository provides centralized "runner" scripts to orchestrate common workflows.

### 1. Installation ([`./install.sh`](install.sh))

Automates the full deployment stack in a logical order:

- **System**: Updates, essential packages, and user setup.
- **Hardware**: ROCm stack, AI-NIC drivers/firmware, and NVMe config.
- **Networking**: Build UCX, OpenMPI, and RCCL libraries.
- **Tuning**: GRUB and performance settings.

### 2. Network ([`./network.sh`](network.sh))

Fabric management and RDMA tuning:

- **Config**: SONiC/Mellanox switch configuration.
- **Discovery**: Automatic fabric topology detection.
- **Tuning**: RDMA and RAP (RDMA Auto-Provisioning) services.

### 3. Validation & Testing ([`./test.sh`](test.sh))

Runs health checks and benchmarks to validate the cluster.

- **Health Checks**: CPU, GPU, and Network functional tests (AGFHC).
- **Benchmarks**: InfiniBand (perftest) and RCCL (all-reduce) performance suites.

### 4. Monitoring ([`./monitor.sh`](monitor.sh))

Health monitoring and inventory discovery:

- **Inventory**: System, GPU, and NIC information gathering.
- **Fabric**: Switch metrics and high-level topology views.
- **Logs**: Out-of-band log collection (Redfish/IPMI).

### 5. Debug ([`./debug.sh`](debug.sh))

Deep-dive diagnostics for troubleshooting:

- **Troubleshooting**:: Detailed GPU, Network, and Switch register dumps.
- **Hangs**: Analysis tools for identifying PCIe or ROCm hangs.

### 6. Maintenance ([`./ops.sh`](ops.sh))

General maintenance tasks:

- **Management**: Shell commands, file syncing (`rsync`/`scp`), and reboots.
- **Utilities**: Hostname ping tests and IPMI power management.
- **User Management**: Change passwords for existing user accounts.

---

## Project Structure

| Resource    | Description                  | Playbooks (Ansible)                                 | Support Scripts (Python/Bash)                   |
| :---------- | :--------------------------- | :-------------------------------------------------- | :---------------------------------------------- |
| **Install** | Provisioning & Stack Setup   | [`playbooks/install/`](playbooks/install/README.md) | [`scripts/install/`](scripts/install/README.md) |
| **Network** | Fabric & Switch Management   | [`playbooks/network/`](playbooks/network/README.md) | [`scripts/network/`](scripts/network/README.md) |
| **RAP**     | RDMA Auto-Provisioning       | -                                                   | [`scripts/rap/`](scripts/rap/README.md)         |
| **Test**    | Benchmarking & Health Checks | [`playbooks/test/`](playbooks/test/README.md)       | [`scripts/test/`](scripts/test/README.md)       |
| **Monitor** | Health & Inventory           | [`playbooks/monitor/`](playbooks/monitor/README.md) | [`scripts/monitor/`](scripts/monitor/README.md) |
| **Debug**   | Deep-dive Diagnostics        | [`playbooks/debug/`](playbooks/debug/README.md)     | [`scripts/debug/`](scripts/debug/README.md)     |
| **Ops**     | Maintenance                  | [`playbooks/ops/`](playbooks/ops/README.md)         | -                                               |

---

## Further Information & Resources

Detailed guides and specifications can be found in the [**`docs/`**](docs/README.md) directory.

### Core Guides

- **[Installation Guide](docs/INSTALL.md)**: Physical and software installation steps.
- **[Test Guide](docs/TEST.md)**: Cluster validation workflows.
- **[Debug Guide](docs/DEBUG.md)**: Troubleshooting methodology.
- **[Ansible Reference](docs/ANSIBLE.md)**: Best practices for using this suite.

### Networking & Fabric

- **[Switch Guide](docs/SWITCH_GUIDE.md)**: Multi-rail fabric design and configuration.
- **[Fabric Discovery](docs/FABRIC_DISCOVERY.md)**: How to map and validate your topology.
- **[Switch Config Spec](docs/SWITCH_CONFIG_SPEC.md)**: YAML schema for switch configuration.
- **[Net Debug Handbook](docs/NIC_DEBUG.md)**: Deep-dive host networking diagnostics.

### Hardware Specifics

- **[AI-NIC Manual](docs/AINIC_INSTALL.md)**: Dedicated setup for Pollara NICs.
- **[GPU Debugging](docs/GPU_DEBUG.md)**: AMD GPU specific diagnostic steps.
- **[SMC Bus Scan](scripts/monitor/smc_busscan.sh)**: Low-level hardware discovery script.

---

## Quick Start

### 1. Initialize Environment

Run the setup script to create a Python virtual environment, install dependencies, and generate the initial configuration.

```bash
./setup.sh
source .scaleout-utils-venv/bin/activate
```

> **Smart Alias**: Once activated, you can use the **`ap`** command instead of `ansible-playbook`. It automatically pivots to the project root, allowing you to run playbooks from any subdirectory without path errors.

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

## Configuration & Tips

### Virtual Environment

Always ensure the virtual environment is active before running scripts manually:

```bash
source .scaleout-utils-venv/bin/activate
```

### Inventory Groups

- `[node_servers]`: Your compute/AI nodes.
- `[switch_servers]`: Managed switches (if applicable).
- `[bmc_servers]`: BMC management server access (optional).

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
