# Cisco IOS Command Reference Guide

**VALIDATED FOR IOS/IOS-XE 17.18 (February 2026)**
A comprehensive reference for commonly used Cisco IOS commands, organized by functional area with practical usage examples, operational context, **purpose**, and **pro tips**.

***

## Table of Contents

1. [Session and Privilege Management](#session-and-privilege-management)
2. [Configuration Lifecycle](#configuration-lifecycle)
3. [File Operations](#file-operations)
4. [System Information](#system-information)
5. [Interface Management](#interface-management)
6. [Interface Counters](#interface-counters)
7. [Port Temperature](#port-temperature)
8. [Buffer Statistics](#buffer-statistics)
9. [LLDP Neighbors](#lldp-neighbors)
10. [VLAN and Trunking](#vlan-and-trunking)
11. [Routing](#routing)
12. [BGP](#bgp)
13. [VRF](#vrf)
14. [QoS](#qos)
15. [Monitoring and Diagnostics](#monitoring-and-diagnostics)
16. [Quick Workflows](#quick-workflows)

***

## Session and Privilege Management

### Enter Privileged EXEC Mode

```bash
enable
```

**Purpose**: Escalate from User EXEC mode (`Router>`) to Privileged EXEC mode (`Router#`) to access configuration commands and detailed show commands.

**When to use**: Before making configuration changes, viewing running-config, or accessing privileged diagnostics.

**Pro Tip**: Use `enable secret` (not `enable password`) for MD5-encrypted enable passwords.

### Enter Global Configuration Mode

```bash
configure terminal
# or
conf t
```

**Purpose**: Enter global configuration mode (`Router(config)#`) to make system-wide configuration changes.

**When to use**: Before configuring interfaces, VLANs, routing protocols, or global parameters.

**Pro Tip**: `conf t` saves 7 keystrokes and is universally recognized.

### Exit Current Mode

```bash
exit
```

**Purpose**: Return one level up in the command hierarchy (config-if → global → privileged → user EXEC).

**Pro Tip**: **`end` or `Ctrl+Z` jumps directly to privileged EXEC from ANY config mode** - fastest navigation method.

### Save Configuration

```bash
write memory
# or
wr
copy running-config startup-config
```

**Purpose**: Persist running-config to NVRAM startup-config to survive reboots.

**When to use**: After completing configuration changes you want to make permanent.

**Pro Tip**: **`wr` is 75% shorter** and works on IOS/NX-OS/Juniper.

***

## Configuration Lifecycle

### Show Running Configuration

```bash
show running-config
# or
sh run
```

**Purpose**: Display the currently active device configuration loaded in RAM.

**Useful for**: Verifying recent changes, configuration audits, troubleshooting.

**Pro Tip**: `sh run | include interface` filters to interface configs only.

### Show Startup Configuration

```bash
show startup-config
# or
sh start
```

**Purpose**: Display the saved configuration in NVRAM loaded during boot.

**When to use**: Compare against running-config to identify unsaved changes.

**Pro Tip**: `sh run | diff sh start` (IOS-XE 17+) shows configuration differences.

### Reload Device

```bash
reload
```

**Purpose**: Reboot the device and reload startup-config from NVRAM.

**When to use**:

- After major IOS upgrades
- When services become unresponsive
- To apply startup-config changes

**Warning**: **Unsaved running-config changes are LOST**.

**Pro Tip**: `reload in 5` schedules reboot with 5-minute warning (cancel with `reload cancel`).

### Erase Startup Configuration

```bash
write erase
reload
```

**Purpose**: Perform factory reset by clearing NVRAM startup-config.

**Warning**: Interactive confirmation required; device returns to initial setup wizard.

**Pro Tip**: Always backup first: `copy running-config tftp:`.

***

## File Operations

### List Flash Contents

```bash
dir flash:
show flash:
```

**Purpose**: Inventory flash filesystem contents (IOS images, configs) with sizes/timestamps.

**Example Output**:

```text
Directory of flash:/
    1  -rw-  33554432  Feb 01 2026 00:00:00  cat9k_iosxe.17.18.01.SPA.bin
```

**Pro Tip**: `dir bootflash:` for IOS-XE platforms.

### Backup Running Config

```bash
copy running-config tftp:
```

**Purpose**: Archive configuration to external TFTP server for backup/DR.

**Example**:

```text
Address or name of remote host []? 192.168.1.100
Destination filename [router-confg]? Switch1-20260206.cfg
```

**Pro Tip**: Use `copy run ftp://user:pass@server/` for authenticated transfers.

### Restore from TFTP

```bash
copy tftp: running-config
```

**Purpose**: Load backup configuration into active running-config.

**Pro Tip**: Test restores in lab first - syntax differences break configs.

***

## System Information

### Display IOS Version

```bash
show version
```

**Purpose**: Complete system inventory: software version, hardware, uptime, memory, licensing, feature set.

**Example Output**:

```text
Cisco IOS XE Software, Catalyst 9300 Software (CAT9K_IOSXE), Version 17.18.01
cisco C9300-48UXM-A (X86_64_LINUX_IOSD-UNIVERSALK9-M),  Architecture: 64-bit
```

**Pro Tip**: `sh ver | include IOS|image` extracts version/filename only.

### Monitor CPU Usage

```bash
show processes cpu sorted
show processes cpu history
```

**Purpose**: Real-time CPU utilization by process; 60-sec/72-hour utilization graphs.

**Pro Tip**: `sh proc cpu | exc 0.00%` shows only active processes.

### Check Memory Usage

```bash
show processes memory sorted
```

**Purpose**: Identify memory leaks or high consumers by process.

**Pro Tip**: Watch for `IP Input` >20% (packet processing bottleneck).

***

## Interface Management

### Show Interface Status

```bash
show ip interface brief
```

**Purpose**: Executive summary of ALL interfaces: IP address, admin/oper status, config method.

**Example Output**:

```text
Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet1/0/1   10.1.1.2       YES manual up                    up
GigabitEthernet1/0/2   unassigned     YES unset  administratively down down
```

**Look for**: **Admin UP/Oper DOWN = physical/cabling issues**.

**Pro Tip**: `sh ip int brie | exc down` shows only UP interfaces.

### Admin Up/Down Interface

```bash
configure terminal
interface GigabitEthernet1/0/1
shutdown          # Admin down (red)
no shutdown       # Admin up (green)
```

**Purpose**: Administratively disable/enable interface for maintenance.

**Pro Tip**: `int range Gi1/0/1 - 48, shut` bulk operations.

***

## Interface Counters

### Show All Interface Packet Counters

```bash
show interfaces counters
```

**Purpose**: Total In/Out octets, unicast/multicast/broadcast packets **per port**.

**Example Output**:

```text
Port      InOctets   OutOctets  InUcastPkts  OutUcastPkts
Gi1/0/1   24.5G      15.2G      25M          16M
Gi1/0/24  856M       1.2G       892K         1.1M
```

**Pro Tip**: **3850/9300 ONLY** - 2960 uses `show interfaces`.

### Show Interface Error Counters (All Ports)

```bash
show interfaces counters errors
```

**Purpose**: Layer 1/2 errors: CRC, alignment, giants, runts, FCS **per port**.

**Example Output**:

```text
Port        Align-Err  FCS-Err  Xmit-Err  Rcv-Err  UnderSize  Oversize
Gi1/0/1     0         0        0         0        0          0
Gi1/0/24    0         15       0         0        0          2
```

**Critical**: **ANY non-zero = physical layer problems** (cable, SFP, optics).

**Pro Tip**: `sh int coun err | exc 0` shows only problematic ports.

### Clear Interface Counters

```bash
clear counters [GigabitEthernet1/0/1]
clear counters [all]
```

**Purpose**: Reset ALL counters to zero for clean baseline measurements.

**When to use**: Before traffic generation tests or performance analysis.

**Pro Tip**: Always clear before/after tests for accurate delta calculations.

***

## Port Temperature

### Show Transceiver Temperature (Per Port)

```bash
show interfaces transceiver
show interfaces transceiver detail
```

**Purpose**: Monitor SFP/QSFP temperature, voltage, Tx/Rx optical power **per port**.

**Example Output**:

```text
Interface  Temp(°C)  Voltage(V)  Tx Power(dBm)  Rx Power(dBm)  Status
Gi1/0/1    42.5      3.31        -2.1          -3.4           Normal
Gi1/0/24   72.8      3.29        -1.8          -14.2          Low Signal!
```

**Critical Thresholds**:

- **Temp**: >70°C = thermal warning
- **Rx Power**: <-12dBm = weak signal

**Pro Tip**: `sh int trans | inc High|Low|°C` alerts only.

### Show Chassis Temperature

```bash
show environment all
show environment temperature
```

**Purpose**: System-wide temperatures: CPU, inlet/outlet, power supplies, modules.

**Example Output**:

```text
System Temperatures:
  Inlet:  32°C (Normal)    Exhaust: 45°C (Normal)
  CPU:    52°C (Normal)
```

**Pro Tip**: Available on ALL Catalyst platforms.

***

## Buffer Statistics

### Show ASIC Buffer Drops

```bash
show platform port-asic stats drop
show platform hardware qos queue stats all
```

**Purpose**: Hardware-level buffer exhaustion, queue drops **per port/queue** (3850/9300+).

**Example Output**:

```text
Port          Queue  Enqueued   Dropped
Gi1/0/1       0      1.2G       0
Gi1/0/1       3      856M       **124** ← BUFFER EXHAUSTION!
```

**Critical**: **Drops > 0 = congestion or insufficient QoS buffers**.

**Pro Tip**: **3850/9300 ONLY** - 2960 lacks ASIC visibility.

### Show QoS Policy Buffer Drops

```bash
show policy-map interface GigabitEthernet1/0/1
```

**Purpose**: Class-based queue drops and buffer utilization.

**Pro Tip**: `| include drops` shows only drop statistics.

***

## LLDP Neighbors

### Enable LLDP Globally

```bash
configure terminal
lldp run
```

**Purpose**: Enable multi-vendor Link Layer Discovery Protocol advertisements.

**Note**: **Disabled by default** on Cisco IOS.

### Show LLDP Neighbors

```bash
show lldp neighbors
```

**Purpose**: Discover directly-connected LLDP-enabled devices (SONiC, Arista, Juniper).

**Example Output**:

```text
Device ID          Local Intf     Hold-time  Capability  Port ID
SONiC-Switch-01    Gi1/0/24       120        B R         Ethernet0
Arista-7050        Gi1/0/48       180        B R         Ethernet4
```

**Pro Tip**: `sh lldp neigh det` shows system description/version.

***

## VLAN and Trunking

### Show VLAN Database

```bash
show vlan brief
```

**Purpose**: Complete VLAN inventory: ID, name, status, assigned ports.

**Example Output**:

```text
VLAN Name               Status    Ports
---- -------------------- --------- -------------------------------
1    default            active    Gi1/0/1
100  RoCE_Storage       active    Gi1/0/10
200  Management         active
```

### Create VLAN

```bash
configure terminal
vlan 100
 name RoCE_Storage
 exit
```

**Purpose**: Create VLAN with descriptive name.

**Pro Tip**: VLAN 1000+ recommended for non-default VLANs.

### Configure Access Port

```bash
interface GigabitEthernet1/0/10
 switchport mode access
 switchport access vlan 100
```

**Purpose**: Assign single VLAN to access port.

### Configure Trunk Port

```bash
interface GigabitEthernet1/0/24
 switchport mode trunk
 switchport trunk allowed vlan 10,100,200
 switchport trunk native vlan 999
```

**Purpose**: Carry multiple VLANs between switches.

**Pro Tip**: **Always set `native vlan` ≠ VLAN 1** for security.

***

## Routing

### Show IP Routing Table

```bash
show ip route
show ip route 10.0.0.0
```

**Purpose**: Active routes with next-hops, metrics, protocol origin.

**Legend**:

- `C` = Connected
- `S` = Static
- `O` = OSPF
- `B` = BGP
- Multiple equal-cost paths = **ECMP**

**Pro Tip**: `sh ip route sum` shows route protocol summary.

### Enable IP Routing

```bash
configure terminal
ip routing
```

**Purpose**: Enable Layer 3 routing capability (L3 switches).

### Static Route

```bash
ip route 10.2.0.0 255.255.0.0 10.1.1.1
```

**Purpose**: Manual route entry overriding dynamic protocols.

***

## BGP

### Show BGP Summary

```bash
show ip bgp summary
```

**Purpose**: BGP neighbor session status, prefix counts, uptime, message statistics.

**Example Output**:

```text
Neighbor        V    AS   MsgRcvd  MsgSent  Up/Down   State/PfxRcd
10.1.1.1        4  65101 2345     2345     01:23:45  **456**
10.1.1.2        4  65101 0        0        00:00:12  **Active** ← DOWN!
```

**Critical**: **State = numeric prefixes** (not "Idle/Active/Connect").

**Pro Tip**: `sh ip bgp sum | exc Idle|Active` shows healthy neighbors only.

***

## VRF

### Show VRF Summary

```bash
show ip vrf
```

**Purpose**: List configured VRFs and interface bindings.

### Create VRF

```bash
configure terminal
ip vrf Customer-A
 rd 100:1
 route-target export 100:1
 route-target import 100:1
```

**Purpose**: Virtual Routing and Forwarding for traffic isolation.

***

## QoS

### Show Applied QoS Policy

```bash
show policy-map interface GigabitEthernet1/0/1
```

**Purpose**: Verify QoS classification, drops, queue depths **per class**.

**Pro Tip**: `| include drops|queue` focuses on congestion statistics.

***

## Monitoring and Diagnostics

### Ping Test

```bash
ping 10.1.1.1
ping 10.1.1.1 source GigabitEthernet1/0/1
```

**Purpose**: Verify IP connectivity and routing.

**Pro Tip**: `ping | inc !!!!!` shows success markers only.

### Show MAC Address Table

```bash
show mac address-table
```

**Purpose**: Layer 2 forwarding database (MAC → port mappings).

### Show ARP Table

```bash
show arp
```

**Purpose**: IP → MAC address resolution cache.

### Terminal Monitor

```bash
terminal monitor
terminal no monitor
```

**Purpose**: Enable/disable live syslog messages to current session.

**Pro Tip**: Essential for real-time troubleshooting.

***

## Quick Workflows

### Workflow 1: Complete Interface Baseline (90 seconds)

```bash
clear counters
show ip interface brief
show interfaces counters errors | exclude 0
show interfaces counters
show interfaces transceiver | include °C
```

### Workflow 2: Thermal + Buffer Health Check

```bash
show interfaces transceiver | include High|°C|Low
show environment temperature
show platform port-asic stats drop | exclude 0
```

### Workflow 3: RoCE Lossless Validation

```bash
clear counters
show interfaces counters errors
show policy-map interface | include drops
show platform hardware qos queue stats | include drops|queue
```

### Workflow 4: Fabric Health (SONiC → IOS)

```bash
show ip interface brief
show lldp neighbors
show interfaces counters errors | exclude 0
show ip bgp summary
show vlan brief
```

***

## Command Cheat Sheet

### Universal 30-Second Health Check

```bash
sh ip int brief
sh int counters errors | exc 0
sh lldp neigh
sh ip bgp sum
```

### Emergency Recovery Sequence

```bash
wr erase
reload
enable
conf t
hostname Emergency-Switch
int range Gi1/0/1 - 48, no shut
wr
```
