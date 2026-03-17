# SONiC Switch Configuration Management

Complete guide for managing SONiC switch configurations on Tomahawk 5 platforms using Ansible automation.

---

## Table of Contents

- [Overview](#overview)
- [Configuration Concepts](#configuration-concepts)
- [Manual SONiC Configuration Commands](#manual-sonic-configuration-commands)
- [Manual Backup & Restore Operations](#manual-backup--restore-operations)
- [Quick Start (Automation)](#quick-start-automation)
- [Playbook Design](#playbook-design)
- [Usage Guide](#usage-guide)
- [Common Workflows](#common-workflows)
- [Fast Configuration Cloning (JSON Import)](#fast-configuration-cloning-json-import)
- [Performance Optimization & Traffic Tuning](#performance-optimization--traffic-tuning)
  - [Advanced RoCEv2 Optimization (Lossless Fabric)](#advanced-rocev2-optimization-lossless-fabric)
  - [UEC LossySpray Optimization (Packet-Based)](#uec-lossyspray-optimization-packet-based)
  - [Optimization Validation Suite](#optimization-validation-suite)
  - [Enhanced Role Matrix](#enhanced-role-matrix)
- [Verification](#verification)
- [File Locations](#file-locations)
- [Best Practices](#best-practices)
- [Troubleshooting](#troubleshooting)
- [References](#references)

---

## Overview

SONiC stores its **running configuration** in Redis ConfigDB and the **startup configuration** in `/etc/sonic/config_db.json`. This guide covers both manual configuration methods and automated management using Ansible.

### Key Features of the Automation Suite

- ✅ **Automated backups** with timestamps
- ✅ **Automatic pre-load backup** - saves current config before any load operation
- ✅ **Safe by design** - export is default, load requires explicit tag
- ✅ **Two restore modes** - merge (safe) and replace (full reload)
- ✅ **Pre/post verification** - captures system state before and after loads
- ✅ **Version control ready** - JSON configs perfect for Git
- ✅ **Fleet-wide operations** - manage all switches or target specific hosts

---

## Configuration Concepts

### Configuration Modes

#### Merge Mode (Safe - Default)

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

**Risk Level:** 🟢 Low

#### Replace Mode (Caution)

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

**Risk Level:** 🔴 High

**⚠️ WARNING:** Replace mode can cause interface flapping, BGP session resets, and temporary loss of connectivity. **Always use replace mode during scheduled maintenance windows!**

---

## Manual SONiC Configuration Commands

> **Note:** Always validate these commands in a lab environment before executing on production switches.

This section breaks down the configuration into logical steps, explaining **why** each command is used. This is useful for understanding the underlying CLI commands that the automation abstracts away.

### 1. System Configuration

**Goal:** Define the identity of the switch and its management connectivity.

```bash
# Set switch hostname
# Why: Essential for identifying the device in logs and LLDP topology.
config system hostname Rail1-S1

# Set the Management IP (Optional)
# Why: If not using DHCP, static IP ensures reliable management access.
# config interface ip add eth0 <mgmt-ip>/<mask-len> <gateway>
```

### 2. Port Configuration

**Goal:** Configure the high-speed data plane interfaces.
**Context:** This configuration assumes 400G interfaces which require specific FEC settings.

```bash
# Configure standard data port (Ethernet0)
# 1. Set Speed
# Why: Defines the link bandwidth. 400000 = 400 Gbps.
config interface speed Ethernet0 400000

# 2. Set FEC (Forward Error Correction)
# Why: 400G links usually require Reed-Solomon (RS) FEC to maintain signal integrity.
# 'rs' = RS-FEC (544,514)
config interface fec Ethernet0 rs

# 3. Set MTU (Maximum Transmission Unit)
# Why: Set to 9100 (Jumbo Frames) to support RoCEv2 and storage traffic without fragmentation.
config interface mtu Ethernet0 9100

# 4. Enable Interface
# Why: Interfaces are often admin down by default.
config interface startup Ethernet0
```

### 3. Interface & L3 Configuration

**Goal:** Configure IP routing capabilities on the interfaces.
**Context:** We use **BGP Unnumbered**, which relies on IPv6 Link-Local addresses instead of assigning static IPv4 addresses to every link.

```bash
# Enable IPv6 Link-Local
# Why: BGP Unnumbered uses the automatic IPv6 link-local address (fe80::...)
# to establish peering, avoiding complex IP address management (IPAM).
config interface ipv6 enable link-local Ethernet0
```

### 4. BGP Configuration

**Goal:** Establish dynamic routing to exchange reachability information.
**Context:** Switch acts as a BGP speaker (ASN 65001) properly peering with neighbors.

```bash
# 1. Configure Global BGP ASN
# Why: Defines the Autonomous System Number. 65001 is a private ASN provided in the design.
config bgp add 65001

# 2. Define the Peer Group 'leaf'
# Why: Groups common settings (remote-as, capabilities) to apply to multiple neighbors efficiently.
vtysh -c "configure terminal
 router bgp 65001
  neighbor leaf peer-group
  neighbor leaf remote-as external
  neighbor leaf capability extended-nexthop
 exit"

# 3. Add Interface-based Neighbors (BGP Unnumbered)
# Why: Binds the BGP session to the interface hardware. The switch will automatically
# discover the neighbor on 'Ethernet0' using IPv6 RA/Link-Local.
vtysh -c "configure terminal
 router bgp 65001
  neighbor Ethernet0 interface peer-group leaf
 exit"
```

### 5. Buffer Configuration (RoCE/Lossless)

**Goal:** Configure traffic classes to prevent packet loss for RDMA.
**Context:** RoCEv2 requires a "lossless" network class which pauses traffic (PFC) instead of dropping it during congestion.

```bash
# Create Buffer Pools (Ingress/Egress)
# Why: Reserves switch memory for packet buffering.
# 'lossless' pools are critical for absorbing bursts without drops.
# config buffer pool add ingress_lossless_pool --type ingress --mode dynamic
```

_Note: Buffer commands are highly hardware-specific and complex. Using the `config_db.json` import method is recommended for this section._

### 6. Step-by-Step Troubleshooting (Manual Config)

If a step fails, verify the following:

| Step     | Common Failure  | Debug Command                                                                                                |
| -------- | --------------- | ------------------------------------------------------------------------------------------------------------ |
| **Port** | Link stays down | `show interfaces transceiver presence` (Check optics) <br> `show interface status` (Check speed/fec match)   |
| **BGP**  | Neighbor Idle   | `show ip bgp summary` (Check state) <br> `ping6 <neighbor-link-local-ip>%Ethernet0` (Verify L3 connectivity) |
| **RoCE** | PFC Drops       | `show interface counters errors` (Check for overflows/drops)                                                 |

---

## Manual Backup & Restore Operations

If you need to perform operations directly on a switch via SSH, bypassing the automation.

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

## Quick Start (Automation)

This section covers how to use the `switch_config.yaml` Ansible playbook for scalable management.

### Export (Backup) Configurations - DEFAULT

```bash
# Export all switches (runs by default, no tags needed)
ansible-playbook switch_config.yaml

# Export specific switch
ansible-playbook switch_config.yaml --limit Rail1-L1

# Export multiple switches
ansible-playbook switch_config.yaml --limit 'Rail1-*'
```

**Output:**

- JSON Backup: `./results/switch_config/<hostname>/config_db.<timestamp>.json`
- **Reproduction Script:** `./results/switch_config/<hostname>/switch_config.sh` (Shell script to apply config via CLI)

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

| Operation  | Tags Required  | Behavior                 | Safety                   |
| ---------- | -------------- | ------------------------ | ------------------------ |
| **Export** | None (default) | Backup ConfigDB to JSON  | ✅ Always safe           |
| **Load**   | `--tags load`  | Restore from JSON backup | ⚠️ Requires explicit tag |

### Design Rationale

**Why export as default?**

- Backups are safe to run anytime
- Encourages frequent backups
- No risk of accidentally changing switch config
- Simpler command for most common operation

**Why load requires explicit tag?**

- Prevents accidental configuration changes
- Makes intention explicit
- Safer by design

### Tags

| Tag    | Behavior             | Description                                          |
| ------ | -------------------- | ---------------------------------------------------- |
| (none) | **Export (default)** | Exports running ConfigDB to timestamped JSON backups |
| `load` | **Load/Restore**     | Loads configuration from backup files                |

### Variables (for load operations)

| Variable        | Default                 | Options             | Description                                      |
| --------------- | ----------------------- | ------------------- | ------------------------------------------------ |
| `config_action` | `merge`                 | `merge`, `replace`  | Load mode: merge (safe) or replace (full reload) |
| `config_file`   | `config_db.latest.json` | Any exported config | Specific config to load                          |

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

#### What Export Does

1. Saves current running ConfigDB to `/etc/sonic/config_db.json` on switch
2. Creates timestamped backup copy in `/home/admin/config_backups/`
3. Fetches backup to control node: `./results/switch_config/<hostname>/config_db.<timestamp>.json`
4. Creates symlink to latest config: `./results/switch_config/<hostname>/config_db.latest.json`
5. Generates metadata file with restore instructions

### Load Operations

#### Load Latest Config (Merge - Safe)

```bash
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1
```

#### What Load Does

##### AUTOMATIC PRE-LOAD BACKUP (Both Modes)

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

---

## Common Workflows

### Daily Backup

Schedule daily configuration exports:

```bash
# Cron entry example: Daily at 2 AM
0 2 * * * cd /path/to/cluster-manager && ansible-playbook switch_config.yaml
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

## Script-Based Configuration Reproduction

For scenarios where you need to apply configurations manually (e.g., initial provisioning without Ansible, or for auditing purposes), you can generate a standalone shell script that reproduces the configuration using standard SONiC CLI commands.

### Generating the Scripts

A helper script is provided to convert the exported JSON configurations into executable shell scripts:

```bash
python3 scripts/networking/switch_config.py --spec switch_config_spec.yaml
```

This will create `config_db.json` and `switch_config.sh` files in each switch's output directory.

### Usage

1. **Transfer** the script to the switch:

   ```bash
   scp results/switch_config/Rail1-L1/switch_config.sh admin@<switch-ip>:~

   ```

2. **Execute** on the switch:

   ```bash
   ssh admin@<switch-ip>
   chmod +x switch_config.sh
   ./switch_config.sh

   ```

### Script Contents

The generated script uses **optimized Bash loops** to maximize compactness and readability. It covers:

- **Port Configuration**: Groups ports by speed/MTU/FEC profiles.
- **IP Addresses**: Uses arrays for efficient interface IP assignment.
- **BGP**: Generates `vtysh` commands via a temporary file for fast execution.
- **Load Balancing**: Automatically sets `hashing-mode packet` (Quality/Spraying) if Adaptive Routing is detected.

#### Example Output (`switch_config.sh`)

```bash
# Hostname
sudo config hostname Rail1-L1

# Port Configuration (Optimized with Loops)
PORT_GROUP_1=(Ethernet0 Ethernet4 Ethernet8 ...)
for port in "${PORT_GROUP_1[@]}"; do
    sudo config interface startup $port
    sudo config interface speed $port 400000
    # ...
done

# Interface IP Configuration (Loop optimized)
IP_CONFIGS=(
    "Ethernet0|172.33.1.1/31"
    "Ethernet4|172.33.1.3/31"
)
for entry in "${IP_CONFIGS[@]}"; do
    intf=${entry%|*}
    ip=${entry#*|}
    sudo config interface ip add $intf $ip
done

# BGP Configuration (vtysh via temp file)
BGP_CFG=/tmp/bgp_config.cmd
cat <<EOF > $BGP_CFG
configure terminal
router bgp 65001
EOF

# Loop neighbors by peer-group
for nbr in "${BGP_NEIGHBORS_SPINE[@]}"; do
   echo " neighbor interface $nbr" >> $BGP_CFG
   echo "  peer-group spine" >> $BGP_CFG
done
sudo vtysh -f $BGP_CFG

# Load Balance / ARS Configuration
# Automatically enables Packet Spraying for optimal performance
sudo config loadbalance hashing-mode packet
```

This ensures complete visibility into exactly _what_ commands are defining the switch state, bridging the gap between obscured JSON databases and human-readable CLI operations.

---

## Fast Configuration Cloning (JSON Import)

This workflow allows you to quickly clone a "Golden Configuration" from one switch to another using JSON files.

### 1. Export Golden Config

First, grab the configuration from your source switch (e.g., `Rail1-S1`).

```bash
ansible-playbook switch_config.yaml --limit Rail1-S1

# Result: ./results/switch_config/Rail1-S1/config_db.latest.json
```

### 2. Prepare for Target Switch

Copy the file to the target switch's directory (e.g., `Rail2-S1`).

```bash
# Create directory if missing
mkdir -p ./results/switch_config/Rail2-S1/

# Copy and rename
cp ./results/switch_config/Rail1-S1/config_db.latest.json \
   ./results/switch_config/Rail2-S1/config_db.cloned.json
```

### 3. Modify Unique Identifiers (Important!)

You **must** edit the JSON file to change unique values before loading. Open `config_db.cloned.json` and change:

- `DEVICE_METADATA`: `hostname`, `mac` (if present, safe to remove `mac` to let HW detect it)
- `INTERFACE`: IP addresses
- `BGP_NEIGHBOR`: Neighbor IPs

### 4. Load to Target Switch

Use the playbook to push the new config.

```bash
ansible-playbook switch_config.yaml --tags load --limit Rail2-S1 \
  -e config_file=config_db.cloned.json \
  -e config_action=replace
```

_Tip: Use `replace` mode for a clean clone. The playbook will automatically backup the previous state for safety._

---

## Performance Optimization & Traffic Tuning

There are two distinct profiles for high-performance networks: **RoCEv2** (Lossless) and **UEC** (Lossy/Sprayed). Choose the one matching your architecture.

### Advanced RoCEv2 Optimization (Lossless Fabric)

#### Tomahawk 5 Specific Tuning

This profile guarantees zero packet loss for traditional RoCEv2 workloads using precise buffer sizing.

##### Buffer Profiles with Exact Sizing

```bash
config buffer profile add roce_lossless \
  --pool egress_lossless_pool \
  --size 1383500 \
  --xoff 66272
```

##### Why these values

- **1.38MB static headroom**: Calculated to absorb 400G microbursts without dropping packets.
- **XOFF 66KB**: Triggers PFC early enough to account for round-trip time and processing latency [Ref: file:18].

#### ECN Aggressive Marking

```bash
config qosmap pfc priority 3 ecn 3
config buffer ecn --green-threshold-kb 20 --yellow-threshold-kb 200
```

**Tuning Strategy**:

- **Green=20KB**: Start marking immediately to signal minor congestion.
- **Yellow=200KB**: Stronger signaling before PFC is triggered.

#### PFC Watchdog (Critical)

```bash
config pfc watchdog Ethernet0 3 30 # 30s timeout, pri 3
```

**Purpose**: Prevents "deadlock storms" where a stuck NIC pauses the entire fabric.
**Verification**:

```bash
show pfcdynamiccounters # PFC frames <100/sec healthy
show queuing qoccupancy # No spills on lossless pool
```

---

### UEC LossySpray Optimization (Packet-Based)

#### Tomahawk 5 DLB Tuning

This profile optimizes for Ultra Ethernet Transport (UEC), prioritizing link utilization over zero-loss.

##### Disable PFC Completely

```bash
config interface pfc Ethernet0 off  # No pauses
config pfc watchdog Ethernet0 off
```

##### Enable Packet Spraying (DLB)

```bash
config loadbalance hashing-mode packet  # Per-packet ECMP
config dynamicloadbalance enable        # DLB groups
```

**Impact**: Utilization typically jumps **3x** compared to flow-hashing. Receiving NICs must handle out-of-order packets.

##### Dynamic Buffers (No Headroom)

```bash
config buffer pool add ingress_lossy --type ingress --mode dynamic_shared
config buffer profile add uec_lossy --pool ingress_lossy --size 0
```

**Verification**:

```bash
show loadbalance hash  # Packet mode active
show queuing drops     # <0.01% drops healthy for UEC
```

---

### Optimization Validation Suite

#### One-liner Health Check

```bash
sonic-cli "show pfcdynamiccounters; show queuing qoccupancy; show loadbalance hash; show interface errors"
```

#### Expected Metrics Matrix

| Metric           | RoCEv2 (Lossless) | UEC (LossySpray)       |
| :--------------- | :---------------- | :--------------------- |
| **PFC TX**       | < 100/sec         | 0 (Disabled)           |
| **Buffer Usage** | < 5% XOFF         | N/A                    |
| **ECN Marking**  | Low (<1%)         | > 10% (Path selection) |
| **Drops**        | **0** (Critical)  | < 9216 pkts/sec        |
| **Load Bal**     | Static Hash       | Dynamic Spray          |

---

### Enhanced Role Matrix

Use this table to align settings across your topology.

| Feature → Role ↓    | Leaf (RoCE/UEC)                     | Spine (RoCE) | Spine (UEC) | Superspine |
| :------------------ | :---------------------------------- | :----------- | :---------- | :--------- |
| **PFC**             | Pri3 ON (RoCE) / OFF (UEC)          | Pri3 ON      | OFF         | OFF        |
| **ECN Threshold**   | 20KB / 200KB                        | 50KB / 500KB | N/A         | N/A        |
| **Buffer Headroom** | 1.38MB static                       | 512KB static | Dynamic     | Dynamic    |
| **Load Balance**    | Flow ECMP (RoCE) / Packet DLB (UEC) | Flow ECMP    | Packet DLB  | Packet DLB |
| **MTU**             | 9100                                | 9216         | 9216        | 9216       |
| **PFC Watchdog**    | 30s (RoCE only)                     | 60s          | OFF         | OFF        |

---

## Verification

### Automated Verification

The playbook automatically generates a verification report with pre/post snapshots at:

```text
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

| Location                                                                        | Description                          |
| ------------------------------------------------------------------------------- | ------------------------------------ |
| `./results/switch_config/<hostname>/`                                           | Exported configuration backups       |
| `./results/switch_config/<hostname>/config_db.latest.json`                      | Symlink to most recent backup        |
| `./results/switch_config/<hostname>/config_db.pre_load_backup.<timestamp>.json` | **Automatic pre-load safety backup** |
| `./results/switch_config_loads/<hostname>/`                                     | Load verification reports            |

### On Switch

| Location                      | Description                                            |
| ----------------------------- | ------------------------------------------------------ |
| `/etc/sonic/config_db.json`   | Running configuration (in Redis ConfigDB)              |
| `/home/admin/config_backups/` | Export backup staging area (includes pre-load backups) |
| `/home/admin/config_restore/` | Restore file staging area                              |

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
   - Use cron: `0 2 * * * cd /path/to/cluster-manager && ansible-playbook switch_config.yaml`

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

### Common Performance Issues (Log Analysis)

Use `switch_debug.yaml` to generate the summary log. Match the warnings below to solutions.

| Error / Warning (Log)                 | Probable Cause              | Solution                                                                                                                                                                                                         |
| :------------------------------------ | :-------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **PFC Watchdog Drops**                | Congestion Spreading (RoCE) | 1. Verify PFC is **ENABLED** on Priority 3/4.<br>2. Check for "parking lot" victims (slow receivers).<br>3. Tune ECN thresholds lower (e.g., 20KB/200KB).                                                        |
| **UEC Queue Health (High Drops)**     | Transport Retransmits (UEC) | 1. **Normal behavior** for Lossy networks (if app performance is OK).<br>2. If performance is low, check **Packet Spraying** (DLB) configuration.<br>3. Verify NICs are handling out-of-order packets correctly. |
| **Buffer ... "sizing mismatch"**      | Wrong Buffer Profile        | 1. **Critical**: Ensure `ingress_lossless_pool` (RoCE) or `ingress_lossy_pool` (UEC) matches your workload.<br>2. RoCE needs **Headroom** defined; UEC does not.                                                 |
| **DLB Spray Health: "No DLB groups"** | Load Balancing Failure      | 1. Enable DLB (Dynamic Load Balancing) for UEC.<br>2. Verify ECMP is set to packet-based, not flow-based hashing.                                                                                                |
| **Link Flapping / CRC Errors**        | Physical Layer Issue        | 1. Clean/Replace fiber cables.<br>2. Check for "Firecode" FEC (switch to **RS-FEC**).<br>3. Check Transceiver power levels (`show interfaces transceiver eeprom`).                                               |

### General Troubleshooting Steps

### Config file not found

**Error:** `Configuration file not found ...`
**Solution:** Run export first: `ansible-playbook switch_config.yaml --limit <hostname>`

### Replace mode stuck/slow

**Issue:** `config reload` takes > 5 mins.
**Solution:** Common with large ACL/Route tables. Increase ansible `async` timeout or run manually via `screen`/`tmux`.

### Interfaces still down after reload

**Issue:** PHY link down.
**Solution:**

1. Check `show interface status` for "Admin Down".
2. Verify `config interface startup <intf>`.
3. Check compatible FEC settings (RS vs Firecode).

### BGP neighbors not establishing

**Issue:** State = Active/Connect (not Established).
**Solution:**

1. Check connectivity: `ping6 <neighbor-link-local-ip>%<interface>`.
2. Verify ASN match: `show ip bgp summary`.
3. Check mismatched capabilities (Extended Next Hop).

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
