# Monitoring & Status Playbooks

Playbooks for gathering cluster state, inventory information, and health status for non-network components.

## Playbooks

| Playbook                | Description                                               |
| ----------------------- | --------------------------------------------------------- |
| `sys_info.yaml`         | Gathers general system information (CPU, Kernel, OS).     |
| `gpu_info.yaml`         | Collects GPU-specific inventory and basic health.         |
| `ipmi_info.yaml`        | Retrieves IPMI sensor data and system status.             |
| `redfish_all_logs.yaml` | Collects comprehensive out-of-band logs from Redfish/BMC. |
| `redfish_power.yaml`    | Monitors or manages power state via Redfish.              |
| `redfish_fanmode.yaml`  | Checks or sets fan control modes via Redfish.             |
| `hf_scan.yaml`          | Scans for HuggingFace model cache and local weights.      |

Note: Networking-related information playbooks (`nic_info.yaml`, `switch_info.yaml`) have been moved to `playbooks/network/`.

## Usage

These playbooks are primarily informational and do not modify the system state (except for the Redfish control playbooks).

```bash
ap playbooks/monitor/sys_info.yaml
```
