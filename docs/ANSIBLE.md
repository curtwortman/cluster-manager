# Ansible Handbook: Scaleout Utilities

This handbook acts as a comprehensive guide for using Ansible within the Scaleout Utilities project. It covers core concepts, setup, common workflows, and troubleshooting.

## 1. Introduction

This repository relies heavily on Ansible for infrastructure-as-code automation. We use it for:

- **System Provisioning**: Installing OS dependencies, users, and drivers.
- **Configuration Management**: Managing network configs, hardware tuning, and monitoring stacks.
- **Orchestration**: Running complex benchmarks and test suites across multiple nodes.

## 2. Core Concepts

### Inventory

The inventory defines _where_ Ansible runs.

- **Source**: `config/inventory.ini` (symlinked from `local-inventory.ini`).
- **Main Group**: `[node_servers]` targets your compute/AI nodes.
- **Helper Groups**: `[switch_servers]` for network switches, `[bmc_servers]` for BMC management access.

### Playbooks

Playbooks define _what_ Ansible does.

- **Location**: `playbooks/`
- **Structure**:
  - `playbooks/install/`: Setup & deployments (e.g., `rocm_install.yaml`).
  - `playbooks/networking/`: Network configs & discovery (e.g., `fabric_discovery.yaml`).
  - `playbooks/test/`: Validation & benchmarks (e.g., `benchmark_rccl.yaml`).

### Variables

- **Defaults**: Defined in playbook `vars` sections.
- **Overrides**: Can be passed via command line (`-e "variable=value"`) or inventory vars.

## 3. Setup & Configuration

### Initialization

Always start by ensuring your environment is set up:

```bash
./setup.sh
source .scaleout-utils-venv/bin/activate
```

This installs Ansible and dependencies into a local virtual environment.

### Configuration (`ansible.cfg`)

The project includes a tuned `ansible.cfg` that sets:

- Default inventory path (`config/inventory.ini`).
- Performance tuning (`forks = 20`).
- Key checking disabled for easier internal lab usage.

## 4. Running Playbooks (The "How-To")

### Basic Execution

Run a playbook against all hosts defined in it:

```bash
ansible-playbook playbooks/install/packages_install.yaml
```

### Limiting Scope with Tags (`--tags`)

Most playbooks in this repo are "tagged". Use tags to run only specific parts of a playbook.
_Why?_ To save time or re-run just a failed step.

```bash
# Example: Only update the grub config, don't re-install packages
ansible-playbook playbooks/install/grub_update.yaml --tags config
```

### Limiting Targets (`--limit`)

Run on specific servers only.
_Why?_ To fix a single node that failed during a larger run.

```bash
# Run only on server1
ansible-playbook playbooks/networking/networking_install.yaml --limit server1

# Run on a specific list
ansible-playbook playbooks/networking/networking_install.yaml --limit "server1,server2"
```

### Overriding Variables (`-e`)

Inject variables at runtime.
_Why?_ To change versions or paths without editing code.

```bash
# Example: Install a specific user
ansible-playbook playbooks/install/create_user.yaml -e "user=my_new_user"
```

### Dry Run (`--check`)

Simulate changes without applying them.
_Note_: Not all modules support this, but it's useful for config files.

```bash
ansible-playbook playbooks/install/base_config.yaml --check
```

### Verbose Mode (`-v`, `-vvv`)

Increase output detail for debugging.

- `-v`: Show result of tasks.
- `-vvv`: Show connection details and full module inputs (very noisy).

```bash
ansible-playbook playbooks/test/healthcheck_gpu.yaml -v
```

## 5. Common Workflows

### System Update & Driver Install

Use the `install.sh` wrapper or run components manually:

1. Update OS: `ansible-playbook playbooks/install/update_upgrade.yaml`
2. Install ROCm: `ansible-playbook playbooks/install/rocm_install.yaml`

### Networking & Fabric Discovery

1. Discover Topology: `ansible-playbook playbooks/networking/fabric_discovery.yaml`
2. Check Health: `ansible-playbook playbooks/test/healthcheck_net.yaml`

### Running Benchmarks

Benchmarks are in `playbooks/test/`. They often fetch results back to the controller.

```bash
# Run RCCL benchmark
ansible-playbook playbooks/test/benchmark_rccl.yaml

# Results location:
ls results/test/benchmark_rccl/
```

## 6. Handling Proxies & Jump Hosts

If your cluster is behind a jump host, configure your inventory variables in `config/inventory.ini`:

```ini

[node_servers:vars]

# Configure ProxyJump

ansible_ssh_common_args='-o ProxyCommand="ssh -W %h:%p -q user@jumpbox-ip"'

# Configure Rsync through Proxy (Critical for 'synchronize' module)

ansible_rsync_opts="--rsh='ssh -o ProxyCommand=\"ssh -W %h:%p user@jumpbox-ip\"'"
```

**Troubleshooting Synchronize Module**:
When using the `synchronize` module (rsync) with proxies, standard Ansible SSH args aren't always inherited. You explicitly need `ansible_rsync_opts` as shown above.

## 7. Best Practices in This Repo

1. **Use the "Runners"**: Prefer using `install.sh`, `networking.sh`, and `test.sh` for standard workflows. They ensure logical ordering.
2. **Check Results**: Look in the `results/` directory. We standardized output paths so you don't have to hunt for logs.
3. **Idempotency**: Playbooks are designed to be run multiple times safely. If a playbook fails, fix the issue and re-run it; it should skip already-completed tasks.
4. **Absolute Paths**: When adding new playbooks, always use `{{ playbook_dir }}/../../results` for local output paths to maintain portability.

## 8. Troubleshooting

**"Permission denied" (SSH)**

- Check your SSH key: `ssh -i ~/.ssh/id_rsa user@host`
- verify `ansible_user` in `config/inventory.ini`.

**"Module not found"**

- Ensure you activated the venv: `source .scaleout-utils-venv/bin/activate`

**"Undefined variable"**

- Check if the playbook expects an extra var (like `user` in `create_user.yaml`).

**"Rsync failed"**

- Check if `rsync` is installed on **both** controller and remote nodes.
- If using a proxy, verify `ansible_rsync_opts`.
- Do not use `$HOME` in synchronization paths; use absolute paths or `~/`.
