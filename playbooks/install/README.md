# Installation Playbooks

Playbooks for managing software installation, updates, and system configuration on servers.

## Playbooks

| Playbook                | Description                                                                 |
| ----------------------- | --------------------------------------------------------------------------- |
| `ainic_upgrade.yaml`    | Upgrades the AI-NIC software stack (firmware/drivers).                      |
| `packages_install.yaml` | Installs common system packages and utilities.                              |
| `create_user.yaml`      | Manages user creation and SSH key setup.                                    |
| `user_setup.yaml`       | Configures user access and permissions.                                     |
| `rap_install.yaml`      | Installs the RAP (Remote Access Point) service.                             |
| `update_upgrade.yaml`   | Performs system package updates (`apt update/upgrade`) and kernel upgrades. |
| `rocm_install.yaml`     | Installs the AMD ROCm stack.                                                |
| `metrics_install.yaml`  | Deploys monitoring agents (Prometheus, Grafana exporters).                  |
| `server_setup.yaml`     | Baseline server configuration (users, packages, tuning).                    |
| `nvme_config.yaml`      | Configuration and management for NVMe drives.                               |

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

### `rap_install.yaml`

- `install`: Installs the service.
- `remove`: Uninstalls the service.
- `status`: Checks service status.

### `create_user.yaml`

- `user_access`: Creates the user and sets password.
- `ssh_key`: Sets up authorized_keys.
- `groups`: Adds user to docker/render groups.

## Troubleshooting

### "Could not get lock /var/lib/apt/lists/lock"

If an installation fails with a message indicating that `apt` or `dpkg` is locked by another process (e.g., `held by process 12345 (apt-get)`), it means a previous installation was interrupted or is stuck.

**Resolution:**

1.  **Identify the Node:** Note the hostname or IP of the failed node.
2.  **Kill the Stuck Process:** SSH into the node and kill the process ID (PID) mentioned in the error.
    ```bash
    ssh user@<node_ip> "sudo kill -9 <PID>"
    ```
3.  **Repair the Database:** Immediately repair the package database to clean up the interruption.
    ```bash
    ssh user@<node_ip> "sudo dpkg --configure -a"
    ```
4.  **Retry:** Re-run the playbook locally from the controller.

## Documentation

- **Installation Guide**: [`AINIC_INSTALL.md`](../../docs/AINIC_INSTALL.md)
- **Upgrade Guide**: [`AINIC_UPGRADE.md`](../../docs/AINIC_UPGRADE.md)
