# Scaleout Utils: Installation Guide & Handbook

## Overview
This comprehensive guide details the installation process for the Scaleout Utils suite. It is designed to take a fresh system from zero to a fully configured environment ready for AI/HPC workloads with AMD GPUs and high-performance networking.

## Prerequisites
Before starting, ensure you have:
- **OS**: Supported Linux distribution (e.g., Ubuntu 20.04/22.04).
- **Access**: User with `sudo` privileges.
- **Hardware**: AMD GPU nodes with supported networking hardware (AI-NICs).
- **Network**: Internet access for downloading packages and repositories.

## Usage

To perform a standard installation:

```bash
# 1. Initialize Environment
./setup.sh

# 2. Run Main Installer
./install.sh

# 3. Reboot to apply kernel/driver changes
sudo reboot
```

---

## Detailed Installation Process

### 1. Environment Setup (`setup.sh`)
The `setup.sh` script is the entry point. It prepares your local control environment where Ansible will run.

**What it does:**
- Installs base system dependencies (`sshpass`, `ipmitool`, `python3-venv`).
- Creates a Python virtual environment (`.scaleout-utils-venv`).
- Installs Python requirements from `requirements.txt`.
- Generates a default `.env` file for project variables (`RESULTS_DIR`, `CONFIG_DIR`).
- Generates a local Ansible inventory at `config/inventory.ini`.

**Usage:**
```bash
./setup.sh
```
*Note: This script is idempotent and safe to re-run.*

### 2. Main Installation (`install.sh`)
The `install.sh` script orchestrates the deployment of the entire software stack across your cluster (or local node) using Ansible playbooks. It follows a phased approach:

#### Phase 1: System Updates & Prerequisites
- **Playbooks**: `update_upgrade.yaml`, `packages_install.yaml`
- **Actions**: Updates `apt` repositories, upgrades packages, and installs essential utilities (compilers, tools).

#### Phase 2: Server Configuration
- **Playbooks**: `server_setup.yaml`
- **Actions**: Configures user limits, standard system settings, and basic storage/docker setups.
- *Note: User creation is handled optionally via `create_user.yaml`.*

#### Phase 3: Hardware Stack (ROCm & AI-NIC)
- **Playbooks**: `rocm_install.yaml`, `ainic_upgrade.yaml`
- **Actions**:
    - Installs the AMD ROCm platform (runtime, libraries, compilers).
    - Installs/Upgrades AMD AI-NIC drivers and firmware.

#### Phase 4: Networking Stack
- **Playbooks**: `networking_install.yaml`
- **Actions**: Builds and installs the high-performance networking stack, including:
    - **UCX**: Unified Communication X framework.
    - **OMPI**: OpenMPI.
    - **RCCL**: ROCm Communication Collectives Library (AMD's NCCL equivalent).


#### Phase 5: Configuration & Tuning
- **Playbooks**: `grub_update.yaml`, `perf_config.yaml`, `metrics_install.yaml`
- **Actions**:
    - Updates GRUB boot parameters for performance (system isolation, IOMMU settings).
    - Applies system tuning for HPC workloads.
    - Installs Prometheus exporters for observability.

### 3. Multi-Node Configuration Details
For multi-node clusters, specific optimizations are required to ensure low-latency, high-bandwidth communication between nodes.
Reference: [AMD Instinct Multi-Node Configuration Guide](https://instinct.docs.amd.com/projects/gpu-cluster-networking/en/develop/how-to/multi-node-config.html)

#### BIOS & PCIe Tuning
- **Large BAR Addressing**: Must be **Enabled** in BIOS to support Peer-to-Peer (P2P) GPU memory access.
- **ACS (Access Control Services)**: Must be **Disabled** to allow P2P transactions to bypass the PCIe root complex.
    - *Note*: If BIOS settings are insufficient, run the [disable ACS script](https://github.com/ROCm/cluster-networking/blob/main/general_scripts/dis_acs.sh) (included in `script/networking/rap/disable_acs.sh`).
- **SR-IOV**: Enable if using virtual functions, otherwise typically disabled for bare metal performance.

#### Switch Configuration
Ensure your leaf/spine switches are configured for RDMA/RoCE workloads:
1.  **Ports**: Verify all host ports are active and auto-negotiated to the correct speed (e.g., 400G).
2.  **InfiniBand**: Ensure a Subnet Manager (OpenSM) is running on the switch or a host.
3.  **Ethernet (RoCEv2)**:
    -   Configure **MTU** (Jumbo Frames, e.g., 9000+).
    -   Enable **PFC** (Priority Flow Control) and **ECN** (Explicit Congestion Notification).
4.  **Counters**: Clear port counters (`nicctl clear ...` or switch CLI) before performance testing.

#### RCCL Setup
RCCL (ROCm Communication Collectives Library) is the backbone of multi-node scaling.
- **Installation**: Included in the ROCm stack. For custom builds, use `scripts/install/rccl_install.sh`.
- **Validation**: Use `rccl-tests` to verify functional correctness and performance (`scripts/test/run_rccl_test.sh`).

#### Phase 6: Post-Installation
- **Recommended**: Reboot all nodes to load new kernels, drivers, and GRUB settings.

---

## Directory Structure Reference
- **`playbooks/install/`**: Contains the Ansible YAML files for each installation step.
- **`scripts/install/`**: Contains shell scripts and utilities called by the playbooks (e.g., `ainic_install.sh`, `rccl_install.sh`).
- **`config/`**: Contains `inventory.ini` and individual node configs.

## Troubleshooting
- **Logs**: Ansible logs are output to stdout. Detailed command logs from scripts are often saved to `results/`.
- **Failures**: If a step fails, you can run specific playbooks individually (e.g., `ansible-playbook playbooks/install/rocm_install.yaml`) after fixing the issue.
- **Verification**: Use the Testing Guide (`docs/TEST.md`) to verify the installation.
