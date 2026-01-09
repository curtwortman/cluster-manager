#!/usr/bin/env python3
"""
Fabric Discovery Aggregator
Core engine for collecting, normalizing, and aggregating fabric topology data
from multi-tier SONiC switches and Linux hosts. Generates the 'fabric_topology.json'
source of truth and executive markdown/CSV reports.
"""

import json
import argparse
import sys
import os
import csv
from collections import defaultdict, Counter
from datetime import datetime

import re
from itertools import groupby
from operator import itemgetter
import yaml
from fabric_dashboard import generate_enhanced_dashboard

# ==============================================================================
# 1. Data Loading & Normalization
# ==============================================================================

def load_data(input_file):
    with open(input_file, 'r') as f:
        return json.load(f)

def extract_port_num(pname):
    """Extract integer port number from string like 'Ethernet1/1' or 'Eth4'."""
    m = re.search(r'(\d+)', pname)
    return int(m.group(1)) if m else 0

def get_safe_value(data, key):
    """Safely extract value from data which might be a dict with 'value' key or a direct value."""
    val = data.get(key)
    if isinstance(val, dict):
        return val.get('value')
    return val

def parse_scaleout_ip(ip, pattern=None):
    """
    Parse ScaleOut IP address into components using path pattern or standard heuristics.
    pattern: e.g. "172.<RailSubnet>.<LeafGroup>.<HostID>"
    """
    if not ip or ip == 'N/A': return None
    try:
        clean_ip = ip.split('/')[0]
        parts = clean_ip.split('.')
        if len(parts) != 4: return None

        tier = None
        group = None
        host = None

        # Strategy 1: Use Pattern if provided
        if pattern:
            pat_parts = pattern.split('.')
            if len(pat_parts) == 4:
                # Extract Rail/Tier
                if '<RailSubnet>' in pat_parts:
                    idx = pat_parts.index('<RailSubnet>')
                    tier = int(parts[idx])
                elif pat_parts[1].isdigit(): # Fallback to Octet 2 constant
                    tier = int(parts[1])

                # Extract LeafGroup
                if '<LeafGroup>' in pat_parts:
                    idx = pat_parts.index('<LeafGroup>')
                    group = int(parts[idx])
                elif pat_parts[2].isdigit(): # Fallback to Octet 3 constant
                    group = int(parts[2])

                # Extract Host
                if '<HostID>' in pat_parts:
                    idx = pat_parts.index('<HostID>')
                    host = int(parts[idx])
                elif pat_parts[3].isdigit():
                    host = int(parts[3])

        # Strategy 2: Heuristic Fallback (Standard 172.Rail.Leaf.Host)
        if tier is None and parts[0] == '172': tier = int(parts[1])
        if group is None and parts[0] == '172': group = int(parts[2])
        if host is None and parts[3].isdigit(): host = int(parts[3])

        # Strategy 3: Heuristic for non-172 (assume A.Rail.Leaf.Host)
        if tier is None and len(parts) == 4: tier = int(parts[1])
        if group is None and len(parts) == 4: group = int(parts[2])

        return {
            'tier': tier,
            'group': group,
            'host': host,
            'raw': clean_ip
        }
    except Exception:
        return None

def format_port_for_csv(node, raw_port, role):
    """Format port for CSV export: (PortID, PortName)."""
    # Host logic: Port=Name, PortName=""
    if 'Host' in role:
        return raw_port, ""

    # Switch logic: Port=ID, PortName=Name
    # Infer ID from EthernetX -> (X // 8) + 1, assuming breaking out 8x ports?
    # Or just standard Ethernet mapping.
    # Current Logic seems to imply breakout or specific mapping (val // 8) + 1
    match = re.search(r'Ethernet(\d+)', raw_port, re.IGNORECASE)
    if match:
        val = int(match.group(1))
        # Preserving original logic: pid = (val // 8) + 1
        # This seems specific to a certain platform (e.g. 8 lanes per cage?)
        pid = (val // 8) + 1
        return str(pid), raw_port

    # Fallback for unknown switch port formats
    return raw_port, raw_port

# ==============================================================================
# 2. Topology Construction
# ==============================================================================

class FabricModel:
    def __init__(self):
        self.devices = {}
        self.links = []
        self._link_map = {} # optimization for O(1) lookup
        self.issues = []
        self.tiers = defaultdict(list)
        self.rail_mapping = defaultdict(dict)
        self.port_errors = []

    def add_device(self, hostname, role, mgmt_ip, metadata=None):
        if hostname not in self.devices:
            self.devices[hostname] = {
                'id': hostname,
                'role': role,
                'mgmt_ip': mgmt_ip,
                'metadata': metadata or {}
            }
            self.tiers[role].append(hostname)

    @staticmethod
    def normalize_port(name):
        """Normalize port names to standard format."""
        if not name: return name
        # Normalize Eth/ethernet/ET to Ethernet
        match = re.match(r'^(?:Eth|Ethernet|et)(\d+.*)', name, re.IGNORECASE)
        if match:
             return f"Ethernet{match.group(1)}"
        return name

    def add_link(self, src, src_port, dst, dst_port, speed=0, status='up', **kwargs):
        src_port = self.normalize_port(src_port)
        dst_port = self.normalize_port(dst_port)

        n1, p1 = (src, src_port)
        n2, p2 = (dst, dst_port)

        if n1 > n2:
            n1, n2 = n2, n1
            p1, p2 = p2, p1

        link_id = f"{n1}:{p1}<->{n2}:{p2}"

        # Optimization: O(1) lookup
        if link_id in self._link_map:
            l = self._link_map[link_id]
            # Merge details if provided
            if 'details' in kwargs:
                if 'details' not in l:
                    l['details'] = {}
                l['details'].update(kwargs['details'])

            # Prioritize 'host-link' type if discovered from host side
            if kwargs.get('type') == 'host-link':
                l['type'] = 'host-link'
            return

        link_data = {
            'id': link_id,
            'source': src, 'source_port': src_port,
            'target': dst, 'target_port': dst_port,
            'speed': speed,
            'status': status
        }
        link_data.update(kwargs)
        self.links.append(link_data)
        self._link_map[link_id] = link_data

# ==============================================================================
# 6. CSV Exports
# ==============================================================================

def generate_p2p_csv(model, output_dir):
    """Generate Point-to-Point connections CSV."""
    p2p_path = os.path.join(output_dir, "exports/connections.csv")
    os.makedirs(os.path.join(output_dir, "exports"), exist_ok=True)

    with open(p2p_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['a_node', 'a_port', 'a_portname', 'a_type',
                         'z_node', 'z_port', 'z_portname', 'z_type'])

        # Sort links by source for consistency
        links = sorted(model.links, key=lambda l: (l['source'], l['source_port']))

        # Track written links to avoid duplication if links are bidirectional in model
        # (FabricModel deduplicates, but let's be safe regarding direction)
        written = set()

        for l in links:
            n1, p1 = l['source'], l['source_port']
            n2, p2 = l['target'], l['target_port']

            # Determine A (Alpha) and Z (Omega) based on string order
            # This generally puts Switches (Rail...) before Hosts (server...)
            # And Leaf (Rail...L...) before Spine (Rail...S...)
            if n1 < n2:
                a_node, a_port_raw, z_node, z_port_raw = n1, p1, n2, p2
            else:
                a_node, a_port_raw, z_node, z_port_raw = n2, p2, n1, p1

            # Key to ensure uniqueness
            link_key = tuple(sorted([(a_node, a_port_raw), (z_node, z_port_raw)]))
            if link_key in written:
                continue
            written.add(link_key)

            # Get roles
            a_role = model.devices.get(a_node, {}).get('role', 'Unknown').capitalize()
            z_role = model.devices.get(z_node, {}).get('role', 'Unknown').capitalize()

            a_pid, a_pname = format_port_for_csv(a_node, a_port_raw, a_role)
            z_pid, z_pname = format_port_for_csv(z_node, z_port_raw, z_role)

            writer.writerow([a_node, a_pid, a_pname, a_role, z_node, z_pid, z_pname, z_role])


# ==============================================================================
# 3. Analysis Logic
# ==============================================================================

def analyze_fabric(hostvars):
    model = FabricModel()

    for hostname, vars in hostvars.items():
        # Normalize hostname
        hostname = hostname.split('.')[0]
        group_names = vars.get('group_names', [])
        mgmt_ip = vars.get('ansible_host', vars.get('ansible_ssh_host', ''))

        # Phase 1: Ingest Hosts
        if 'ubuntu_servers' in group_names:
            # Extract custom network facts if available
            scaleout_net = vars.get('ansible_local', {}).get('scaleout_net', {})
            bonding_info = scaleout_net.get('bonding', {})
            pause_params = scaleout_net.get('pause_params', {})

            model.add_device(hostname, 'host', mgmt_ip, metadata={
                'bonding': bonding_info,
                'pause_params': pause_params
            })

            lldp = vars.get('lldp_info', {})
            interfaces = lldp.get('lldp', {}).get('interface', [])
            if isinstance(interfaces, dict): interfaces = [interfaces]

            # Extract custom network facts if available
            scaleout_net = vars.get('ansible_local', {}).get('scaleout_net', {})
            net_interfaces = scaleout_net.get('interfaces', [])

            # Helper to find metrics for an interface
            def get_iface_metrics(if_name):
                # Basic info from sysfs scan
                net_info = next((i for i in net_interfaces if i.get('iface') == if_name), None)
                identity = {}
                stats = {}

                if net_info:
                    bdf = net_info.get('pci', '').lower() # e.g. 0000:41:00.0

                    identity.update({
                        'Hostname': hostname,
                        'Interface': if_name,
                        'BDF': bdf,
                        'MAC Address': net_info.get('mac', 'N/A'),
                        'RDMA Dev': net_info.get('rdma_dev', 'N/A'),
                        'IP Address': net_info.get('ip', 'N/A'),
                        'Status': 'Active',
                        'NUMA Node': net_info.get('numa_node', 'N/A'),
                        'PCIe Link': net_info.get('pcie_link', 'N/A')
                    })

                    # 2. Find Port UUID via properties matching (mirrors net_summary.py)
                    # nicctl output structure: {'nic': [{'id': 'uuid', 'port': [{'status': {'mac_address': '...', ...}}]}]}
                    port_data = scaleout_net.get('port', {})
                    matched_uuid = None
                    matched_status = {}

                    target_mac = net_info.get('mac', '').strip().lower()

                    for nic in port_data.get('nic', []):
                        pid = nic.get('id')
                        # Check ports inside this nic
                        for p in nic.get('port', []):
                            status = p.get('status', {})
                            pmac = status.get('mac_address', '').strip().lower()

                            if pmac and pmac == target_mac:
                                matched_uuid = pid
                                matched_status = status
                                break
                        if matched_uuid:
                            break

                    if matched_uuid:
                        identity['Port UUID'] = matched_uuid
                        identity['Link'] = matched_status.get('operational_status', 'Unknown')
                        identity['Speed'] = matched_status.get('port_speed', 'N/A')

                        # 3. Stats - Structure: {'nic': [{'id': 'uuid', 'port': [{'statistics': {...}}]}]}
                        stats_data = scaleout_net.get('port_stats', {})
                        matched_stats = {}

                        for nic in stats_data.get('nic', []):
                            if nic.get('id') == matched_uuid:
                                if nic.get('port'):
                                    matched_stats = nic['port'][0].get('statistics', {})
                                break

                        if matched_stats:
                             stats['FEC Uncorr'] = matched_stats.get('rsfec_uncorrectable_word', '0')
                             stats['TxBad'] = matched_stats.get('frames_tx_bad', '0')
                             stats['RxBad'] = matched_stats.get('frames_rx_bad_all', '0')
                             stats['TxPause'] = matched_stats.get('frames_tx_pause', '0')
                             stats['RxPause'] = matched_stats.get('frames_rx_pause', '0')
                        else:
                             stats['Note'] = "Stats not found for UUID"
                    else:
                        identity['Port UUID'] = 'Not Found (Non-Pollara?)'

                return identity, stats

            host_ifaces = []

            for item in interfaces:
                for ifname, data in item.items():
                    host_ifaces.append(ifname)
                    chassis = data.get('chassis', {})
                    if isinstance(chassis, list): chassis = chassis[0]

                    # Extract details
                    details = {}
                    chassis_details = {}
                    if isinstance(chassis, dict):
                        for k, v in chassis.items():
                            if isinstance(v, (str, int, float)):
                                chassis_details[k] = v
                            elif isinstance(v, dict):
                                for vk, vv in v.items():
                                    chassis_details[f"{k} {vk}"] = str(vv)

                    if chassis_details:
                        details['Chassis Details'] = chassis_details

                    # Inject Host Network Metrics
                    host_identity, host_stats = get_iface_metrics(ifname)
                    if host_identity:
                        details['Host Interface'] = host_identity
                    if host_stats:
                        details['Host Statistics'] = host_stats

                        # Aggregate Host Errors
                        fec = int(float(host_stats.get('FEC Uncorr', 0)))
                        tx_bad = int(float(host_stats.get('TxBad', 0)))
                        rx_bad = int(float(host_stats.get('RxBad', 0)))

                        total_host_err = fec + tx_bad + rx_bad

                        if total_host_err > 0:
                            model.port_errors.append({
                                'device': hostname,
                                'port': ifname,
                                'fec_uncorr': fec,
                                'rx_bad': rx_bad,
                                'tx_bad': tx_bad,
                                'total': total_host_err,
                                'role': 'host' # Explicit role marker
                            })

                    port_data = data.get('port', {})
                    if isinstance(port_data, list): port_data = port_data[0]

                    if isinstance(port_data, dict):
                        for k, v in port_data.items():
                             if isinstance(v, (str, int, float)):
                                 details[f"Port {k}"] = v

                    remote_sys = get_safe_value(chassis, 'name')
                    if not remote_sys and isinstance(chassis, dict):
                        # Handle lldpcli json format where key is the chassis name, or nested name
                        keys = list(chassis.keys())
                        if keys:
                             # Sometimes keys[0] is just "id", check if it looks like a hostname
                             first_key = keys[0]
                             if isinstance(chassis[first_key], dict):
                                  remote_sys = first_key
                             elif 'name' in chassis:
                                  remote_sys = chassis['name']['value'] if isinstance(chassis['name'], dict) else chassis['name']

                    # Fallback for remote_sys
                    if not remote_sys and 'Chassis Details' in details:
                        cd = details['Chassis Details']
                        remote_sys = cd.get('name', cd.get('id', cd.get('Chassis name', cd.get('Chassis id'))))

                    remote_port_id = get_safe_value(port_data, 'id')
                    remote_port_desc = get_safe_value(port_data, 'descr')

                    # Prefer Ethernet ID if available (matches SONiC native interface names)
                    if remote_port_id and str(remote_port_id).startswith('Ethernet'):
                        remote_port = remote_port_id
                    else:
                        remote_port = remote_port_desc if remote_port_desc else remote_port_id

                    if remote_sys:
                         remote_sys = remote_sys.split('.')[0]
                         model.add_link(hostname, ifname, remote_sys, remote_port, type='host-link', details=details)

            host_ifaces.sort()
            for idx, ifname in enumerate(host_ifaces):
                model.rail_mapping[hostname][idx] = ifname
                for l in model.links:
                    if l['source'] == hostname and l['source_port'] == ifname:
                        l['rail'] = idx
                    elif l['target'] == hostname and l['target_port'] == ifname:
                        l['rail'] = idx

        # Phase 2: Ingest Switches
        elif 'switch_servers' in group_names:
            role = 'switch'
            if 'SSP' in hostname or 'superspine' in hostname.lower(): role = 'superspine'
            elif '-S' in hostname or 'spine' in hostname.lower(): role = 'spine'
            elif '-L' in hostname or 'leaf' in hostname.lower(): role = 'leaf'

            port_matrix = vars.get('switch_port_data', [])
            lldp_data = vars.get('switch_lldp_data', [])

            # Aggregate port errors
            for port in port_matrix:
                rx_err = int(port.get('RX_ERR', 0))
                tx_err = int(port.get('TX_ERR', 0))
                rx_drp = int(port.get('RX_DRP', 0))
                tx_drp = int(port.get('TX_DRP', 0))

                total_errors = rx_err + tx_err + rx_drp + tx_drp
                if total_errors > 0:
                    model.port_errors.append({
                        'device': hostname,
                        'port': port.get('interface'),
                        'rx_err': rx_err,
                        'tx_err': tx_err,
                        'rx_drp': rx_drp,
                        'tx_drp': tx_drp,
                        'total': total_errors
                    })

            # Load new switch facts
            buffer_data = vars.get('switch_buffer_data', [])
            wred_data = vars.get('switch_wred_data', {})
            xcvr_data = vars.get('switch_xcvr_data', {})
            pfc_config = vars.get('switch_pfc_config', [])
            bgp_data = vars.get('switch_bgp_data', {})

            metadata = {
                'ports': port_matrix,
                'buffers': buffer_data,
                'wred': wred_data,
                'xcvr': xcvr_data,
                'pfc': pfc_config,
                'bgp': bgp_data
            }
            model.add_device(hostname, role, mgmt_ip, metadata)

            for neighbor in lldp_data:
                local_if = neighbor.get('local_if')
                remote = neighbor.get('remote_device')
                if remote: remote = remote.split('.')[0]
                remote_port = neighbor.get('remote_port')

                if local_if and remote and remote_port:
                    speed = "Unknown"
                    status = "Unknown"
                    port_stats = {}
                    details = {}

                    for p in port_matrix:
                        if p['interface'] == local_if:
                            speed = p.get('speed', 'Unknown')
                            status = p.get('link_status', 'Unknown')

                            # Extract Stats
                            port_stats['RX_ERR'] = p.get('RX_ERR', '0')
                            port_stats['TX_ERR'] = p.get('TX_ERR', '0')
                            port_stats['RX_DRP'] = p.get('RX_DRP', '0')
                            port_stats['TX_DRP'] = p.get('TX_DRP', '0')
                            port_stats['RX_OVR'] = p.get('RX_OVR', '0')
                            port_stats['TX_OVR'] = p.get('TX_OVR', '0')
                            port_stats['RX_OK'] = p.get('RX_OK', '0')
                            port_stats['TX_OK'] = p.get('TX_OK', '0')
                            port_stats['RX_BPS'] = p.get('RX_BPS', '0')
                            port_stats['TX_BPS'] = p.get('TX_BPS', '0')
                            port_stats['RX_UTIL'] = p.get('RX_UTIL', '0')
                            port_stats['TX_UTIL'] = p.get('TX_UTIL', '0')

                            # Capture Alias
                            details['Alias'] = p.get('alias', '')
                            break

                    # Group LLDP info into Chassis Details
                    chassis_details = {}
                    for k, v in neighbor.items():
                        if k not in ['local_if', 'remote_device', 'remote_port', 'remote_desc']:
                            chassis_details[k] = v

                    if chassis_details:
                         details['Chassis Details'] = chassis_details

                    # Port Details
                    port_details = {
                        'Remote Port': remote_port,
                        'Remote Description': neighbor.get('remote_desc', 'N/A'),
                        'Speed': speed,
                        'Status': status,
                        'Device': hostname,
                        'Alias': details.get('Alias', '')
                    }
                    details['Switch Port'] = port_details

                    if port_stats:
                        details['Switch Statistics'] = port_stats

                    model.add_link(hostname, local_if, remote, remote_port,
                                   speed=speed, status=status, type='switch-link',
                                   details=details)

    return model

# ==============================================================================
# Dynamic Rules Generation
# ==============================================================================

def generate_dynamic_rules(model, output_dir):
    """Generate fabric_rules.yaml dynamically based on discovered topology."""

    # Analyze discovered fabric to extract patterns
    discovered_speeds = set()
    discovered_rdma_subnets = {}
    discovered_rail_alignment = defaultdict(list)
    host_nic_counts = []

    # Extract MTU and FEC values from switch interfaces
    mtu_values = []
    fec_values = []

    for device_name, device in model.devices.items():
        if device.get('role') in ['leaf', 'spine', 'superspine']:
            # Get port matrix data for this switch
            ports = device.get('metadata', {}).get('ports', [])
            for port in ports:
                mtu = port.get('mtu')
                fec = port.get('fec')

                # Only collect from active ports with valid data
                if mtu and mtu != 'N/A' and str(mtu).isdigit():
                    mtu_values.append(int(mtu))
                if fec and fec != 'N/A' and fec != 'none':
                    fec_values.append(str(fec).lower())

    # Determine most common MTU (default to 9100 if none found)
    discovered_mtu = 9100
    if mtu_values:
        from collections import Counter
        mtu_counts = Counter(mtu_values)
        discovered_mtu = mtu_counts.most_common(1)[0][0]

    # Determine most common FEC (default to 'rs' if none found)
    discovered_fec = 'rs'
    if fec_values:
        fec_counts = Counter(fec_values)
        most_common_fec = fec_counts.most_common(1)[0][0]
        # Normalize FEC names
        if 'rs' in most_common_fec or 'rsfec' in most_common_fec:
            discovered_fec = 'rs'
        elif 'fc' in most_common_fec or 'firecode' in most_common_fec:
            discovered_fec = 'fc'
        else:
            discovered_fec = most_common_fec

    # Extract speeds from links
    for link in model.links:
        speed = link.get('speed', 'Unknown')
        # Convert to string and filter out invalid/zero speeds
        speed_str = str(speed)
        if speed_str not in ['Unknown', '0', 'None', ''] and speed != 0:
            discovered_speeds.add(speed_str)

    # Determine most common speed (for validation)
    primary_speed = '400G'  # default
    if discovered_speeds:
        from collections import Counter
        # Count frequency of each speed value
        speed_counts = Counter(discovered_speeds)
        # Get the most common speed
        most_common_speed = speed_counts.most_common(1)[0][0]
        primary_speed = most_common_speed

    # Extract RDMA subnet mappings from host interfaces
    for hostname, device in model.devices.items():
        if device.get('role') == 'host':
            # Look for RDMA/IP mappings in the links
            for link in model.links:
                if link.get('source') == hostname or link.get('target') == hostname:
                    details = link.get('details', {})
                    host_iface = details.get('Host Interface', {})
                    rdma_dev = host_iface.get('RDMA Dev', 'N/A')
                    ip_addr = host_iface.get('IP Address', 'N/A')

                    if rdma_dev != 'N/A' and ip_addr != 'N/A' and '/' in ip_addr:
                        # Extract subnet (second octet)
                        parts = ip_addr.split('.')
                        if len(parts) >= 2:
                            subnet = parts[1]
                            if rdma_dev not in discovered_rdma_subnets:
                                discovered_rdma_subnets[rdma_dev] = int(subnet)

            # Count NICs per host
            host_link_count = sum(1 for l in model.links
                                 if l.get('source') == hostname or l.get('target') == hostname)
            if host_link_count > 0:
                host_nic_counts.append(host_link_count)

    # ---------------------------------------------------------
    # 2. Dynamic Rail & IP Pattern Detection
    # ---------------------------------------------------------

    rdma_ips = defaultdict(list)
    ip_samples = []

    # Collect IPs for variance analysis
    for link in model.links:
        details = link.get('details', {})
        host_iface = details.get('Host Interface', {})
        if host_iface:
            rdma_dev = host_iface.get('RDMA Dev', 'N/A')
            ip_addr = host_iface.get('IP Address', 'N/A')

            if ip_addr != 'N/A' and '.' in ip_addr:
                 clean_ip = ip_addr.split('/')[0]
                 if rdma_dev != 'N/A' and rdma_dev.startswith('ionic'):
                     rdma_ips[rdma_dev].append(clean_ip)
                 ip_samples.append(clean_ip)

    # Find the octet index (1 or 2, corresponding to Octet 2 or 3) that acts as the Rail Discriminator
    # The discriminator should have LOW variance for a single ionic_X (same rail), but HIGH variance across different ionic_X
    best_octet_idx = 1 # Default to Octet 2
    lowest_inconsistency = float('inf')

    for idx in [1, 2]: # Check Octet 2 and 3
        inconsistency = 0
        valid_devs = 0
        for r_dev, ips in rdma_ips.items():
            if not ips: continue
            try:
                # Get unique values for this octet for this device
                values = set([ip.split('.')[idx] for ip in ips if len(ip.split('.')) > idx])
                if values:
                    # Inconsistency = deviation from having exactly 1 subnet per device type
                    inconsistency += (len(values) - 1)
                    valid_devs += 1
            except: pass

        if valid_devs > 0:
            if inconsistency < lowest_inconsistency:
                lowest_inconsistency = inconsistency
                best_octet_idx = idx
            elif inconsistency == lowest_inconsistency:
                 # Tie-breaker: If both are equally consistent (e.g. 0), prefer Octet 2 (Index 1)
                 if best_octet_idx != 1: best_octet_idx = idx

    rail_octet_idx = best_octet_idx

    # ---------------------------------------------------------
    # 3. Build Rail Alignment Mapping (from LLDP Neighbors)
    # ---------------------------------------------------------
    # Strategy: Identify which Rail (e.g. Rail1, Rail2) each RDMA device typically connects to.
    # Use Majority Vote from connected switch names.

    rdma_rail_votes = defaultdict(lambda: defaultdict(int))

    for link in model.links:
        # Check both directions for host links
        host = None
        switch = None

        if model.devices.get(link['source'], {}).get('role') == 'host':
            host = link['source']
            switch = link['target']
            details = link.get('details', {}).get('Host Interface', {})
        elif model.devices.get(link['target'], {}).get('role') == 'host':
            host = link['target']
            switch = link['source']
            details = link.get('details', {}).get('Host Interface', {})

        if host and switch and details:
            rdma = details.get('RDMA Dev', 'N/A')
            if rdma != 'N/A' and rdma.startswith('ionic'):
                # Extract Rail Prefix from switch name (e.g. Rail1-L1 -> Rail1)
                # Assume standard naming: [RailPrefix]-[Tier][ID]...
                if '-' in switch:
                    prefix = switch.split('-')[0]
                    # Check if prefix looks like a Rail (starts with Rail or groups)
                    if prefix.startswith('Rail'):
                        rdma_rail_votes[rdma][prefix] += 1

    # Determine dominant Rail for each RDMA device
    discovered_rail_alignment_map = defaultdict(list)
    for rdma, votes in rdma_rail_votes.items():
        if votes:
            # Get rail with most votes
            dominant_rail = max(votes.items(), key=lambda x: x[1])[0]
            discovered_rail_alignment_map[dominant_rail].append(rdma)

    # Sort and structure for rules
    discovered_rail_alignment = {}
    for rail in sorted(discovered_rail_alignment_map.keys()):
        discovered_rail_alignment[rail] = sorted(discovered_rail_alignment_map[rail])

    # Also populate discovered_rdma_subnets for validation (mapping RDMA -> Subnet)
    # This is still useful for consistency checks, separate from Rail Alignment
    rdma_subnet_count = defaultdict(lambda: defaultdict(int))
    for r_dev, ips in rdma_ips.items():
         for ip in ips:
             try:
                 parts = ip.split('.')
                 if len(parts) > rail_octet_idx:
                     subnet = int(parts[rail_octet_idx])
                     rdma_subnet_count[r_dev][subnet] += 1
             except: pass

    # Determine primary subnet for each RDMA device
    discovered_rdma_subnets = {}
    for rdma, subnet_counts in rdma_subnet_count.items():
        if subnet_counts:
            primary_subnet = max(subnet_counts.items(), key=lambda x: x[1])[0]
            discovered_rdma_subnets[rdma] = primary_subnet


    # Generate IP Pattern String
    detected_ip_pattern = "172.<RailSubnet>.<LeafGroup>.<HostID>" # Default fallback
    if ip_samples:
         first_octets = [int(ip.split('.')[0]) for ip in ip_samples]
         base_network = max(set(first_octets), key=first_octets.count)

         parts = [str(base_network)]

         # Octet 2 (Index 1)
         if rail_octet_idx == 1:
             parts.append("<RailSubnet>")
         else:
             parts.append("<LeafGroup>")

         # Octet 3 (Index 2)
         if rail_octet_idx == 2:
             parts.append("<RailSubnet>")
         else:
             if "<LeafGroup>" not in parts: parts.append("<LeafGroup>")
             else: parts.append("Y") # Constant?

         parts.append("<HostID>")
         detected_ip_pattern = ".".join(parts)


    # Count devices
    host_count = len([d for d in model.devices.values() if d.get('role') == 'host'])
    leaf_count = len([d for d in model.devices.values() if d.get('role') == 'leaf'])
    spine_count = len([d for d in model.devices.values() if d.get('role') == 'spine'])
    superspine_count = len([d for d in model.devices.values() if d.get('role') == 'superspine'])

    avg_nics_per_host = int(sum(host_nic_counts) / len(host_nic_counts)) if host_nic_counts else 8
    hosts_per_leaf = int(host_count / leaf_count) if leaf_count > 0 else 4

    # Calculate expected link counts dynamically from discovered topology
    # Group leaves by type (L1 vs L2) based on naming convention
    l1_leaves = [d for d in model.devices.keys() if model.devices[d].get('role') == 'leaf' and ('-L1' in d or 'L1' in d)]
    l2_leaves = [d for d in model.devices.keys() if model.devices[d].get('role') == 'leaf' and ('-L2' in d or 'L2' in d)]
    all_spines = [d for d in model.devices.keys() if model.devices[d].get('role') == 'spine']
    all_superspines = [d for d in model.devices.keys() if model.devices[d].get('role') == 'superspine']

    # Calculate leaf-spine link counts (average per leaf type)
    l1_spine_link_counts = []
    l2_spine_link_counts = []

    for leaf in l1_leaves:
        for spine in all_spines:
            # Count links between this leaf and spine
            link_count = sum(1 for l in model.links
                           if (l['source'] == leaf and l['target'] == spine) or
                              (l['source'] == spine and l['target'] == leaf))
            if link_count > 0:
                l1_spine_link_counts.append(link_count)

    for leaf in l2_leaves:
        for spine in all_spines:
            link_count = sum(1 for l in model.links
                           if (l['source'] == leaf and l['target'] == spine) or
                              (l['source'] == spine and l['target'] == leaf))
            if link_count > 0:
                l2_spine_link_counts.append(link_count)

    # Calculate spine-superspine link counts
    spine_superspine_link_counts = []
    for spine in all_spines:
        for superspine in all_superspines:
            link_count = sum(1 for l in model.links
                           if (l['source'] == spine and l['target'] == superspine) or
                              (l['source'] == superspine and l['target'] == spine))
            if link_count > 0:
                spine_superspine_link_counts.append(link_count)

    # Use median or most common count as expected value (more robust than average)
    from statistics import median
    exp_leaf_spine_l1 = int(median(l1_spine_link_counts)) if l1_spine_link_counts else 8
    exp_leaf_spine_l2 = int(median(l2_spine_link_counts)) if l2_spine_link_counts else 10
    exp_spine_superspine = int(median(spine_superspine_link_counts)) if spine_superspine_link_counts else 18

    # Build dynamic rules structure
    dynamic_rules = {
        'validation_rules': {
            'global': {
                'transport_mode': 'uec',
                'mtu': discovered_mtu,
                'speed': primary_speed,
                'fec': discovered_fec,
                'host_nics': avg_nics_per_host,
                'total_host_links': len([l for l in model.links if l.get('type') == 'host-link']),
                'total_switch_links': len([l for l in model.links if l.get('type') == 'switch-link']),
            },
            'nodes': {
                'hosts': host_count,
                'leaves': leaf_count,
                'spines': spine_count,
                'superspines': superspine_count
            },
            'links': {
                'leaf_spine_l1': exp_leaf_spine_l1,
                'leaf_spine_l2': exp_leaf_spine_l2,
                'spine_superspine': exp_spine_superspine,
                'hosts_per_leaf': hosts_per_leaf
            },
            'error_thresholds': {
                'symbol_errors': 0,
                'crc_errors': 0,
                'flaps': 5
            },
            'rdma_subnets': discovered_rdma_subnets if discovered_rdma_subnets else {
                'ionic_0': 1, 'ionic_1': 225, 'ionic_2': 161, 'ionic_3': 193,
                'ionic_4': 129, 'ionic_5': 97, 'ionic_7': 33, 'ionic_8': 65
            },
            'rail_alignment': dict(discovered_rail_alignment) if discovered_rail_alignment else {
                'Rail0': ['ionic_4', 'ionic_5', 'ionic_7', 'ionic_8'],
                'Rail1': ['ionic_0', 'ionic_1', 'ionic_2', 'ionic_3']
            },
            'ip_pattern': detected_ip_pattern,
            'rail_balance': {
                'allowed_rails_per_leaf': [hosts_per_leaf - 1, hosts_per_leaf, hosts_per_leaf + 1],
                'enforce_balance': True
            },
            'topology': {
                'leaf_spine_ports': {
                    'l1_s1': {'start': 256, 'end': 288, 'step': 4},
                    'l1_s2': {'start': 312, 'end': 344, 'step': 4},
                    'l2_s1': {'start': 256, 'end': 296, 'step': 4},
                    'l2_s2': {'start': 312, 'end': 352, 'step': 4},
                },
                'spine_superspine_ports': {
                    'start': 256, 'end': 328, 'step': 4
                }
            },
            'host_exceptions': {}  # User can add exceptions manually
        }
    }

    # Save to output directory with helpful comments
    rules_path = os.path.join(output_dir, 'fabric_rules.yaml')
    with open(rules_path, 'w') as f:
        # Write with section comments for better readability
        f.write("# Fabric Validation Rules - Dynamically Generated\n")
        f.write(f"# Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("# This file contains discovered fabric topology rules and validation thresholds\n\n")

        f.write("validation_rules:\n")

        # Section 1: Global
        f.write("  # GLOBAL - Network-wide settings\n")
        f.write("  global:\n")
        global_section = dynamic_rules['validation_rules']['global']
        for key, value in global_section.items():
            f.write(f"    {key}: {value}\n")

        # Section 2: Nodes
        f.write("\n  # NODES - Discovered device counts\n")
        f.write("  nodes:\n")
        nodes_section = dynamic_rules['validation_rules']['nodes']
        for key, value in nodes_section.items():
            f.write(f"    {key}: {value}\n")

        # Section 3: Links
        f.write("\n  # LINKS - Expected link counts per connection type\n")
        f.write("  links:\n")
        links_section = dynamic_rules['validation_rules']['links']
        for key, value in links_section.items():
            f.write(f"    {key}: {value}\n")

        # Section 4: Error Thresholds
        f.write("\n  # ERROR THRESHOLDS - Validation criteria for physical layer\n")
        f.write("  error_thresholds:\n")
        thresh_section = dynamic_rules['validation_rules']['error_thresholds']
        for key, value in thresh_section.items():
            f.write(f"    {key}: {value}\n")

        # Section 5: IP Pattern
        f.write("\n  # IP PATTERN - Expected IP addressing scheme\n")
        f.write(f"  ip_pattern: \"{dynamic_rules['validation_rules']['ip_pattern']}\"\n")

        # Section 6: Rail Alignment
        f.write("\n  # RAIL ALIGNMENT - Grouping of RDMA devices by network rail (based on IP subnets)\n")
        f.write("  rail_alignment:\n")
        rail_section = dynamic_rules['validation_rules']['rail_alignment']
        for rail, devices in rail_section.items():
            devices_str = '[' + ', '.join(devices) + ']'
            f.write(f"    {rail}: {devices_str}\n")

        # Section 7: Rail Balance
        f.write("\n  # RAIL BALANCE - Host distribution rules across leaf switches\n")
        f.write("  rail_balance:\n")
        balance_section = dynamic_rules['validation_rules']['rail_balance']
        allowed = balance_section['allowed_rails_per_leaf']
        f.write(f"    allowed_rails_per_leaf: [{', '.join(map(str, allowed))}]\n")
        f.write(f"    enforce_balance: {str(balance_section['enforce_balance']).lower()}\n")

        # Section 8: RDMA Subnets
        f.write("\n  # RDMA SUBNETS - Mapping of RDMA devices to IP subnets (second octet)\n")
        f.write("  rdma_subnets:\n")
        rdma_section = dynamic_rules['validation_rules']['rdma_subnets']
        for key, value in rdma_section.items():
            f.write(f"    {key}: {value}\n")

        # Section 9: Topology
        f.write("\n  # TOPOLOGY - Port range definitions for switch interconnections\n")
        f.write("  topology:\n")
        topo_section = dynamic_rules['validation_rules']['topology']

        f.write("    leaf_spine_ports:\n")
        for port_type, port_range in topo_section['leaf_spine_ports'].items():
            f.write(f"      {port_type}:\n")
            f.write(f"        start: {port_range['start']}\n")
            f.write(f"        end: {port_range['end']}\n")
            f.write(f"        step: {port_range['step']}\n")

        f.write("    spine_superspine_ports:\n")
        ssp = topo_section['spine_superspine_ports']
        f.write(f"      start: {ssp['start']}\n")
        f.write(f"      end: {ssp['end']}\n")
        f.write(f"      step: {ssp['step']}\n")

        # Section 10: Host Exceptions
        f.write("\n  # HOST EXCEPTIONS - Hosts to exclude from validation (add manually if needed)\n")
        f.write("  host_exceptions: {}\n")

    print(f"✓ Generated dynamic fabric rules: {rules_path}")
    print(f"  • Discovered {len(discovered_rdma_subnets)} RDMA subnet mappings")
    print(f"  • Primary speed: {primary_speed}")
    print(f"  • Average NICs per host: {avg_nics_per_host}")
    print(f"  • Expected hosts per leaf: {hosts_per_leaf}")
    print(f"  • Expected L1 leaf-spine links: {exp_leaf_spine_l1}")
    print(f"  • Expected L2 leaf-spine links: {exp_leaf_spine_l2}")
    print(f"  • Expected spine-superspine links: {exp_spine_superspine}")
    print(f"  • Detected IP pattern: {detected_ip_pattern}")
    print(f"  • Discovered MTU: {discovered_mtu}")
    print(f"  • Discovered FEC: {discovered_fec}")

    return dynamic_rules

# ==============================================================================
# Helper for Status Calculation
# ==============================================================================
def calculate_link_status_color(link):
    """
    Calculate status color based on merged stats.
    Red: FEC Uncorr > 0, Tx/Rx Bad > 0, Speed != 400G, Link != UP
    Yellow: Tx/Rx Pause > 0
    Green: Otherwise
    """
    details = link.get('details', {})
    host_stats = details.get('Host Statistics', {})
    switch_stats = details.get('Switch Statistics', {})

    def get_int(d, k):
        try: return int(float(d.get(k, 0)))
        except: return 0

    # 1. Check RED Conditions
    # FEC Uncorrection (Host only mostly)
    if get_int(host_stats, 'FEC Uncorr') > 0: return 'red'

    # Bad Packets (Host)
    if get_int(host_stats, 'TxBad') > 0 or get_int(host_stats, 'RxBad') > 0: return 'red'

    # Error Packets (Switch)
    if get_int(switch_stats, 'RX Error') > 0 or get_int(switch_stats, 'TX Error') > 0: return 'red'

    # Speed Check (Host side 400G is usually 400000 or similar, Switch "400G")
    # Simplify: If speed is reported and not containing "400", flag it.
    # Note: Host reports Speed='400000', Switch reports Speed='400G' or '400000'.
    speed = str(link.get('speed', 'Unknown'))
    if '400' not in speed and speed != 'Unknown':
         # Check host identity speed if available
         h_speed = str(details.get('Host Interface', {}).get('Speed', ''))
         if '400' not in h_speed and h_speed != 'N/A' and h_speed != '':
              return 'red'
         # If switch speed is definitely not 400 (e.g. 100G)
         if speed != 'Unknown': return 'red'

    # Link Status
    status = str(link.get('status', 'Unknown')).lower()
    if status not in ['up', 'active', 'connected']:
         # Double check host side
         h_status = str(details.get('Host Interface', {}).get('Link', '')).lower()
         if h_status not in ['up', 'active', 'connected', 'unknown', '']: # 'unknown' fallback
             return 'red'
         if status != 'unknown': return 'red'

    # 2. Check YELLOW Conditions
    # Pause Frames
    if get_int(host_stats, 'TxPause') > 0 or get_int(host_stats, 'RxPause') > 0: return 'yellow'
    # Switch Pause (usually in standard counters if mapped, otherwise rely on Host or specific keys)
    # switch_stats might not have explicit pause keys unless mapped, but let's check standard
    # PFC/Pause are often separate. Assuming standard frames_tx_pause if available.
    # The parser puts 'RX_OVR' etc. Let's stick to what we have.

    return 'green'

# ==============================================================================
# 4. Advanced Health & Validation
# ==============================================================================

def _load_validation_rules(model=None, output_dir=None):
    """Load and return validation rules and mappings."""
    val_rules = {}
    loaded_rail_map = {}
    rdma_subnet_map = {}
    host_exceptions = {}

    if output_dir is None:
        # Default to looking in results directory if not specified
        output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../results/fabric_discovery'))

    rules_path = os.path.join(output_dir, 'fabric_rules.yaml')

    try:
        if os.path.exists(rules_path):
             with open(rules_path) as f:
                 rules = yaml.safe_load(f) or {}
                 val_rules = rules.get('validation_rules', {})

                 # Extract Maps
                 rdma_subnet_map = val_rules.get('rdma_subnets', {})
                 rail_config = val_rules.get('rail_alignment', {})
                 host_exceptions = val_rules.get('host_exceptions', {})

                 for rail, devices in rail_config.items():
                     for dev in devices:
                         loaded_rail_map[dev] = rail
        else:
            print(f"Note: fabric_rules.yaml not found at {rules_path} - will be generated")
    except Exception as e:
        print(f"Warning: Failed to load fabric_rules.yaml: {e}")

    return val_rules, loaded_rail_map, rdma_subnet_map, host_exceptions

def validate_fabric(model, output_dir=None):
    summary = {
        'healthy_links': 0,
        'warnings': 0,
        'critical': 0,
        'issues': [],
        'speed_mismatches': [],
        'duplicate_rail_landings': [],
        'ignored_links': 0
    }

    # Load Validation Rules
    val_rules, loaded_rail_map, rdma_subnet_map, host_exceptions = _load_validation_rules(model, output_dir)

    # Initialize Defaults
    expected_speed = '400G'
    expected_mtu = 9100
    expected_fec = 'rs'
    switch_links = 32
    host_nics = 8
    total_host_links = 72
    total_switch_links = 144

    # Extract Global Rules
    g_rules = val_rules.get('global', {})
    expected_speed = g_rules.get('speed', expected_speed)
    expected_mtu = g_rules.get('mtu', expected_mtu)
    expected_fec = g_rules.get('fec', expected_fec)
    switch_links = g_rules.get('switch_links', switch_links)
    host_nics = g_rules.get('host_nics', host_nics)
    total_host_links = g_rules.get('total_host_links', total_host_links)
    total_host_links = g_rules.get('total_host_links', total_host_links)
    total_switch_links = g_rules.get('total_switch_links', total_switch_links)

    # Extract Rail Balance Rules
    rail_balance_rules = val_rules.get('rail_balance', {})
    allowed_rails_per_leaf = rail_balance_rules.get('allowed_rails_per_leaf', [1, 4])
    enforce_rail_balance = rail_balance_rules.get('enforce_balance', True)

    # Helper to add issues checking exceptions
    def add_issue(desc, severity='critical', hosts=None):
        if hosts is None: hosts = []
        if isinstance(hosts, str): hosts = [hosts]

        effective_severity = severity
        is_ignored = False

        # Check for exceptions
        for h in hosts:
            if h in host_exceptions:
                action = host_exceptions[h].lower()
                if action == 'ignore':
                    is_ignored = True
                    effective_severity = 'warning' # Downgrade to warning (User request)
                elif action == 'warning':
                    effective_severity = 'warning'

        # Construct Label
        label = "❌" if effective_severity == 'critical' else "⚠️"

        if is_ignored:
            summary['ignored_links'] += 1 # Factor into health score filtering
            summary['issues'].append(f"⚠️ Ignored: {desc}")
            summary['warnings'] += 1 # Count as warning as requested
            return True

        summary['issues'].append(f"{label} {desc}")

        if effective_severity == 'critical':
            summary['critical'] += 1
        else:
            summary['warnings'] += 1

        return True

    transport_mode = g_rules.get('transport_mode', 'roce_lossless') # Options: roce_lossless, uec, roce_loose

    # 0. Transport Mode / PFC Validation
    # ----------------------------------
    for hostname, device in model.devices.items():
        role = device.get('role', 'unknown')
        metadata = device.get('metadata', {})

        # Switch Validation
        if role in ['leaf', 'spine', 'superspine']:
            pfc_config = metadata.get('pfc', [])
            # Config format: [{'interface': 'Ethernet0', 'admin_mode': 'Enabled', ...}]

            for item in pfc_config:
                iface = item.get('interface')
                admin = item.get('admin_mode', 'N/A').lower()

                # Validation Logic
                if transport_mode == 'roce_lossless':
                    if admin != 'enabled':
                        add_issue(f"PFC Disabled on {hostname}:{iface} (Required for RoCE Lossless)", 'warning', hostname)
                elif transport_mode in ['uec', 'roce_lossy']:
                    if admin == 'enabled':
                        add_issue(f"PFC Enabled on {hostname}:{iface} (Should be Disabled for {transport_mode.upper()})", 'warning', hostname)

        # Host Validation
        elif role == 'host':
            pause_params = metadata.get('pause_params', {}) # {'eth0': '...'}
            for iface, output in pause_params.items():
                # Parse ethtool output: "RX: on", "TX: on"
                # Note: this is flow control (PAUSE), not necessarily PFC, but often correlated.
                # UEC implies NO Flow Control.

                rx_on = "RX: on" in output
                tx_on = "TX: on" in output

                if transport_mode in ['uec', 'roce_lossy']:
                    if rx_on or tx_on:
                         add_issue(f"Flow Control Enabled on {hostname}:{iface} (Should be Disabled for {transport_mode.upper()})", 'warning', hostname)


    leaf_rail_map = defaultdict(lambda: defaultdict(int))

    # 1. Rail Balance & Duplicate Detection
    host_leaf_rails = defaultdict(lambda: defaultdict(list))  # host -> leaf -> [rails]

    for l in model.links:
        if l.get('type') == 'host-link':
            node = l['source']
            leaf = l['target']

            if model.devices.get(node, {}).get('role') != 'host':
                node, leaf = leaf, node

            if model.devices.get(node, {}).get('role') == 'host':
                rail = l.get('rail')
                if rail is None:
                     ifname = l['source_port']
                     for r_id, mapped_if in model.rail_mapping[node].items():
                         if mapped_if == ifname:
                             rail = r_id
                             break

                if rail is not None:
                     leaf_rail_map[leaf][rail] += 1
                     host_leaf_rails[node][leaf].append(rail)

    # Check for duplicate rail landing
    for host, leafs in host_leaf_rails.items():
        for leaf, rails in leafs.items():
            count = len(rails)
            if count > 1:
                if enforce_rail_balance and count not in allowed_rails_per_leaf:
                    issue_msg = f"Host {host}: {count} rails land on {leaf} (rails: {sorted(rails)}) - Expected: {allowed_rails_per_leaf}"
                    summary['duplicate_rail_landings'].append(issue_msg)
                    add_issue(f"Duplicate Rail Landing: {issue_msg}", 'warning', host)

    # 2. Link Health & Speed Mismatch
    link_speed_map = defaultdict(list)  # link_id -> [speeds reported]

    for l in model.links:
        if l.get('status', 'up').lower() not in ['up', 'connected']:
             l['health'] = 'critical'
             if not add_issue(f"Link Down: {l['id']}", 'critical', [l['source'], l['target']]):
                 summary['ignored_links'] += 1
                 l['health'] = 'ignored'
        else:
             summary['healthy_links'] += 1
             l['health'] = 'healthy'

        # Track speeds for mismatch detection
        speed = str(l.get('speed', 'Unknown'))
        if speed != 'Unknown':
            # Check against Expected Speed
            if speed != '0' and speed != expected_speed:
                 # Check if it's a host link or ISL (ignore slow mgmt links if any)
                 add_issue(f"Speed Mismatch: Link {l['id']} is {speed} (Expected {expected_speed})", 'warning', [l['source'], l['target']])

            # Create normalized link ID for bidirectional matching
            n1, n2 = sorted([l['source'], l['target']])
            base_link = f"{n1}<->{n2}"
            link_speed_map[base_link].append((l['id'], speed))

    # Log total ignored links if any
    if summary['ignored_links'] > 0:
        summary['issues'].append(f"ℹ️ {summary['ignored_links']} links ignored due to configured host exceptions")

    # Detect speed mismatches
    for base_link, speed_records in link_speed_map.items():
        if len(speed_records) > 1:
            speeds = [s[1] for s in speed_records]
            if len(set(speeds)) > 1:
                issue = f"{base_link}: Asymmetric speeds {speeds}"
                summary['speed_mismatches'].append(issue)
                summary['issues'].append(f"⚠️ Speed Mismatch: {issue}")
                summary['warnings'] += 1

    # 2.5 Missing Link Analysis - Check connectivity counts
    device_link_counts = defaultdict(int)
    host_link_total = 0
    switch_link_total = 0

    for l in model.links:
        if l.get('status', 'up').lower() in ['up', 'connected']:
            device_link_counts[l['source']] += 1
            device_link_counts[l['target']] += 1

    for device_name, device_data in model.devices.items():
        role = device_data.get('role', 'unknown')
        actual_links = device_link_counts.get(device_name, 0)

        if role == 'host':
            host_link_total += actual_links
            if actual_links < host_nics:
                issue_msg = f"{device_name}: {actual_links}/{host_nics} NICs (Missing {host_nics - actual_links})"
                add_issue(f"Missing Links: {issue_msg}", 'warning', device_name)
        elif role in ['leaf', 'spine', 'superspine']:
            switch_link_total += actual_links
            if actual_links < switch_links:
                issue_msg = f"{device_name}: {actual_links}/{switch_links} links (Missing {switch_links - actual_links})"
                add_issue(f"Missing Links: {issue_msg}", 'warning', device_name)

    # Check total connectivity
    if host_link_total < total_host_links:
        issue_msg = f"Total Host Links: {host_link_total}/{total_host_links} (Missing {total_host_links - host_link_total})"
        add_issue(f"Total Connectivity: {issue_msg}", 'warning', 'fabric')

    if switch_link_total < total_switch_links:
        issue_msg = f"Total Switch Links: {switch_link_total}/{total_switch_links} (Missing {total_switch_links - switch_link_total})"
        add_issue(f"Total Connectivity: {issue_msg}", 'warning', 'fabric')

    # 3. IP Consistency Check
    # Pattern: 172.<RailID><PodID>.<LeafGroup>.<HostID>/31
    # X = RailID + PodID (encoded tier/subnet ID: 33, 65, 97, 129, 161, 193, 225, 1)
    # L = Leaf Group (1 or 2)
    # H = Host ID (Offset: 0, 2, 4, 6, 8)
    summary['ip_mismatches'] = []

    for host, data in model.devices.items():
        if data['role'] != 'host': continue

        # Analyze host interfaces from links
        host_links = [l for l in model.links if l['source'] == host or l['target'] == host]

        for l in host_links:
            details = l.get('details', {}).get('Host Interface', {})
            ip = details.get('IP Address', 'N/A')

            parsed = parse_scaleout_ip(ip, pattern=val_rules.get('ip_pattern'))
            if not parsed: continue

            leaf_grp = parsed['group']
            host_off = parsed['host']

            # Validate Leaf Group (1 or 2)
            if leaf_grp not in [1, 2]:
                issue = f"Host {host} IP {ip}: Invalid Leaf Group {leaf_grp} (expected 1 or 2)"
                summary['ip_mismatches'].append(issue)
                summary['issues'].append(f"⚠️ IP Mismatch: {issue}")
                summary['warnings'] += 1

            # Validate Host Offset (must be even: 0, 2, 4, 6, 8)
            if host_off % 2 != 0:
                issue = f"Host {host} IP {ip}: Invalid Host Offset {host_off} (expected even number)"
                summary['ip_mismatches'].append(issue)
                summary['issues'].append(f"⚠️ IP Mismatch: {issue}")
                summary['warnings'] += 1

    # 4. RDMA Consistency Check
    # Map: Interface Name -> set(RDMA Devices)
    iface_rdma_map = defaultdict(set)

    # Load Validation Rules from external file


    # Fallback Defaults if file missing or empty
    if not rdma_subnet_map:
        rdma_subnet_map = {
            'ionic_8': 65,
            'ionic_7': 33,
            'ionic_5': 97,
            'ionic_4': 129,
            'ionic_3': 193,
            'ionic_2': 161,
            'ionic_1': 225,
            'ionic_0': 1,
        }

    for l in model.links:
        if l.get('type') == 'host-link':
            # Identify host side
            host = l['source']
            if model.devices.get(host, {}).get('role') != 'host':
                 host = l['target']

            # Extract details
            details = l.get('details', {}).get('Host Interface', {})
            iface = details.get('Interface')
            rdma = details.get('RDMA Dev')
            ip = details.get('IP Address', 'N/A')

            if iface and rdma and rdma != 'N/A':
                 iface_rdma_map[iface].add(rdma)

                 # Check RDMA -> IP Subnet Mapping
                 expected_subnet = rdma_subnet_map.get(rdma)
                 if expected_subnet:
                     parsed = parse_scaleout_ip(ip, pattern=val_rules.get('ip_pattern'))
                     if parsed:
                         actual_subnet = parsed['tier']
                         if actual_subnet != expected_subnet:
                             iface = details.get('Interface', 'Unknown')
                             issue = f"Host {host}:{iface}: RDMA {rdma} maps to Subnet {expected_subnet} but IP is {ip} (Subnet {actual_subnet})"
                             # Flag major mismatches only (ignore management/other nets)
                             summary['ip_mismatches'].append(issue)
                             summary['issues'].append(f"⚠️ RDMA/IP Mismatch: {issue}")
                             summary['warnings'] += 1

    # 4.5 BDF Consistency Check
    # Verify that interfaces assigned to the same RDMA device have consistent BDF addresses across hosts
    # This helps identify interface naming issues that can occur after reboots
    summary['bdf_mismatches'] = []
    rdma_bdf_map = defaultdict(lambda: defaultdict(list))  # rdma_dev -> interface -> [(host, bdf)]

    for l in model.links:
        if l.get('type') == 'host-link':
            details = l.get('details', {}).get('Host Interface', {})
            rdma = details.get('RDMA Dev', 'N/A')
            iface = details.get('Interface', 'Unknown')
            bdf = details.get('BDF', 'N/A')
            host = l['source'] if model.devices.get(l['source'], {}).get('role') == 'host' else l['target']

            if rdma != 'N/A' and bdf != 'N/A' and iface != 'Unknown':
                rdma_bdf_map[rdma][iface].append((host, bdf))

    # Check for BDF inconsistencies
    for rdma, iface_data in rdma_bdf_map.items():
        for iface, host_bdfs in iface_data.items():
            if len(host_bdfs) > 1:
                bdfs = [bdf for _, bdf in host_bdfs]
                unique_bdfs = set(bdfs)

                if len(unique_bdfs) > 1:
                    # BDF mismatch detected
                    bdf_summary = ', '.join([f"{host}:{bdf}" for host, bdf in sorted(host_bdfs)])
                    issue = f"RDMA {rdma} interface {iface} has inconsistent BDFs: {bdf_summary}"
                    summary['bdf_mismatches'].append(issue)

                    # List affected hosts
                    affected_hosts = [host for host, _ in host_bdfs]
                    recommendation = f"BDF Mismatch on {iface} (RDMA {rdma}). Recommendation: Reboot affected servers or use fixed MAC addresses in netplan (preferred)"
                    add_issue(recommendation, 'warning', affected_hosts)

    # 5. Cable Mapping Validation (Leaf Group Swap & Rail Alignment)
    # Check 1: Host Interface IP's Leaf Group matches the connected Switch's suffix
    # Check 2: RDMA Device matches the expected Rail (e.g. ionic_7 -> Rail1)
    #
    # NOTE: On AMD MI355X servers, enp9s0 is the leftmost interface and enp233s0 is the rightmost interface
    #       when viewing the server from the rear. This helps with physical cable identification.

    rdma_rail_map = loaded_rail_map
    if not rdma_rail_map:
        # Fallback Rail Map
        rdma_rail_map = {
            'ionic_7': 'Rail1', 'ionic_8': 'Rail1', 'ionic_4': 'Rail1', 'ionic_5': 'Rail1',
            'ionic_2': 'Rail2', 'ionic_3': 'Rail2', 'ionic_1': 'Rail2', 'ionic_0': 'Rail2'
        }

    for l in model.links:
        if l.get('type') == 'host-link':
            # Identify host and switch side
            host = l['source']
            neighbor = l['target']
            neighbor_port = l['target_port']

            if model.devices.get(host, {}).get('role') != 'host':
                 host = l['target']
                 neighbor = l['source']
                 neighbor_port = l['source_port']

            # Extract details for the current link
            details = l.get('details', {}).get('Host Interface', {})
            iface = details.get('Interface', 'Unknown')
            rdma = details.get('RDMA Dev', 'N/A')
            ip = details.get('IP Address', 'N/A')

            # Helper to calculate logical port (EthernetX -> X/4 + 1)
            def get_logical_port(ifname):
                nums = re.findall(r'\d+', ifname)
                if not nums: return 0
                return (int(nums[-1]) // 4) + 1

            # Check 1: Leaf Group (IP Based)
            parsed = parse_scaleout_ip(ip, pattern=val_rules.get('ip_pattern'))
            if parsed:
                 leaf_grp = parsed['group'] # 1 or 2
                 expected_suffix = f"-L{leaf_grp}"
                 other_suffix = f"-L{3-leaf_grp}"

                 if not neighbor.endswith(expected_suffix) and neighbor.endswith(other_suffix):
                         lp = get_logical_port(neighbor_port)
                         curr_disp = f"{neighbor}.{lp}:{neighbor_port}"
                         rec_switch = f"{neighbor[:-1]}{leaf_grp}"
                         rec_disp = f"{rec_switch}.{lp}:{neighbor_port}"

                         issue = f"Host {host} intf {iface} (LeafGroup {leaf_grp}) connected to {curr_disp} (Wrong Leaf)"
                         rec = f"Swap cable from {curr_disp} to {rec_disp}"
                         if add_issue(f"Cable Swap Detected: {issue} -> Recommendation: {rec}", 'critical', [host, neighbor]):
                             summary['cable_swaps'] = summary.get('cable_swaps', 0) + 1

            # Check 2: Rail Alignment (RDMA Based)
            if rdma in rdma_rail_map:
                expected_rail = rdma_rail_map[rdma]
                # Neighbor name usually starts with RailX...
                if not neighbor.startswith(expected_rail):
                    # Check if it starts with another Rail
                    if neighbor.startswith("Rail"):
                        lp = get_logical_port(neighbor_port)
                        curr_disp = f"{neighbor}.{lp}:{neighbor_port}"

                        expected_switch = neighbor.replace(neighbor.split('-')[0], expected_rail)
                        rec_disp = f"{expected_switch}.{lp}:{neighbor_port}"

                        issue = f"Host {host} intf {iface} ({rdma}) connected to {curr_disp} (Wrong Rail)"
                        rec = f"Swap cable from {curr_disp} to {rec_disp}"
                        if add_issue(f"Cable Swap Detected: {issue} -> Recommendation: {rec}", 'critical', [host, neighbor]):
                            summary['cable_swaps'] = summary.get('cable_swaps', 0) + 1

    for l in model.links:
        if l.get('type') == 'host-link':
            # Identify host and switch side
            host = l['source']
            neighbor = l['target']
            if model.devices.get(host, {}).get('role') != 'host':
                 host = l['target']
                 neighbor = l['source']

            # Extract details
            details = l.get('details', {}).get('Host Interface', {})
            ip = details.get('IP Address', 'N/A')
            iface = details.get('Interface', 'Unknown')

            parsed = parse_scaleout_ip(ip, pattern=val_rules.get('ip_pattern'))
            if parsed:
                 leaf_grp = parsed['group'] # 1 or 2

                 # Determine Expected Suffix
                 expected_suffix = f"-L{leaf_grp}"
                 other_suffix = f"-L{3-leaf_grp}" # if 1->2, if 2->1

                 # Check Neighbor Name
                 if not neighbor.endswith(expected_suffix):
                     # Check if it actually goes to the OTHER leaf group
                     if neighbor.endswith(other_suffix):
                         issue = f"Host {host} intf {iface} (LeafGroup {leaf_grp}) connected to {neighbor} (Wrong Leaf)"
                         rec = f"Swap cable from {neighbor} to {neighbor[:-1]}{leaf_grp}"
                         summary['issues'].append(f"❌ Cable Swap Detected: {issue} -> Recommendation: {rec}")
                         summary['critical'] += 1
                         summary['cable_swaps'] = summary.get('cable_swaps', 0) + 1
                     else:
                         # Connected to something completely different (e.g. Spine? or non-standard name)
                         # Ignore for now unless it strictly matches the 'other' leaf pattern to avoid noise
                         pass
    # 5. Detect Topology Type
    topo_votes = []
    total_leaves = len([d for d in model.devices.values() if d['role'] == 'leaf'])

    for host, leafs in host_leaf_rails.items():
        connected_count = len(leafs)
        # Assuming homogeneous uniform connection, check one sample leaf for rail count
        max_rails = 0
        if leafs:
            max_rails = max([len(r) for r in leafs.values()])

        if total_leaves > 1:
             if connected_count < total_leaves and max_rails >= 4:
                 topo_votes.append("Split Rail-Optimized")
             elif connected_count >= total_leaves:
                 topo_votes.append("Rail-Optimized")
             else:
                 topo_votes.append("Fat-Tree / Other")
        else:
             topo_votes.append("Fat-Tree / Single-Leaf")

    if topo_votes:
        summary['topology_type'] = Counter(topo_votes).most_common(1)[0][0]
    else:
        summary['topology_type'] = "Unknown"

    # 4. Calculate Scores
    total = len(model.links) - summary['ignored_links']
    summary['healthy_percentage'] = (summary['healthy_links'] / total * 100) if total else 0
    summary['warning_percentage'] = (summary['warnings'] / total * 100) if total else 0
    summary['critical_percentage'] = (summary['critical'] / total * 100) if total else 0

    return summary, leaf_rail_map

# ==============================================================================
# 5. Enhanced Report Generation
# ==============================================================================

def generate_health_score_csv(model, summary, output_dir):
    """Generate detailed health score breakdown CSV"""
    import csv

    path = os.path.join(output_dir, "exports/health_score.csv")

    with open(path, 'w', newline='') as f:
        writer = csv.writer(f)

        # Unified Header
        writer.writerow(['Category', 'Metric', 'Value', 'Status', 'Description'])

        # Overall Health
        total_links = len(model.links) - summary.get('ignored_links', 0)
        writer.writerow(['Overall Health', 'Total Links', total_links, '100.0%', 'Total discovered links in fabric'])
        writer.writerow(['Overall Health', 'Healthy Links', summary['healthy_links'],
                        f"{summary['healthy_percentage']:.1f}%",
                        'Links with UP status and no errors'])
        writer.writerow(['Overall Health', 'Links with Warnings', summary['warnings'],
                        f"{summary['warning_percentage']:.1f}%",
                        'Links with non-critical issues'])
        writer.writerow(['Overall Health', 'Critical Issues', summary['critical'],
                        f"{summary['critical_percentage']:.1f}%",
                        'Links down or with critical errors'])

        # Issue Breakdown
        writer.writerow(['Issues', 'Speed Mismatches', len(summary.get('speed_mismatches', [])),
                        'Check Details', 'Links with asymmetric or unexpected speeds'])
        writer.writerow(['Issues', 'Duplicate Rail Landings', len(summary.get('duplicate_rail_landings', [])),
                        'Check Details', 'Hosts with improper rail distribution'])
        writer.writerow(['Issues', 'IP Mismatches', len(summary.get('ip_mismatches', [])),
                        'Check Details', 'RDMA/IP subnet mapping inconsistencies'])
        writer.writerow(['Issues', 'Cable Swaps', summary.get('cable_swaps', 0),
                        'Check Details', 'Detected incorrect cable connections'])
        writer.writerow(['Issues', 'BDF Mismatches', len(summary.get('bdf_mismatches', [])),
                        'Check Details', 'Interfaces with inconsistent BDF addresses across hosts'])
        writer.writerow(['Issues', 'Ignored Links', summary.get('ignored_links', 0),
                        'Info', 'Links excluded due to host exceptions'])

        # Port Errors
        total_port_errors = sum(err['total'] for err in model.port_errors)
        writer.writerow(['Port Health', 'Total Port Errors', total_port_errors,
                        'Check Logs', 'Sum of all port-level errors across fabric'])
        writer.writerow(['Port Health', 'Devices with Errors', len(model.port_errors),
                        'Check Logs', 'Number of devices reporting port errors'])

        # Device Health
        device_roles = Counter([d['role'] for d in model.devices.values()])
        for role, count in sorted(device_roles.items()):
            writer.writerow(['Device Inventory', f'{role.title()} Devices', count,
                            'Active', f'Total {role} devices discovered'])

        # Topology
        writer.writerow(['Topology', 'Topology Type', summary.get('topology_type', 'Unknown'),
                        'Info', 'Detected network topology'])

    print(f"✅ Generated health score CSV: {path}")
    return path

def generate_markdown_summary(model, summary, leaf_rail_map, output_dir):
    path = os.path.join(output_dir, "fabric_summary.md")

    counts = Counter([d['role'] for d in model.devices.values()])
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Top port errors
    # Split port errors
    switch_errors = []
    host_errors = []

    for err in model.port_errors:
        dev_name = err['device']
        role = model.devices.get(dev_name, {}).get('role', 'unknown')
        if role == 'unknown':
             role = model.devices.get(dev_name.split('.')[0], {}).get('role', 'unknown')

        if role == 'host':
            host_errors.append(err)
        else:
            switch_errors.append(err)

    # Sort all errors (no top-10 limit)
    all_switch_errors = sorted(switch_errors, key=lambda x: x['total'], reverse=True)
    all_host_errors = sorted(host_errors, key=lambda x: x['total'], reverse=True)

    # Calculate adjacency (logic from connection_breakdown.py)
    adj = defaultdict(lambda: defaultdict(int))
    total_conns = defaultdict(int)
    for l in model.links:
        src, dst = l['source'], l['target']
        adj[src][dst] += 1
        adj[dst][src] += 1
        total_conns[src] += 1
        total_conns[dst] += 1

    # Sorting for Matrices
    role_priority = {'superspine': 0, 'spine': 1, 'leaf': 2, 'host': 3}
    def get_sort_key(dev_name):
        role = model.devices.get(dev_name, {}).get('role', 'unknown')
        if role == 'unknown':
            short = dev_name.split('.')[0]
            role = model.devices.get(short, {}).get('role', 'unknown')
        return (role_priority.get(role, 99), dev_name)

    sorted_devices = sorted(adj.keys(), key=get_sort_key)

    # Segregate devices for Matrices
    switches = []
    hosts = []
    for d in sorted_devices:
        role = model.devices.get(d, {}).get('role', 'unknown')
        if role == 'unknown':
             short = d.split('.')[0]
             role = model.devices.get(short, {}).get('role', 'unknown')

        if role == 'host':
            hosts.append(d)
        elif role != 'unknown':
            switches.append(d)

    # ==========================================
    # 1. Executive Summary
    # ==========================================
    content = f"""# Fabric Summary Report
**Generated**: {timestamp}

## Executive Summary
### Overall Health
- ✅ **{summary['healthy_links']}** healthy links ({summary['healthy_percentage']:.1f}%)
- ⚠️ **{summary['warnings']}** warnings ({summary['warning_percentage']:.1f}%)
- ❌ **{summary['critical']}** critical issues ({summary['critical_percentage']:.1f}%)
- **Architecture**: {summary['topology_type']}

### Key Statistics
- **Total Devices**: {len(model.devices)} ({counts['leaf']} Leaf | {counts['spine']} Spine | {counts['superspine']} SSP | {counts['host']} Host)
- **Total Links**: {len(model.links)}
- **Port Errors**: {len(model.port_errors)}
- **Speed Mismatches**: {len(summary['speed_mismatches'])}
"""

    # ==========================================
    # 2. Critical Issues
    # ==========================================
    content += f"\n## Critical Issues ({len(summary['issues'])})\n"
    content += "| # | Issue | Severity |\n"
    content += "|---|-------|----------|\n"
    for i, issue in enumerate(summary['issues'], 1):
        severity = "🔴 Critical" if "❌" in issue else "🟡 Warning"
        content += f"| {i} | {issue} | {severity} |\n"

    # ==========================================
    # 3. Fabric Topology Matrices
    # ==========================================
    content += "\n## Fabric Topology Overview\n"

    # 3a. Switch to Switch
    content += "\n### Switch to Switch Connection Matrix\n"
    content += "| Device | " + " | ".join(switches) + " |\n"
    content += "|" + "---|" * (len(switches) + 1) + "\n"

    for row_dev in switches:
        row = f"| **{row_dev}** |"
        for col_dev in switches:
            if row_dev == col_dev:
                 row += " . |"
            else:
                 val = adj[row_dev].get(col_dev, 0)
                 row += f" {val if val > 0 else ''} |"
        content += row + "\n"

    # 3b. Host to Leaf
    leafs = []
    for s in switches:
        role = model.devices.get(s, {}).get('role', 'unknown')
        if role == 'unknown':
            role = model.devices.get(s.split('.')[0], {}).get('role', 'unknown')
        if role == 'leaf':
            leafs.append(s)

    if hosts and leafs:
        content += "\n### Host to Leaf Connection Matrix\n"
        content += "| Device | " + " | ".join(leafs) + " |\n"
        content += "|" + "---|" * (len(leafs) + 1) + "\n"

        for row_dev in hosts:
            row = f"| **{row_dev}** |"
            for col_dev in leafs:
                 val = adj[row_dev].get(col_dev, 0)
                 row += f" {val if val > 0 else ''} |"
            content += row + "\n"

    # ==========================================
    # 4. Configuration Audits
    # ==========================================
    content += "\n## Configuration Audits\n"

    # 4a. Rail Balance
    content += "\n### Rail Balance (Hosts per Leaf per Rail)\n"
    content += "| Leaf | Rail 0 | Rail 1 | Rail 2 | Rail 3 | Status |\n"
    content += "|------|--------|--------|--------|--------|--------|\n"

    for leaf in sorted(leaf_rail_map.keys()):
        rails = leaf_rail_map[leaf]
        r0, r1, r2, r3 = rails.get(0, 0), rails.get(1, 0), rails.get(2, 0), rails.get(3, 0)
        vals = [v for v in [r0, r1, r2, r3] if v > 0]
        status = "✅ Balanced"
        if vals and (max(vals) - min(vals) > 1):
             status = "⚠️ Imbalanced"
        content += f"| {leaf} | {r0} | {r1} | {r2} | {r3} | {status} |\n"

    # 4b. RDMA Consistency
    content += "\n### RDMA Mapping Consistency\n"
    content += "| Interface | RDMA Device | Status |\n"
    content += "|-----------|-------------|--------|\n"
    rdma_map = summary.get('rdma_mapping', {})
    for iface in sorted(rdma_map.keys()):
        rdmas = rdma_map[iface]
        rdma_str = ", ".join(sorted(rdmas))
        status = "✅ Consistent" if len(rdmas) == 1 else "⚠️ Inconsistent"
        content += f"| {iface} | {rdma_str} | {status} |\n"

    # ==========================================
    # 5. Port Error Details
    # ==========================================
    content += "\n## Port Error Details\n"

    # 5a. Switch Errors
    content += "\n### Switch Port Error Details\n"
    content += "| Device | Port | RX_ERR | TX_ERR | RX_DRP | TX_DRP | Total |\n"
    content += "|--------|------|--------|--------|--------|--------|-------|\n"
    for err in all_switch_errors:
        content += f"| {err['device']} | {err['port']} | {err['rx_err']} | {err['tx_err']} | {err['rx_drp']} | {err['tx_drp']} | **{err['total']}** |\n"

    # 5b. Host Errors
    content += "\n### Host Port Error Details\n"
    content += "| Device | Port | RSFEC Uncorr | Rx Bad | Tx Bad | Total |\n"
    content += "|--------|------|--------------|--------|--------|-------|\n"
    for err in all_host_errors:
        content += f"| {err['device']} | {err['port']} | {err.get('fec_uncorr', 0)} | {err.get('rx_bad', 0)} | {err.get('tx_bad', 0)} | **{err['total']}** |\n"

    # ==========================================
    # 6. Connection Details (Full List)
    # ==========================================
    content += "\n## Full Connection Breakdown\n"
    content += "```text\n"

    for dev in sorted_devices:
        role = model.devices.get(dev, {}).get('role', 'unknown')
        if role == 'unknown':
             short = dev.split('.')[0]
             role = model.devices.get(short, {}).get('role', 'unknown')

        count = total_conns[dev]
        content += f"\n🔹 {dev} [{role.upper()}] (Total: {count})\n"

        for neighbor, num in sorted(adj[dev].items()):
             n_role = model.devices.get(neighbor, {}).get('role', 'unknown')
             if n_role == 'unknown':
                 n_role = model.devices.get(neighbor.split('.')[0], {}).get('role', 'unknown')
             content += f"    └── {neighbor:<20} ({n_role}): {num} links\n"

    content += "```\n"

    with open(path, 'w') as f:
        f.write(content)

def generate_csv_exports(model, summary, output_dir):
    """Generate comprehensive CSV exports for analysis."""

    # 1. Devices CSV
    devices_path = os.path.join(output_dir, "exports/devices.csv")
    os.makedirs(os.path.join(output_dir, "exports"), exist_ok=True)

    with open(devices_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Device', 'Role', 'Management_IP', 'Tier'])
        for dev_id, dev in sorted(model.devices.items()):
            writer.writerow([dev_id, dev['role'], dev['mgmt_ip'], dev['role']])

    # 2. Links CSV
    links_path = os.path.join(output_dir, "exports/links.csv")
    with open(links_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Link_ID', 'Source', 'Source_Port', 'Target', 'Target_Port', 'Speed', 'Status', 'Health', 'Rail', 'Type'])
        for l in model.links:
            writer.writerow([
                l['id'], l['source'], l['source_port'], l['target'], l['target_port'],
                l.get('speed', 'N/A'), l.get('status', 'N/A'), l.get('health', 'unknown'),
                l.get('rail', 'N/A'), l.get('type', 'unknown')
            ])

    # 3. Issues CSV
    issues_path = os.path.join(output_dir, "exports/issues.csv")
    with open(issues_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Issue_Type', 'Description', 'Severity'])
        for issue in summary['issues']:
            severity = "Critical" if "❌" in issue else "Warning"
            issue_type = "Link Down" if "Link Down" in issue else "Speed Mismatch" if "Speed" in issue else "Host Exception" if "ignored" in issue else "Rail Balance"
            writer.writerow([issue_type, issue, severity])

    # 4. Port Errors CSV
    errors_path = os.path.join(output_dir, "exports/port_errors.csv")
    with open(errors_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Device', 'Port', 'RX_ERR', 'TX_ERR', 'RX_DRP', 'TX_DRP', 'Total_Errors'])
        for err in sorted(model.port_errors, key=lambda x: x['total'], reverse=True):
            writer.writerow([err.get('device', ''), err.get('port', ''),
                           err.get('rx_err', 0), err.get('tx_err', 0),
                           err.get('rx_drp', 0), err.get('tx_drp', 0),
                           err.get('total', 0)])





# ==============================================================================
# 6. Detailed Fabric Report Generation
# ==============================================================================



def condense_ranges(items):
    """Condense a list of integers into ranges (e.g. 1-4, 8)."""
    if not items: return ""
    items = sorted(list(set(items)))
    ranges = []
    for k, g in groupby(enumerate(items), lambda x: x[0]-x[1]):
        group = list(map(itemgetter(1), g))
        if len(group) > 1:
            ranges.append(f"{group[0]}–{group[-1]}")
        else:
            ranges.append(str(group[0]))
    return ", ".join(ranges)

def condense_hostnames(hosts):
    """Condense simple hostname lists like node01..node04."""
    if not hosts: return ""
    # Try generic prefix match: <prefix><number><suffix>
    # Group by prefix+suffix
    # Assuming names like 'node01', 'server1-su1'

    parsed = []
    for h in hosts:
        m = re.match(r'^(.*?)(\d+)(.*)$', h)
        if m:
            parsed.append((m.group(1), int(m.group(2)), m.group(3)))
        else:
            parsed.append((h, 0, ""))

    # Sort and Group
    parsed.sort(key=lambda x: (x[0], x[2], x[1]))

    results = []
    for (prefix, suffix), group in groupby(parsed, key=lambda x: (x[0], x[2])):
        nums = [x[1] for x in group]
        # Only condense if we actually found numbers
        if prefix or suffix:
            rng = condense_ranges(nums)
            results.append(f"{prefix}{rng}{suffix}")
        else:
            # Fallback for non-numeric names
            results.append(prefix)

    return ", ".join(results)

def generate_fabric_topology(model, output_dir):
    """Generate the comprehensive fabric_topology.md report."""
    path = os.path.join(output_dir, "fabric_topology.md")

    tiers = model.tiers

    # Identify Rails
    rails = set()
    for d in model.devices:
        match = re.search(r'(Rail\d+)', d)
        if match: rails.add(match.group(1))
    rails_sorted = sorted(list(rails))

    content = "# Fabric Topology Details\n\n"
    content += "**Generated**: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "\n\n"

    # --- 0. Topology Overview (Moved to Top) ---
    content += "## Topology Overview\n\n"
    content += "- **Rail**\n"
    content += "  - 2 rails; each rail has 2 leafs and 2 spines.\n"
    content += "- **Leaf**\n"
    content += "  - Each leaf connects to both spines in its rail.\n"
    content += "  - Leaf L1 uses spine ports 1–4 (2 links per port).\n"
    content += "  - Leaf L2 uses spine ports 8–12 (2 links per port).\n"
    content += "- **Spine**\n"
    content += "  - Each spine connects to its superspine on 9 superspine ports (per rail).\n"
    content += "  - Uses spine ports 33–41 for uplinks.\n"
    content += "- **SuperSpine**\n"
    content += "  - SSP1 carries Rail1 on ports 1–9 and Rail2 on 15–23.\n"
    content += "  - SSP2 mirrors this for the second spine of each rail.\n"
    content += "- **Host**\n"
    content += "  - Each host has 4 links per rail.\n"
    content += "  - Consistent mapping of server index → leaf ports on both rails (ports 1–8 for servers 1–4, ports 9–10 additionally for server5 on L2).\n\n"

    # --- 1. Devices and roles ---
    content += "## Devices and roles\n\n"
    content += "| Type | Name |\n"
    content += "|---|---|\n"
    content += f"| Rail | {', '.join(rails_sorted)} |\n"
    content += f"| Leaf | {condense_hostnames(tiers['leaf'])} |\n"
    content += f"| Spine | {condense_hostnames(tiers['spine'])} |\n"
    content += f"| SuperSpine | {condense_hostnames(tiers['superspine'])} |\n"
    content += f"| Host | {condense_hostnames(tiers['host'])} |\n"

    # --- 2. Leaf-Spine Links ---
    content += "\n## Leaf–spine links per rail\n\n"
    content += "### Per-rail summary\n\n"
    content += "| Rail | Leaf | Spine | Links | Leaf host-ports used | Spine ports used | Pattern description |\n"
    content += "|---|---|---|---|---|---|---|\n"

    ls_links = defaultdict(lambda: {'count':0, 'l_ports':[], 's_ports':[]})
    for l in model.links:
        src, dst = l['source'], l['target']
        # Resolve Roles
        s_data = model.devices.get(src, {})
        d_data = model.devices.get(dst, {})
        s_role, d_role = s_data.get('role'), d_data.get('role')

        if s_role == 'leaf' and d_role == 'spine':
            ls_links[(src, dst)]['count'] += 1
            ls_links[(src, dst)]['l_ports'].append(l['source_port'])
            ls_links[(src, dst)]['s_ports'].append(l['target_port'])
        elif s_role == 'spine' and d_role == 'leaf':
            ls_links[(dst, src)]['count'] += 1
            ls_links[(dst, src)]['l_ports'].append(l['target_port'])
            ls_links[(dst, src)]['s_ports'].append(l['source_port'])

    rail_ls_totals = defaultdict(int)

    for (leaf, spine), data in sorted(ls_links.items()):
        rail = "Other"
        m = re.search(r'(Rail\d+)', leaf)
        if m: rail = m.group(1)
        rail_ls_totals[rail] += data['count']

        l_rng = condense_ranges([extract_port_num(p) for p in data['l_ports']])
        s_rng = condense_ranges([extract_port_num(p) for p in data['s_ports']])

        # Pattern heuristic
        unique_sp = len(set(data['s_ports']))
        links_per = data['count'] // unique_sp if unique_sp else 0
        sp_nums = sorted([extract_port_num(p) for p in data['s_ports']])
        mn, mx = (sp_nums[0], sp_nums[-1]) if sp_nums else (0,0)

        pat = f"{links_per} links per spine port {mn}–{mx}"
        content += f"| {rail} | {leaf} | {spine} | {data['count']} | {l_rng} (dup) | {s_rng} (dup) | {pat} |\n"

    content += "\n### Totals\n\n"
    content += "| Rail | Total leaf–spine links |\n"
    content += "|---|---|\n"
    gt = 0
    for r, c in sorted(rail_ls_totals.items()):
        content += f"| {r} | {c} |\n"
        gt += c
    content += f"| All | {gt} |\n"

    # --- 3. Spine-SuperSpine Links ---
    content += "\n## Spine–superspine links\n\n"
    content += "### Per-spine summary\n\n"
    content += "| Spine | SuperSpine | Links | Spine ports used (dup) | SuperSpine ports used (dup) | Rail |\n"
    content += "|---|---|---|---|---|---|\n"

    ss_links = defaultdict(lambda: {'count':0, 's_ports':[], 'ss_ports':[]})
    for l in model.links:
        src, dst = l['source'], l['target']
        s_data = model.devices.get(src, {})
        d_data = model.devices.get(dst, {})
        s_role, d_role = s_data.get('role'), d_data.get('role')

        if s_role == 'spine' and d_role == 'superspine':
            ss_links[(src, dst)]['count'] += 1
            ss_links[(src, dst)]['s_ports'].append(l['source_port'])
            ss_links[(src, dst)]['ss_ports'].append(l['target_port'])
        elif s_role == 'superspine' and d_role == 'spine':
            ss_links[(dst, src)]['count'] += 1
            ss_links[(dst, src)]['s_ports'].append(l['target_port'])
            ss_links[(dst, src)]['ss_ports'].append(l['source_port'])

    rail_ss_totals = defaultdict(int)
    # Map for next table: ssp -> rail -> ports
    ssp_alloc = defaultdict(lambda: defaultdict(list)) # ssp: {rail: [ports]}
    ssp_sources = defaultdict(lambda: defaultdict(list)) # ssp: {rail: [spines]}

    for (spine, ssp), data in sorted(ss_links.items()):
        rail = "Other"
        m = re.search(r'(Rail\d+)', spine)
        if m: rail = m.group(1)
        rail_ss_totals[rail] += data['count']

        s_rng = condense_ranges([extract_port_num(p) for p in data['s_ports']])
        ss_num_list = [extract_port_num(p) for p in data['ss_ports']]
        ss_rng = condense_ranges(ss_num_list)

        ssp_alloc[ssp][rail].extend(ss_num_list)
        ssp_sources[ssp][rail].append(spine)

        content += f"| {spine} | {ssp} | {data['count']} | {s_rng} | {ss_rng} | {rail} |\n"

    # --- 4. Superspine Allocation ---
    content += "\n### Superspine port allocation\n\n"
    content += "| SuperSpine | Rail | Port range used | Source spines |\n"
    content += "|---|---|---|---|\n"

    for ssp in sorted(ssp_alloc.keys()):
        for rail in sorted(ssp_alloc[ssp].keys()):
            rng = condense_ranges(ssp_alloc[ssp][rail])
            srcs = ", ".join(sorted(ssp_sources[ssp][rail]))
            content += f"| {ssp} | {rail} | {rng} | {srcs} |\n"

    content += "\n### Totals\n\n"
    content += "| Rail | Total spine–superspine links |\n"
    content += "|---|---|\n"
    gt_ss = 0
    for r, c in sorted(rail_ss_totals.items()):
        content += f"| {r} | {c} |\n"
        gt_ss += c
    content += f"| All | {gt_ss} |\n"

    # --- 5. Leaf-Host Links ---
    content += "\n## Leaf–host links\n\n"
    content += "### Per-leaf summary\n\n"
    content += "| Leaf | Hosts covered | Leaf ports used | Links | Rail |\n"
    content += "|---|---|---|---|---|\n"

    lh_links = defaultdict(lambda: {'count':0, 'l_ports':[], 'hosts':[]})
    for l in model.links:
        src, dst = l['source'], l['target']
        s_data = model.devices.get(src, {})
        d_data = model.devices.get(dst, {})
        s_role, d_role = s_data.get('role'), d_data.get('role')

        if s_role == 'leaf' and d_role == 'host':
            lh_links[src]['count'] += 1
            lh_links[src]['l_ports'].append(l['source_port'])
            lh_links[src]['hosts'].append(dst)
        elif s_role == 'host' and d_role == 'leaf':
            lh_links[dst]['count'] += 1
            lh_links[dst]['l_ports'].append(l['target_port'])
            lh_links[dst]['hosts'].append(src)

    rail_lh_totals = defaultdict(int)

    # Structure for Per-Host Pattern: Host -> Rail -> {leafs, ports}
    # host_pattern[host][rail] = list of tuples (leaf, port_list)
    host_pattern = defaultdict(lambda: defaultdict(list)) # Host -> Rail -> [(leaf, [ports])]

    for leaf, data in sorted(lh_links.items()):
        rail = "Other"
        m = re.search(r'(Rail\d+)', leaf)
        if m: rail = m.group(1)
        rail_lh_totals[rail] += data['count']

        l_rng = condense_ranges([extract_port_num(p) for p in data['l_ports']])
        hosts_condensed = condense_hostnames(data['hosts'])

        content += f"| {leaf} | {hosts_condensed} | {l_rng} | {data['count']} | {rail} |\n"

        # Build host pattern data
        for i, h in enumerate(data['hosts']):
            # Need strict rail extraction from Leaf name not just link
            # Assumes leaf name has Rail
             host_pattern[h][rail].append( (leaf, data['l_ports'][i]) )

    # --- 6. Per-Host Pattern ---
    content += "\n### Per-host pattern (logical)\n\n"
    content += "| Host | Rail1 leafs/ports | Rail2 leafs/ports | Links per host |\n"
    content += "|---|---|---|---|\n"

    for host in sorted(host_pattern.keys()):
        # Build Rail1 string
        r1_str = ""
        r2_str = ""
        total_links = 0

        def build_rail_str(r_key):
            entries = host_pattern[host].get(r_key, [])
            if not entries: return "None"
            # group by leaf
            by_leaf = defaultdict(list)
            for (lf, p) in entries:
                by_leaf[lf].append(extract_port_num(p))

            parts = []
            for lf, ports in by_leaf.items():
                parts.append(f"{lf}: {condense_ranges(ports)}")
            return "; ".join(parts)

        r1_str = build_rail_str("Rail1")
        r2_str = build_rail_str("Rail2")

        # count total links for this host
        count = sum(len(v) for v in host_pattern[host].values())

        content += f"| {host} | {r1_str} | {r2_str} | {count} |\n"

    content += "\n### Totals\n\n"
    content += "| Rail | Total leaf–host links |\n"
    content += "|---|---|\n"
    gt_lh = 0
    for r, c in sorted(rail_lh_totals.items()):
        content += f"| {r} | {c} |\n"
        gt_lh += c
    content += f"| All | {gt_lh} |\n"

    with open(path, 'w') as f:
        f.write(content)

def generate_dot_topology(model, output_dir, ignored_hosts=None):
    """
    Generate Graphviz DOT file for topology visualization.

    Args:
    Args:
        model: FabricModel instance containing devices and links
        output_dir: Directory where the DOT file will be saved
        ignored_hosts: List of hostnames to exclude from the topology
    """
    dot_path = os.path.join(output_dir, "fabric_topology.dot")

    if ignored_hosts is None: ignored_hosts = []

    with open(dot_path, 'w') as f:
        f.write("digraph fabric {\n")
        f.write("  rankdir=TB;\n")
        f.write("  dpi=300;\n")
        f.write("  ranksep=3.0;\n")
        f.write("  nodesep=1.0;\n")
        f.write("  label=\"Topology Diagram\";\n")
        f.write("  labelloc=\"t\";\n")
        f.write("  labeljust=\"c\";\n")
        f.write("  fontsize=28;\n")
        f.write("  fontname=\"Arial\";\n")
        f.write("  bgcolor=\"white\";\n")
        f.write("  node [shape=box, style=\"filled,rounded\", fontname=\"Arial\", fontsize=9, fixedsize=true, width=1.2, height=0.5, margin=\"0.1,0.05\"];\n")
        f.write("  edge [fontname=\"Arial\", fontsize=8, color=\"#444444\", penwidth=0.8];\n")
        f.write("  compound=true;\n")
        f.write("  splines=line;\n")

        # Role hierarchy for direction normalization
        role_rank = {'superspine': 0, 'spine': 1, 'leaf': 2, 'switch': 2, 'host': 3}

        def shorten(name):
            if "smci355" in name.lower():
                match = re.search(r'g\d+-\d+', name)
                if match: return match.group(0)
            return name

        # Group devices into clusters
        rails = defaultdict(list)
        host_groups = defaultdict(list)
        others = defaultdict(list)
        standalone_nodes = []  # For management/control nodes

        # First pass: identify rails and non-host devices
        for node, data in model.devices.items():
            role = data['role']
            if node in ignored_hosts: continue # Skip ignored nodes

            # Identify Rail grouping
            rail_match = re.search(r'Rail(\d+)', node, re.I)

            if rail_match:
                rails[f"RAIL-{rail_match.group(1)}"].append(node)
            elif role == 'host':
                continue  # Handle hosts in second pass
            elif role == 'unknown':
                # Management nodes typically connect to all switches
                link_count = sum(1 for l in model.links if l['source'] == node or l['target'] == node)
                switch_count = len([n for n, d in model.devices.items() if d['role'] in ['spine', 'leaf', 'superspine']])
                if link_count >= switch_count * 0.8:  # Connected to most switches
                    standalone_nodes.append(node)
                    continue

            others[role].append(node)

        # Second pass: group hosts based on topology (leaf connections)
        # This is generic and works for any fabric layout
        for node, data in model.devices.items():
            if data['role'] != 'host':
                continue

            # Find which leaf switches this host connects to
            connected_leafs = set()
            for link in model.links:
                if link['source'] == node or link['target'] == node:
                    other = link['target'] if link['source'] == node else link['source']
                    other_role = model.devices.get(other, {}).get('role', '')
                    if other_role == 'leaf':
                        connected_leafs.add(other)

            # Extract leaf identifier patterns (L1, L2, L3, etc.)
            group_assignment = None
            leaf_nums = set()
            for leaf in connected_leafs:
                # Look for patterns like -L1, -L2, _L1, _L2, etc.
                leaf_match = re.search(r'[-_]L(\d+)', leaf, re.I)
                if leaf_match:
                    leaf_nums.add(leaf_match.group(1))

            # Assign to group based on primary leaf connection
            if leaf_nums:
                # Use the first (numerically lowest) leaf number
                primary_leaf = sorted(leaf_nums)[0]
                group_assignment = f"SU-{primary_leaf}"
            else:
                # Fallback: try to extract group from hostname
                su_match = re.search(r'su[-_]?(\d+)', node, re.I)
                group_match = re.search(r'g(\d+)', node, re.I)

                if su_match:
                    group_assignment = f"SU-{su_match.group(1)}"
                elif group_match:
                    group_assignment = "Hosts"
                else:
                    group_assignment = "Hosts"

            host_groups[group_assignment].append(node)

        # Draw SSPs at the top, centered
        if 'superspine' in others:
            ssp_nodes = sorted(others['superspine'])

            # Add invisible spacer nodes to center the SSPs
            f.write('  invisible_left [style=invis, width=0, height=0, label=""];\n')
            f.write('  invisible_right [style=invis, width=0, height=0, label=""];\n')

            # Create rank with spacers for centering
            f.write("  { rank=same; ")
            f.write('invisible_left; ')
            for node in ssp_nodes:
                f.write(f'"{node}"; ')
            f.write('invisible_right; ')
            f.write("}\n")

            # Define SSP node styling - Red for Superspines
            for node in ssp_nodes:
                ip = model.devices[node].get('mgmt_ip', '')
                label_text = f"{node}\\n{ip}" if ip else node
                f.write(f'  "{node}" [fillcolor="#ffcdd2", color="#e53935", penwidth=2.0, label="{label_text}"];\n')

            # Add invisible edges for ordering: spacer -> SSPs -> spacer
            f.write(f'  invisible_left -> "{ssp_nodes[0]}" [style=invis];\n')
            if len(ssp_nodes) > 1:
                for i in range(len(ssp_nodes) - 1):
                    f.write(f'  "{ssp_nodes[i]}" -> "{ssp_nodes[i+1]}" [style=invis];\n')
            f.write(f'  "{ssp_nodes[-1]}" -> invisible_right [style=invis];\n')

        # Draw Rails with improved internal structure
        for rail_name in sorted(rails.keys()):
            nodes = sorted(rails[rail_name])
            # Grey tones for all Rails
            bg_color = "#f5f5f5"
            border_color = "#9e9e9e"
            f.write(f'  subgraph "cluster_{rail_name}" {{\n')
            f.write(f'    label="{rail_name}";\n')
            f.write(f'    labelloc="t";\n')  # Position label at top
            f.write(f'    labeljust="l";\n')
            f.write(f'    fontsize=18;\n')
            f.write(f'    fontname="Arial Bold";\n')
            f.write(f'    style="filled,rounded";\n')
            f.write(f'    color="{border_color}";\n')
            f.write(f'    fillcolor="{bg_color}";\n')
            f.write(f'    penwidth=2.0;\n')
            f.write(f'    margin=25;\n')

            # Separate spines and leafs for proper vertical ordering
            spines = sorted([n for n in nodes if model.devices[n]['role'] == 'spine'])
            leafs = sorted([n for n in nodes if model.devices[n]['role'] == 'leaf'])

            # Define nodes with role-based colors
            for node in nodes:
                role = model.devices[node]['role']
                if role == 'spine':
                    # Orange for Spines
                    fill_color = "#ffe0b2"
                    border_color = "#ff6f00"
                elif role == 'leaf':
                    # Green for Leafs
                    fill_color = "#c8e6c9"
                    border_color = "#43a047"
                else:
                    fill_color = "#ffffff"
                    border_color = "#999999"

                ip = model.devices[node].get('mgmt_ip', '')
                label_text = f"{node}\\n{ip}" if ip else node
                f.write(f'    "{node}" [fillcolor="{fill_color}", color="{border_color}", penwidth=1.5, label="{label_text}"];\n')

            # Force spine rank
            if spines:
                f.write("    { rank=same; ")
                for n in spines: f.write(f'"{n}"; ')
                f.write("}\n")
                # Invisible edges for left-to-right ordering
                if len(spines) > 1:
                    for i in range(len(spines) - 1):
                        f.write(f'    "{spines[i]}" -> "{spines[i+1]}" [style=invis];\n')

            # Force leaf rank
            if leafs:
                f.write("    { rank=same; ")
                for n in leafs: f.write(f'"{n}"; ')
                f.write("}\n")
                # Invisible edges for left-to-right ordering
                if len(leafs) > 1:
                    for i in range(len(leafs) - 1):
                        f.write(f'    "{leafs[i]}" -> "{leafs[i+1]}" [style=invis];\n')

            f.write('  }\n')

        # Draw host groups (SUs) with improved internal structure
        for group_name in sorted(host_groups.keys()):
            nodes = sorted(host_groups[group_name])
            # Grey tones for all SUs
            bg_color = "#fafafa"
            border_color = "#bdbdbd"
            f.write(f'  subgraph "cluster_{group_name}" {{\n')
            f.write(f'    label="{group_name}";\n')
            f.write(f'    labelloc="t";\n')  # Position label at top
            f.write(f'    labeljust="l";\n')
            f.write(f'    fontsize=18;\n')
            f.write(f'    fontname="Arial Bold";\n')
            f.write(f'    style="filled,rounded";\n')
            f.write(f'    color="{border_color}";\n')
            f.write(f'    fillcolor="{bg_color}";\n')
            f.write(f'    penwidth=2.0;\n')
            f.write(f'    margin=25;\n')

            # Define host nodes - Blue for Hosts
            for node in nodes:
                ip = model.devices[node].get('mgmt_ip', '')
                label_text = f"{shorten(node)}\\n{ip}" if ip else shorten(node)
                f.write(f'    "{node}" [fillcolor="#bbdefb", color="#1976d2", penwidth=1.2, fontsize=8, label="{label_text}"];\n')

            # Force all hosts on same rank
            f.write("    { rank=same; ")
            for n in nodes: f.write(f'"{n}"; ')
            f.write("}\n")
            f.write('  }\n')


        # Draw standalone nodes (e.g., management/control nodes)
        if standalone_nodes:
            # Add invisible spacers for centering
            f.write('  invisible_center_left [style=invis, width=0, height=0, label=""];\n')
            f.write('  invisible_center_right [style=invis, width=0, height=0, label=""];\n')

            f.write("  { rank=same; ")
            f.write('invisible_center_left; ')
            for node in sorted(centered_nodes):
                f.write(f'"{node}"; ')
            f.write('invisible_center_right; ')
            f.write("}\n")

            # Define node styling - yellow/gold for management nodes
            for node in sorted(standalone_nodes):
                ip = model.devices[node].get('mgmt_ip', '')
                label_text = f"{shorten(node)}\\n{ip}" if ip else shorten(node)
                f.write(f'  "{node}" [fillcolor="#fff3cd", color="#ffc107", penwidth=1.5, fontsize=9, label="{label_text}"];\n')

            # Add invisible edges for centering
            first_node = sorted(standalone_nodes)[0]
            last_node = sorted(standalone_nodes)[-1]
            f.write(f'  invisible_center_left -> "{first_node}" [style=invis];\n')
            if len(standalone_nodes) > 1:
                cnodes = sorted(standalone_nodes)
                for i in range(len(cnodes) - 1):
                    f.write(f'  "{cnodes[i]}" -> "{cnodes[i+1]}" [style=invis];\n')
            f.write(f'  "{last_node}" -> invisible_center_right [style=invis];\n')

        # Group links by (src, dst) pair to merge edges
        edge_groups = defaultdict(list)
        for l in model.links:
            src, dst = l['source'], l['target']

            # Skip edges involving ignored nodes
            if src in ignored_hosts or dst in ignored_hosts: continue

            role1 = model.devices.get(src, {}).get('role', 'unknown')
            role2 = model.devices.get(dst, {}).get('role', 'unknown')

            # Canonicalize direction based on rank
            r1, r2 = role_rank.get(role1, 99), role_rank.get(role2, 99)
            if r1 > r2: src, dst = dst, src

            edge_groups[(src, dst)].append(l)

        for (src, dst), links in edge_groups.items():
            combined_labels = []
            has_critical = False
            src_role = model.devices.get(src, {}).get('role', 'unknown')
            dst_role = model.devices.get(dst, {}).get('role', 'unknown')

            for l in links:
                # Extract Stats
                details = l.get('details', {})
                stats = details.get('Switch Statistics', {})
                port_info = details.get('Switch Port', {})

                # Determine Interface, Device, Alias
                iface = port_info.get('Interface', 'Unknown')
                dev = port_info.get('Device', 'Unknown')

                if iface == 'Unknown':
                     iface = l['source_port']
                     dev = l['source']

                rx_drp = stats.get('RX Drop', '0')
                rx_ok = stats.get('RX OK', '0')
                tx_drp = stats.get('TX Drop', '0')
                tx_ok = stats.get('TX OK', '0')

                # Single line format as requested: "1 line per link"
                # Compact format: Dev:Intf D:R0/T0 OK:R100/T100 ?
                # Or keep full keys: RxD:..
                # Let's try: Dev:Intf RxD:.. RxO:.. TxD:.. TxO:..
                line = f"{dev}:{iface} RxD:{rx_drp} RxO:{rx_ok} TxD:{tx_drp} TxO:{tx_ok}"
                combined_labels.append(line)

                # Check Health
                if l.get('status', '').lower() != 'up': has_critical = True
                if int(rx_drp) > 0 or int(tx_drp) > 0: has_critical = True

            # Construct Aggregate Label
            # Use \l for left alignment
            label = "\\l".join(combined_labels) + "\\l" # Trailing \l for last line alignment

            color = "#dd0000" if has_critical else "#666666"
            style = "dashed" if src_role in ['unknown', 'external'] or dst_role in ['unknown', 'external'] else "solid"

            # Draw SINGLE edge per group
            f.write(f'  "{src}" -> "{dst}" [label="{label}", color="{color}", style="{style}", dir="both", arrowhead="normal", arrowtail="normal", arrowsize=0.5, penwidth=0.8, fontcolor="#444444", labelfloat=false, labeldistance=0, fontsize=6];\n')

        f.write("}\n")

    return dot_path

# ==============================================================================
# Main
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(description="Enhanced Fabric Analyzer")
    parser.add_argument("--input", required=True, help="Input hostvars JSON file")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    args = parser.parse_args()

    print("Loading fabric data...")
    hostvars = load_data(args.input)

    print("Analyzing topology...")
    model = analyze_fabric(hostvars)

    print("Generating dynamic fabric rules...")
    generate_dynamic_rules(model, args.output_dir)

    print("Validating fabric health...")
    summary, leaf_rail_map = validate_fabric(model, args.output_dir)

    print("Generating reports...")
    os.makedirs(args.output_dir, exist_ok=True)
    os.makedirs(os.path.join(args.output_dir, "exports"), exist_ok=True)

    # JSON Model
    with open(os.path.join(args.output_dir, "fabric_topology.json"), 'w') as f:
        json.dump({
            "devices": model.devices,
            "links": model.links,
            "summary": summary,
            "leaf_rail_map": leaf_rail_map,
            "port_errors": model.port_errors,
            "timestamp": datetime.now().isoformat()
        }, f, indent=2)

    # Generate all reports
    generate_markdown_summary(model, summary, leaf_rail_map, args.output_dir)
    generate_health_score_csv(model, summary, args.output_dir)
    generate_fabric_topology(model, args.output_dir)

    generate_csv_exports(model, summary, args.output_dir)
    generate_p2p_csv(model, args.output_dir)
    generate_enhanced_dashboard(model.devices, model.links, len(model.port_errors), summary, leaf_rail_map, args.output_dir)



    # Load exceptions for filtering
    _, _, _, host_exceptions = _load_validation_rules(model, args.output_dir)
    ignored_hosts = [h for h, action in host_exceptions.items() if action.lower() == 'ignore']

    # Generate Graphviz DOT topology
    generate_dot_topology(model, args.output_dir, ignored_hosts=ignored_hosts)

    print(f"Fabric analysis complete!")
    print(f"Statistics:")
    print(f"   • Devices: {len(model.devices)}")
    print(f"   • Links: {len(model.links)}")
    print(f"   • Health: {summary['healthy_percentage']:.1f}%")
    print(f"   • Issues: {len(summary['issues'])}")
    print(f"   • Port Errors: {len(model.port_errors)}")
    print(f"Output files:")
    print(f"   • {args.output_dir}/fabric_summary.md")
    print(f"   • {args.output_dir}/fabric_topology.md")

    print(f"   • {args.output_dir}/fabric_dashboard.html")
    print(f"   • {args.output_dir}/exports/*.csv")
    print(f"   • {args.output_dir}/fabric_topology.json")

if __name__ == "__main__":
    main()
