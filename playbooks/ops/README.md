# Operational Playbooks

Playbooks for day-to-day maintenance tasks.

## Playbooks

| Playbook               | Description                                            |
| ---------------------- | ------------------------------------------------------ |
| `shell_command.yaml`   | Run ad-hoc shell commands across the cluster.          |
| `sync_files.yaml`      | Sync local files or directories to nodes.              |
| `remote_rsync.yaml`    | Orchestrate rsync operations between remote nodes.     |
| `scp_command.yaml`     | Helper for secure copy operations.                     |
| `reboot_shutdown.yaml` | Managed system reboot and shutdown.                    |
| `ipmi_power.yaml`      | Out-of-band power management via IPMI.                 |
| `ping_hostname.yaml`   | Functional check for host reachability and resolution. |
| `history_archive.yaml` | Archive and manage result/log history.                 |
| `change_password.yaml` | Change user password for existing accounts.            |

## Usage

These playbooks help automate common tasks like file distribution or cluster-wide command execution.

### `ipmi_power.yaml`

Manages server power states via IPMI.

- `status`: Get power status (default).
- `on` / `off`: Power on/off.
- `cycle`: Power cycle.
- `ac_cycle`: **Full AC Cycle** sequence (Off -> Wait 5m -> On -> Wait for SSH).
- `soft`: Soft shutdown.
- `diag`: Diagnostic interrupt.

**Example:**

```bash
ansible-playbook playbooks/ops/ipmi_power.yaml --tags "ac_cycle"
```

### General Command

```bash
ansible-playbook playbooks/ops/shell_command.yaml -e "cmd='uptime'"
```
