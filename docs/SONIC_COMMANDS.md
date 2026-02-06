# SONiC OS Command Reference Guide

A comprehensive reference for commonly used SONiC OS commands, organized by functional area with practical usage examples and operational context.

---

## Table of Contents

1. [Session and Privilege Management](#session-and-privilege-management)
2. [Configuration Lifecycle](#configuration-lifecycle)
3. [File and Config DB Operations](#file-and-config-db-operations)
4. [System Information](#system-information)
5. [Interface Management](#interface-management)
6. [Routing and VRF](#routing-and-vrf)
7. [QoS, Buffers, and PFC](#qos-buffers-and-pfc)
8. [WRED/ECN Configuration](#wredecn-configuration)
9. [ARS Adaptive Routing](#ars-adaptive-routing)
10. [Monitoring and Diagnostics](#monitoring-and-diagnostics)
11. [Platform and IPMI](#platform-and-ipmi)

---

## Session and Privilege Management

### Enter Root Shell

```bash
sudo -i
```

**Purpose**: Start a root shell from the admin account to run privileged operations such as editing system files or reloading configuration.

**When to use**: Before modifying `/etc/sonic/config_db.json`, installing packages, or performing system-level changes.

### Enter SONiC Industry-Standard CLI

```bash
sonic-cli

# or
soniccli
```

**Purpose**: Enter the SONiC industry-standard CLI (Broadcom/Dell style) where you use `configure terminal`, interface config, QoS, BGP, etc.

**When to use**: For standard network configuration tasks using familiar Cisco-like command syntax.

### Exit Shell or CLI Mode

```bash
exit
```

**Purpose**: Leave the current shell or CLI mode.

- From `sonic-cli`: returns to Linux shell
- From subshells: moves one level up

### Enter FRR Routing CLI

```bash
vtysh
```

**Purpose**: Enter the FRR routing CLI used for low-level BGP/OSPF configuration and verification when not using industry-standard CLI abstractions.

**When to use**: Advanced routing protocol debugging, viewing detailed BGP neighbor states, or configuring BGP directly.

---

## Configuration Lifecycle

### Enter Configuration Mode

```bash
# From sonic-cli
configure terminal
```

**Purpose**: Move to global configuration mode to make persistent config changes (QoS, ARS, interfaces, etc.).

**When to use**: Before modifying any switch configuration (interfaces, routing, QoS).

### Save Configuration

```bash
write memory
```

**Purpose**: Save the current running configuration to non-volatile storage so it survives reboots.

**When to use**: After completing configuration changes that you want to persist.

### Reload Configuration from Config DB

```bash
sudo config reload
sudo config reload -y  # Auto-confirm, no prompt
```

**Purpose**: Reload the entire system configuration from `/etc/sonic/config_db.json`; with `-y` it auto-confirms and restarts relevant services.

**When to use**:

- After manually editing `config_db.json`
- To revert to last saved configuration
- During troubleshooting to ensure clean config state

**Warning**: This will restart services and may cause brief traffic interruption.

### Reboot Switch

```bash
sudo reboot

# or
reboot
```

**Purpose**: Reboot the switch, typically after major OS or config DB changes when a full restart is desired.

**When to use**:

- After firmware upgrades
- After kernel parameter changes
- When services are not responding properly

---

## File and Config DB Operations

### Navigate to SONiC Configuration Directory

```bash
cd /etc/sonic/
```

**Purpose**: Change into the main SONiC configuration directory that holds `config_db.json` and other config artifacts.

### List Files with Details

```bash
ls -l
```

**Purpose**: List files with permissions and timestamps; used to confirm copies/permissions of config files.

### Backup Configuration Database

```bash
cp config_db.json config_db.json.backup
sudo cp config_db.json config_db.json.$(date +%Y%m%d_%H%M%S)
```

**Purpose**: Create a backup copy of the current configuration database before manual edits.

**Best Practice**: Always backup before editing `config_db.json`.

### Change File Permissions

```bash
chmod 777 <file>
sudo chmod 777 <file>
```

**Purpose**: Change file permissions to world-read/write/execute, typically to allow editing of a config snapshot.

**Warning**: `777` is overly permissive. Use `644` for config files: `sudo chmod 644 config_db.json`

### Edit Configuration Database

```bash
sudo vi /etc/sonic/config_db.json
```

**Purpose**: Edit the SONiC configuration database directly with vi; powerful but risky, usually done for advanced or unsupported changes.

**Warning**:

- Manual edits can break the system if JSON syntax is invalid
- Use `config reload -y` after editing
- Always backup first

### View Configuration Database

```bash
sudo cat /etc/sonic/config_db.json
sudo cat /etc/sonic/config_db.json | jq '.'  # Pretty-print with jq
```

**Purpose**: Dump the current config DB to the terminal for inspection or quick diffing.

**Useful for**: Verifying changes, comparing with backups, debugging configuration issues.

---

## System Information

### Display OS Version

```bash
show version
```

**Purpose**: Display OS version, platform, and build information for the switch.

**Example Output**:

```text
SONiC Software Version: SONiC.202305.01-870c6f71c
Distribution: Debian 11.7
Kernel: 5.10.0-18-2-amd64
Build Date: Wed 31 May 2023 12:00:00 UTC
```

### View Command History

```bash
history
```

**Purpose**: Show previously executed shell commands; useful for auditing what changes were made.

**Pro Tip**: `history | grep <command>` to find previously run commands.

### Monitor CPU and Process Usage

```bash
top
htop  # If available, more user-friendly
```

**Purpose**: View real-time CPU and process usage to check for high-load daemons.

**When to use**: Investigating performance issues, high CPU, or stuck processes.

### Check Telemetry Service

```bash
show services | grep -i telem
sudo systemctl status telemetry
```

**Purpose**: List running services and filter for telemetry to see if streaming telemetry daemons are present.

**When to use**: Verifying observability infrastructure is running.

---

---

## Zero Touch Provisioning (ZTP)

### Disable ZTP

```bash
sudo ztp disable
```

**Purpose**: Disable Zero Touch Provisioning service. ZTP is often enabled by default and attempts to provision the switch from a DHCP server. It should be disabled if you are configuring the switch manually or via Ansible.

**When to use**: On initial boot if ZTP is running and interrupting operations.

### Set Hostname

```bash
sudo hostname <name>

# Example:
sudo hostname Rail-1-S2
```

**Purpose**: Set the system hostname immediately. Note that for persistence this should differ from `config_db.json`, but `sudo hostname` changes the kernel hostname instantly.

---

## Interface Management

### Show Interface Status

```bash
show interfaces status
```

**Purpose**: Summarize all interfaces (admin/oper status, speed, type, alias) to confirm link state.

**Example Output**:

```text
Interface    Lanes    Speed    MTU    Alias             Oper    Admin
-----------  -------  -------  -----  ----------------  ------  -------
Ethernet0    0        400G     9100   Ethernet1/1       up      up
Ethernet4    1        400G     9100   Ethernet1/2       down    up
```

**Look for**: "Zombie links" where Admin=up but Oper=down.

### Show Interface Counters

```bash
show interfaces counters
show interfaces counters errors      # Only error counters
show interfaces counters -a          # All counters including link events
show interfaces counters -c          # Clear on read
```

**Purpose**: Display per-interface packet and byte counters for traffic and error visibility.

### Show Detailed Interface Counters

```bash
show interfaces counters detailed <interface>

# Example:
show interfaces counters detailed Ethernet56
```

**Purpose**: Display extremely detailed packet counters for a specific interface, including size buckets (64, 65-127, etc.), unicast/multicast types, and jabbers/oversize errors.

**Example Output**:

```bash

admin@Rail1-S2:~$ show interfaces counters detailed Ethernet56
Packets Received 64 Octets..................... 0
Packets Received 65-127 Octets................. 305,596,541
Packets Received 128-255 Octets................ 686
Packets Received 256-511 Octets................ 64,359
Packets Received 512-1023 Octets............... 41,761
Packets Received 1024-1518 Octets.............. 33,092
Packets Received 1519-2047 Octets.............. 75,504
Packets Received 2048-4095 Octets.............. 275,932
Packets Received 4096-9216 Octets.............. 15,951,843,487
Packets Received 9217-16383 Octets............. 0

Total Packets Received Without Errors.......... 16,257,931,362
Unicast Packets Received....................... 16,257,839,906
Multicast Packets Received..................... 91,456
Broadcast Packets Received..................... 0

Jabbers Received............................... 0
Fragments Received............................. 0
Undersize Received............................. 0
Overruns Received.............................. N/A

Packets Transmitted 64 Octets.................. 0
Packets Transmitted 65-127 Octets.............. 320,353,613
Packets Transmitted 128-255 Octets............. 744
Packets Transmitted 256-511 Octets............. 57,368
Packets Transmitted 512-1023 Octets............ 34,791
Packets Transmitted 1024-1518 Octets........... 49,632
Packets Transmitted 1519-2047 Octets........... 62,920
Packets Transmitted 2048-4095 Octets........... 264,270
Packets Transmitted 4096-9216 Octets........... 14,127,463,513
Packets Transmitted 9217-16383 Octets.......... 0

Total Packets Transmitted Successfully......... 14,448,286,851
Unicast Packets Transmitted.................... 14,448,195,392
Multicast Packets Transmitted.................. 91,459
Broadcast Packets Transmitted.................. 0
Time Since Counters Last Cleared............... 2024-09-15 09:10:00.194864
```

**When to use**: diagnosing MTU issues (oversize), physical layer noise (jabbers), or traffic distribution (size buckets).

### Show Interface Rates

```bash
show interfaces counters rate
```

**Purpose**: Show per-interface traffic rates (bps/pps) over an interval, useful for load and congestion analysis.

**Example Output**:

```text
IFACE       RX_BPS    RX_PPS    TX_BPS    TX_PPS
Ethernet0   380.2G    31.2M     379.8G    31.1M
```

### Interface Help

```bash
show interfaces ?
```

**Purpose**: Display context-sensitive help for additional `show interfaces` sub-commands.

### Administratively Disable/Enable Interface

```bash
sudo ifconfig Ethernet300 down
sudo ifconfig Ethernet300 up
```

**Purpose**: Bring a physical interface administratively down or up from the Linux side (e.g., for maintenance or experiments).

**Alternative** (from sonic-cli):

```bash
configure terminal
interface Ethernet 300
shutdown            # Disable
no shutdown         # Enable
```

### Show LLDP Neighbors

```bash
show lldp neighbors
show lldp table      # Abbreviated as 'show lldp t'
```

**Purpose**: Display LLDP neighbor information to verify physical topology and peer identities.

**Example Output**:

```text
Interface    NeighborDevice           NeighborPort
-----------  -----------------------  --------------
Ethernet0    spine-01-01              Ethernet1/1
Ethernet4    spine-01-02              Ethernet1/1
```

**When to use**: Validating physical cabling matches design, troubleshooting "which port connects where."

---

## Routing and VRF

### Show IP Routing Table

```bash
show ip route
show ip route <prefix>     # Show routes for specific prefix
```

**Purpose**: Dump the routing table, including connected, static, and BGP-learned routes.

**When to use**:

- Verifying ECMP path count
- Checking route propagation
- Debugging routing issues

**Look for**: Multiple `nexthop via` entries indicating ECMP.

### Show BGP Summary

```bash
show ip bgp summary
```

**Purpose**: Summarize BGP sessions (state, prefixes, uptime) for quick routing-plane health checks.

**Example Output**:

```text
Neighbor        V    AS   MsgRcvd   MsgSent   Up/Down    State/PfxRcd
10.1.1.1        4  65100      1234      1234  00:12:34   123
10.1.1.2        4  65100         0         0  00:00:00   Active
```

**Look for**: State should be numeric (prefix count), not "Active" or "Connect" (down).

### Show VRFs

```bash
show vrf
```

**Purpose**: List VRFs configured on the switch and their status.

**When to use**: Multi-tenant environments or traffic isolation scenarios.

---

## QoS, Buffers, and PFC

### Show QoS Configuration

```bash
show qos
show qos -h          # Help
show qos --help
```

**Purpose**: Display QoS configuration (scheduling, maps, policies) or built-in help for QoS commands.

### Show Buffer Configuration

```bash
show buffer configuration
show buffer profile
show buffer priority-group
```

**Purpose**: Inspect buffer profiles, allocations, and priority-group mappings to understand memory usage per traffic class.

**When to use**:

- Sizing buffers for lossless RDMA
- Troubleshooting buffer exhaustion

### Show Queue Counters

```bash
show queue counters
show queue counters Ethernet56      # Show counters for specific interface
show queue counters | grep UC3      # Filter for UC3 (RoCE queue)
```

**Purpose**: Show per-queue packet counts and drops.

**Example Output**:

```text
admin@Rail1-S2:~$ show queue counters Ethernet56
      Port    TxQ    Counter/pkts    Counter/bytes    Drop/pkts    Drop/bytes    Pkts/s    Bytes/s    Bits/s
----------  -----  --------------  ---------------  -----------  ------------  --------  ---------  --------
Ethernet56    UC0            4120           753400            0             0         0          0         0
Ethernet56    UC1               0                0            0             0         0          0         0
Ethernet56    UC2               0                0            0             0         0          0         0
Ethernet56    UC3     52965146597  219799895633206            0             0         0          0         0
Ethernet56    UC4               0                0            0             0         0          0         0
Ethernet56    UC5               0                0            0             0         0          0         0
Ethernet56    UC6       597627999      45098973378            0             0         0          0         0
Ethernet56    UC7               0                0            2           180         0          0         0
Ethernet56    MC8               0                0            0             0         0          0         0
Ethernet56    MC9               0                0            0             0         0          0         0
Ethernet56   MC10               0                0            0             0         0          0         0
Ethernet56   MC11               0                0            0             0         0          0         0
```

**Critical**: **Drops should be 0** on lossless (UC) queues. Any drops indicate PFC failure or buffer overflow.

### Show Queue Watermarks

```bash
show queue watermark
show queue watermark unicast
```

**Purpose**: Display queue watermark levels to see peak buffer usage and potential congestion.

**When to use**: Understanding maximum queue depth reached during traffic bursts.

### Show Queue Configuration

```bash
show queue
```

**Purpose**: Summarize queues configured on interfaces, mapping to priorities and profiles.

### Show PFC Configuration

```bash
show pfc
show pfc priority
show pfc priority --help
```

**Purpose**: View global PFC settings and which priorities are configured as lossless.

**Example Output**:

```text
Interface    Priority    Status
-----------  ----------  --------
Ethernet0    3           on
Ethernet0    4           on
```

### Show PFC Counters

```bash
show pfc counters
```

**Purpose**: Show PFC frame statistics per interface/priority to detect congestion signaling, deadlocks, or asymmetry.

**Note**: This command does **not** support filtering by interface argument (e.g., `show pfc counters Ethernet0` will fail). Use `grep` to filter:

```bash
show pfc counters | grep Ethernet0
```

**Example Output**:

```text
Interface    Priority    RX Pause    TX Pause
-----------  ----------  ----------  ----------
Ethernet0    3           1234        0
Ethernet0    4           0           5678
```

**Interpretation**:

- **RX Pause > 0**: Downstream congestion (switch receiving backpressure)
- **TX Pause > 0**: Upstream congestion (switch sending backpressure)
- **Both high**: Potential PFC storm or deadlock

### Show Priority Group Mapping

```bash
show qos priority-group
```

**Purpose**: Display mapping between traffic priorities and buffer priority groups.

---

## WRED/ECN Configuration

### Create/Modify WRED Policy

```bash
configure terminal
qos wred-policy ROCE
  green minimum-threshold 256 maximum-threshold 1024 drop-probability 20
  ecn green
  exit
```

**Purpose**: Configure WRED/ECN policy named "ROCE" targeting specific queues.

**Parameters**:

- **minimum-threshold**: Queue depth to start ECN marking (in packets or cells)
- **maximum-threshold**: Queue depth for maximum marking/drop probability
- **drop-probability**: Percentage of packets to mark/drop above max threshold
- **ecn green**: Enable ECN marking instead of dropping

**Example Values** (400G, 10µs RTT):

```bash
qos wred-policy ROCE
  green minimum-threshold 256
  green maximum-threshold 1024
  green drop-probability 20
  ecn green
```

### Apply WRED Policy to Queue

```bash
configure terminal
interface range Ethernet 0-508
  queue 3 wred-policy ROCE
  exit
```

**Purpose**: Bind WRED profile to UC3 (RoCE) queue on interface range.

### View WRED Policy

```bash
show qos wred-policy ROCE
```

**Purpose**: Display configured WRED thresholds and ECN settings.

---

## Priority Flow Control (PFC) Configuration

### Enable PFC on Priorities

```bash
configure terminal
interface range Ethernet 0-508
  priority-flow-control priority 3
  priority-flow-control priority 4
  exit
```

**Purpose**: Enable PFC on priorities 3 and 4 (lossless RoCE traffic) on interface range.

### Configure PFC Watchdog

```bash
configure terminal
interface range Ethernet 0-508
  priority-flow-control watchdog action drop
  priority-flow-control watchdog on detect-time 200 restore-time 400
  exit
```

**Purpose**: Configure PFC watchdog to detect deadlocks and recover.

**Parameters**:

- **action drop**: Drop traffic on deadlock detection (alternative: `alert`)
- **detect-time**: Milliseconds to declare deadlock (e.g., 200ms)
- **restore-time**: Milliseconds to wait before re-enabling PFC (e.g., 400ms)

### Apply QoS Maps

```bash
configure terminal
interface range Ethernet 0-508
  qos-map pfc-priority-queue ROCE
  qos-map pfc-priority-pg ROCE
  exit
```

**Purpose**: Bind PFC priorities to queues and priority-groups using the ROCE map.

### Disable PFC and Watchdog Global

```bash
sonic-cli -c "configure terminal" \
  -c "interface range Ethernet 0-588" \
  -c "no qos-map pfc-priority-pg" \
  -c "no priority-flow-control priority" \
  -c "no priority-flow-control watchdog action" \
  -c "no priority-flow-control watchdog on-detect-time" \
  -c "no priority-flow-control watchdog restore-time" \
  -c "end" \
  -c "write memory"
```

**Purpose**: Programmatically disable all PFC and PFC Watchdog features on all interfaces in a single command line. This is useful for quickly ensuring a "clean slate" or reverting to Lossy mode across the entire switch without entering interactive mode.

### Remove PFC Configuration

```bash
configure terminal
interface range Ethernet 0-508
  no priority-flow-control priority 3
  no qos-map pfc-priority-queue
  exit
```

**Purpose**: Remove PFC settings from interfaces.

---

## ARS Adaptive Routing

### Show ARS Configuration

```bash
show ars
```

**Purpose**: Show Adaptive Routing (ARS) configuration and status, including which objects and modes are active.

**Example Output**:

```text
ARS Status: Enabled
ARS Mode: flowlet-quality
Flowlet Timeout: 512 µs
```

### Configure ARS Object

```bash
configure terminal
ars object default
  mode flowlet-quality
  exit
```

**Purpose**: Configure the default ARS object with routing behavior.

**ARS Modes**:

| Mode                | Description                      | Use Case                                     |
| ------------------- | -------------------------------- | -------------------------------------------- |
| **fixed**           | Static ECMP hashing              | Default, predictable                         |
| **packet-random**   | Per-packet random spray          | Maximum entropy, causes reordering           |
| **packet-quality**  | Per-packet based on link quality | Better than random, still reorders           |
| **flowlet-quality** | Flow-aware with quality metrics  | **Recommended for RoCE** (avoids reordering) |

### Configure ARS Route-Map

```bash
configure terminal
route-map ars-map permit 10
  set ars-object default
  exit
```

**Purpose**: Create route-map to attach ARS object to traffic flows.

### Bind ARS to Interfaces

```bash
configure terminal
interface range Ethernet 0-508
  ars bind default
  exit
```

**Purpose**: Bind the default ARS object to interface range so traffic uses adaptive routing.

**Best Practice**: Only bind ARS on **inter-switch links** (leaf↔spine), **NOT** on host-facing ports.

### Remove ARS Configuration

```bash
configure terminal
route-map ars-map permit 10
  no set ars-object
  exit
```

---

## Monitoring and Diagnostics

### Clear Counters

#### Clear Interface Counters

```bash
sonic-clear counters
```

**Purpose**: Clear generic interface counters on all ports.

#### Clear Queue Counters

```bash
sonic-clear queuecounters
```

**Purpose**: Reset all queue counters to zero.

#### Clear PFC Counters

```bash
sonic-clear pfccounters
```

**Purpose**: Clear PFC counters across interfaces and priorities.

#### Clear QoS Counters

```bash
sonic-clear qos counters
```

**Purpose**: Reset QoS-related counters (e.g., WRED drops).

**When to use**: Before test runs to get clean baseline measurements.

### Real-Time Monitoring with Watch

```bash
watch '<command>'
watch -n 1 'show pfc counters'              # Update every 1 second
watch 'show queue counters | grep UC3'      # Monitor UC3 queue
watch 'show interfaces counters rate | grep Ethernet0'
```

**Purpose**: Re-run a show command periodically for real-time monitoring during experiments.

**Default interval**: 2 seconds
**Custom interval**: `-n <seconds>`

**Examples**:

```bash
# Monitor PFC activity in real-time
watch -n 1 'show pfc counters | grep -v "^Interface"'

# Monitor queue drops on UC3
watch 'show queue counters | grep UC3'

# Monitor interface rates for specific ports
watch 'show interfaces counters rate | grep -E "Ethernet(0|4|8|12)"'
```

### Filtered Monitoring

```bash
show interfaces counters rate | grep -E "Ethernet(0|4|8)"
show queue counters | grep UC3
show pfc counters | awk '$3 > 0 || $4 > 0'    # Show only interfaces with PFC activity
```

**Purpose**: Filter output to specific interfaces, queues, or conditions for focused analysis.

---

## Show ECN Statistics

```bash
show ecn
show ecn -h
show ecn ?
```

**Purpose**: Display ECN configuration and counters, or get help for ECN-related commands.

**When to use**: Verifying ECN marking rates under congestion, validating DCQCN tuning.

---

## Platform and IPMI

### Show IPMI LAN Configuration

```bash
ipmitool lan print
ipmitool lan print 1
sudo ipmitool lan print
```

**Purpose**: Query BMC/IPMI LAN configuration such as IP, gateway, and MAC from the switch platform.

**Example Output**:

```text
IP Address              : 10.255.255.10
Subnet Mask             : 255.255.255.0
Default Gateway IP      : 10.255.255.1
MAC Address             : aa:bb:cc:dd:ee:ff
```

**When to use**: Out-of-band management troubleshooting, verifying IPMI network settings.

---

## Quick Reference: Common Workflows

### Workflow 1: Baseline Traffic Measurement

```bash
# Clear all counters
sonic-clear counters
sonic-clear queuecounters
sonic-clear pfccounters

# Wait for traffic...
sleep 60

# Collect measurements
show interfaces counters rate
show queue counters | grep UC3
show pfc counters
```

### Workflow 2: Validate Lossless RoCE Configuration

```bash
# Check PFC is enabled on priority 3 & 4
show pfc priority

# Verify WRED policy
show qos wred-policy ROCE

# Check ARS mode
show ars

# Verify no queue drops
show queue counters | grep UC

# Check for PFC activity (should be minimal)
show pfc counters
```

### Workflow 3: Backup and Edit Config DB

```bash
# Backup current config
sudo cp /etc/sonic/config_db.json /etc/sonic/config_db.json.backup

# Edit config
sudo vi /etc/sonic/config_db.json

# Validate JSON syntax (optional, if jq available)
sudo cat /etc/sonic/config_db.json | jq '.' > /dev/null

# Reload configuration
sudo config reload -y

# Verify changes
show qos wred-policy ROCE
show pfc priority
```

### Workflow 4: Troubleshoot High PFC Activity

```bash
# Identify interfaces with PFC storms
show pfc counters | awk 'NR==1 || $3 > 1000 || $4 > 1000'

# Check queue occupancy
show queue watermark unicast

# Look for errors on interfaces
show interfaces counters errors

# Check buffer configuration
show buffer priority-group
show buffer profile
```

### Workflow 5: Monitor Test Run in Real-Time

```bash
# Terminal 1: Monitor PFC
watch -n 1 'show pfc counters | grep -v "^Interface"'

# Terminal 2: Monitor UC3 queue
watch 'show queue counters | grep UC3'

# Terminal 3: Monitor interface rates
watch 'show interfaces counters rate | grep -E "Ethernet(0|4|8)"'

# After test: Check for any drops or errors
show queue counters | grep UC
show pfc counters
show interfaces counters errors
```

---

## Best Practices

### Configuration Management

1. **Always backup** before editing `config_db.json`
2. **Use `sonic-cli` for standard changes** instead of manual JSON editing
3. **Test in staging** before applying to production
4. **Save configs** with `write memory` after successful changes
5. **Version control** configs in Git with timestamps

### Monitoring

1. **Clear counters** before baseline measurements
2. **Use `watch`** for real-time monitoring during tests
3. **Set up telemetry** for continuous observability
4. **Define SLOs** for PFC, drops, and errors
5. **Automate validation** with scripts or Ansible

### QoS and PFC

1. **Enable PFC only on needed priorities** (e.g., 3 & 4), not all 8
2. **Configure PFC watchdog** to prevent deadlocks
3. **Size buffers analytically** based on RTT × Bandwidth
4. **Derive WRED thresholds** from BDP calculations
5. **Apply settings consistently** across leaf/spine/superspine

### Adaptive Routing and Switching (ARS)

1. **Use `flowlet-quality`** for RoCE fabrics
2. **Bind ARS only to inter-switch links**, not host ports
3. **Test before production** to validate no packet reordering
4. **Monitor convergence** time under link failures

### Troubleshooting

1. **Start with physical layer** (links, transceivers)
2. **Verify routing next** (BGP, ECMP paths)
3. **Check for congestion** (PFC, queue drops)
4. **Validate config consistency** across fabric tiers
5. **Use detailed logs** when counters don't explain issues

---

## Command Cheat Sheet

### Quick Diagnostics

```bash
# Health check
show version
show interfaces status
show ip bgp summary
show pfc counters
show queue counters

# Clear baselines
sonic-clear counters
sonic-clear queuecounters
sonic-clear pfccounters

# Real-time monitoring
watch 'show pfc counters'
watch 'show queue counters | grep UC3'
```

### Configuration Snippets

#### Enable Lossless RoCE on All Ports

```bash
configure terminal
interface range Ethernet 0-508
  priority-flow-control priority 3
  priority-flow-control priority 4
  priority-flow-control watchdog action drop
  priority-flow-control watchdog on detect-time 200 restore-time 400
  qos-map pfc-priority-queue ROCE
  queue 3 wred-policy ROCE
  exit
write memory
```

#### Configure ARS Flowlet-Quality

```bash
configure terminal
ars object default
  mode flowlet-quality
  exit
route-map ars-map permit 10
  set ars-object default
  exit
interface range Ethernet 0-508
  ars bind default
  exit
write memory
```

---

## Further Reading

- **SONiC Documentation**: https://github.com/sonic-net/SONiC/wiki
- **FRR Routing Suite**: https://docs.frrouting.org/
- **RoCEv2 Lossless Design**: RDMA Consortium Best Practices
- **PFC Deep Dive**: IEEE 802.1Qbb Priority-based Flow Control
- **ECN/DCQCN**: RFC 3168 (ECN), RFC 8257 (Data Center TCP)

---

**Document Version**: 1.0
**Last Updated**: 2025-12-27
**Maintained By**: Network Engineering Team
