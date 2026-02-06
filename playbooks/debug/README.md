# Diagnostic & Debug Playbooks

Playbooks for deep-dive troubleshooting and hardware-level diagnostics.

## Playbooks

| Playbook            | Description                                                            |
| ------------------- | ---------------------------------------------------------------------- |
| `gpu_debug.yaml`    | Detailed GPU diagnostics, ECC errors, and register dumps.              |
| `nic_debug.yaml`    | Detailed host-side network diagnostics (RoCE, PCIe, Signal Integrity). |
| `switch_debug.yaml` | Comprehensive switch-side deep diagnostic suite (Phased analysis).     |

## Usage

These playbooks often generate high-verbosity output and logs in the `results/` directory.

```bash
ansible-playbook playbooks/debug/nic_debug.yaml
```
