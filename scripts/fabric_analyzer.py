#!/usr/bin/env python3
"""
Enhanced Fabric Analyzer & Visualization Engine
With Advanced Analytics, Multi-format Exports, and Rich Visualizations
"""

import json
import argparse
import sys
import os
import csv
from collections import defaultdict, Counter
from datetime import datetime
import statistics
import re

# ==============================================================================
# 1. Data Loading & Normalization
# ==============================================================================

def load_data(input_file):
    with open(input_file, 'r') as f:
        return json.load(f)

def extract_port_number(ifname):
    """Extract numeric port ID for sorting."""
    nums = re.findall(r'\d+', ifname)
    return int(nums[-1]) if nums else 0

def get_safe_value(data, key):
    """Safely extract value from data which might be a dict with 'value' key or a direct value."""
    val = data.get(key)
    if isinstance(val, dict):
        return val.get('value')
    return val

# ==============================================================================
# 2. Topology Construction
# ==============================================================================

class FabricModel:
    def __init__(self):
        self.devices = {}
        self.links = []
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

        for l in self.links:
            if l['id'] == link_id:
                # Merge details if provided
                if 'details' in kwargs:
                    if 'details' not in l:
                        l['details'] = {}
                    l['details'].update(kwargs['details'])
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

# ==============================================================================
# 6. CSV Exports
# ==============================================================================

def generate_p2p_csv(model, output_dir):
    """Generate Point-to-Point connections CSV."""
    p2p_path = os.path.join(output_dir, "exports/connections_p2p.csv")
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

            # Helper to format port columns
            def fmt_port(node, raw_port, role):
                # Host logic: Port=Name, PortName=""
                if 'Host' in role:
                    return raw_port, ""

                # Switch logic: Port=ID, PortName=Name
                # Infer ID from EthernetX -> (X // 8) + 1
                match = re.search(r'Ethernet(\d+)', raw_port)
                if match:
                    val = int(match.group(1))
                    pid = (val // 8) + 1
                    return str(pid), raw_port

                # Fallback for unknown switch port formats
                return raw_port, raw_port

            a_pid, a_pname = fmt_port(a_node, a_port_raw, a_role)
            z_pid, z_pname = fmt_port(z_node, z_port_raw, z_role)

            writer.writerow([a_node, a_pid, a_pname, a_role, z_node, z_pid, z_pname, z_role])


# ==============================================================================
# 3. Analysis Logic
# ==============================================================================

def analyze_fabric(hostvars):
    model = FabricModel()

    # Phase 1: Ingest Hosts
    for hostname, vars in hostvars.items():
        # Normalize hostname
        hostname = hostname.split('.')[0]

        if 'ubuntu_servers' in vars.get('group_names', []):
            mgmt_ip = vars.get('ansible_host', vars.get('ansible_ssh_host', ''))
            model.add_device(hostname, 'host', mgmt_ip)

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

                    # 1. basic Identity
                    identity.update({
                        'Hostname': hostname,
                        'Interface': if_name,
                        'BDF': bdf,
                        'MAC Address': net_info.get('mac', 'N/A'),
                        'RDMA Dev': net_info.get('rdma_dev', 'N/A'),
                        'IP Address': net_info.get('ip', 'N/A'),
                        'Status': 'Active'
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
    for hostname, vars in hostvars.items():
        # Normalize hostname
        hostname = hostname.split('.')[0]

        if 'switch_servers' in vars.get('group_names', []):
            role = 'switch'
            if 'SSP' in hostname or 'superspine' in hostname.lower(): role = 'superspine'
            elif '-S' in hostname or 'spine' in hostname.lower(): role = 'spine'
            elif '-L' in hostname or 'leaf' in hostname.lower(): role = 'leaf'

            mgmt_ip = vars.get('ansible_host', '')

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

            metadata = {'ports': port_matrix}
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

                    for p in port_matrix:
                        if p['interface'] == local_if:
                            speed = p.get('speed', 'Unknown')
                            status = p.get('link_status', 'Unknown')

                            # Extract Stats
                            port_stats['RX Error'] = p.get('RX_ERR', '0')
                            port_stats['TX Error'] = p.get('TX_ERR', '0')
                            port_stats['RX Drop'] = p.get('RX_DRP', '0')
                            port_stats['TX Drop'] = p.get('TX_DRP', '0')
                            port_stats['RX Overrun'] = p.get('RX_OVR', '0')
                            port_stats['TX Overrun'] = p.get('TX_OVR', '0')
                            port_stats['RX OK'] = p.get('RX_OK', '0')
                            port_stats['TX OK'] = p.get('TX_OK', '0')
                            port_stats['RX BPS'] = p.get('RX_BPS', '0')
                            port_stats['TX BPS'] = p.get('TX_BPS', '0')
                            port_stats['RX Util'] = p.get('RX_UTIL', '0')
                            port_stats['TX Util'] = p.get('TX_UTIL', '0')
                            break

                    details = {}

                    # Group LLDP info into Chassis Details
                    chassis_details = {}
                    for k, v in neighbor.items():
                        if k not in ['local_if', 'remote_device', 'remote_port', 'remote_desc']:
                            chassis_details[k] = v

                    if chassis_details:
                         details['Chassis Details'] = chassis_details

                    # Port Details
                    port_details = {
                        'Interface': local_if,
                        'Remote Port': remote_port,
                        'Remote Description': neighbor.get('remote_desc', 'N/A'),
                        'Speed': speed,
                        'Status': status
                    }
                    details['Switch Port'] = port_details

                    if port_stats:
                        details['Switch Statistics'] = port_stats

                    model.add_link(hostname, local_if, remote, remote_port,
                                   speed=speed, status=status, type='switch-link',
                                   details=details)

    return model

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

def validate_fabric(model):
    summary = {
        'healthy_links': 0,
        'warnings': 0,
        'critical': 0,
        'issues': [],
        'speed_mismatches': [],
        'duplicate_rail_landings': []
    }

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
                if count == 4:
                    # Intended Split Rail-Optimized Topology
                    # Do not flag as warning, maybe log as info if needed, but definitely not a Duplicate Rail Warning
                    pass
                else:
                    issue = f"Host {host}: {count} rails land on {leaf} (rails: {sorted(rails)})"
                    summary['duplicate_rail_landings'].append(issue)
                    summary['issues'].append(f"⚠️ Duplicate Rail Landing: {issue}")
                    summary['warnings'] += 1

    # 2. Link Health & Speed Mismatch
    link_speed_map = defaultdict(list)  # link_id -> [speeds reported]

    for l in model.links:
        if l.get('status', 'up').lower() not in ['up', 'connected']:
             summary['critical'] += 1
             l['health'] = 'critical'
             summary['issues'].append(f"❌ Link Down: {l['id']}")
        else:
             summary['healthy_links'] += 1
             l['health'] = 'healthy'

        # Track speeds for mismatch detection
        speed = str(l.get('speed', 'Unknown'))
        if speed != 'Unknown':
            # Create normalized link ID for bidirectional matching
            n1, n2 = sorted([l['source'], l['target']])
            base_link = f"{n1}<->{n2}"
            link_speed_map[base_link].append((l['id'], speed))

    # Detect speed mismatches
    for base_link, speed_records in link_speed_map.items():
        if len(speed_records) > 1:
            speeds = [s[1] for s in speed_records]
            if len(set(speeds)) > 1:
                issue = f"{base_link}: Asymmetric speeds {speeds}"
                summary['speed_mismatches'].append(issue)
                summary['issues'].append(f"⚠️ Speed Mismatch: {issue}")
                summary['warnings'] += 1

    # 3. RDMA Consistency Check
    # Map: Interface Name -> set(RDMA Devices)
    iface_rdma_map = defaultdict(set)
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

            if iface and rdma and rdma != 'N/A':
                 iface_rdma_map[iface].add(rdma)

    summary['rdma_mapping'] = {k: list(v) for k, v in iface_rdma_map.items()}
    for iface, rdmas in iface_rdma_map.items():
        if len(rdmas) > 1:
            issue = f"Interface {iface} maps to multiple RDMA devices: {sorted(rdmas)}"
            summary['issues'].append(f"⚠️ Inconsistent RDMA Mapping: {issue}")
            summary['warnings'] += 1

    # 4. Detect Topology Type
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
    total = len(model.links)
    summary['healthy_percentage'] = (summary['healthy_links'] / total * 100) if total else 0
    summary['warning_percentage'] = (summary['warnings'] / total * 100) if total else 0
    summary['critical_percentage'] = (summary['critical'] / total * 100) if total else 0

    return summary, leaf_rail_map

# ==============================================================================
# 5. Enhanced Report Generation
# ==============================================================================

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
    content = f"""# Fabric Health Summary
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
- **Ports with Errors**: {len(model.port_errors)}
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
    content += "\n### RDMA Custom Mapping Consistency\n"
    content += "| Interface | Mapped RDMA Device | Status |\n"
    content += "|-----------|--------------------|--------|\n"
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
    content += "| Device | Port | FEC Uncorr | Rx Bad | Tx Bad | Total |\n"
    content += "|--------|------|------------|--------|--------|-------|\n"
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

    # Output Files Section
    abs_out = os.path.abspath(output_dir)
    content += "\n## Output Files\n"
    content += "| File | Path |\n"
    content += "|------|------|\n"
    content += f"| **Dashboard** | `{os.path.join(abs_out, 'fabric_dashboard.html')}` |\n"
    content += f"| **Summary** | `{os.path.join(abs_out, 'fabric_summary.md')}` |\n"
    content += f"| **Topology JSON** | `{os.path.join(abs_out, 'topology.json')}` |\n"
    content += f"| **ASCII Diagram** | `{os.path.join(abs_out, 'topology_ascii.txt')}` |\n"
    content += f"| **Graphviz DOT** | `{os.path.join(abs_out, 'topology_debug.dot')}` |\n"
    content += f"| **Exports (CSV)** | `{os.path.join(abs_out, 'exports/')}` |\n"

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
            issue_type = "Link Down" if "Link Down" in issue else "Speed Mismatch" if "Speed" in issue else "Rail Balance"
            writer.writerow([issue_type, issue, severity])

    # 4. Port Errors CSV
    errors_path = os.path.join(output_dir, "exports/port_errors.csv")
    with open(errors_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Device', 'Port', 'RX_ERR', 'TX_ERR', 'RX_DRP', 'TX_DRP', 'Total_Errors'])
        for err in sorted(model.port_errors, key=lambda x: x['total'], reverse=True):
            writer.writerow([err['device'], err['port'], err['rx_err'], err['tx_err'],
                           err['rx_drp'], err['tx_drp'], err['total']])

def generate_enhanced_dashboard(model, summary, leaf_rail_map, output_dir):
    path = os.path.join(output_dir, "fabric_dashboard.html")

    # Ensure all link endpoints are included in nodes
    viz_nodes = set(model.devices.keys())
    for l in model.links:
        viz_nodes.add(l['source'])
        viz_nodes.add(l['target'])

    nodes_list = []
    for n in viz_nodes:
        if n in model.devices:
            nodes_list.append({"id": n, "group": model.devices[n]['role']})
        else:
            nodes_list.append({"id": n, "group": "external"})

    nodes_json = json.dumps(nodes_list)
    links_json = json.dumps([{
        "source": l['source'],
        "target": l['target'],
        "value": 1,
        "health": l.get('health', 'unknown'),
        "speed": str(l.get('speed', 'Unknown')),
        "rail": l.get('rail', 'N/A')
    } for l in model.links])

    # Prepare rail balance data
    rail_data = []
    for leaf in sorted(leaf_rail_map.keys()):
        rails = leaf_rail_map[leaf]
        rail_data.append({
            'leaf': leaf,
            'rail0': rails.get(0, 0),
            'rail1': rails.get(1, 0),
            'rail2': rails.get(2, 0),
            'rail3': rails.get(3, 0)
        })
    rail_json = json.dumps(rail_data)

    # Prepare Connection Details Data
    # Prepare Connection Details Data
    adj_details = defaultdict(lambda: defaultdict(list))
    total_conns = defaultdict(int)

    unique_links = {}
    for l in model.links:
        # Deduplicate based on physical link endpoints (direction agnostic)
        endpoints = sorted([(l['source'], l['source_port']), (l['target'], l['target_port'])])
        key = tuple(endpoints)

        if key not in unique_links:
            unique_links[key] = {
                'source': endpoints[0][0],
                'source_port': endpoints[0][1],
                'target': endpoints[1][0],
                'target_port': endpoints[1][1],
                'details': l.get('details', {}).copy()
            }
        else:
             # Merge details if available
             if l.get('details'):
                 unique_links[key]['details'].update(l['details'])

    for l in unique_links.values():
        src, dst = l['source'], l['target']
        # Add to both sides
        adj_details[src][dst].append({
            'local': l['source_port'],
            'remote': l['target_port'],
            'details': l['details']
        })
        adj_details[dst][src].append({
            'local': l['target_port'],
            'remote': l['source_port'],
            'details': l['details']
        })
        total_conns[src] += 1
        total_conns[dst] += 1

    breakdown_data = []
    role_priority = {'superspine': 0, 'spine': 1, 'leaf': 2, 'host': 3}
    def get_sort_key(dev_name):
        role = model.devices.get(dev_name, {}).get('role', 'unknown')
        if role == 'unknown':
            short = dev_name.split('.')[0]
            role = model.devices.get(short, {}).get('role', 'unknown')
        return (role_priority.get(role, 99), dev_name)

    for dev in sorted(adj_details.keys(), key=get_sort_key):
        role = model.devices.get(dev, {}).get('role', 'unknown')
        if role == 'unknown':
             short = dev.split('.')[0]
             role = model.devices.get(short, {}).get('role', 'unknown')

        neighbors = []
        for neighbor, connections in sorted(adj_details[dev].items()):
             n_role = model.devices.get(neighbor, {}).get('role', 'unknown')
             if n_role == 'unknown':
                 n_role = model.devices.get(neighbor.split('.')[0], {}).get('role', 'unknown')

             # formatting port pairs with details
             port_pairs = []
             for c in connections:
                 port_item = {'details': c['details']}
                 if role == 'host':
                     h_details = c['details'].get('Host Interface', {})
                     port_item['type'] = 'host'
                     port_item['local'] = c['local']
                     port_item['remote'] = c['remote']
                     port_item['rdma'] = h_details.get('RDMA Dev', 'N/A')
                     port_item['ip'] = h_details.get('IP Address', 'N/A')
                     port_item['label'] = f"{c['local']}"
                 else:
                     port_item['type'] = 'switch'
                     port_item['label'] = f"{c['local']} <-> {c['remote']}"

                 # Calculate Status Color for this specific connection
                 # Reconstruct a temporary link object for the helper
                 tmp_link = {
                     'details': c['details'],
                     'speed': c['details'].get('Switch Port', {}).get('Speed', 'Unknown'),
                     'status': c['details'].get('Switch Port', {}).get('Status', 'Unknown')
                 }
                 port_item['status_color'] = calculate_link_status_color(tmp_link)

                 port_pairs.append(port_item)

             # Sort by label
             port_pairs.sort(key=lambda x: x['label'])

             neighbors.append({
                 "name": neighbor,
                 "role": n_role,
                 "links": len(connections),
                 "ports": port_pairs
             })

        breakdown_data.append({
            "device": dev,
            "role": role.upper(),
            "total": total_conns[dev],
            "neighbors": neighbors
        })
    breakdown_json = json.dumps(breakdown_data)

    html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Fabric Dashboard - Enhanced</title>
    <meta charset="UTF-8">
    <script src="https://d3js.org/d3.v7.min.js"></script>
    <style>
        :root {{
            --bg-color: #0f172a;
            --header-bg: #1e293b;
            --card-bg: #1e293b;
            --text-color: #e2e8f0;
            --text-muted: #94a3b8;
            --border-color: #334155;
            --shadow-color: rgba(0,0,0,0.5);
            --gradient: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
            --th-bg: #334155;
            --tr-hover: #334155;
            --link-color: #64748b;
            --rail-text-color: #ffffff;
        }}

        summary::-webkit-details-marker {{
            display: none;
        }}
        .custom-marker {{
            display: inline-block;
            margin-right: 8px;
            color: var(--text-muted);
            font-size: 0.8em;
            transition: transform 0.2s;
        }}
        details[open] > summary > .custom-marker {{
            transform: rotate(90deg);
        }}

        body.light-mode {{
            --bg-color: #f0f2f5;
            --header-bg: #ffffff;
            --card-bg: #ffffff;
            --text-color: #334155;
            --text-muted: #64748b;
            --border-color: #e2e8f0;
            --shadow-color: rgba(0,0,0,0.1);
            --gradient: linear-gradient(135deg, #f0f2f5 0%, #e2e8f0 100%);
            --th-bg: #f8f9fa;
            --tr-hover: #f8f9fa;
            --link-color: #94a3b8;
            --rail-text-color: #1e293b;
        }}

        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            background: var(--gradient);
            color: var(--text-color);
            min-height: 100vh;
            padding: 20px;
            transition: background 0.3s, color 0.3s;
        }}
        .container {{ max-width: 1600px; margin: 0 auto; }}
        .header {{
            background: var(--header-bg);
            padding: 30px;
            border-radius: 12px;
            box-shadow: 0 10px 40px var(--shadow-color);
            margin-bottom: 30px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        h1 {{ color: var(--text-color); font-size: 32px; }}
        h3 {{ color: var(--text-color); margin-bottom: 20px; font-size: 20px; }}
        .timestamp {{ color: var(--text-muted); font-size: 14px; }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}
        .card {{
            background: var(--card-bg);
            padding: 25px;
            border-radius: 12px;
            box-shadow: 0 4px 15px var(--shadow-color);
            transition: transform 0.2s, box-shadow 0.2s;
        }}
        .card:hover {{
            transform: translateY(-5px);
            box-shadow: 0 8px 25px var(--shadow-color);
        }}
        .metric {{
            font-size: 36px;
            font-weight: bold;
            color: var(--text-color);
            margin-bottom: 8px;
        }}
        .label {{ color: var(--text-muted); font-size: 14px; text-transform: uppercase; letter-spacing: 1px; }}
        .graph-container {{
            background: var(--card-bg);
            padding: 30px;
            border-radius: 12px;
            box-shadow: 0 4px 15px var(--shadow-color);
            margin-bottom: 30px;
        }}
        #network-graph {{ width: 100%; height: 600px; }}
        .legend {{
            display: flex;
            gap: 20px;
            margin-top: 15px;
            flex-wrap: wrap;
        }}
        .legend-item {{
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 13px;
            color: var(--text-muted);
        }}
        .legend-dot {{
            width: 12px;
            height: 12px;
            border-radius: 50%;
        }}
        #rail-heatmap {{ margin-top: 20px; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
            color: var(--text-color);
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid var(--border-color);
        }}
        th {{
            background: var(--th-bg);
            font-weight: 600;
            color: var(--text-color);
        }}
        tr:hover {{ background: var(--tr-hover); }}
        .rail-cell {{
            padding: 8px 12px;
            border-radius: 6px;
            text-align: center;
            font-weight: 600;
            color: var(--rail-text-color);
        }}
        .collapsible {{
            background-color: var(--card-bg);
            color: var(--text-color);
            cursor: pointer;
            padding: 18px;
            width: 100%;
            border: 1px solid var(--border-color);
            text-align: left;
            outline: none;
            font-size: 15px;
            border-radius: 6px;
            transition: 0.2s;
            margin-bottom: 5px;
            font-weight: 600;
        }}
        .active, .collapsible:hover {{
            background-color: var(--th-bg);
        }}
        .content {{
            padding: 0 18px;
            display: none;
            overflow: hidden;
            background-color: var(--card-bg);
            margin-top: 10px;
            border-top: 1px solid var(--border-color);
        }}
        .rail-balanced {{ background: #10b981; }}
        .rail-warning {{ background: #f59e0b; }}
        .rail-critical {{ background: #ef4444; }}

        button#theme-toggle {{
            background: var(--border-color);
            color: var(--text-color);
            border: none;
            padding: 10px 20px;
            border-radius: 6px;
            cursor: pointer;
            font-weight: bold;
            transition: background 0.3s;
        }}
        button#theme-toggle:hover {{
            background: var(--text-muted);
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1>Network Fabric Dashboard</h1>
                <p class="timestamp">Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
            </div>
            <button id="theme-toggle" onclick="toggleTheme()">☀️ Light Mode</button>
        </div>

        <div class="stats-grid">
            <div class="card">
                <div class="metric">{len(model.devices)}</div>
                <div class="label">Total Devices</div>
            </div>
            <div class="card">
                <div class="metric">{len(model.links)}</div>
                <div class="label">Total Links</div>
            </div>
            <div class="card">
                <div class="metric" style="color: #10b981">{summary['healthy_percentage']:.1f}%</div>
                <div class="label">Health Score</div>
            </div>
            <div class="card">
                <div class="metric" style="color: #ef4444">{summary['critical']}</div>
                <div class="label">Critical Issues</div>
            </div>
            <div class="card">
                <div class="metric" style="color: #f59e0b">{summary['warnings']}</div>
                <div class="label">Warnings</div>
            </div>
            <div class="card">
                <div class="metric" style="color: #8b5cf6">{len(model.port_errors)}</div>
                <div class="label">Ports with Errors</div>
            </div>
        </div>

        <div class="graph-container">
            <h3>Network Topology</h3>
            <div id="network-graph"></div>
            <div class="legend">
                <div class="legend-item">
                    <div class="legend-dot" style="background: #3b82f6"></div>
                    <span>Host</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: #10b981"></div>
                    <span>Leaf</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: #f59e0b"></div>
                    <span>Spine</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: #ef4444"></div>
                    <span>Superspine</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: #9ca3af"></div>
                    <span>External/Unknown</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: var(--link-color); border: 1px solid var(--text-muted)"></div>
                    <span>Healthy Link</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: #ef4444"></div>
                    <span>Critical Link</span>
                </div>
            </div>
        </div>

        <div class="graph-container">
            <h3>Rail Balance Heatmap</h3>
            <div id="rail-heatmap">
                <table>
                    <thead>
                        <tr>
                            <th>Leaf Switch</th>
                            <th>Rail 0</th>
                            <th>Rail 1</th>
                            <th>Rail 2</th>
                            <th>Rail 3</th>
                            <th>Status</th>
                        </tr>
                    </thead>
                    <tbody id="rail-table-body"></tbody>
                </table>
            </div>
        </div>

        <div class="graph-container">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
                <h3>Connection Details</h3>
                <div>
                     <button onclick="expandAll()" style="padding: 5px 12px; cursor: pointer; border: 1px solid var(--border-color); background: var(--card-bg); color: var(--text-color); border-radius: 4px; font-weight: bold; font-size: 1.2em;" title="Expand All">+</button>
                     <button onclick="collapseAll()" style="padding: 5px 12px; cursor: pointer; border: 1px solid var(--border-color); background: var(--card-bg); color: var(--text-color); border-radius: 4px; font-weight: bold; font-size: 1.2em;" title="Collapse All">-</button>
                </div>
            </div>
            <div id="breakdown-list"></div>
        </div>
    </div>

    <script>
        const nodes = {nodes_json};
        const links = {links_json};
        const railData = {rail_json};
        const breakdownData = {breakdown_json};

        // Theme Toggle
        function toggleTheme() {{
            document.body.classList.toggle('light-mode');
            const btn = document.getElementById('theme-toggle');
            if (document.body.classList.contains('light-mode')) {{
                btn.textContent = '🌙 Dark Mode';
                updateGraphColors('#94a3b8');
            }} else {{
                btn.textContent = '☀️ Light Mode';
                updateGraphColors('#64748b');
            }}
        }}

        // Render Breakdown
        const bdList = document.getElementById('breakdown-list');
        breakdownData.forEach(dev => {{
            const details = document.createElement('details');
            details.style.cssText = "margin-bottom: 8px; border: 1px solid var(--border-color); border-radius: 6px; overflow: hidden;";

            const summary = document.createElement('summary');
            summary.style.cssText = "padding: 12px 15px; background: var(--th-bg); cursor: pointer; display: flex; align-items: center; justify-content: space-between; outline: none;";
            summary.innerHTML = `
                <div>
                    <strong>${{dev.device}}</strong>
                    <span style="font-size: 0.85em; opacity: 0.8; margin-left: 8px; background: rgba(0,0,0,0.1); padding: 2px 6px; border-radius: 4px;">${{dev.role}}</span>
                </div>
                <div style="font-size: 0.9em; font-weight: 600;">${{dev.total}} Links</div>
            `;

            const content = document.createElement('div');
            content.style.cssText = "padding: 15px; background: var(--card-bg); border-top: 1px solid var(--border-color);";

            dev.neighbors.forEach(n => {{
                // Neighbor Block
                const nBlock = document.createElement('details');
                nBlock.style.cssText = "margin-bottom: 8px; padding-left: 10px;";

                const nSummary = document.createElement('summary');
                nSummary.style.cssText = "cursor: pointer; outline: none; margin-bottom: 5px; color: var(--text-color);";
                nSummary.innerHTML = `
                    <strong>${{n.name}}</strong>
                    <span style="color: var(--text-muted); font-size: 0.85em;">(${{n.role}})</span>:
                    ${{n.links}} links
                `;

                const nContent = document.createElement('div');
                nContent.style.cssText = "padding-left: 35px; font-size: 0.9em; color: var(--text-muted); margin-bottom: 10px;";

                // Port mapping pairs
                nContent.innerHTML = n.ports.map(p => {{
                    let statusDot = `<span style="display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:8px; background-color:${{p.status_color === 'red' ? '#ef4444' : p.status_color === 'yellow' ? '#f59e0b' : '#10b981'}};" title="Status: ${{p.status_color}}"></span>`;

                    let displayHtml = statusDot + p.label;
                    if (p.type === 'host') {{
                         displayHtml = `<div style="display: grid; grid-template-columns: 20px 80px 80px 120px 20px 1fr; gap: 10px; align-items: center; font-family: monospace; width: 100%;">
                                            ${{statusDot}}
                                            <span style="font-weight:600; color: #a5b4fc;">${{p.local}}</span>
                                            <span style="color: #60a5fa;">${{p.rdma}}</span>
                                            <span style="color: #c084fc;">${{p.ip}}</span>
                                            <span style="color: #94a3b8;">&harr;</span>
                                            <span style="color: #e2e8f0;">${{p.remote}}</span>
                                        </div>`;
                    }}

                    if (p.details && Object.keys(p.details).length > 0) {{
                         const rows = Object.entries(p.details).map(([k, v]) => {{
                             if (typeof v === 'object' && v !== null) {{
                                  // Nested object (e.g. Port Statistics)
                                  const subRows = Object.entries(v).map(([sk, sv]) => `<div style="margin-left: 10px; font-size: 0.9em; display: flex; justify-content: space-between; border-bottom: 1px solid rgba(255,255,255,0.05); padding: 2px 0;"><span style="opacity: 0.7">${{sk}}</span> <span>${{sv}}</span></div>`).join('');
                                  return `<div style="margin-top: 8px; margin-bottom: 8px;">
                                            <details open>
                                                <summary style="opacity: 0.9; color: var(--accent-color); font-weight: bold; cursor: pointer; outline: none;">${{k}}</summary>
                                                <div style="background: rgba(0,0,0,0.2); border-radius: 4px; padding: 8px; margin-top: 4px;">${{subRows}}</div>
                                            </details>
                                          </div>`;
                             }}
                             return `<div style="margin-bottom: 2px;"><strong style="opacity: 0.8">${{k}}:</strong> ${{v}}</div>`;
                         }}).join('');
                         const detailBlock = `<div style="padding: 8px 12px; background: rgba(0,0,0,0.1); border-left: 2px solid var(--border-color); margin-top: 4px; border-radius: 4px; font-size: 0.9em;">${{rows}}</div>`;
                         return `<details style="margin-bottom: 4px;">
                                     <summary style="display: flex; align-items: center; cursor: pointer; outline: none; padding: 2px 0; width: 100%; list-style: none;">
                                         <span class="custom-marker">▶</span>
                                         ${{displayHtml}}
                                     </summary>
                                     ${{detailBlock}}
                                 </details>`;
                    }} else {{
                         return `<div style="padding: 2px 0; width: 100%;">${{displayHtml}}</div>`;
                    }}
                }}).join('');

                nBlock.appendChild(nSummary);
                nBlock.appendChild(nContent);
                content.appendChild(nBlock);
            }});

            details.appendChild(summary);
            details.appendChild(content);
            bdList.appendChild(details);
        }});

        // Global Expand/Collapse Functions
        function expandAll() {{
            const allDetails = document.querySelectorAll('details');
            allDetails.forEach(el => el.open = true);
        }}

        function collapseAll() {{
            const allDetails = document.querySelectorAll('details');
            allDetails.forEach(el => el.open = false);
        }}

        // Render Rail Heatmap
        const tbody = document.getElementById('rail-table-body');
        railData.forEach(row => {{
            const vals = [row.rail0, row.rail1, row.rail2, row.rail3].filter(v => v > 0);
            const isBalanced = vals.length === 0 || (Math.max(...vals) - Math.min(...vals) <= 1);

            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><strong>${{row.leaf}}</strong></td>
                <td class="rail-cell ${{row.rail0 >= 2 && row.rail0 <= 4 ? 'rail-balanced' : row.rail0 > 0 ? 'rail-warning' : ''}}">${{row.rail0}}</td>
                <td class="rail-cell ${{row.rail1 >= 2 && row.rail1 <= 4 ? 'rail-balanced' : row.rail1 > 0 ? 'rail-warning' : ''}}">${{row.rail1}}</td>
                <td class="rail-cell ${{row.rail2 >= 2 && row.rail2 <= 4 ? 'rail-balanced' : row.rail2 > 0 ? 'rail-warning' : ''}}">${{row.rail2}}</td>
                <td class="rail-cell ${{row.rail3 >= 2 && row.rail3 <= 4 ? 'rail-balanced' : row.rail3 > 0 ? 'rail-warning' : ''}}">${{row.rail3}}</td>
                <td>${{isBalanced ? '✅' : '⚠️'}}</td>
            `;
            tbody.appendChild(tr);
        }});

        // D3 Network Graph
        const width = document.getElementById('network-graph').clientWidth;
        const height = 600;

        const svg = d3.select("#network-graph").append("svg")
            .attr("width", width)
            .attr("height", height);

        const simulation = d3.forceSimulation(nodes)
            .force("link", d3.forceLink(links).id(d => d.id).distance(100))
            .force("charge", d3.forceManyBody().strength(-300))
            .force("center", d3.forceCenter(width / 2, height / 2))
            .force("collision", d3.forceCollide().radius(20));

        const link = svg.append("g")
            .selectAll("line")
            .data(links)
            .join("line")
            .attr("stroke", d => d.health === 'critical' ? '#ef4444' : '#64748b')
            .attr("stroke-width", d => d.health === 'critical' ? 3 : 1.5)
            .attr("stroke-opacity", 0.6);

        const node = svg.append("g")
            .selectAll("circle")
            .data(nodes)
            .join("circle")
            .attr("r", d => d.group === 'host' ? 8 : 10)
            .attr("fill", d => {{
                if(d.group === 'host') return '#3b82f6';
                if(d.group === 'leaf') return '#10b981';
                if(d.group === 'spine') return '#f59e0b';
                if(d.group === 'superspine') return '#ef4444';
                return '#9ca3af';
            }})
            .attr("stroke", "#ffffff")
            .attr("stroke-width", 2)
            .call(d3.drag()
                .on("start", dragstarted)
                .on("drag", dragged)
                .on("end", dragended));

        node.append("title").text(d => `${{d.id}}\\nRole: ${{d.group}}`);

        const labels = svg.append("g")
            .selectAll("text")
            .data(nodes)
            .join("text")
            .text(d => d.id)
            .attr("font-size", 10)
            .attr("dx", 12)
            .attr("dy", 4)
            .attr("fill", "#e2e8f0"); // Default text color

        function updateGraphColors(linkColor) {{
            // Update link color for non-critical links
            link.attr("stroke", d => d.health === 'critical' ? '#ef4444' : linkColor);

            // Update label text color based on mode
            const textColor = document.body.classList.contains('light-mode') ? '#334155' : '#e2e8f0';
            labels.attr("fill", textColor);
        }}

        simulation.on("tick", () => {{
            link
                .attr("x1", d => d.source.x)
                .attr("y1", d => d.source.y)
                .attr("x2", d => d.target.x)
                .attr("y2", d => d.target.y);
            node
                .attr("cx", d => d.x)
                .attr("cy", d => d.y);
            labels
                .attr("x", d => d.x)
                .attr("y", d => d.y);
        }});

        function dragstarted(event) {{
            if (!event.active) simulation.alphaTarget(0.3).restart();
            event.subject.fx = event.subject.x;
            event.subject.fy = event.subject.y;
        }}

        function dragged(event) {{
            event.subject.fx = event.x;
            event.subject.fy = event.y;
        }}

        function dragended(event) {{
            if (!event.active) simulation.alphaTarget(0);
            event.subject.fx = null;
            event.subject.fy = null;
        }}
    </script>
</body>
</html>
"""
    with open(path, 'w') as f:
        f.write(html)

def generate_ascii_diagram(model, output_dir):
    path = os.path.join(output_dir, "topology_ascii.txt")

    content = "╔════════════════════════════════════════════════════════════╗\n"
    content += "║          FABRIC TOPOLOGY (ASCII REPRESENTATION)            ║\n"
    content += "╚════════════════════════════════════════════════════════════╝\n\n"

    for tier in ['superspine', 'spine', 'leaf', 'host']:
        nodes = sorted(model.tiers[tier])
        if not nodes: continue
        content += f"[{tier.upper()} TIER]\n"
        content += "─" * 60 + "\n"
        for i in range(0, len(nodes), 6):
             content += "  ".join(f"{n:20}" for n in nodes[i:i+6]) + "\n"
        content += "\n"
        if tier != 'host':
            content += "  ↓ ↓ ↓ ↓ ↓\n\n"

    content += f"\nTotal: {len(model.devices)} devices, {len(model.links)} links\n"

    with open(path, 'w') as f:
        f.write(content)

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

    print("Validating fabric health...")
    summary, leaf_rail_map = validate_fabric(model)

    print("Generating reports...")
    os.makedirs(args.output_dir, exist_ok=True)
    os.makedirs(os.path.join(args.output_dir, "exports"), exist_ok=True)

    # JSON Model
    with open(os.path.join(args.output_dir, "topology.json"), 'w') as f:
        json.dump({
            "devices": model.devices,
            "links": model.links,
            "summary": summary,
            "timestamp": datetime.now().isoformat()
        }, f, indent=2)

    # Generate all reports
    generate_markdown_summary(model, summary, leaf_rail_map, args.output_dir)
    generate_csv_exports(model, summary, args.output_dir)
    generate_p2p_csv(model, args.output_dir)
    generate_enhanced_dashboard(model, summary, leaf_rail_map, args.output_dir)
    generate_ascii_diagram(model, args.output_dir)

    # Graphviz DOT
    dot_path = os.path.join(args.output_dir, "topology_debug.dot")
    with open(dot_path, 'w') as f:
        f.write("digraph fabric {\\n")
        f.write("  rankdir=TB;\\n")
        f.write("  node [style=filled];\\n")
        for node, data in model.devices.items():
             color = "lightblue" if data['role'] == 'host' else "lightgreen" if data['role'] == 'leaf' else "orange"
             f.write(f'  "{node}" [fillcolor={color}, label="{node}\\\\n{data["role"]}"];\\n')
        for l in model.links:
             color = "red" if l.get('health') == 'critical' else "black"
             f.write(f'  "{l["source"]}" -> "{l["target"]}" [color={color}];\\n')
        f.write("}\\n")

    print(f"Fabric analysis complete!")
    print(f"Statistics:")
    print(f"   • Devices: {len(model.devices)}")
    print(f"   • Links: {len(model.links)}")
    print(f"   • Health: {summary['healthy_percentage']:.1f}%")
    print(f"   • Issues: {len(summary['issues'])}")
    print(f"   • Port Errors: {len(model.port_errors)}")
    print(f"Output files:")
    print(f"   • {args.output_dir}/fabric_summary.md")
    print(f"   • {args.output_dir}/fabric_dashboard.html")
    print(f"   • {args.output_dir}/exports/*.csv")
    print(f"   • {args.output_dir}/topology.json")

if __name__ == "__main__":
    main()
