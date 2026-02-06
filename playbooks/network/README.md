# Networking & Fabric Playbooks

Playbooks for discovering, diagnosing, and managing the Ethernet/RoCE fabric (Switches and Host Networking).

## Playbooks

| Playbook                  | Description                                                                   | Scripts Used                                |
| ------------------------- | ----------------------------------------------------------------------------- | ------------------------------------------- |
| `nic_info.yaml`           | Collects basic network information and "fingerprints" from hosts.             | `nic_summary.py`                            |
| `switch_info.yaml`        | Gathers operational state from switches (Neighbors, Counters, Routes).        | `sonic_parser.py`                           |
| `fabric_discovery.yaml`   | Crawls the fabric to map topology and verify connectivity using LLDP and ARP. | `fabric_discovery.py`, `fabric_analyzer.py` |
| `networking_install.yaml` | Builds and installs network stack (UCX, OMPI, RCCL).                          | -                                           |
| `networking_config.yaml`  | IP address and route configuration for nodes.                                 | -                                           |
| `switch_config.yaml`      | Pushes configurations to SONiC switches (QoS, Buffers, ACLs).                 | `switch_config.py`                          |
| `switch_metrics.yaml`     | Collects periodic metrics from proper telemetry endpoints.                    | `switch_summary.py`                         |

## Usage & Tags

For detailed information on any playbook, please read the **header comments** in the `yaml` file itself. They contain full descriptions of purposes, variables, and available tags.

### `fabric_discovery.yaml`

- `gather`: Collects IP/MAC/LLDP data from hosts.
- `analyze`: Processes collected data to build topology and validate links.

### `switch_config.yaml`

- `generate`: Generates switch config files locally.
- `push`: Applies generated configs to switches.
- `verify`: Checks if applied config matches intent.

## Documentation

- **Fabric Discovery**: [`FABRIC_DISCOVERY.md`](../../docs/FABRIC_DISCOVERY.md)
- **Switch Diagnostics**: [`SWITCH_DEBUG.md`](../../docs/SWITCH_DEBUG.md)
- **Switch Configuration**: [`SWITCH_CONFIG.md`](../../docs/SWITCH_CONFIG.md)
- **Host Networking**: [`NIC_DEBUG.md`](../../docs/NIC_DEBUG.md)
- **Operational Guide**: [`SWITCH_GUIDE.md`](../../docs/SWITCH_GUIDE.md)
