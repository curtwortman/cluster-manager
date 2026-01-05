#!/usr/bin/env python3
"""
Fabric Intelligence & Validation Engine
Post-processing analytics engine that compares discovered topology against
architectural design specs. Performs impact assessment for missing links,
detects rail imbalances, and generates actionable remediation recommendations.
"""

import json
import argparse
import os
from collections import defaultdict
from datetime import datetime
import re
from operator import itemgetter

# ==============================================================================
# 1. Minimal Model for Validation
# ==============================================================================

class FabricModel:
    """Lightweight model for holding topology data from JSON."""
    def __init__(self):
        self.devices = {}
        self.links = []

def load_topology_json(path):
    """Load pre-processed topology from JSON."""
    with open(path, 'r') as f:
        data = json.load(f)

    model = FabricModel()
    model.devices = data['devices']
    model.links = data['links']

    return model, data.get('summary'), data.get('leaf_rail_map')

# ==============================================================================
# 2. Helper Functions
# ==============================================================================

def extract_port_number(ifname):
    """Extract numeric port ID for sorting."""
    nums = re.findall(r'\d+', ifname)
    return int(nums[-1]) if nums else 0

def port_to_logical(ethernet_name):
    """Convert Ethernet256 -> port 33 (assuming 4-wide breakout: port = eth/4 + 1)"""
    num = extract_port_number(ethernet_name)
    return (num // 4) + 1 if num >= 0 else 0

def extract_port_status(model, device, port):
    """
    Extract port status information from device metadata.
    Returns dict with all available port information.
    """
    dev_data = model.devices.get(device, {})
    metadata = dev_data.get('metadata', {})
    ports = metadata.get('ports', [])

    for p in ports:
        if p.get('interface') == port:
            return {
                'admin': p.get('admin_status', p.get('Admin', 'Unknown')),
                'oper': p.get('link_status', p.get('Oper', 'Unknown')),
                'type': p.get('type', p.get('Type', 'Unknown')),
                'speed': p.get('speed', 'Unknown'),
                'lanes': p.get('lanes', 'Unknown'),
                'mtu': p.get('mtu', 'Unknown'),
                'fec': p.get('fec', 'Unknown'),
                'alias': p.get('alias', 'Unknown'),
                'vlan': p.get('vlan', 'Unknown')
            }

    return {
        'admin': 'Unknown', 'oper': 'Unknown', 'type': 'Unknown',
        'speed': 'Unknown', 'lanes': 'Unknown', 'mtu': 'Unknown',
        'fec': 'Unknown', 'alias': 'Unknown', 'vlan': 'Unknown'
    }

def find_expected_leaf_port(model, leaf, spine, spine_port, is_l1):
    """
    Intelligently find which leaf port should connect to the given spine port.
    Analyzes existing connection patterns to determine the actual port range being used.
    """
    dev_data = model.devices.get(leaf, {})
    metadata = dev_data.get('metadata', {})
    ports = metadata.get('ports', [])

    # Find all existing connections between this leaf and spine
    connected_leaf_ports = set()
    connected_port_nums = []

    for link in model.links:
        if (link['source'] == leaf and link['target'] == spine) or \
           (link['source'] == spine and link['target'] == leaf):
            leaf_port = link['source_port'] if link['source'] == leaf else link['target_port']
            connected_leaf_ports.add(leaf_port)
            # Extract port number
            match = re.search(r'Ethernet(\d+)', leaf_port)
            if match:
                connected_port_nums.append(int(match.group(1)))

    # If we have existing connections, analyze the pattern
    if connected_port_nums:
        min_port = min(connected_port_nums)
        max_port = max(connected_port_nums)

        # Extract all available leaf port numbers
        all_leaf_port_nums = []
        for p in ports:
            if_name = p.get('interface', '')
            match = re.search(r'Ethernet(\d+)', if_name)
            if match:
                all_leaf_port_nums.append(int(match.group(1)))

        # Expand range down a bit to catch ports just before the minimum
        candidate_range_start = max(0, min_port - 10)  # Look a bit before min
        candidate_range_end = max_port + 20  # Allow some extension
        candidate_range = range(candidate_range_start, candidate_range_end)

        # Find unconnected ports, preferring those closer to min_port
        candidates = []
        for port_num in sorted(all_leaf_port_nums):
            if port_num in candidate_range:
                port_name = f"Ethernet{port_num}"
                if port_name not in connected_leaf_ports:
                    candidates.append(port_num)

        # Return the candidate closest to min_port
        if candidates:
            best_candidate = min(candidates, key=lambda x: abs(x - min_port))
            port_name = f"Ethernet{best_candidate}"
            for p in ports:
                if p.get('interface') == port_name:
                    return {
                        'port': port_name,
                        'admin': p.get('admin_status', p.get('Admin', 'Unknown')),
                        'oper': p.get('link_status', p.get('Oper', 'Unknown')),
                        'type': p.get('type', p.get('Type', 'Unknown')),
                        'lanes': p.get('lanes', 'Unknown'),
                        'speed': p.get('speed', 'Unknown'),
                        'mtu': p.get('mtu', 'Unknown'),
                        'fec': p.get('fec', 'Unknown'),
                        'alias': p.get('alias', 'Unknown'),
                        'vlan': p.get('vlan', 'Unknown')
                    }

    # Fallback: if no pattern detected, just find first unconnected port
    all_ports_set = set(p.get('interface') for p in ports if p.get('interface'))
    for port_name in sorted(all_ports_set):
        if port_name not in connected_leaf_ports and 'Ethernet' in port_name:
            for p in ports:
                if p.get('interface') == port_name:
                    return {
                        'port': port_name,
                        'admin': p.get('admin_status', p.get('Admin', 'Unknown')),
                        'oper': p.get('link_status', p.get('Oper', 'Unknown')),
                        'type': p.get('type', p.get('Type', 'Unknown')),
                        'lanes': p.get('lanes', 'Unknown'),
                        'speed': p.get('speed', 'Unknown'),
                        'mtu': p.get('mtu', 'Unknown'),
                        'fec': p.get('fec', 'Unknown'),
                        'alias': p.get('alias', 'Unknown'),
                        'vlan': p.get('vlan', 'Unknown')
                    }

    return {
        'port': 'Candidate not found',
        'admin': 'Unknown', 'oper': 'Unknown', 'type': 'Unknown',
        'lanes': 'Unknown', 'speed': 'Unknown', 'mtu': 'Unknown',
        'fec': 'Unknown', 'alias': 'Unknown', 'vlan': 'Unknown'
    }

def diagnose_link_failure(spine_info, leaf_info):
    """
    Diagnose the type of link failure based on Admin and Oper status.
    Returns a diagnosis string.
    """
    spine_admin = str(spine_info.get('admin', '')).lower()
    spine_oper = str(spine_info.get('oper', '')).lower()
    leaf_admin = str(leaf_info.get('admin', '')).lower()
    leaf_oper = str(leaf_info.get('oper', '')).lower()

    # Case 1: Both sides Admin down
    if 'down' in spine_admin and 'down' in leaf_admin:
        return "⚙️ Configuration Issue: Both sides Admin down - ports not enabled"

    # Case 2: One side Admin down
    elif 'down' in spine_admin:
        return "⚙️ Configuration Issue: Spine port Admin down"
    elif 'down' in leaf_admin:
        return "⚙️ Configuration Issue: Leaf port Admin down"

    # Case 3: Both Admin up but both Oper down
    elif 'up' in spine_admin and 'up' in leaf_admin and 'down' in spine_oper and 'down' in leaf_oper:
        return "🔌 Physical Layer Issue: Both Admin up, both Oper down - Check cable/transceiver"

    # Case 4: Admin up, one side Oper down
    elif 'up' in spine_admin and 'down' in spine_oper:
        return "⚠️ Spine Physical Issue: Admin up, Oper down - Check transceiver/cable on spine side"
    elif 'up' in leaf_admin and 'down' in leaf_oper:
        return "⚠️ Leaf Physical Issue: Admin up, Oper down - Check transceiver/cable on leaf side"

    # Case 5: No LLDP discovery (cable not connected or miscabled)
    elif 'unknown' in spine_admin.lower() or 'unknown' in leaf_admin.lower():
        return "❓ Discovery Issue: Port status unknown - Cable may not be connected"

    # Default
    return "❓ Unknown Issue: Investigate both ends manually"

# ==============================================================================
# 3. Enhanced Validation & Intelligence Engine
# ==============================================================================

def extract_port_from_alias(alias):
    """
    Extract physical port number from Alias field.

    Common formats:
        - 'Eth1/5/' -> '5'
        - 'Ethernet1/10' -> '10'
        - 'etp5' -> '5'
        - 'N/A' -> 'N/A'

    Args:
        alias: Alias string from port metadata

    Returns:
        Extracted port number as string, or 'N/A' if not found
    """
    if not alias or alias == 'Unknown' or alias == 'N/A':
        return 'N/A'

    # Try to match Eth1/$PORT/ or Ethernet1/$PORT format
    import re
    match = re.search(r'Eth(?:ernet)?1?/(\d+)', alias, re.IGNORECASE)
    if match:
        return match.group(1)

    # Try to match etp$PORT format
    match = re.search(r'etp(\d+)', alias, re.IGNORECASE)
    if match:
        return match.group(1)

    # If no pattern matches, return the alias as-is
    return alias

def create_missing_link_record(model, local_device, local_port, remote_device, remote_port_finder,
                                rail, expected_count, extra_fields=None):
    """
    Generic helper to create a missing link record with port information from both sides.

    Args:
        model: FabricModel with device and port metadata
        local_device: Name of the local device (e.g., spine)
        local_port: Port name on local device
        remote_device: Name of the remote device (e.g., leaf or superspine)
        remote_port_finder: Function or dict that returns remote port info
        rail: Rail name for this connection
        expected_count: Total expected links for capacity impact calculation
        extra_fields: Optional dict of additional fields to include in the record

    Returns:
        Dict with comprehensive port information from both sides
    """
    # Extract local port information
    local_port_info = extract_port_status(model, local_device, local_port)

    # Get remote port information (could be from finder function or direct dict)
    if callable(remote_port_finder):
        remote_port_info = remote_port_finder()
    else:
        remote_port_info = remote_port_finder

    # Build the standardized record
    record = {
        'local_device': local_device,
        'local_interface': local_port,  # SONiC interface name (e.g., Ethernet0)
        'local_port': extract_port_from_alias(local_port_info.get('alias', 'Unknown')),  # Physical port from alias
        'local_port_logical': port_to_logical(local_port),
        'local_port_admin': local_port_info.get('admin', 'Unknown'),
        'local_port_oper': local_port_info.get('oper', 'Unknown'),
        'local_port_type': local_port_info.get('type', 'Unknown'),
        'local_lanes': local_port_info.get('lanes', 'Unknown'),
        'local_speed': local_port_info.get('speed', 'Unknown'),
        'local_mtu': local_port_info.get('mtu', 'Unknown'),
        'local_fec': local_port_info.get('fec', 'Unknown'),
        'local_alias': local_port_info.get('alias', 'Unknown'),
        'local_vlan': local_port_info.get('vlan', 'Unknown'),
        'remote_device': remote_device,
        'remote_interface_candidate': remote_port_info.get('port', 'Unknown'),  # SONiC interface name
        'remote_port_candidate': extract_port_from_alias(remote_port_info.get('alias', 'Unknown')),  # Physical port from alias
        'remote_port_admin': remote_port_info.get('admin', 'Unknown'),
        'remote_port_oper': remote_port_info.get('oper', 'Unknown'),
        'remote_lanes': remote_port_info.get('lanes', 'Unknown'),
        'remote_speed': remote_port_info.get('speed', 'Unknown'),
        'remote_type': remote_port_info.get('type', 'Unknown'),
        'remote_mtu': remote_port_info.get('mtu', 'Unknown'),
        'remote_fec': remote_port_info.get('fec', 'Unknown'),
        'remote_alias': remote_port_info.get('alias', 'Unknown'),
        'remote_vlan': remote_port_info.get('vlan', 'Unknown'),
        'rail': rail,
        'capacity_impact': (1 / expected_count) * 100,
        'diagnosis': diagnose_link_failure(local_port_info, remote_port_info)
    }

    # Add any extra fields specific to this connection type
    if extra_fields:
        record.update(extra_fields)

    return record

def generate_topology_validation(model, output_dir, summary, leaf_rail_map):
    """Generate comprehensive fabric validation with in-depth insights and actionable guidance."""
    path = os.path.join(output_dir, "fabric_validation.md")

    # 1. Gather Data
    link_counts = defaultdict(int)
    actual_ports_map = defaultdict(set)

    # Track per-link details for deep analysis
    link_details = []

    for l in model.links:
        s, d = sorted((l['source'], l['target']))
        link_counts[(s, d)] += 1
        actual_ports_map[(l['source'], l['target'])].add(l['source_port'])
        actual_ports_map[(l['target'], l['source'])].add(l['target_port'])
        link_details.append(l)

    # Devices by role/rail
    rails = defaultdict(lambda: {'L1':[], 'L2':[], 'S1':[], 'S2':[]})
    ssps = []
    hosts = []

    for d, data in model.devices.items():
        role = data.get('role', 'unknown')
        if role == 'superspine':
            ssps.append(d)
        elif role == 'host':
            hosts.append(d)

        m = re.match(r'(Rail\d+)-([LS])(\d+)', d)
        if m:
            r_name, type_char, idx = m.groups()
            key = f"{type_char}{idx}"
            rails[r_name][key].append(d)

    # 2. Define Expected Topology Rules
    checks = []
    rail_stats = defaultdict(lambda: {'exp':0, 'act':0, 'ls_status': True, 'ss_status': True, 'lh_status': True})

    # Expected port ranges (design spec)
    l1_spine_ports = {f"Ethernet{i}" for i in range(0, 32, 4)}  # Ports 0-28 (logical 1-4, 2 links/port)
    l2_spine_ports = {f"Ethernet{i}" for i in range(56, 96, 4)}  # Ports 56-92 (logical 8-12, 2 links/port)

    # 3. Leaf-Spine Validation with Port Analysis
    check_id = 1
    missing_cables = []

    for r_name in sorted(rails.keys()):
        r_devs = rails[r_name]
        spines = r_devs['S1'] + r_devs['S2']
        leafs = r_devs['L1'] + r_devs['L2']

        for leaf in leafs:
            is_l1 = 'L1' in leaf
            expected_ports = l1_spine_ports if is_l1 else l2_spine_ports
            expected_count = len(expected_ports)
            leaf_type = "L1" if is_l1 else "L2"

            for spine in spines:
                actual_ports = actual_ports_map[(spine, leaf)]
                actual_count = len(actual_ports)

                rail_stats[r_name]['exp'] += expected_count
                rail_stats[r_name]['act'] += actual_count

                missing = expected_ports - actual_ports
                unexpected = actual_ports - expected_ports

                status = "✅ PASS"
                details_list = []

                if missing:
                    status = "❌ FAIL"
                    rail_stats[r_name]['ls_status'] = False
                    missing_sorted = sorted(list(missing), key=extract_port_number)
                    details_list.append(f"Missing Spine-side connections on: {missing_sorted}")

                    # Record for detailed analysis with port status from both sides
                    for port in missing:
                        # Use generic helper to create missing link record
                        record = create_missing_link_record(
                            model=model,
                            local_device=spine,
                            local_port=port,
                            remote_device=leaf,
                            remote_port_finder=lambda p=port: find_expected_leaf_port(model, leaf, spine, p, is_l1),
                            rail=r_name,
                            expected_count=expected_count
                        )

                        # Map generic fields to legacy field names for backward compatibility
                        missing_cables.append({
                            'leaf': leaf,
                            'leaf_type': leaf_type,
                            'spine': spine,
                            'spine_port': port,
                            'spine_port_logical': record['local_port_logical'],
                            'spine_port_admin': record['local_port_admin'],
                            'spine_port_oper': record['local_port_oper'],
                            'spine_port_type': record['local_port_type'],
                            'spine_lanes': record['local_lanes'],
                            'spine_speed': record['local_speed'],
                            'spine_mtu': record['local_mtu'],
                            'spine_fec': record['local_fec'],
                            'spine_alias': record['local_alias'],
                            'spine_vlan': record['local_vlan'],
                            'leaf_port_candidate': record['remote_port_candidate'],
                            'leaf_port_admin': record['remote_port_admin'],
                            'leaf_port_oper': record['remote_port_oper'],
                            'leaf_port_type': record['remote_type'],
                            'leaf_lanes': record['remote_lanes'],
                            'leaf_speed': record['remote_speed'],
                            'leaf_mtu': record['remote_mtu'],
                            'leaf_fec': record['remote_fec'],
                            'leaf_alias': record['remote_alias'],
                            'leaf_vlan': record['remote_vlan'],
                            'rail': r_name,
                            'capacity_impact': record['capacity_impact'],
                            'diagnosis': record['diagnosis']
                        })

                if unexpected:
                    status = "⚠️ WARN" if status == "✅ PASS" else "❌ FAIL"
                    details_list.append(f"Unexpected connections on Spine ports: {sorted(list(unexpected), key=extract_port_number)}")

                if not missing and not unexpected:
                    details_list.append(f"All {expected_count} expected links found.")

                checks.append({
                    'id': f"LS-{check_id:03d}",
                    'conn': f"{leaf} ↔ {spine}",
                    'exp': expected_count,
                    'act': actual_count,
                    'status': status,
                    'details': "; ".join(details_list),
                    'missing_ports': list(missing) if missing else [],
                    'leaf': leaf,
                    'spine': spine
                })
                check_id += 1

    # 4. Spine-SuperSpine Validation with Port Analysis
    ss_check_id = 1
    ss_missing_cables = []

    # Expected port ranges for Spine-SuperSpine connections (design spec)
    # Spine ports to SuperSpine: typically Ethernet32-68 (logical ports 5-9, 2 links per port = 18 total)
    spine_ssp_ports = {f"Ethernet{i}" for i in range(32, 72, 4)}  # Ports 32-68 (9 ports × 2 = 18 links)

    for r_name in sorted(rails.keys()):
        r_devs = rails[r_name]
        for spine in r_devs['S1'] + r_devs['S2']:
            target_ssp_key = "SSP1" if "S1" in spine else "SSP2"
            targets = [s for s in ssps if target_ssp_key in s]

            for t_ssp in targets:
                # Get actual ports used for this connection
                actual_spine_ports = actual_ports_map[(spine, t_ssp)]
                actual_ssp_ports = actual_ports_map[(t_ssp, spine)]

                s, d = sorted((spine, t_ssp))
                actual = link_counts[(s, d)]
                expect = 18  # Design spec: 9 ports × 2 links

                # Determine missing ports on spine side
                missing_spine_ports = spine_ssp_ports - actual_spine_ports

                status = "✅ PASS" if actual == expect else ("⚠️ WARN" if actual >= 9 else "❌ FAIL")
                details_list = []

                if missing_spine_ports:
                    missing_sorted = sorted(list(missing_spine_ports), key=extract_port_number)
                    details_list.append(f"Missing Spine-side connections on: {missing_sorted}")

                    # Record detailed port status for each missing link
                    for port in missing_spine_ports:
                        # Helper function to find superspine candidate port
                        def find_ssp_port():
                            # For superspine, we need to infer which port should connect
                            # Since we don't have a clear pattern like leaf-spine, we'll look for unused ports
                            ssp_metadata = model.devices.get(t_ssp, {}).get('metadata', {})
                            ssp_all_ports = ssp_metadata.get('ports', [])
                            connected_ssp_ports = {l['source_port'] if l['source'] == t_ssp else l['target_port']
                                                  for l in model.links
                                                  if t_ssp in [l['source'], l['target']]}

                            # Find first unconnected port as candidate
                            for p in ssp_all_ports:
                                if p.get('interface') not in connected_ssp_ports and 'Ethernet' in p.get('interface', ''):
                                    return {
                                        'port': p.get('interface', 'Unknown'),
                                        'admin': p.get('admin_status', p.get('Admin', 'Unknown')),
                                        'oper': p.get('link_status', p.get('Oper', 'Unknown')),
                                        'type': p.get('type', p.get('Type', 'Unknown')),
                                        'lanes': p.get('lanes', 'Unknown'),
                                        'speed': p.get('speed', 'Unknown'),
                                        'mtu': p.get('mtu', 'Unknown'),
                                        'fec': p.get('fec', 'Unknown'),
                                        'alias': p.get('alias', 'Unknown'),
                                        'vlan': p.get('vlan', 'Unknown')
                                    }

                            # No candidate found
                            return {
                                'port': 'Unknown', 'admin': 'Unknown', 'oper': 'Unknown',
                                'type': 'Unknown', 'lanes': 'Unknown', 'speed': 'Unknown',
                                'mtu': 'Unknown', 'fec': 'Unknown', 'alias': 'Unknown', 'vlan': 'Unknown'
                            }

                        # Use generic helper to create missing link record
                        record = create_missing_link_record(
                            model=model,
                            local_device=spine,
                            local_port=port,
                            remote_device=t_ssp,
                            remote_port_finder=find_ssp_port,
                            rail=r_name,
                            expected_count=expect
                        )

                        # Map generic fields to legacy field names for backward compatibility
                        ss_missing_cables.append({
                            'spine': spine,
                            'superspine': t_ssp,
                            'spine_port': port,
                            'spine_port_logical': record['local_port_logical'],
                            'spine_port_admin': record['local_port_admin'],
                            'spine_port_oper': record['local_port_oper'],
                            'spine_port_type': record['local_port_type'],
                            'spine_lanes': record['local_lanes'],
                            'spine_speed': record['local_speed'],
                            'spine_mtu': record['local_mtu'],
                            'spine_fec': record['local_fec'],
                            'spine_alias': record['local_alias'],
                            'spine_vlan': record['local_vlan'],
                            'ssp_port_candidate': record['remote_port_candidate'],
                            'ssp_port_admin': record['remote_port_admin'],
                            'ssp_port_oper': record['remote_port_oper'],
                            'ssp_port_type': record['remote_type'],
                            'ssp_lanes': record['remote_lanes'],
                            'ssp_speed': record['remote_speed'],
                            'ssp_mtu': record['remote_mtu'],
                            'ssp_fec': record['remote_fec'],
                            'ssp_alias': record['remote_alias'],
                            'ssp_vlan': record['remote_vlan'],
                            'rail': r_name,
                            'capacity_impact': record['capacity_impact'],
                            'diagnosis': record['diagnosis']
                        })

                if not details_list:
                    details_list.append(f"Found {actual}/{expect} links")

                if actual < expect: rail_stats[r_name]['ss_status'] = False

                checks.append({
                    'id': f"SS-{ss_check_id:03d}",
                    'conn': f"{spine} ↔ {t_ssp}",
                    'exp': expect,
                    'act': actual,
                    'status': status,
                    'details': "; ".join(details_list)
                })
                ss_check_id += 1

    # 5. Host Balance Validation
    leaf_hosts = defaultdict(set)
    for l in model.links:
        s, d = l['source'], l['target']
        s_role = model.devices.get(s,{}).get('role')
        d_role = model.devices.get(d,{}).get('role')

        if s_role == 'leaf' and d_role == 'host':
            leaf_hosts[s].add(d)
        elif d_role == 'leaf' and s_role == 'host':
            leaf_hosts[d].add(s)

    balance_checks = []
    for r_name in sorted(rails.keys()):
        for leaf in rails[r_name]['L1']:
            count = len(leaf_hosts[leaf])
            status = "✅ Balanced" if count == 4 else "⚠️ Imbalanced"
            if count != 4: rail_stats[r_name]['lh_status'] = False
            balance_checks.append({'leaf': leaf, 'leaf_type': 'L1', 'exp': 4, 'act': count, 'status': status, 'rail': r_name})

        for leaf in rails[r_name]['L2']:
            count = len(leaf_hosts[leaf])
            status = "✅ Balanced" if count == 4 else "⚠️ Imbalanced"
            if count != 4: rail_stats[r_name]['lh_status'] = False
            balance_checks.append({'leaf': leaf, 'leaf_type': 'L2', 'exp': 4, 'act': count, 'status': status, 'rail': r_name})

    # ==============================================================================
    # 6. Generate Comprehensive Report
    # ==============================================================================

    content = "# Fabric Validation & Recommendations \n\n"
    content += f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"

    content += "---\n\n"

    # Section 1: Executive Summary
    content += "## 1. Executive Summary\n\n"

    total_exp = sum(st['exp'] for st in rail_stats.values())
    total_act = sum(st['act'] for st in rail_stats.values())
    efficiency = (total_act / total_exp * 100) if total_exp > 0 else 0

    content += f"**Fabric Efficiency**: {efficiency:.1f}% ({total_act}/{total_exp} leaf-spine links active)\n\n"

    content += "| Rail | Leaf-Spine Status | Spine-SS Status | Host Balance | Links (Act/Exp) |\n"
    content += "|---|---|---|---|---|\n"

    for r in sorted(rails.keys()):
        st = rail_stats[r]
        ls_icon = "✅" if st['ls_status'] else "❌"
        ss_icon = "✅" if st['ss_status'] else "⚠️"
        lh_icon = "✅" if st['lh_status'] else "⚠️"
        content += f"| {r} | {ls_icon} | {ss_icon} | {lh_icon} | {st['act']} / {st['exp']} |\n"

    # ==============================================================================
    # Section 2: Detailed Analysis of Missing Links (Generic for All Connection Types)
    # ==============================================================================

    # Normalize all missing cables into a unified format with local/remote terminology
    all_missing_links = []

    # Add Leaf-Spine missing cables
    for cable in missing_cables:
        all_missing_links.append({
            'connection_type': 'Leaf-Spine',
            'local_device': cable['spine'],
            'local_role': 'Spine',
            'local_interface': cable['spine_port'],  # SONiC interface name
            'local_port': extract_port_from_alias(cable.get('spine_alias', 'N/A')),  # Physical port from alias
            'local_port_logical': cable['spine_port_logical'],
            'local_admin': cable['spine_port_admin'],
            'local_oper': cable['spine_port_oper'],
            'local_type': cable['spine_port_type'],
            'local_lanes': cable.get('spine_lanes', 'N/A'),
            'local_speed': cable.get('spine_speed', '400G'),
            'local_mtu': cable.get('spine_mtu', '9100'),
            'local_fec': cable.get('spine_fec', 'rs'),
            'local_alias': cable.get('spine_alias', 'N/A'),
            'local_vlan': cable.get('spine_vlan', 'routed'),
            'remote_device': cable['leaf'],
            'remote_role': 'Leaf',
            'remote_interface': cable['leaf_port_candidate'],  # SONiC interface name
            'remote_port': extract_port_from_alias(cable.get('leaf_alias', 'N/A')),  # Physical port from alias
            'remote_admin': cable['leaf_port_admin'],
            'remote_oper': cable['leaf_port_oper'],
            'remote_type': cable.get('leaf_port_type', 'Unknown'),
            'remote_lanes': cable.get('leaf_lanes', 'N/A'),
            'remote_speed': cable.get('leaf_speed', '400G'),
            'remote_mtu': cable.get('leaf_mtu', '9100'),
            'remote_fec': cable.get('leaf_fec', 'rs'),
            'remote_alias': cable.get('leaf_alias', 'N/A'),
            'remote_vlan': cable.get('leaf_vlan', 'routed'),
            'rail': cable['rail'],
            'capacity_impact': cable['capacity_impact'],
            'diagnosis': cable['diagnosis'],
            'expected_links': 8 if cable['leaf_type'] == 'L1' else 10,
            'expected_ports_desc': f"Ethernet0, 4, 8, 12, 16, 20, 24, 28 (logical 1-4)" if cable['leaf_type'] == 'L1' else "Ethernet56, 60, 64, 68, 72, 76, 80, 84, 88, 92 (logical 8-12)"
        })

    # Add Spine-SuperSpine missing cables
    for cable in ss_missing_cables:
        all_missing_links.append({
            'connection_type': 'Spine-SuperSpine',
            'local_device': cable['spine'],
            'local_role': 'Spine',
            'local_interface': cable['spine_port'],  # SONiC interface name
            'local_port': extract_port_from_alias(cable.get('spine_alias', 'N/A')),  # Physical port from alias
            'local_port_logical': cable['spine_port_logical'],
            'local_admin': cable['spine_port_admin'],
            'local_oper': cable['spine_port_oper'],
            'local_type': cable['spine_port_type'],
            'local_lanes': cable.get('spine_lanes', 'N/A'),
            'local_speed': cable.get('spine_speed', '400G'),
            'local_mtu': cable.get('spine_mtu', '9100'),
            'local_fec': cable.get('spine_fec', 'rs'),
            'local_alias': cable.get('spine_alias', 'N/A'),
            'local_vlan': cable.get('spine_vlan', 'routed'),
            'remote_device': cable['superspine'],
            'remote_role': 'SuperSpine',
            'remote_interface': cable['ssp_port_candidate'],  # SONiC interface name
            'remote_port': extract_port_from_alias(cable.get('ssp_alias', 'N/A')),  # Physical port from alias
            'remote_admin': cable['ssp_port_admin'],
            'remote_oper': cable['ssp_port_oper'],
            'remote_type': cable.get('ssp_port_type', 'Unknown'),
            'remote_lanes': cable.get('ssp_lanes', 'N/A'),
            'remote_speed': cable.get('ssp_speed', '400G'),
            'remote_mtu': cable.get('ssp_mtu', '9100'),
            'remote_fec': cable.get('ssp_fec', 'rs'),
            'remote_alias': cable.get('ssp_alias', 'N/A'),
            'remote_vlan': cable.get('ssp_vlan', 'routed'),
            'rail': cable['rail'],
            'capacity_impact': cable['capacity_impact'],
            'diagnosis': cable['diagnosis'],
            'expected_links': 18,
            'expected_ports_desc': "Ethernet32, 36, 40, 44, 48, 52, 56, 60, 64, 68 (logical 5-9)"
        })

    # Generate unified missing links report
    if all_missing_links:
        content += "\n---\n\n"
        content += "## 2. Detailed Analysis of Missing Links\n\n"
        content += f"**Total Missing Links**: {len(all_missing_links)}\n\n"

        # Group by connection type for summary
        from collections import Counter
        type_counts = Counter(link['connection_type'] for link in all_missing_links)
        content += "**Breakdown by Connection Type:**\n"
        for conn_type, count in sorted(type_counts.items()):
            content += f"- {conn_type}: {count} missing link(s)\n"
        content += "\n"

        for idx, link in enumerate(all_missing_links, 1):
            content += f"### Missing Link #{idx}: **{link['local_device']} ↔ {link['remote_device']}** ({link['connection_type']})\n\n"

            # Diagnosis Banner
            content += f"**🔍 Diagnosis**: {link['diagnosis']}\n\n"

            # Generic Port Status Table - Role-based approach
            content += f"**Port Status Summary:**\n\n"
            content += "| Role | Device | Port | Interface | Lanes | Speed | MTU | FEC | Alias | Vlan | Oper | Admin | Type |\n"
            content += "|------|--------|------|-----------|-------|-------|-----|-----|-------|------|------|-------|------|\n"
            content += f"| {link['local_role']} | {link['local_device']} | {link['local_port']} | {link['local_interface']} | {link['local_lanes']} | {link['local_speed']} | {link['local_mtu']} | {link['local_fec']} | {link['local_alias']} | {link['local_vlan']} | **{link['local_oper']}** | **{link['local_admin']}** | {link['local_type']} |\n"
            content += f"| {link['remote_role']} | {link['remote_device']} | {link['remote_port']} | {link['remote_interface']} | {link['remote_lanes']} | {link['remote_speed']} | {link['remote_mtu']} | {link['remote_fec']} | {link['remote_alias']} | {link['remote_vlan']} | **{link['remote_oper']}** | **{link['remote_admin']}** | {link['remote_type']} |\n"
            content += "\n"

            # Design spec expectations
            content += f"**Expected from Design Spec:**\n\n"
            content += f"```\n"
            content += f"Connection Type: {link['connection_type']}\n"
            content += f"Expected Links: {link['expected_links']} between {link['local_device']} ↔ {link['remote_device']}\n"
            content += f"Port Range: {link['expected_ports_desc']}\n"
            content += f"Pattern: 2 parallel links per port group\n"
            content += f"```\n\n"

            # Missing interface/port detail
            content += f"**Missing Connection:**\n\n"
            content += f"```\n"
            content += f"MISSING: {link['local_device']}\n"
            content += f"  Interface: {link['local_interface']} (logical port {link['local_port_logical']})\n"
            content += f"  Physical Port: {link['local_port']}\n"
            content += f"\n"
            content += f"Expected remote: {link['remote_device']}\n"
            content += f"  Interface: {link['remote_interface']}\n"
            content += f"  Physical Port: {link['remote_port']}\n"
            content += f"```\n\n"

            # Impact analysis
            content += f"**Impact:**\n\n"
            content += f"- **Bandwidth**: {link['capacity_impact']:.1f}% capacity reduction on this link pair\n"
            content += f"- **Rail/Tier**: {link['rail']} affected\n"

            # Connection-specific impacts
            if link['connection_type'] == 'Leaf-Spine':
                content += f"- **Workload Impact**: NCCL/RCCL all-reduce rings using this path will experience bottleneck\n"
                content += f"- **Redundancy**: Reduced east-west traffic capacity\n"
            elif link['connection_type'] == 'Spine-SuperSpine':
                content += f"- **Inter-Rail Traffic**: Cross-rail communication will experience bottleneck\n"
                content += f"- **Failure Resilience**: Reduced redundancy for north-south traffic\n"
            else:
                content += f"- **Network Path**: Reduced redundancy and capacity for this connection\n"
            content += "\n"

            # Generic diagnostic steps
            content += f"**Diagnostic Steps:**\n\n"
            content += f"1. **Check Local Interface Status ({link['local_device']} - {link['local_role']})**:\n"
            content += f"   ```bash\n"
            content += f"   # Step 1: Verify interface configuration\n"
            content += f"   show interfaces status {link['local_interface']}\n"
            content += f"   # Expected: Admin=up, Oper=up\n"
            content += f"   # Actual: Admin={link['local_admin']}, Oper={link['local_oper']}\n"
            content += f"   # Physical Port: {link['local_port']}\n"
            content += f"   \n"
            content += f"   # Step 2: Check LLDP neighbor discovery\n"
            content += f"   show lldp neighbors interface {link['local_interface']} detail\n"
            content += f"   # Should discover: {link['remote_device']}\n"
            content += f"   ```\n\n"

            content += f"2. **Check Remote Interface Status ({link['remote_device']} - {link['remote_role']})**:\n"
            content += f"   ```bash\n"
            content += f"   # Step 1: Verify interface configuration\n"
            content += f"   show interfaces status {link['remote_interface']}\n"
            content += f"   # Expected: Admin=up, Oper=up\n"
            content += f"   # Actual: Admin={link['remote_admin']}, Oper={link['remote_oper']}\n"
            content += f"   # Physical Port: {link['remote_port']}\n"
            content += f"   \n"
            content += f"   # Step 2: Check all operational interfaces\n"
            content += f"   show interfaces status | grep -E 'up.*up'\n"
            content += f"   show lldp neighbors | grep {link['local_device']}\n"
            content += f"   ```\n\n"

            # Diagnosis-specific troubleshooting
            if "Physical Layer" in link['diagnosis']:
                content += f"3. **Physical Layer Troubleshooting**:\n"
                content += f"   - **Both Admin UP, both Oper DOWN** indicates physical connectivity issue\n"
                content += f"   - Verify cable is properly seated on both sides\n"
                content += f"   - Check transceiver/optic insertion and compatibility\n"
                content += f"   - Inspect cable for damage or excessive length\n"
                content += f"   - Try cable replacement if reseating doesn't resolve\n"
                content += f"   - Verify transceiver supports required speed ({link['local_speed']})\n\n"
            elif "Configuration" in link['diagnosis']:
                content += f"3. **Configuration Fix**:\n"
                content += f"   - Enable the port: `config interface startup <port>`\n"
                content += f"   - Verify interface configuration matches design spec\n"
                content += f"   - Check for any interface shutdown or error-disable state\n"
                content += f"   - Validate configuration: `show interfaces status <port>`\n\n"
            elif "Discovery" in link['diagnosis']:
                content += f"3. **Cable Connection Check**:\n"
                content += f"   - Verify physical cable is connected to both devices\n"
                content += f"   - Confirm cable is not plugged into incorrect port\n"
                content += f"   - Trace cable path from {link['local_device']} to {link['remote_device']}\n"
                content += f"   - Check patch panel or intermediate connections\n\n"
            else:
                content += f"3. **General Troubleshooting**:\n"
                content += f"   - Review port status and error counters on both sides\n"
                content += f"   - Check for recent configuration changes\n"
                content += f"   - Verify LLDP is enabled on both interfaces\n"
                content += f"   - Review system logs for interface errors\n\n"

            # Verification steps
            content += f"4. **After Remediation - Verification**:\n"
            content += f"   ```bash\n"
            content += f"   # Wait 30 seconds for LLDP discovery after fixing connection\n"
            content += f"   # Verify from local side\n"
            content += f"   {link['local_device']}# show lldp neighbors interface {link['local_interface']}\n"
            content += f"   # Should show: {link['remote_device']}\n"
            content += f"   \n"
            content += f"   # Verify bidirectional LLDP discovery\n"
            content += f"   {link['remote_device']}# show lldp neighbors interface {link['remote_interface']}\n"
            content += f"   # Should show: {link['local_device']}\n"
            content += f"   \n"
            content += f"   # Confirm both interfaces show up/up\n"
            content += f"   {link['local_device']}# show interfaces status {link['local_interface']} | grep -E 'up.*up'\n"
            content += f"   {link['remote_device']}# show interfaces status {link['remote_interface']} | grep -E 'up.*up'\n"
            content += f"   ```\n\n"
            content += f"---\n\n"

    # Section 3: Rail Balance Analysis
    imbalanced_leaves = [b for b in balance_checks if "Imbalanced" in b['status']]
    if imbalanced_leaves:
        content += "## 3. Rail Balance Imbalance Analysis\n\n"
        content += "**Issue**: Host distribution is uneven across leaf switches, which impacts NCCL ring construction and can create performance hotspots.\n\n"

        content += "### Current Host Distribution Per Leaf\n\n"
        content += "| Leaf | Type | Expected Hosts | Actual Hosts | Oversubscription | Status |\n"
        content += "|---|---|---|---|---|---|\n"

        for b in sorted(balance_checks, key=itemgetter('leaf')):
            if b['act'] > 0:
                oversub = f"{(b['act'] * 4) / 18:.2f}:1" if b['leaf_type'] == 'L2' or b['leaf_type'] == 'L1' else "N/A"
                content += f"| {b['leaf']} | {b['leaf_type']} | {b['exp']} | **{b['act']}** | {oversub} | {b['status']} |\n"

        content += "\n### Technical Implications\n\n"
        content += "| Impact Area | L2 Leaves (5 hosts) | L1 Leaves (4 hosts) | Consequence |\n"
        content += "|---|---|---|---|\n"
        content += "| **Downstream Ports** | 20 host ports used | 16 host ports used | **+25% port exhaustion** on L2 |\n"
        content += "| **Uplink Load** | Higher aggregated traffic | Lower aggregated traffic | **Hotspot risk** on L2→Spine |\n"
        content += "| **Oversubscription** | 20 ports → 18 uplinks (1.1:1) | 16 ports → 18 uplinks (0.9:1) | **Uneven capacity** |\n"
        content += "| **Failure Domain** | 5 servers lost if L2 fails | 4 servers lost if L1 fails | **Larger blast radius** on L2 |\n\n"

        content += "### NCCL All-Reduce Performance Impact\n\n"
        content += "```\n"
        content += "Ideal balanced ring (4 hosts per leaf):\n"
        content += "Host1(L1) → Host2(L1) → Host3(L2) → Host4(L2) → repeat\n\n"
        content += "Actual imbalanced ring (L2 has 5th host):\n"
        content += "Host1(L1) → Host2(L1) → Host3(L2) → Host4(L2) → Host5(L2) → ???\n"
        content += "                                         ↑ Extra host creates ring skew\n"
        content += "```\n\n"

        content += "**Symptoms to Watch For:**\n"
        content += "- Longer all-reduce latency for multi-host jobs\n"
        content += "- Uneven GPU utilization (L2 hosts wait longer in collective ops)\n"
        content += "- Hotspot congestion on L2→Spine uplinks during training\n\n"

        content += "### Recommended Remediation\n\n"
        content += "| Option | Action | Complexity | Downtime | Priority |\n"
        content += "|---|---|---|---|---|\n"
        content += "| **1. Recable extra hosts** | Move 5th host from L2 to L1 (if ports available) | Medium | 30 min | HIGH |\n"
        content += "| **2. NCCL topology hints** | Use `NCCL_TOPO_FILE` to guide ring placement | Low | None | MEDIUM |\n"
        content += "| **3. Accept imbalance** | Monitor and validate performance is acceptable | Low | None | LOW |\n\n"

        content += "---\n\n"

    # Section 4: Validation Table
    content += "## 4. Topology Validation: Expected vs Actual\n\n"
    content += "| Check ID | Connection | Expected | Actual | Status | Details |\n"
    content += "|---|---|---|---|---|---|\n"

    for c in checks:
        content += f"| {c['id']} | {c['conn']} | {c['exp']} | {c['act']} | {c['status']} | {c['details']} |\n"

    # Section 5: Action Checklist
    content += "\n---\n\n"
    content += "## 5. Prioritized Action Checklist\n\n"

    action_items = []
    for cable in missing_cables:
        action_items.append({
            'priority': 'HIGH',
            'category': 'Missing Cable',
            'device': cable['spine'],
            'port': cable['spine_port'],
            'action': f"Verify physical cable {cable['spine']}:{cable['spine_port']} ↔ {cable['leaf']}",
            'validation': f"show lldp neighbors interface {cable['spine_port']}"
        })

    for cable in ss_missing_cables:
        action_items.append({
            'priority': 'HIGH',
            'category': 'Missing Cable (SS)',
            'device': cable['spine'],
            'port': cable['spine_port'],
            'action': f"Verify physical cable {cable['spine']}:{cable['spine_port']} ↔ {cable['superspine']}",
            'validation': f"show lldp neighbors interface {cable['spine_port']}"
        })

    for b in imbalanced_leaves:
        action_items.append({
            'priority': 'MEDIUM',
            'category': 'Host Imbalance',
            'device': b['leaf'],
            'port': 'N/A',
            'action': f"Review host distribution on {b['leaf']} ({b['act']} hosts vs {b['exp']} expected)",
            'validation': f"show lldp neighbors | grep -c host"
        })

    if action_items:
        content += "| Priority | Category | Device | Port | Action | Validation Command |\n"
        content += "|---|---|---|---|---|---|\n"
        for item in action_items:
            content += f"| {item['priority']} | {item['category']} | {item['device']} | {item['port']} | {item['action']} | `{item['validation']}` |\n"
    else:
        content += "✅ **No action items** - All validation checks passed!\n"

    # Section 6: Next Steps
    content += "\n---\n\n"
    content += "## 6. Recommended Next Steps\n\n"

    if missing_cables or ss_missing_cables:
        content += "### Immediate\n"
        total_missing = len(missing_cables) + len(ss_missing_cables)
        content += f"1. Address {total_missing} missing cable(s) using verification steps above\n"
        if missing_cables:
            content += f"   - {len(missing_cables)} Leaf-Spine missing cable(s)\n"
        if ss_missing_cables:
            content += f"   - {len(ss_missing_cables)} Spine-SuperSpine missing cable(s)\n"
        content += "2. Run `show lldp neighbors` on affected switches to verify connections post-fix\n"
        content += "3. Re-run discovery: `ansible-playbook fabric_discovery.yaml`\n\n"

    if imbalanced_leaves:
        content += "### Short-term\n"
        content += "1. Evaluate host redistribution options (check available L1 leaf ports)\n"
        content += "2. Run NCCL all-reduce benchmarks to measure imbalance impact\n"
        content += "3. Consider implementing `NCCL_TOPO_FILE` if recabling is not feasible\n\n"

    content += "### Medium-term\n"
    content += "1. Establish baseline fabric metrics (run fabric_discovery weekly)\n"
    content += "2. Set up automated LLDP monitoring and alerting\n"
    content += "3. Document any intentional deviations from design spec\n\n"

    content += "### Long-term\n"
    content += "1. Implement periodic NCCL/RCCL collective benchmarks\n"
    content += "2. Monitor switch port error counters for degradation\n"
    content += "3. Maintain topology validation as part of change management process\n\n"

    with open(path, 'w') as f:
        f.write(content)

    return len(action_items)

# ==============================================================================
# 4. Main Entry Point
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(description="Fabric Intelligence & Validation Engine")
    parser.add_argument("--features", required=True, help="Input fabric_topology.json file (from fabric_discovery.py)")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    args = parser.parse_args()

    print("Loading fabric topology...")
    model, summary, leaf_rail_map = load_topology_json(args.features)

    print("Running comprehensive validation...")
    os.makedirs(args.output_dir, exist_ok=True)

    action_count = generate_topology_validation(model, args.output_dir, summary, leaf_rail_map)

    print(f"Analysis complete.")
    print(f"📋 Validation Report: {os.path.join(args.output_dir, 'fabric_validation.md')}")
    if action_count > 0:
        print(f"⚠️  {action_count} action items require attention - see report for details")
    else:
        print(f"✅ No critical issues found - fabric topology matches design spec")

if __name__ == "__main__":
    main()
