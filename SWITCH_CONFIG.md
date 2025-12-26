# SONiC Switch Configuration Management

Complete guide for managing SONiC switch configurations on Tomahawk 5 platforms using Ansible automation.

---

## Table of Contents

- [Overview](#overview)
- [Quick Start](#quick-start)
- [Playbook Design](#playbook-design)
- [Usage Guide](#usage-guide)
- [Configuration Modes](#configuration-modes)
- [Common Workflows](#common-workflows)
- [Manual Operations](#manual-operations)
- [Verification](#verification)
- [File Locations](#file-locations)
- [Best Practices](#best-practices)
- [Troubleshooting](#troubleshooting)
- [References](#references)

---

## Overview

SONiC stores its **running configuration** in Redis ConfigDB and the **startup configuration** in `/etc/sonic/config_db.json`. This playbook provides automated configuration backup and restore capabilities across your switch infrastructure.

### Key Features

- ✅ **Automated backups** with timestamps
- ✅ **Automatic pre-load backup** - saves current config before any load operation
- ✅ **Safe by design** - export is default, load requires explicit tag
- ✅ **Two restore modes** - merge (safe) and replace (full reload)
- ✅ **Pre/post verification** - captures system state before and after loads
- ✅ **Version control ready** - JSON configs perfect for Git
- ✅ **Fleet-wide operations** - manage all switches or target specific hosts

---

## Quick Start

### Export (Backup) Configurations - DEFAULT

```bash
# Export all switches (runs by default, no tags needed)
ansible-playbook switch_config.yaml

# Export specific switch
ansible-playbook switch_config.yaml --limit Rail1-L1

# Export multiple switches
ansible-playbook switch_config.yaml --limit 'Rail1-*'
```

**Output:** `./results/switch_config/<hostname>/config_db.<timestamp>.json`

### Load (Restore) Configurations - Requires `--tags load`

```bash
# Load latest config (safe merge mode)
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1

# Load latest config (full replace - CAUTION)
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 -e config_action=replace

# Load specific timestamped config
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_file=config_db.20251226_101500.json
```

**Output:** `./results/switch_config_loads/<hostname>/load_verification.<timestamp>.txt`

---

## Playbook Design

### Consolidated Approach

The `switch_config.yaml` playbook combines both export and load functionality in a single file:

| Operation | Tags Required | Behavior | Safety |
|-----------|---------------|----------|--------|
| **Export** | None (default) | Backup ConfigDB to JSON | ✅ Always safe |
| **Load** | `--tags load` | Restore from JSON backup | ⚠️ Requires explicit tag |

### Design Rationale

**Why export as default?**
- Backups are safe to run anytime
- Encourages frequent backups
- No risk of accidentally changing switch config
- Simpler command for most common operation

**Why load requires explicit tag?**
- Prevents accidental configuration changes
- Makes intention explicit
- Follows principle of least surprise
- Safer by design

### Tags

| Tag | Behavior | Description |
|-----|----------|-------------|
| (none) | **Export (default)** | Exports running ConfigDB to timestamped JSON backups |
| `load` | **Load/Restore** | Loads configuration from backup files |

### Variables (for load operations)

| Variable | Default | Options | Description |
|----------|---------|---------|-------------|
| `config_action` | `merge` | `merge`, `replace` | Load mode: merge (safe) or replace (full reload) |
| `config_file` | `config_db.latest.json` | Any exported config | Specific config to load |

---

## Usage Guide

### Export Operations

#### Export All Switches
```bash
ansible-playbook switch_config.yaml
```

#### Export Specific Switch
```bash
ansible-playbook switch_config.yaml --limit Rail1-L1
```

#### Export Multiple Switches (Pattern)
```bash
ansible-playbook switch_config.yaml --limit 'Rail1-*'
ansible-playbook switch_config.yaml --limit 'Rail2-S*'
```

#### What Export Does

1. Saves current running ConfigDB to `/etc/sonic/config_db.json` on switch
2. Creates timestamped backup copy in `/home/admin/config_backups/`
3. Fetches backup to control node: `./results/switch_config/<hostname>/config_db.<timestamp>.json`
4. Creates symlink to latest config: `./results/switch_config/<hostname>/config_db.latest.json`
5. Generates metadata file with restore instructions

#### Export Output Structure

```
./results/switch_config/
├── Rail1-L1/
│   ├── config_db.20251226_101500.json       # Timestamped backup
│   ├── config_db.20251226_101500.json.meta  # Backup metadata
│   ├── config_db.20251226_143000.json       # Another backup
│   ├── config_db.20251226_143000.json.meta
│   └── config_db.latest.json -> config_db.20251226_143000.json  # Symlink
├── Rail1-L2/
│   ├── config_db.20251226_101502.json
│   └── ...
└── ...
```

### Load Operations

#### Load Latest Config (Merge - Safe)
```bash
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1
```

#### Load Specific Timestamped Config (Merge)
```bash
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_file=config_db.20251226_101500.json
```

#### Load with Replace Mode (CAUTION)
```bash
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_action=replace
```

#### Load Specific Config with Replace
```bash
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_file=config_db.20251226_101500.json \
  -e config_action=replace
```

#### What Load Does

**🔒 AUTOMATIC PRE-LOAD BACKUP (Both Modes)**

Before any load operation (merge or replace), the playbook automatically:
1. Saves current running config to `/etc/sonic/config_db.json`
2. Creates timestamped safety backup: `config_db.pre_load_backup.<timestamp>.json`
3. Fetches it to control node for rollback if needed
4. **This happens automatically - no extra steps required!**

##### Merge Mode (`config_action=merge`)
1. **Creates automatic pre-load backup** (safety net)
2. Uploads config file to switch
3. Runs `config load -y <file>` - adds/modifies entries
4. Captures pre/post state for verification
5. Generates verification report

##### Replace Mode (`config_action=replace`)
1. **Creates automatic pre-load backup** (safety net)
2. Uploads config file to switch
3. Shows warning and 5-second pause
4. Runs `config reload -y <file>` - clears ConfigDB and loads only specified config
5. Waits for system stabilization (10 seconds)
6. Captures pre/post state for verification
7. Generates verification report with rollback instructions

#### Load Verification Report

Generated at: `./results/switch_config_loads/<hostname>/load_verification.<timestamp>.txt`

The report includes:
- Pre-load interface and BGP status
- Load operation details
- Post-load interface and BGP status
- Interface error counters
- Verification checklist
- Rollback instructions

---

## Configuration Modes

### Merge Mode (Safe - Default)

**Command:** `config load -y <file>`

**Behavior:**
- ✅ Adds new configuration entries
- ✅ Modifies existing entries if they differ
- ✅ **Does NOT remove** existing configuration
- ✅ Safe for incremental changes
- ✅ Won't disrupt running services unless modified

**Use Cases:**
- Adding new interfaces, VLANs, or routes
- Modifying specific configuration sections
- Applying incremental changes
- Day-to-day configuration updates

**Example:**
```bash
# Safe merge of latest configuration
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1
```

**Risk Level:** 🟢 Low

### Replace Mode (Caution)

**Command:** `config reload -y <file>`

**Behavior:**
- ⚠️ **Clears entire ConfigDB**
- ⚠️ Loads only what is in the JSON file
- ⚠️ **Can flap interfaces and protocols**
- ⚠️ Services restart/reload
- ⚠️ Complete configuration replacement

**Use Cases:**
- Disaster recovery
- Factory reset to known-good config
- Major configuration changes
- Reverting to golden config
- **Maintenance windows only**

**Example:**
```bash
# Full config replacement - use during maintenance
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_action=replace
```

**Risk Level:** 🔴 High

**⚠️ WARNING:** Replace mode can cause:
- Interface flapping
- BGP session resets
- Temporary loss of connectivity
- Service interruptions

**Always use replace mode during scheduled maintenance windows!**

---

## Common Workflows

### Daily Backup

Schedule daily configuration exports:
```bash
# Cron entry example: Daily at 2 AM
0 2 * * * cd /path/to/scaleout-utils && ansible-playbook switch_config.yaml
```

### Pre-Change Backup

Before making configuration changes:
```bash
# 1. Export current config as backup
ansible-playbook switch_config.yaml --limit Rail1-L1

# 2. Make your changes manually or via other playbooks
# ...

# 3. If needed, rollback to previous config
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_file=config_db.20251226_101500.json \
  -e config_action=replace
```

### Disaster Recovery

Restore switch to last known-good configuration:
```bash
# 1. Check available backups
ls -lt ./results/switch_config/Rail1-L1/

# 2. Restore specific backup (replace mode)
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_file=config_db.20251226_101500.json \
  -e config_action=replace
```

### Golden Configuration Deployment

Deploy standardized configuration to new switches:
```bash
# 1. Export golden config from reference switch
ansible-playbook switch_config.yaml --limit Rail1-L1

# 2. Copy golden config to target switch directory
cp ./results/switch_config/Rail1-L1/config_db.latest.json \
   ./results/switch_config/Rail2-L1/config_db.golden.json

# 3. Deploy to target switch
ansible-playbook switch_config.yaml --tags load --limit Rail2-L1 \
  -e config_file=config_db.golden.json \
  -e config_action=replace
```

### Configuration Version Control

Integrate with Git for version control:
```bash
# 1. Export all switch configs
ansible-playbook switch_config.yaml

# 2. Add to version control
cd results/switch_config
git add .
git commit -m "Switch config backup $(date +%Y-%m-%d)"
git push

# 3. Later, restore from Git history
git checkout <commit-hash> -- Rail1-L1/config_db.latest.json
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1
```

---

## Manual Operations

If you need to perform operations directly on a switch via SSH:

### Manual Export

```bash
ssh admin@<switch-ip>

# Save running config to startup
sudo config save -y

# Copy to backup location
sudo cp /etc/sonic/config_db.json /home/admin/my-backup.json

# Copy off-switch (from your workstation)
scp admin@<switch-ip>:/home/admin/my-backup.json .
```

### Manual Load (Merge)

```bash
# Copy config to switch if needed (from your workstation)
scp my-backup.json admin@<switch-ip>:/home/admin/

# SSH to switch
ssh admin@<switch-ip>

# Merge into running config (safe)
sudo config load -y /home/admin/my-backup.json
```

### Manual Load (Replace)

```bash
# Copy config to switch if needed (from your workstation)
scp my-backup.json admin@<switch-ip>:/home/admin/

# SSH to switch
ssh admin@<switch-ip>

# Replace running config entirely (CAUTION)
sudo config reload -y /home/admin/my-backup.json
```

---

## Verification

### Automated Verification

The playbook automatically generates a verification report with pre/post snapshots at:
```
./results/switch_config_loads/<hostname>/load_verification.<timestamp>.txt
```

### Manual Post-Load Verification

After loading a configuration (especially in replace mode), verify:

#### 1. Interface Status
```bash
ssh admin@<switch-ip>
show interface status
show interface counters errors
```

#### 2. BGP Status
```bash
vtysh -c 'show ip bgp summary'
vtysh -c 'show ip bgp neighbors'
```

#### 3. Routes
```bash
show ip route
ip route show
```

#### 4. LLDP Topology
```bash
show lldp neighbors
show lldp table
```

#### 5. Check for Errors
```bash
dmesg | tail -50
show logging | tail -50
```

---

## File Locations

### On Control Node (Ansible Controller)

| Location | Description |
|----------|-------------|
| `./results/switch_config/<hostname>/` | Exported configuration backups |
| `./results/switch_config/<hostname>/config_db.latest.json` | Symlink to most recent backup |
| `./results/switch_config/<hostname>/config_db.pre_load_backup.<timestamp>.json` | **Automatic pre-load safety backup** |
| `./results/switch_config_loads/<hostname>/` | Load verification reports |

### On Switch

| Location | Description |
|----------|-------------|
| `/etc/sonic/config_db.json` | Running configuration (in Redis ConfigDB) |
| `/home/admin/config_backups/` | Export backup staging area (includes pre-load backups) |
| `/home/admin/config_restore/` | Restore file staging area |

---

## Best Practices

1. **Always export before major changes**
   - Create a backup before making significant configuration modifications
   - Use: `ansible-playbook switch_config.yaml --limit <switch>`

2. **Use merge mode by default**
   - Safer and doesn't disrupt services
   - Reserve replace mode for disaster recovery

3. **Schedule regular backups**
   - Daily automated exports for disaster recovery
   - Use cron: `0 2 * * * cd /path/to/scaleout-utils && ansible-playbook switch_config.yaml`

4. **Version control your configs**
   - Store exported configs in Git for change tracking
   - Commit after each export: `git add . && git commit -m "Config backup $(date)"`

5. **Test in dev first**
   - Try config load operations on non-production switches first
   - Validate changes before production deployment

6. **Use replace mode sparingly**
   - Reserve for maintenance windows and disaster recovery
   - Always notify team before using replace mode

7. **Verify after load**
   - Always check interface status, BGP, and connectivity
   - Review the auto-generated verification report

8. **Document golden configs**
   - Maintain well-documented reference configurations
   - Label and version your golden configs

9. **Label backups descriptively**
   - Timestamps are automatic, but add context in Git commits
   - Example: `git commit -m "Pre-upgrade backup - v3.2.0 to v3.3.0"`

10. **Export frequently**
    - No penalty for frequent backups
    - Simple command: `ansible-playbook switch_config.yaml`

---

## Troubleshooting

### Config file not found

**Error:**
```
Configuration file not found: ./results/switch_config/Rail1-L1/config_db.latest.json
```

**Solution:**
Run export first to create backups:
```bash
ansible-playbook switch_config.yaml --limit Rail1-L1
```

### Config command not available

**Error:**
```
SONiC 'config' command not found on <hostname>
```

**Solutions:**
1. Verify the target host is running SONiC OS
2. Check if host is in the `switch_servers` inventory group
3. Verify SSH connectivity and permissions

### Replace mode stuck/slow

**Issue:**
Replace mode runs `config reload` which can take time depending on complexity.

**Solution:**
- The playbook uses `async: 300` (5 minute timeout)
- For very complex configs, increase this value in the playbook
- Normal reload time: 1-3 minutes for typical configs

### Interfaces still down after reload

**Issue:**
Some interfaces may require manual intervention or downstream device reset.

**Solutions:**
1. Check physical connectivity
2. Verify transceiver status:
   ```bash
   show interfaces transceiver presence
   ```
3. Check for errors:
   ```bash
   show interface counters errors
   ```
4. Manually bounce interface if needed:
   ```bash
   config interface startup <interface>
   ```

### BGP neighbors not establishing

**Solutions:**
1. Check BGP summary:
   ```bash
   vtysh -c 'show ip bgp summary'
   ```
2. Verify neighbor configuration:
   ```bash
   vtysh -c 'show run bgp'
   ```
3. Check routing:
   ```bash
   show ip route
   ```

---

## Quick Reference

### Export Commands

```bash
# All switches
ansible-playbook switch_config.yaml

# Single switch
ansible-playbook switch_config.yaml --limit Rail1-L1

# Multiple switches (pattern)
ansible-playbook switch_config.yaml --limit 'Rail1-*'
```

### Load Commands

```bash
# Merge (safe)
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1

# Merge specific file
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_file=config_db.20251226_101500.json

# Replace (CAUTION)
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_action=replace
```

### Key Differences Table

| Mode | Command | Behavior | Risk | Use Case |
|------|---------|----------|------|----------|
| **Merge** | `config load` | Add/modify only | 🟢 Low | Daily operations |
| **Replace** | `config reload` | Clear & replace | 🔴 High | Disaster recovery |

---

## Security Considerations

- Config files may contain sensitive information (passwords, keys, community strings)
- Protect `./results/switch_config/` directory with appropriate permissions
- Use encrypted Ansible vaults for sensitive variables if needed
- Restrict SSH access to switches (use SSH keys, not passwords)
- Audit config changes through version control (Git)
- Implement proper RBAC for Ansible playbook execution
- Review exported configs before committing to public repositories

---

## Related Playbooks

| Playbook | Purpose |
|----------|---------|
| `switch_info.yaml` | Collect switch diagnostic information |
| `switch_debug.yaml` | Run switch debugging diagnostics |
| `net_info.yaml` | Network information collection |
| `net_debug.yaml` | Network debugging diagnostics |

---

## References

### SONiC Documentation

- [Cisco SONiC Configuration Management](https://developer.cisco.com/docs/sonic/configuration-management/)
- [SONiC Configuration Wiki](https://github.com/sonic-net/SONiC/wiki/Configuration)
- [Enterprise SONiC Backup/Restore](https://support.edge-core.com/hc/en-us/articles/360035050754--Enterprise-SONiC-Backup-Restore-configure)
- [SONiC ConfigDB Guide](https://hardwarenation.com/wp-content/uploads/2024/04/Guide-for-Config_DB-in-SONiC-April-16.pdf)

### SONiC Commands

- `config save` - Save running config to `/etc/sonic/config_db.json`
- `config load <file>` - Merge config from file into running config
- `config reload <file>` - Replace entire running config with file
- `show runningconfiguration all` - Display current running configuration

---

## Summary

The `switch_config.yaml` playbook provides a comprehensive, safe, and automated solution for managing SONiC switch configurations:

✅ **Export by default** - Encourages frequent backups
✅ **Load requires explicit tag** - Prevents accidents
✅ **Timestamped backups** - Never lose configuration history
✅ **Two modes** - Merge for safety, replace for disaster recovery
✅ **Automated verification** - Pre/post snapshots for comparison
✅ **Fleet-wide** - Manage all switches or target specific hosts

For questions or issues, refer to the troubleshooting section or consult the SONiC documentation.
