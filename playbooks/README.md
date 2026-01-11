# Ansible Playbooks

This directory groups Ansible playbooks by their primary function: Networking, Installation, and Testing.

## Directory Structure

| Directory | Description |
|-----------|-------------|
| **[`networking`](networking/README.md)** | Fabric discovery, switch management, and network diagnostics. |
| **[`install`](install/README.md)** | System installation, software upgrades, and user management. |
| **[`test`](test/README.md)** | Performance benchmarking and health checks. |
| **[`ops`](ops/README.md)** | Operational tasks (reboots, maintenance) - *if applicable*. |

## Common Usage

Run a playbook with:
```bash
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
- **Host Networking**: [`NET_DEBUG.md`](../docs/NET_DEBUG.md)
