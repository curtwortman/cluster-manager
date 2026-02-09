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

# ==============================================================================
# Data Loading & Normalization
# ==============================================================================

def load_data(input_file):
    with open(input_file, 'r') as f:
        return json.load(f)

def extract_port_num(pname):
    """Extract integer port number from string like 'Ethernet1/1' or 'Eth4'."""
    m = re.search(r'(\d+)', pname)
    return int(m.group(1)) if m else 0

def natural_sort_key(value):
    """Natural sort key for interface names (e.g., eth2 before eth10)."""
    if value is None:
        return []
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r'(\d+)', str(value))]

def pci_sort_key(pci):
    """Sort key for PCI BDF strings like 0000:41:00.0."""
    if not pci:
        return (9999, 9999, 9999, 9999)
    pci = str(pci).lower().replace('pci@', '')
    parts = pci.split(':')
    if len(parts) == 3:
        domain, bus, devfn = parts
    elif len(parts) == 2:
        domain, bus, devfn = "0000", parts[0], parts[1]
    else:
        return (9999, 9999, 9999, 9999)
    if '.' in devfn:
        dev, fn = devfn.split('.', 1)
    else:
        dev, fn = devfn, "0"
    try:
        return (int(domain, 16), int(bus, 16), int(dev, 16), int(fn, 16))
    except ValueError:
        return (9999, 9999, 9999, 9999)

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


# ==============================================================================
# Topology Construction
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
# Logic
# ==============================================================================

def analyze_fabric(hostvars):
    model = FabricModel()

    # Phase 0: Build Identity Map (IP -> SysName) from all LLDP data
    # This allows us to resolve Inventory Names (e.g. spine1-ccs...) to Real Hostnames (e.g. amd-spine1)
    ip_to_hostname = {}

    for vars in hostvars.values():
        # Check switch LLDP
        lldp = vars.get('switch_lldp_data', [])
        for n in lldp:
            sysname = n.get('Chassis SysName', n.get('IOS System Name', n.get('remote_device')))
            mgmt_ip = n.get('Chassis MgmtIP', n.get('mgmt_ip'))

            if sysname and mgmt_ip:
                clean_name = sysname.split('.')[0]
                ip_to_hostname[mgmt_ip] = clean_name

        # Check Linux LLDP
        linux_lldp = vars.get('lldp_info', {}).get('lldp', {}).get('interface', [])
        if isinstance(linux_lldp, dict): linux_lldp = [linux_lldp]
        for item in linux_lldp:
            for ifname, data in item.items():
                 chassis = data.get('chassis', {})
                 if isinstance(chassis, list): chassis = chassis[0]

                 sysname = None
                 if isinstance(chassis, dict):
                     sysname = chassis.get('name', {}).get('value') if isinstance(chassis.get('name'), dict) else chassis.get('name')

                 mgmt_ip = None # Extracting MgmtIP from Linux LLDP nested structure is harder, usually under chassis
                 if isinstance(chassis, dict) and 'mgmt-ip' in chassis:
                      ip_val = chassis['mgmt-ip']
                      if isinstance(ip_val, list): ip_val = ip_val[0]
                      if isinstance(ip_val, dict): ip_val = ip_val.get('value')
                      mgmt_ip = ip_val

                 if sysname and mgmt_ip:
                      clean_name = sysname.split('.')[0]
                      ip_to_hostname[mgmt_ip] = clean_name

    for hostname, vars in hostvars.items():
        # Normalize hostname properties

        # SPECIAL CASE: Map localhost to amd-s0
        # The local controller often gathers facts as 'localhost' but is physically 'amd-s0'
        if hostname == 'localhost':
            hostname = 'amd-s0'

        # If we have a resolution for this IP, use the resolved name (Real Hostname)
        mgmt_ip = vars.get('ansible_host', vars.get('ansible_ssh_host', ''))

        original_inventory_name = hostname
        if mgmt_ip in ip_to_hostname:
            hostname = ip_to_hostname[mgmt_ip]
        elif hostname != 'amd-s0': # Don't re-split if we just renamed it
            hostname = hostname.split('.')[0]

        group_names = vars.get('group_names', [])

        # Phase 1: Ingest Hosts
        if 'node_servers' in group_names:
            # Extract custom network facts if available
            scaleout_net = vars.get('ansible_local', {}).get('scaleout_net', {})
            bonding_info = scaleout_net.get('bonding', {})
            pause_params = scaleout_net.get('pause_params', {})
            nic_interfaces = scaleout_net.get('interfaces', [])

            # Custom Port Aggregator Linkage
            # Helper to find metrics for an interface
            def get_iface_metrics(if_name):
                # Basic info from sysfs scan
                nic_info = next((i for i in nic_interfaces if i.get('iface') == if_name), None)
                identity = {}
                stats = {}

                if nic_info:
                    bdf = nic_info.get('pci', '').lower() # e.g. 0000:41:00.0

                    identity.update({
                        'Hostname': hostname,
                        'Interface': if_name,
                        'BDF': bdf,
                        'MAC Address': nic_info.get('mac', 'N/A'),
                        'RDMA Dev': nic_info.get('rdma_dev', 'N/A'),
                        'IP Address': nic_info.get('ip', 'N/A'),
                        'Status': 'Active',
                        'NUMA Node': nic_info.get('numa_node', 'N/A'),
                        'PCIe Link': nic_info.get('pcie_link', 'N/A')
                    })

                    # 2. Find Port UUID via properties matching (mirrors nic_summary.py)
                    # nicctl output structure: {'nic': [{'id': 'uuid', 'port': [{'status': {'mac_address': '...', ...}}]}]}
                    port_data = scaleout_net.get('port', {})
                    matched_uuid = None
                    matched_status = {}

                    target_mac = nic_info.get('mac', '').strip().lower()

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

                        # Collect transceiver details (new requirement)
                        temp = matched_status.get('transceiver_temperature', matched_status.get('temperature', 'N/A'))
                        identity['Temperature'] = temp
                        identity['transceiver_type'] = matched_status.get('transceiver_type', 'N/A')
                        identity['transceiver_state'] = matched_status.get('transceiver_state', 'N/A')
                        identity['transceiver_pid'] = matched_status.get('transceiver_pid', 'N/A')
                        identity['LinkSM'] = matched_status.get('link_fsm_state', 'N/A')

                        # 3. Stats - Structure: {'nic': [{'id': 'uuid', 'port': [{'statistics': {...}}]}]}
                        stats_data = scaleout_net.get('port_stats', {})
                        matched_stats = {}

                        for nic in stats_data.get('nic', []):
                            if nic.get('id') == matched_uuid:
                                if nic.get('port'):
                                    matched_stats = nic['port'][0].get('statistics', {})
                                break

                        if matched_stats:
                             stats['RxOk'] = matched_stats.get('frames_rx_ok', '0')
                             stats['TxOk'] = matched_stats.get('frames_tx_ok', '0')
                             stats['RxBad'] = matched_stats.get('frames_rx_bad_all', '0')
                             stats['TxBad'] = matched_stats.get('frames_tx_bad', '0')
                             stats['RxPause'] = matched_stats.get('frames_rx_pause', '0')
                             stats['TxPause'] = matched_stats.get('frames_tx_pause', '0')
                             stats['FEC Uncorr'] = matched_stats.get('rsfec_uncorrectable_word', '0')
                        else:
                             stats['Note'] = "Stats not found for UUID"
                    else:
                        identity['Port UUID'] = 'Not Found'

                return identity, stats

            # Enrich all interfaces with hardware metrics BEFORE adding device
            enriched_interfaces = []
            for iface_obj in nic_interfaces:
                if_name = iface_obj.get('iface')
                if if_name:
                    ident, stats = get_iface_metrics(if_name)
                    iface_obj.update(ident)
                    if stats:
                        iface_obj.update(stats)
                enriched_interfaces.append(iface_obj)

            model.add_device(hostname, 'host', mgmt_ip, metadata={
                'bonding': bonding_info,
                'pause_params': pause_params,
                'interfaces': enriched_interfaces
            })

            lldp = vars.get('lldp_info', {})
            interfaces = lldp.get('lldp', {}).get('interface', [])
            if isinstance(interfaces, dict): interfaces = [interfaces]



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

            # Determine Rail IDs using stable definition from local facts (PHY NICs)
            # Prefer PCI ordering to avoid lexicographic issues (e.g., NIC 10 before NIC 2)
            rdma_netdev_map = {}
            if nic_interfaces:
                for nic in nic_interfaces:
                    rdma_dev = nic.get('rdma_dev')
                    iface = nic.get('iface')
                    if rdma_dev and iface:
                        rdma_netdev_map[rdma_dev] = iface

            iface_entries = []
            for nic in nic_interfaces:
                iface = nic.get('iface')
                pci = nic.get('pci')
                if iface and pci:
                    iface_entries.append((iface, pci))

            if iface_entries:
                unique_iface_entries = {iface: pci for iface, pci in iface_entries}
                ordered_ifaces = sorted(
                    unique_iface_entries.items(),
                    key=lambda item: (pci_sort_key(item[1]), natural_sort_key(item[0]))
                )
                all_phys_ifaces = [iface for iface, _ in ordered_ifaces]
            else:
                # Fallback to discovered LLDP interfaces if facts missing
                all_phys_ifaces = sorted(set(host_ifaces), key=natural_sort_key)

            rail_map = {name: i for i, name in enumerate(all_phys_ifaces)}

            for ifname in host_ifaces:
                if ifname in rail_map:
                    rid = rail_map[ifname]
                    model.rail_mapping[hostname][rid] = ifname
                    for l in model.links:
                        if l['source'] == hostname and l['source_port'] == ifname:
                            l['rail'] = rid
                        elif l['target'] == hostname and l['target_port'] == ifname:
                            l['rail'] = rid

            # Ingest additional Node JSON artifacts
            model.devices[hostname]['metadata']['qos'] = vars.get('node_qos', {})
            model.devices[hostname]['metadata']['counters'] = vars.get('node_counters', {})
            model.devices[hostname]['metadata']['xcvr'] = vars.get('node_xcvr', {})
            model.devices[hostname]['metadata']['xcvr_details'] = vars.get('node_xcvr_details', '')
            model.devices[hostname]['metadata']['xcvr_details_json'] = vars.get('node_xcvr_details_json', {})
            model.devices[hostname]['metadata']['ports_cfg'] = vars.get('node_ports', {})
            model.devices[hostname]['metadata']['rdma_stats'] = vars.get('node_rdma_stats', {})

            # Process RDMA Links (Add disconnected interfaces)
            rdma_links = vars.get('node_rdma_links', [])
            if isinstance(rdma_links, list):
                 for rlink in rdma_links:
                     # Prefer netdev to match existing Link model (Physical Interface)
                     rdma_dev_name = rlink.get('ifname')
                     phys_dev_name = rlink.get('netdev') or rdma_netdev_map.get(rdma_dev_name)

                     if not rdma_dev_name and not phys_dev_name: continue

                     # Check if link exists
                     exists = False
                     for l in model.links:
                         # Link could be stored as Source->Target or Target->Source due to normalization
                         is_source = (l['source'] == hostname)
                         is_target = (l['target'] == hostname)

                         if not is_source and not is_target:
                             continue

                         is_match = False
                         link_port = l['source_port'] if is_source else l['target_port']

                         # Match 1: Physical Interface Name (netdev)
                         if phys_dev_name and link_port == phys_dev_name:
                             is_match = True

                         # Match 2: RDMA Device Name (ifname) matched against Link Metadata
                         if not is_match and rdma_dev_name:
                             # Extract details from the correct side
                             details = l.get('details', {})
                             # Details might be bi-directional or just flat, usually we put host details under 'Host Interface'
                             # But we need to ensure we are looking at THIS host's metadata
                             # If both are hosts, it's tricky, but usually host links are Host<->Switch or Host<->Host
                             # Assuming 'Host Interface' generally refers to the 'host' role side or merged details.
                             # For now, simplistic check of the common 'Host Interface' key

                             link_rdma_dev = details.get('Host Interface', {}).get('RDMA Dev')
                             if link_rdma_dev and link_rdma_dev == rdma_dev_name:
                                 is_match = True

                         # Match 3: Direct match of ifname (fallback)
                         if not is_match and rdma_dev_name and link_port == rdma_dev_name:
                             is_match = True

                         if is_match:
                             exists = True
                             # Enhance existing link
                             if 'custom_fields' not in l: l['custom_fields'] = {}
                             l['custom_fields']['rdma_state'] = rlink.get('state')
                             l['custom_fields']['rdma_phys_state'] = rlink.get('physical_state')
                             # Only update status if it's currently generic/unknown to avoid overwriting UP with polling
                             if l['status'] in ['Unknown', 'N/A']:
                                 l['status'] = rlink.get('state', l['status'])
                             break

                     if not exists:
                         # Use physical name if possible, else RDMA name
                         ifname = phys_dev_name or rdma_dev_name

                         # Add Stub Link
                         details = {
                             'RDMA State': rlink.get('state', 'Unknown'),
                             'Physical State': rlink.get('physical_state', 'Unknown'),
                             'Netdev': rlink.get('netdev', 'Unknown')
                         }
                         # Determine Rail (map RDMA devs back to netdev if needed)
                         if ifname not in rail_map and rdma_dev_name in rdma_netdev_map:
                             ifname = rdma_netdev_map.get(rdma_dev_name, ifname)
                         rid = rail_map.get(ifname, -1)

                         model.add_link(
                             hostname, ifname, "Disconnected", "N/A",
                             speed=0, status=rlink.get('state', 'Unknown'),
                             type='host-link', details=details, rail=rid
                         )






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

                            # Capture Alias and Temperature
                            details['Alias'] = p.get('alias', '')
                            # Pull from xcvr_data if possible for switches
                            temp = p.get('Temperature', 'N/A')
                            if temp == 'N/A' and xcvr_data and local_if in xcvr_data:
                                 # New structure: Temperature is under MonitorData section
                                 monitor_data = xcvr_data[local_if].get('MonitorData', {})
                                 temp = monitor_data.get('Temperature', 'N/A')
                            details['Temperature'] = temp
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

    # Load existing config/fabric_rules.yaml to preserve static thresholds
    config_rules_path = os.path.join(os.path.dirname(output_dir), '..', 'config', 'fabric_rules.yaml')
    existing_thresholds = {
        'symbol_errors': 0,
        'crc_errors': 0,
        'flaps': 5,
        'temperature': 65,
        'temperature_warn': 65,
        'temperature_crit': 75,
        'temperature_shut': 85,
        'tx_bias': 90,
        'tx_bias_low': 10,
        'tx_power_low': -3.5,
        'rx_power_low': -10.0,
        'voltage_low': 2.9,
        'pre_fec_ber': 2.4e-4,
        'gateway_hops': 1
    }

    if os.path.exists(config_rules_path):
        try:
            import yaml
            with open(config_rules_path, 'r') as f:
                config_rules = yaml.safe_load(f) or {}
                config_thresholds = config_rules.get('validation_rules', {}).get('error_thresholds', {})
                # Preserve user-defined thresholds from config
                existing_thresholds.update(config_thresholds)
        except Exception as e:
            print(f"Warning: Could not load config/fabric_rules.yaml: {e}")

    # Analyze discovered fabric to extract patterns
    discovered_speeds = set()
    discovered_rdma_subnets = {}
    discovered_rail_alignment = defaultdict(list)
    host_nic_counts = []

    # Detect optic types (SR/DR) for RX power thresholds
    optic_types = set()
    for dev in model.devices.values():
        meta = dev.get('metadata', {})
        ports = meta.get('ports', [])
        for p in ports:
            p_type = p.get('type')
            if p_type and p_type not in ['--', 'Unknown']:
                optic_types.add(str(p_type))
        xcvr = meta.get('xcvr', {})
        if isinstance(xcvr, dict):
            for v in xcvr.values():
                if isinstance(v, dict):
                    p_type = v.get('type') or v.get('Type') or v.get('transceiver_type')
                    if p_type:
                        optic_types.add(str(p_type))
        xd = meta.get('xcvr_details_json', {})
        if isinstance(xd, dict):
            for nic in xd.get('nic', []):
                for port in nic.get('port', []):
                    p_type = port.get('spec', {}).get('type') or port.get('spec', {}).get('media')
                    if p_type:
                        optic_types.add(str(p_type))

    optic_types_lower = [t.lower() for t in optic_types]
    has_sr = any('sr' in t for t in optic_types_lower)
    has_dr = any('dr' in t for t in optic_types_lower)
    if has_sr and 'rx_power_low_sr' not in existing_thresholds:
        existing_thresholds['rx_power_low_sr'] = -9.0
    if has_dr and 'rx_power_low_dr' not in existing_thresholds:
        existing_thresholds['rx_power_low_dr'] = -12.0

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

    def normalize_speed_to_gbps(speed_value):
        """Normalize speed strings/numbers to Gbps float."""
        if speed_value is None:
            return None
        s = str(speed_value).strip()
        if s in ['Unknown', '0', 'None', '']:
            return None
        try:
            upper = s.upper()
            if 'G' in upper:
                num = float(re.sub(r'[^\d\.]', '', upper))
                return num
            if 'M' in upper:
                num = float(re.sub(r'[^\d\.]', '', upper))
                return num / 1000.0
            # Raw numeric (often Mbps)
            num = float(re.sub(r'[^\d\.]', '', upper))
            # Heuristic: values >= 10000 are Mbps for fabric (e.g., 400000 -> 400G)
            return num / 1000.0 if num >= 10000 else num / 1000.0
        except Exception:
            return None

    # Extract speeds from links (normalize to Gbps)
    link_speed_gbps = []
    host_speed_gbps = []
    switch_speed_gbps = []
    for link in model.links:
        gbps = normalize_speed_to_gbps(link.get('speed', 'Unknown'))
        if not gbps:
            continue
        link_speed_gbps.append(gbps)
        if link.get('type') == 'host-link':
            host_speed_gbps.append(gbps)
        elif link.get('type') == 'switch-link':
            switch_speed_gbps.append(gbps)

    def select_primary_speed(candidates, default_speed):
        if not candidates:
            return default_speed
        from collections import Counter
        high = [s for s in candidates if s >= 50]
        pick = high if high else candidates
        speed_counts = Counter(pick)
        most_common_speed = speed_counts.most_common(1)[0][0]
        return f"{int(round(most_common_speed))}G"

    # Determine most common fabric speeds (prefer >=50G)
    primary_speed = select_primary_speed(link_speed_gbps, '400G')
    primary_nic_speed = select_primary_speed(host_speed_gbps, primary_speed)
    primary_switch_speed = select_primary_speed(switch_speed_gbps, primary_speed)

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
            nic_interfaces = device.get('metadata', {}).get('interfaces', [])
            if nic_interfaces:
                host_nic_counts.append(len(nic_interfaces))
            else:
                host_link_count = sum(1 for l in model.links
                                     if l.get('source') == hostname or l.get('target') == hostname)
                if host_link_count > 0:
                    host_nic_counts.append(host_link_count)

    # ---------------------------------------------------------
    # Dynamic Rail & IP Pattern Detection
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
                 if rdma_dev != 'N/A' and (rdma_dev.startswith('ionic') or rdma_dev.endswith('_rdma')):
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

    # Build Rail Alignment Mapping (from LLDP Neighbors)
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
    rdma_subnic_count = defaultdict(lambda: defaultdict(int))
    for r_dev, ips in rdma_ips.items():
         for ip in ips:
             try:
                 parts = ip.split('.')
                 if len(parts) > rail_octet_idx:
                     subnet = int(parts[rail_octet_idx])
                     rdma_subnic_count[r_dev][subnet] += 1
             except: pass

    # Determine primary subnet for each RDMA device
    discovered_rdma_subnets = {}
    for rdma, subnic_counts in rdma_subnic_count.items():
        if subnic_counts:
            primary_subnet = max(subnic_counts.items(), key=lambda x: x[1])[0]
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

    # Calculate connected hosts per leaf (Data Driven)
    leaf_host_counts = []
    leaves = [d for d in model.devices.keys() if model.devices[d].get('role') == 'leaf']
    for leaf in leaves:
        # Count unique hosts connected to this leaf
        connected_hosts = set()
        for l in model.links:
             if l['source'] == leaf and model.devices.get(l['target'], {}).get('role') == 'host':
                 connected_hosts.add(l['target'])
             elif l['target'] == leaf and model.devices.get(l['source'], {}).get('role') == 'host':
                 connected_hosts.add(l['source'])
        if connected_hosts:
             leaf_host_counts.append(len(connected_hosts))

    # Detect topology type based on host->leaf distribution
    # - split-rail: hosts span a small number of leaves (evenly split)
    # - rail-optimized: hosts span many leaves
    # - fat-tree: hosts connect to a single leaf (ToR behavior)
    host_leafs = defaultdict(set)
    host_link_counts = defaultdict(int)
    for l in model.links:
        s, t = l['source'], l['target']
        s_role = model.devices.get(s, {}).get('role')
        t_role = model.devices.get(t, {}).get('role')

        if s_role == 'host' and t_role == 'leaf':
            host_leafs[s].add(t)
            host_link_counts[s] += 1
        elif t_role == 'host' and s_role == 'leaf':
            host_leafs[t].add(s)
            host_link_counts[t] += 1

    total_hosts = len(host_leafs)
    single_leaf_hosts = sum(1 for leafs in host_leafs.values() if len(leafs) <= 1)

    if total_hosts == 0:
        topology_type = 'unknown'
    elif (single_leaf_hosts / total_hosts) >= 0.8:
        topology_type = 'fat-tree'
    else:
        avg_leafs = sum(len(leafs) for leafs in host_leafs.values()) / total_hosts
        avg_links = sum(host_link_counts.values()) / total_hosts if host_link_counts else avg_leafs
        # Rail-optimized: each NIC lands on a different leaf (leafs ~= links)
        if avg_leafs >= 4 or (avg_links > 0 and (avg_leafs / avg_links) >= 0.8):
            topology_type = 'rail-optimized'
        else:
            topology_type = 'split-rail'

    # If fat-tree, allow all RDMA devices on both rails
    if topology_type == 'fat-tree':
        all_rdma_devs = set()
        for dev in model.devices.values():
            if dev.get('role') != 'host':
                continue
            for nic in dev.get('metadata', {}).get('interfaces', []):
                rdma_dev = nic.get('rdma_dev')
                if rdma_dev and rdma_dev != 'N/A' and rdma_dev.endswith('_rdma'):
                    all_rdma_devs.add(rdma_dev)

        if not all_rdma_devs:
            all_rdma_devs.update([r for rails in discovered_rail_alignment_map.values() for r in rails])
        if not all_rdma_devs:
            all_rdma_devs.update(rdma_subnic_count.keys())

        all_rdma_devs = sorted(all_rdma_devs)
        if all_rdma_devs:
            discovered_rail_alignment = {
                'Rail0': all_rdma_devs,
                'Rail1': all_rdma_devs
            }

    from statistics import median
    # Use min/max range to strictly reflect discovered topology
    # This ensures if we have 4 and 5, we expect 4 or 5. 3 would be a missing host.
    if leaf_host_counts:
        min_h = min(leaf_host_counts)
        max_h = max(leaf_host_counts)
        allowed_exp = list(range(min_h, max_h + 1))
    else:
        allowed_exp = [4]

    hosts_per_leaf = int(median(leaf_host_counts)) if leaf_host_counts else 4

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

    # Calculate number of rail groups from discovered rail alignment
    num_rail_groups = len(discovered_rail_alignment) if discovered_rail_alignment else 2

    # Build dynamic rules structure
    # Dynamic Port Range Calculation
    topo_ports = defaultdict(list)
    ssp_ports = []

    for link in model.links:
        s, d = link['source'], link['target']
        sp, dp = link['source_port'], link['target_port']

        # Helper to get numeric port
        def get_p_int(p_str):
            m = re.search(r'(\d+)', str(p_str))
            return int(m.group(1)) if m else None

        s_role = model.devices.get(s, {}).get('role', 'unknown')
        d_role = model.devices.get(d, {}).get('role', 'unknown')

        # Classify Leaf-Spine
        leaf, spine, l_port = None, None, None
        if s_role == 'leaf' and d_role == 'spine':
            leaf, spine, l_port = s, d, sp
        elif d_role == 'leaf' and s_role == 'spine':
            leaf, spine, l_port = d, s, dp

        if leaf and spine:
            htype = "l1" if "L1" in leaf or "-1" in leaf else "l2"
            stype = "s1" if "S1" in spine or "-1" in spine else "s2"

            pval = get_p_int(l_port)
            if pval is not None:
                topo_ports[f"{htype}_{stype}"].append(pval)

        # Classify Spine-SuperSpine (from Spine side)
        spine_node, ssp_node, s_port_val = None, None, None
        if s_role == 'spine' and d_role == 'superspine':
             spine_node, ssp_node, s_port_val = s, d, get_p_int(sp)
        elif d_role == 'spine' and s_role == 'superspine':
             spine_node, ssp_node, s_port_val = d, s, get_p_int(dp)

        if spine_node and s_port_val is not None:
            ssp_ports.append(s_port_val)

    # Build Topology Dict
    topology_rules = {'leaf_spine_ports': {}, 'spine_superspine_ports': {}}

    # Leaf-Spine
    defaults_ls = {
        'l1_s1': {'start': 256, 'end': 288, 'step': 4},
        'l1_s2': {'start': 312, 'end': 344, 'step': 4},
        'l2_s1': {'start': 256, 'end': 296, 'step': 4},
        'l2_s2': {'start': 312, 'end': 352, 'step': 4},
    }

    for key in ['l1_s1', 'l1_s2', 'l2_s1', 'l2_s2']:
        p_list = topo_ports.get(key)
        if p_list:
            # Dynamic Range
            min_p = min(p_list)
            max_p = max(p_list)
            topology_rules['leaf_spine_ports'][key] = {
                'start': min_p,
                'end': max_p + 4, # Exclusive end, assuming step 4
                'step': 4
            }
        else:
            topology_rules['leaf_spine_ports'][key] = defaults_ls[key]

    # Spine-SuperSpine
    if ssp_ports:
        min_p = min(ssp_ports)
        max_p = max(ssp_ports)
        topology_rules['spine_superspine_ports'] = {
            'start': min_p,
            'end': max_p + 4,
            'step': 4
        }
    else:
        topology_rules['spine_superspine_ports'] = {'start': 256, 'end': 328, 'step': 4}

    # Build dynamic rules structure
    dynamic_rules = {
        'validation_rules': {
            'global': {
                'transport_mode': 'uec',
                'workload': 'training',
                'topology_type': topology_type,
                'target_oversubscription': 1.0,
                'mtu': discovered_mtu,
                'speed': primary_speed,
                'nic_speed': primary_nic_speed,
                'switch_speed': primary_switch_speed,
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
            'rails': {
                'groups': num_rail_groups,
                'type': topology_type,
                'require_l2': False if topology_type == 'fat-tree' else True,
                'alignment': dict(discovered_rail_alignment) if discovered_rail_alignment else {
                    'Rail0': ['ionic_4', 'ionic_5', 'ionic_7', 'ionic_8'],
                    'Rail1': ['ionic_0', 'ionic_1', 'ionic_2', 'ionic_3']
                },
                'balance': {
                    'allowed_host_counts': allowed_exp,
                    'enforce_balance': True
                }
            },
            'error_thresholds': existing_thresholds,
            'rdma_subnets': discovered_rdma_subnets if discovered_rdma_subnets else {
                'ionic_0': 1, 'ionic_1': 225, 'ionic_2': 161, 'ionic_3': 193,
                'ionic_4': 129, 'ionic_5': 97, 'ionic_7': 33, 'ionic_8': 65
            },
            'ip_pattern': detected_ip_pattern,
            'topology': topology_rules,
            'host_exceptions': {},  # User can add exceptions manually
            'graph': {
                'show_ip_addresses': True,
                'show_ignored': False,
                'show_link_labels': False,
                'show_port_stats': False
            }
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

        # Section 6: Rails
        f.write("\n  # RAILS - Expected definition of rails\n")
        f.write("  rails:\n")
        rails_section = dynamic_rules['validation_rules']['rails']
        f.write(f"    groups: {rails_section['groups']}\n")

        f.write("\n    # Rail Type - split-rail | rail-optimized | fat-tree\n")
        f.write(f"    type: {rails_section.get('type', 'unknown')}\n")
        f.write("\n    # Rail Alignment - Grouping of RDMA devices by network rail\n")
        f.write("    alignment:\n")
        for rail, devices in rails_section['alignment'].items():
            devices_str = '[' + ', '.join(devices) + ']'
            f.write(f"      {rail}: {devices_str}\n")

        f.write("\n    # Rail Balance - Host distribution rules across leaf switches\n")
        f.write("    balance:\n")
        balance_section = rails_section['balance']
        allowed = balance_section['allowed_host_counts']
        f.write(f"      allowed_host_counts: [{', '.join(map(str, allowed))}]\n")
        f.write(f"      enforce_balance: {str(balance_section['enforce_balance']).lower()}\n")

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
        f.write("  host_exceptions: []\n")

        # Section 11: Graph
        f.write("\n  # GRAPH - Topology Visualization Settings\n")
        f.write("  graph:\n")
        graph_section = dynamic_rules['validation_rules']['graph']
        f.write(f"    show_ip_addresses: {str(graph_section['show_ip_addresses']).lower()}\n")
        f.write(f"    show_ignored: {str(graph_section['show_ignored']).lower()}\n")
        f.write(f"    show_link_labels: {str(graph_section['show_link_labels']).lower()}\n")
        f.write(f"    show_port_stats: {str(graph_section['show_port_stats']).lower()}\n")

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
# Advanced Health & Validation
# ==============================================================================

def _load_validation_rules(model=None, output_dir=None):
    """Load and return validation rules and mappings."""
    val_rules = {}
    loaded_rail_map = {}
    rdma_subnic_map = {}
    host_exceptions = {}

    if output_dir is None:
        # Default to looking in results directory if not specified
        output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../results/fabric_discovery'))

    rules_path = os.path.join(output_dir, 'fabric_rules.yaml')

    try:
        if os.path.exists(rules_path):
             with open(rules_path) as f:
                 rules = yaml.safe_load(f) or {}
                 val_rules = rules.get('validation_rules', {})

                 # Extract Maps
                 rdma_subnic_map = val_rules.get('rdma_subnets', {})
                 rail_config = val_rules.get('rail_alignment', {})
                 host_exceptions_raw = {}
                 # Load from config/fabric_rules.yaml to preserve manual edits
                 config_path = os.path.join(os.path.dirname(output_dir), '..', 'config', 'fabric_rules.yaml')
                 config_path = os.path.abspath(config_path)
                 if os.path.exists(config_path):
                     try:
                         with open(config_path) as cf:
                             cfg = yaml.safe_load(cf) or {}
                             host_exceptions_raw = cfg.get('validation_rules', {}).get('host_exceptions', {})
                     except:
                         host_exceptions_raw = val_rules.get('host_exceptions', {})
                 else:
                     host_exceptions_raw = val_rules.get('host_exceptions', {})


                 # Support both list and dict formats for host_exceptions
                 # List format (new): ['host1', 'host2', 'host3']
                 # Dict format (legacy): {'host1': 'ignore', 'host2': 'warning'}
                 host_exceptions = {}
                 if isinstance(host_exceptions_raw, list):
                     # Convert list to dict with 'ignore' action for all
                     for host in host_exceptions_raw:
                         host_exceptions[host] = 'ignore'
                 elif isinstance(host_exceptions_raw, dict):
                     host_exceptions = host_exceptions_raw

                 for rail, devices in rail_config.items():
                     for dev in devices:
                         loaded_rail_map[dev] = rail
        else:
            print(f"Note: fabric_rules.yaml not found at {rules_path} - will be generated")
    except Exception as e:
        print(f"Warning: Failed to load fabric_rules.yaml: {e}")

    return val_rules, loaded_rail_map, rdma_subnic_map, host_exceptions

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
    val_rules, loaded_rail_map, rdma_subnic_map, host_exceptions = _load_validation_rules(model, output_dir)

    # Initialize Defaults
    expected_speed = '400G'
    expected_nic_speed = None
    expected_switch_speed = None
    expected_mtu = 9100
    expected_fec = 'rs'
    switch_links = 32
    host_nics = 8
    total_host_links = 72
    total_switch_links = 144

    # Extract Global Rules
    g_rules = val_rules.get('global', {})
    expected_speed = g_rules.get('speed', expected_speed)
    expected_nic_speed = g_rules.get('nic_speed', expected_speed)
    expected_switch_speed = g_rules.get('switch_speed', expected_speed)
    expected_mtu = g_rules.get('mtu', expected_mtu)
    expected_fec = g_rules.get('fec', expected_fec)
    switch_links = g_rules.get('switch_links', switch_links)
    host_nics = g_rules.get('host_nics', host_nics)
    total_host_links = g_rules.get('total_host_links', total_host_links)
    total_host_links = g_rules.get('total_host_links', total_host_links)
    total_switch_links = g_rules.get('total_switch_links', total_switch_links)

    # Extract Rail Balance Rules (support legacy and current structures)
    rail_balance_rules = val_rules.get('rail_balance', {}) or val_rules.get('rails', {}).get('balance', {})
    allowed_rails_per_leaf = rail_balance_rules.get('allowed_rails_per_leaf')
    if not allowed_rails_per_leaf:
        allowed_rails_per_leaf = rail_balance_rules.get('allowed_host_counts', [1, 4])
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
            summary['ignored_links'] += 1 # Factor into  filtering
            summary['issues'].append(f"⚠️ Ignored: {desc}")
            summary['warnings'] += 1 # Count as warning as requested
            return False  # Return False to indicate issue was ignored

        summary['issues'].append(f"{label} {desc}")

        if effective_severity == 'critical':
            summary['critical'] += 1
        else:
            summary['warnings'] += 1

        return True

    transport_mode = g_rules.get('transport_mode', 'roce_lossless') # Options: roce_lossless, uec, roce_loose

    # Transport Mode / PFC Validation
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
                     if l['source'] == node:
                         ifname = l['source_port']
                     else:
                         ifname = l['target_port']
                     for r_id, mapped_if in model.rail_mapping[node].items():
                         if mapped_if == ifname:
                             rail = r_id
                             break

                if rail is not None:
                     leaf_rail_map[leaf][rail] += 1
                     host_leaf_rails[node][leaf].append(rail)

    # Check for duplicate rail landing
    # Detect ToR/Fat-tree mode: hosts land on a single leaf
    tor_hosts = 0
    total_hosts = len(host_leaf_rails)
    for host, leafs in host_leaf_rails.items():
        if len(leafs.keys()) <= 1:
            tor_hosts += 1

    is_tor_topology = (total_hosts > 0 and (tor_hosts / total_hosts) >= 0.8)
    if is_tor_topology and host_nics:
        # In ToR/Fat-tree, all rails can land on a single leaf
        allowed_rails_per_leaf = [host_nics]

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
            if speed != '0':
                 # Pick expected speed by link type
                 link_expected = expected_speed
                 if l.get('type') == 'host-link' and expected_nic_speed:
                     link_expected = expected_nic_speed
                 elif l.get('type') == 'switch-link' and expected_switch_speed:
                     link_expected = expected_switch_speed
                 if speed != link_expected:
                     add_issue(f"Speed Mismatch: Link {l['id']} is {speed} (Expected {link_expected})", 'warning', [l['source'], l['target']])

            # Create normalized link ID for bidirectional matching
            n1, n2 = sorted([l['source'], l['target']])
            base_link = f"{n1}<->{n2}"
            link_speed_map[base_link].append((l['id'], speed))

        # Check temperature threshold violations
        temp_threshold = val_rules.get('error_thresholds', {}).get('temperature', 65)
        link_details = l.get('details', {})

        # Check for temperature at root level of details (from transceiver data)
        if 'Temperature' in link_details:
            try:
                temp_str = link_details['Temperature']
                # Parse temperature: "56.6328C" -> 56.6328
                temp_val = float(temp_str.replace('C', '').strip())
                if temp_val > temp_threshold:
                    add_issue(f"Temperature Violation: {l['id']} is {temp_val:.1f}°C (Threshold {temp_threshold}°C)",
                             'warning', [l['source'], l['target']])
                    if l.get('health') == 'healthy':
                        l['health'] = 'warning'
            except (ValueError, TypeError, AttributeError):
                pass  # Ignore non-numeric or malformed temperature values

        # Also check Host Statistics and Switch Statistics for temperature if present
        for stats_key in ['Host Statistics', 'Switch Statistics']:
            stats = link_details.get(stats_key, {})
            if 'Temperature' in stats:
                try:
                    temp_str = stats['Temperature']
                    temp_val = float(temp_str.replace('C', '').strip())
                    if temp_val > temp_threshold:
                        add_issue(f"Temperature Violation: {l['id']} ({stats_key}) is {temp_val:.1f}°C (Threshold {temp_threshold}°C)",
                                 'warning', [l['source'], l['target']])
                        if l.get('health') == 'healthy':
                            l['health'] = 'warning'
                except (ValueError, TypeError, AttributeError):
                    pass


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

    # 2.5 Missing Link - Check connectivity counts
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

            # Strict IP Pattern Validation (Optional/Legacy check)
            # Only enforce if we strictly see 1 or 2 usage, otherwise assume different schema
            # leaf_grp = parsed['group']
            # host_off = parsed['host']

            # (Checks removed to avoid false positives on non-standard IP schemas like 10.235.x.x)

    # 4. RDMA Consistency Check
    # Map: Interface Name -> set(RDMA Devices)
    iface_rdma_map = defaultdict(set)

    # Load Validation Rules from external file


    # Fallback Defaults if file missing or empty
    if not rdma_subnic_map:
        rdma_subnic_map = {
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
                 expected_subnet = rdma_subnic_map.get(rdma)
                 if expected_subnet is None and rdma_subnic_map:
                     iface = details.get('Interface', 'Unknown')
                     issue = f"Host {host}:{iface}: RDMA {rdma} not present in rdma_subnets rules"
                     summary['ip_mismatches'].append(issue)
                     summary['issues'].append(f"⚠️ RDMA/IP Mismatch: {issue}")
                     summary['warnings'] += 1
                     continue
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

    # 4.6 RDMA Dev -> BDF Consistency (Cross-Node)
    # Verify that each RDMA device maps to the same BDF across nodes
    # This validates physical card alignment for RDMA device IDs
    rdma_dev_bdf_map = defaultdict(list)  # rdma_dev -> [(host, iface, bdf)]

    for l in model.links:
        if l.get('type') == 'host-link':
            details = l.get('details', {}).get('Host Interface', {})
            rdma = details.get('RDMA Dev', 'N/A')
            iface = details.get('Interface', 'Unknown')
            bdf = details.get('BDF', 'N/A')
            host = l['source'] if model.devices.get(l['source'], {}).get('role') == 'host' else l['target']

            if rdma != 'N/A' and bdf != 'N/A':
                rdma_dev_bdf_map[rdma].append((host, iface, bdf))

    for rdma, host_bdfs in rdma_dev_bdf_map.items():
        if len(host_bdfs) > 1:
            unique_bdfs = set(bdf for _, _, bdf in host_bdfs)
            if len(unique_bdfs) > 1:
                bdf_summary = ', '.join([f"{host}:{iface}:{bdf}" for host, iface, bdf in sorted(host_bdfs)])
                issue = f"RDMA {rdma} has inconsistent BDFs across nodes: {bdf_summary}"
                summary['bdf_mismatches'].append(issue)

                affected_hosts = [host for host, _, _ in host_bdfs]
                recommendation = f"BDF Mismatch for RDMA {rdma} across nodes. Recommendation: verify PCI slot/card alignment or fix device naming/binding for consistent mapping"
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
# Helper for Offline Analysis
# ==============================================================================

def hydrate_hostvars_from_disk(hostvars, output_dir):
    """
    Scan the output directory for device folders and load their JSON artifacts
    into hostvars if not already present. This allows offline/incremental analysis.
    """
    if not os.path.exists(output_dir):
        return

    print(f"Hydrating hostvars from artifacts in {output_dir}...")

    items = [i for i in os.listdir(output_dir) if os.path.isdir(os.path.join(output_dir, i)) and i not in ['raw_data', 'exports']]
    has_short_names = any(i.startswith('amd-s') for i in items)

    # Check for subdirectories
    for item in items:
        if has_short_names and item.startswith('hpe-darkstar-ccs-'):
            continue

        item_path = os.path.join(output_dir, item)

        hostname = item
        if hostname == 'localhost':
            hostname = 'amd-s0'

        if hostname not in hostvars:
            hostvars[hostname] = {'group_names': [], 'ansible_local': {}}

        vars = hostvars[hostname]

        # Determine if Switch or Node based on artifacts
        is_switch = os.path.exists(os.path.join(item_path, 'port_matrix.json'))
        is_node = (os.path.exists(os.path.join(item_path, 'rdma_stats.json')) or
                   (os.path.exists(os.path.join(item_path, 'counters.json')) and not is_switch))

        if is_switch:
             if 'switch_servers' not in vars.get('group_names', []):
                 vars.setdefault('group_names', []).append('switch_servers')

             mapping = {
                 'switch_port_data': 'port_matrix.json',
                 'switch_lldp_data': 'lldp.json',
                 'switch_buffer_data': 'buffer_profile.json',
                 'switch_wred_data': 'wred_policy.json',
                 'switch_xcvr_data': 'xcvr_detail.json',
                 'switch_pfc_config': 'pfc_config.json',
                 'switch_bgp_data': 'bgp_summary.json'
             }

             for var_name, filename in mapping.items():
                 fpath = os.path.join(item_path, filename)
                 if os.path.exists(fpath):
                     try:
                         with open(fpath) as f:
                             vars[var_name] = json.load(f)
                     except:
                         vars[var_name] = {}

        elif is_node:
             if 'node_servers' not in vars.get('group_names', []):
                 vars.setdefault('group_names', []).append('node_servers')

             mapping = {
                 'node_counters': 'counters.json',
                 'node_qos': 'qos_config.json',
                 'node_xcvr': 'xcvr.json',
                 'node_ports': 'ports.json',
                 'node_rdma_stats': 'rdma_stats.json',
                 'node_rdma_links': 'rdma_link.json',
                 'node_dcqcn': 'dcqcn_cfg.json',
                 'node_profile': 'profile.json',
                 'node_acs': 'acs_cfg.json',
                 'node_network': 'network.json',
                 'node_xcvr_details': 'xcvr_details.txt',
                 'node_xcvr_details_json': 'xcvr_details.json',
             }

             for var_name, filename in mapping.items():
                 fpath = os.path.join(item_path, filename)
                 if os.path.exists(fpath):
                     try:
                         with open(fpath) as f:
                             if filename.endswith('.json'):
                                 vars[var_name] = json.load(f)
                             else:
                                 vars[var_name] = f.read()
                     except:
                         vars[var_name] = {}

             # Special handling for LLDP to reconstruct lldp_info
             fpath = os.path.join(item_path, 'lldp.json')
             if os.path.exists(fpath):
                 try:
                     with open(fpath) as f:
                         node_lldp = json.load(f)
                         interfaces = []
                         for item in node_lldp:
                             local_if = item.get('local_if')
                             details = item.get('details', {})
                             if local_if:
                                 interfaces.append({local_if: details})

                         if interfaces:
                             vars['lldp_info'] = {'lldp': {'interface': interfaces}}
                 except: pass

             # Populate scaleout_net facts
             if 'ansible_local' not in vars: vars['ansible_local'] = {}
             if 'scaleout_net' not in vars['ansible_local']: vars['ansible_local']['scaleout_net'] = {}

             sn = vars['ansible_local']['scaleout_net']
             sn['port'] = vars.get('node_ports', {})
             sn['port_stats'] = vars.get('node_counters', {})

             sn['port'] = vars.get('node_ports', {})
             sn['port_stats'] = vars.get('node_counters', {})

             # Fake interfaces list using rdma_stats or lldp_info if not present
             if 'interfaces' not in sn:
                 fake_interfaces = []
                 seen_ifaces = set()

                 # Strategy 0: Use LSHW output (Best Source for Hardware)
                 if 'node_network' in vars and isinstance(vars['node_network'], list):
                     for item in vars['node_network']:
                         # Skip non-claimed or disabled networks if preferred, but for inventory we want everything
                         ifname = item.get('logicalname')
                         if ifname and ifname not in seen_ifaces:
                            entry = {
                                'iface': ifname,
                                'rdma_dev': ifname,
                                'pci': item.get('businfo', '0000:00:00.0').replace('pci@', ''),
                                'mac': item.get('serial', '00:00:00:00:00:00')
                            }
                            fake_interfaces.append(entry)
                            seen_ifaces.add(ifname)

                 # Strategy 1: Use RDMA Stats (Most comprehensive for RDMA devices)
                 if 'node_rdma_stats' in vars and isinstance(vars['node_rdma_stats'], list):
                     for item in vars['node_rdma_stats']:
                         ifname = item.get('ifname')
                         if ifname and ifname not in seen_ifaces:
                             entry = {'iface': ifname, 'rdma_dev': ifname, 'pci': '00:00.0', 'mac': '00:00:00:00:00:00'}
                             fake_interfaces.append(entry)
                             seen_ifaces.add(ifname)

                 # Strategy 2: Use LLDP Info (For connected links that might not be in RDMA stats)
                 if 'lldp_info' in vars:
                     lldp_ifaces = vars['lldp_info'].get('lldp', {}).get('interface', [])
                     for item in lldp_ifaces:
                         for ifname in item.keys():
                             if ifname not in seen_ifaces:
                                 entry = {'iface': ifname, 'rdma_dev': ifname, 'pci': '00:00.0', 'mac': '00:00:00:00:00:00'}
                                 fake_interfaces.append(entry)
                                 seen_ifaces.add(ifname)

                 if fake_interfaces:
                     sn['interfaces'] = fake_interfaces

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

    # Hydrate missing data
    hydrate_hostvars_from_disk(hostvars, args.output_dir)

    print("Analyzing topology...")
    model = analyze_fabric(hostvars)

    print("Generating dynamic fabric rules...")
    generate_dynamic_rules(model, args.output_dir)

    print("Validating fabric health...")
    summary, leaf_rail_map = validate_fabric(model, args.output_dir)

    print("Generating reports...")
    os.makedirs(args.output_dir, exist_ok=True)
    os.makedirs(os.path.join(args.output_dir, "exports"), exist_ok=True)

    # NIC interface export (host-side)
    nic_matrix_path = os.path.join(args.output_dir, "exports", "nic_interfaces.csv")
    nic_rows = []
    for host, dev in model.devices.items():
        if dev.get('role') != 'host':
            continue
        interfaces = dev.get('metadata', {}).get('interfaces', [])
        for iface_obj in interfaces:
            nic_rows.append({
                'Hostname': iface_obj.get('Hostname', host),
                'Interface': iface_obj.get('Interface') or iface_obj.get('iface') or 'N/A',
                'BDF': iface_obj.get('BDF') or iface_obj.get('pci') or 'N/A',
                'MAC Address': iface_obj.get('MAC Address') or iface_obj.get('mac') or 'N/A',
                'Port UUID': iface_obj.get('Port UUID') or iface_obj.get('port_uuid') or 'N/A',
                'RDMA Dev': iface_obj.get('RDMA Dev') or iface_obj.get('rdma_dev') or 'N/A',
                'IP Address': iface_obj.get('IP Address') or iface_obj.get('ip') or 'N/A',
                'Link': iface_obj.get('Link') or iface_obj.get('link') or 'N/A',
                'Speed': iface_obj.get('Speed') or iface_obj.get('speed') or 'N/A',
                'RxOk': iface_obj.get('RxOk', 'N/A'),
                'TxOk': iface_obj.get('TxOk', 'N/A'),
                'RxBad': iface_obj.get('RxBad', 'N/A'),
                'TxBad': iface_obj.get('TxBad', 'N/A'),
                'RxPause': iface_obj.get('RxPause', 'N/A'),
                'TxPause': iface_obj.get('TxPause', 'N/A'),
                'FEC Uncorr': iface_obj.get('FEC Uncorr', 'N/A')
            })

    nic_rows.sort(key=lambda r: (r['Hostname'], natural_sort_key(r['Interface'])))

    with open(nic_matrix_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'Hostname', 'Interface', 'BDF', 'MAC Address', 'Port UUID', 'RDMA Dev',
            'IP Address', 'Link', 'Speed', 'RxOk', 'TxOk', 'RxBad', 'TxBad',
            'RxPause', 'TxPause', 'FEC Uncorr'
        ])
        writer.writeheader()
        writer.writerows(nic_rows)

    # Switch interface export
    switch_matrix_path = os.path.join(args.output_dir, "exports", "switch_interfaces.csv")
    switch_rows = []
    for hostname, dev in model.devices.items():
        if dev.get('role') not in ['leaf', 'spine', 'superspine']:
            continue
        ports = dev.get('metadata', {}).get('ports', [])
        for port in ports:
            iface = port.get('interface') or port.get('iface') or 'N/A'
            switch_rows.append({
                'Hostname': hostname,
                'Interface': iface,
                'Physical': port.get('alias', 'N/A'),
                'IP Address': port.get('ip', 'N/A'),
                'Link': port.get('link_status', port.get('status', 'N/A')),
                'Speed': port.get('speed', 'N/A'),
                'RX_OK': port.get('RX_OK', '0'),
                'TX_OK': port.get('TX_OK', '0'),
                'RX_ERR': port.get('RX_ERR', '0'),
                'TX_ERR': port.get('TX_ERR', '0'),
                'RX_DRP': port.get('RX_DRP', '0'),
                'TX_DRP': port.get('TX_DRP', '0'),
                'RX_OVR': port.get('RX_OVR', '0'),
                'TX_OVR': port.get('TX_OVR', '0')
            })

    switch_rows.sort(key=lambda r: (r['Hostname'], natural_sort_key(r['Interface'])))

    with open(switch_matrix_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'Hostname', 'Interface', 'Physical', 'IP Address', 'Link', 'Speed',
            'RX_OK', 'TX_OK', 'RX_ERR', 'TX_ERR', 'RX_DRP', 'TX_DRP', 'RX_OVR', 'TX_OVR'
        ])
        writer.writeheader()
        writer.writerows(switch_rows)

    # JSON Model
    with open(os.path.join(args.output_dir, "fabric_topology.json"), 'w') as f:
        json.dump({
            "devices": model.devices,
            "links": model.links,
            "summary": summary,
            "leaf_rail_map": leaf_rail_map,
            "rail_mapping": model.rail_mapping,
            "port_errors": model.port_errors,
            "timestamp": datetime.now().isoformat()
        }, f, indent=2)

    print(f"Fabric analysis complete!")
    print(f"Statistics:")
    print(f"   • Devices: {len(model.devices)}")
    print(f"   • Links: {len(model.links)}")
    print(f"   • Health: {summary['healthy_percentage']:.1f}%")
    print(f"   • Issues: {len(summary['issues'])}")
    print(f"   • Port Errors: {len(model.port_errors)}")
    print(f"Output files:")
    print(f"   • {args.output_dir}/fabric_topology.json")

if __name__ == "__main__":
    main()
