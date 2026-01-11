# Installation Playbooks

Playbooks for managing software installation, updates, and system configuration on servers.

## Playbooks

| Playbook | Description |
|----------|-------------|
| `ainic_upgrade.yaml` | Upgrades the AI-NIC software stack (firmware/drivers). |
| `packages_install.yaml` | Installs common system packages and utilities. |
| `create_user.yaml` | Manages user creation and SSH key setup. |
| `user_access.yaml` | Configures user access and permissions. |
| `update_upgrade.yaml` | Performs system package updates (`apt update/upgrade`) and kernel upgrades. |
| `rocm_install.yaml` | Installs the AMD ROCm stack. |
| `metrics_install.yaml` | Deploys monitoring agents (Prometheus, Grafana exporters). |
| `server_setup.yaml` | Baseline server configuration (users, packages, tuning). |
| `networking_install.yaml` | Builds and installs network stack (UCX, OMPI, RCCL). |
| `networking_config.yaml` | IP address and route configuration (requires manual vars). |

## Usage & Tags

For detailed information on any playbook, please read the **header comments** in the `yaml` file itself. They contain full descriptions of purposes, variables, and available tags.

### `update_upgrade.yaml`
Updates system packages and kernels.
- `upgrade`: Performs `apt update` and `apt upgrade`.
- `reboot`: Reboots the servers if a reboot is pending or required.

### `rocm_install.yaml`
- `install`: Installs the ROCm packages.
- `check`: Verifies the installation (`ams-smi`, `rocminfo`).

### `networking_install.yaml`
- `ucx`: Builds/Installs UCX.
- `mpi`: Builds/Installs OpenMPI.
- `rccl`: Builds/Installs RCCL.
- `deps`: Installs build dependencies only.

### `create_user.yaml`
- `user_access`: Creates the user and sets password.
- `ssh_key`: Sets up authorized_keys.
- `groups`: Adds user to docker/render groups.

## Documentation

- **Installation Guide**: [`AINIC_INSTALL.md`](../../docs/AINIC_INSTALL.md)
- **Upgrade Guide**: [`AINIC_UPGRADE.md`](../../docs/AINIC_UPGRADE.md)
