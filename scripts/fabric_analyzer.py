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
                        'mtu': p.get('mtu', 'Unknown'),
                        'fec': p.get('fec', 'Unknown'),
                        'alias': p.get('alias', 'Unknown'),
                        'vlan': p.get('vlan', 'Unknown')
                    }

    return {
        'port': 'Candidate not found',
        'admin': 'Unknown', 'oper': 'Unknown', 'type': 'Unknown',
        'lanes': 'Unknown', 'mtu': 'Unknown', 'fec': 'Unknown',
        'alias': 'Unknown', 'vlan': 'Unknown'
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
                        # Try to extract port status information from metadata
                        spine_port_info = extract_port_status(model, spine, port)
                        leaf_port_info = find_expected_leaf_port(model, leaf, spine, port, is_l1)

                        missing_cables.append({
                            'leaf': leaf,
                            'leaf_type': leaf_type,
                            'spine': spine,
                            'spine_port': port,
                            'spine_port_logical': port_to_logical(port),
                            'spine_port_admin': spine_port_info.get('admin', 'Unknown'),
                            'spine_port_oper': spine_port_info.get('oper', 'Unknown'),
                            'spine_port_type': spine_port_info.get('type', 'Unknown'),
                            'spine_lanes': spine_port_info.get('lanes', 'Unknown'),
                            'spine_speed': spine_port_info.get('speed', 'Unknown'),
                            'spine_mtu': spine_port_info.get('mtu', 'Unknown'),
                            'spine_fec': spine_port_info.get('fec', 'Unknown'),
                            'spine_alias': spine_port_info.get('alias', 'Unknown'),
                            'spine_vlan': spine_port_info.get('vlan', 'Unknown'),
                            'leaf_port_candidate': leaf_port_info.get('port', 'Unknown'),
                            'leaf_port_admin': leaf_port_info.get('admin', 'Unknown'),
                            'leaf_port_oper': leaf_port_info.get('oper', 'Unknown'),
                            'leaf_lanes': leaf_port_info.get('lanes', 'Unknown'),
                            'leaf_speed': leaf_port_info.get('speed', 'Unknown'),
                            'leaf_mtu': leaf_port_info.get('mtu', 'Unknown'),
                            'leaf_fec': leaf_port_info.get('fec', 'Unknown'),
                            'leaf_alias': leaf_port_info.get('alias', 'Unknown'),
                            'leaf_vlan': leaf_port_info.get('vlan', 'Unknown'),
                            'rail': r_name,
                            'capacity_impact': (1 / expected_count) * 100,
                            'diagnosis': diagnose_link_failure(spine_port_info, leaf_port_info)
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

    # 4. Spine-SuperSpine Validation
    ss_check_id = 1
    for r_name in sorted(rails.keys()):
        r_devs = rails[r_name]
        for spine in r_devs['S1'] + r_devs['S2']:
            target_ssp_key = "SSP1" if "S1" in spine else "SSP2"
            targets = [s for s in ssps if target_ssp_key in s]

            for t_ssp in targets:
                s, d = sorted((spine, t_ssp))
                actual = link_counts[(s, d)]
                expect = 18  # Design spec: 9 ports × 2 links
                status = "✅ PASS" if actual == expect else ("⚠️ WARN" if actual >= 9 else "❌ FAIL")

                if actual < expect: rail_stats[r_name]['ss_status'] = False

                checks.append({
                    'id': f"SS-{ss_check_id:03d}",
                    'conn': f"{spine} ↔ {t_ssp}",
                    'exp': expect,
                    'act': actual,
                    'status': status,
                    'details': f"Found {actual}/{expect} links"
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

    # Section 2: Detailed Analysis of Discrepancies
    if missing_cables:
        content += "\n---\n\n"
        content += "## 2. Detailed Analysis of Missing Leaf-Spine Links\n\n"
        content += f"**Total Missing Links**: {len(missing_cables)}\n\n"

        for idx, cable in enumerate(missing_cables, 1):
            content += f"### Missing Link #{idx}: **{cable['leaf']} ↔ {cable['spine']}**\n\n"

            # Diagnosis Banner
            content += f"**🔍 Diagnosis**: {cable['diagnosis']}\n\n"

            content += f"**Port Status Summary:**\n\n"
            content += "| Side | Device | Port | Lanes | Speed | MTU | FEC | Alias | Vlan | Oper | Admin | Type |\n"
            content += "|------|--------|------|-------|-------|-----|-----|-------|------|------|-------|------|\n"
            content += f"| Spine | {cable['spine']} | {cable['spine_port']} | {cable.get('spine_lanes', 'N/A')} | {cable.get('spine_speed', '400G')} | {cable.get('spine_mtu', '9100')} | {cable.get('spine_fec', 'rs')} | {cable.get('spine_alias', 'N/A')} | {cable.get('spine_vlan', 'routed')} | **{cable['spine_port_oper']}** | **{cable['spine_port_admin']}** | {cable['spine_port_type']} |\n"
            content += f"| Leaf | {cable['leaf']} | {cable['leaf_port_candidate']} | {cable.get('leaf_lanes', 'N/A')} | {cable.get('leaf_speed', '400G')} | {cable.get('leaf_mtu', '9100')} | {cable.get('leaf_fec', 'rs')} | {cable.get('leaf_alias', 'N/A')} | {cable.get('leaf_vlan', 'routed')} | **{cable['leaf_port_oper']}** | **{cable['leaf_port_admin']}** | — |\n"
            content += "\n"

            content += f"**Expected from Design Spec:**\n\n"
            content += f"```\n"
            if cable['leaf_type'] == 'L1':
                content += f"Expected: 8 links between {cable['leaf']} ↔ {cable['spine']}\n"
                content += f"Leaf → Spine on ports: Ethernet0, 4, 8, 12, 16, 20, 24, 28 (logical ports 1-4)\n"
                content += f"Pattern: 2 parallel links per spine port group\n"
            else:
                content += f"Expected: 10 links between {cable['leaf']} ↔ {cable['spine']}\n"
                content += f"Leaf → Spine on ports: Ethernet56, 60, 64, 68, 72, 76, 80, 84, 88, 92 (logical ports 8-12)\n"
                content += f"Pattern: 2 parallel links per spine port group\n"
            content += f"```\n\n"

            content += f"**Missing Spine Port:**\n\n"
            content += f"```\n"
            content += f"MISSING: {cable['spine']} port {cable['spine_port']} (logical port {cable['spine_port_logical']})\n"
            content += f"```\n\n"

            content += f"**Impact:**\n\n"
            content += f"- **Bandwidth**: {cable['capacity_impact']:.1f}% capacity reduction on this leaf-spine pair\n"
            content += f"- **Rail Balance**: {cable['rail']} {'L2' if cable['leaf_type'] == 'L2' else 'L1'} under-connected\n"
            content += f"- **NCCL/RCCL**: All-reduce rings using this path will experience bottleneck\n\n"

            content += f"**Diagnostic Steps:**\n\n"
            content += f"1. **Check Spine Port Status ({cable['spine']})**:\n"
            content += f"   ```bash\n"
            content += f"   # Step 1: Filter by Admin status (check if port is enabled)\n"
            content += f"   show interfaces status {cable['spine_port']}\n"
            content += f"   # Expected: Admin=up, Oper=up\n"
            content += f"   # Actual: Admin={cable['spine_port_admin']}, Oper={cable['spine_port_oper']}\n"
            content += f"   \n"
            content += f"   # Step 2: Check LLDP neighbor discovery\n"
            content += f"   show lldp neighbors interface {cable['spine_port']} detail\n"
            content += f"   ```\n\n"

            content += f"2. **Check Leaf Port Status ({cable['leaf']})**:\n"
            content += f"   ```bash\n"
            content += f"   # Step 1: Filter by Admin status on expected port\n"
            content += f"   show interfaces status {cable['leaf_port_candidate']}\n"
            content += f"   # Expected: Admin=up, Oper=up\n"
            content += f"   # Actual: Admin={cable['leaf_port_admin']}, Oper={cable['leaf_port_oper']}\n"
            content += f"   \n"
            content += f"   # Step 2: Check all up ports to see if miscabled\n"
            content += f"   show interfaces status | grep -E 'up.*up'\n"
            content += f"   show lldp neighbors | grep {cable['spine']}\n"
            content += f"   ```\n\n"

            # Add specific troubleshooting based on diagnosis
            if "Physical Layer" in cable['diagnosis']:
                content += f"3. **Physical Layer Troubleshooting**:\n"
                content += f"   - **Both Admin UP, both Oper DOWN** indicates physical connectivity issue\n"
                content += f"   - Check cable seating on both sides\n"
                content += f"   - Check transceiver/optic is properly inserted\n"
                content += f"   - Try reseating the cable or replacing it\n"
                content += f"   - Check transceiver compatibility (must support 400G)\n\n"
            elif "Configuration" in cable['diagnosis']:
                content += f"3. **Configuration Fix**:\n"
                content += f"   - Enable the port with: `config interface startup <port>`\n"
                content += f"   - Verify with: `show interfaces status <port>`\n\n"
            elif "Discovery" in cable['diagnosis']:
                content += f"3. **Cable Connection Check**:\n"
                content += f"   - Verify cable is physically connected\n"
                content += f"   - Check cable is not plugged into wrong port\n"
                content += f"   - Trace cable path to ensure correct switch-to-switch connection\n\n"

            content += f"4. **After Remediation - Verification**:\n"
            content += f"   ```bash\n"
            content += f"   # Wait 30 seconds for LLDP discovery after physical connection\n"
            content += f"   {cable['spine']}# show lldp neighbors interface {cable['spine_port']}\n"
            content += f"   # Should show: {cable['leaf']}\n"
            content += f"   \n"
            content += f"   # Verify bidirectional LLDP\n"
            content += f"   {cable['leaf']}# show lldp neighbors interface {cable['leaf_port_candidate']}\n"
            content += f"   # Should show: {cable['spine']}\n"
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

    if missing_cables:
        content += "### Immediate\n"
        content += f"1. Address {len(missing_cables)} missing cable(s) using verification steps above\n"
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
