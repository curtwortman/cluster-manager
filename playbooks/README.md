# Ansible Playbooks

This directory groups Ansible playbooks by their primary function: Networking, Installation, and Testing.

## Directory Structure

| Directory                          | Description                                                            |
| ---------------------------------- | ---------------------------------------------------------------------- |
| **[`install`](install/README.md)** | OS provisioning, software stacks (ROCm/RCCL), and driver installation. |
| **[`network`](network/README.md)** | Fabric management, switch configuration, and RDMA tuning.              |
| **[`test`](test/README.md)**       | Validation suites and high-performance benchmarks.                     |
| **[`monitor`](monitor/README.md)** | Status tracking, inventory discovery, and metrics gathering.           |
| **[`debug`](debug/README.md)**     | Deep-dive hardware and network diagnostics.                            |
| **[`ops`](ops/README.md)**         | General maintenance tasks (syncing, shell commands, reboots).          |

Run a playbook with:

```bash
# Using the smart alias (recommended)
ap playbooks/<category>/<playbook_name>.yaml

# Or standard ansible (must run from root)
ansible-playbook playbooks/<category>/<playbook_name>.yaml
```

To limit to specific hosts:

```bash
ansible-playbook -i inventory.ini playbooks/networking/switch_info.yaml --limit switch01
```

## Documentation

For detailed guides, refer to [`docs/README.md`](../docs/README.md).

- **Switch Guide**: [`SWITCH_GUIDE.md`](../docs/SWITCH_GUIDE.md)
- **Fabric Discovery**: [`FABRIC_DISCOVERY.md`](../docs/FABRIC_DISCOVERY.md)
- **Host Networking**: [`NIC_DEBUG.md`](../docs/NIC_DEBUG.md)
