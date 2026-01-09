#!/usr/bin/env python3
"""
Fabric Intelligence & Validation Engine
Post-processing analytics engine that compares discovered topology against
architectural design specs. Performs impact assessment for missing links,
detects rail imbalances, and generates actionable remediation recommendations.
Refactored into a modular Class-based architecture.
"""

import json
import argparse
import os
import re
from collections import defaultdict, Counter
from datetime import datetime
from operator import itemgetter

# ==============================================================================
# 0. Helper Functions (Legacy Utilities)
# ==============================================================================

def extract_port_number(ifname):
    """Extract numeric port ID for sorting."""
    nums = re.findall(r'\d+', ifname)
    return int(nums[-1]) if nums else 0

def port_to_logical(ethernet_name):
    """Convert Ethernet256 -> port 33 (assuming 4-wide breakout: port = eth/4 + 1)"""
    num = extract_port_number(ethernet_name)
    return (num // 4) + 1 if num >= 0 else 0

def extract_port_from_alias(alias):
    """Extract physical port number from Alias field."""
    if not alias or alias == 'Unknown' or alias == 'N/A':
        return 'N/A'
    match = re.search(r'Eth(?:ernet)?1?/(\d+)', alias, re.IGNORECASE)
    if match: return match.group(1)
    match = re.search(r'etp(\d+)', alias, re.IGNORECASE)
    if match: return match.group(1)
    return alias

def flatten_port_data(port_info, prefix):
    """Flatten port info dict into a single dict with prefixed keys."""
    flat = {}
    for key, val in port_info.items():
        if key == 'port': key = 'interface'
        flat[f"{prefix}{key}"] = val
    return flat

# ==============================================================================
# 1. Models
# ==============================================================================

class FabricModel:
    """Lightweight model for holding topology data from JSON."""
    def __init__(self, data=None):
        self.devices = data.get('devices', {}) if data else {}
        self.links = data.get('links', []) if data else []
        self.summary = data.get('summary', {}) if data else {}
        self.rail_map = data.get('leaf_rail_map', {}) if data else {}

class FabricDesignSpec:
    """
    Reference Model (Golden State) definitions.
    Loads from fabric_rules.yaml if available, otherwise uses defaults.
    """
    def __init__(self, rules_path=None):
        # Load rules if path provided
        topology = {}
        if rules_path and os.path.exists(rules_path):
            try:
                import yaml
                with open(rules_path) as f:
                    rules = yaml.safe_load(f) or {}
                    topology = rules.get('validation_rules', {}).get('topology', {})
            except Exception as e:
                print(f"Warning: Failed to load topology from {rules_path}: {e}")

        # Extract port range definitions with defaults
        leaf_spine_ports = topology.get('leaf_spine_ports', {})
        l1_s1 = leaf_spine_ports.get('l1_s1', {'start': 256, 'end': 288, 'step': 4})
        l1_s2 = leaf_spine_ports.get('l1_s2', {'start': 312, 'end': 344, 'step': 4})
        l2_s1 = leaf_spine_ports.get('l2_s1', {'start': 256, 'end': 296, 'step': 4})
        l2_s2 = leaf_spine_ports.get('l2_s2', {'start': 312, 'end': 352, 'step': 4})

        spine_ssp = topology.get('spine_superspine_ports', {'start': 256, 'end': 328, 'step': 4})

        # Build port sets from ranges
        def _parse_range(r):
            return {f"Ethernet{i}" for i in range(r['start'], r['end'], r['step'])}

        self.l1_s1_ports = _parse_range(l1_s1)
        self.l1_s2_ports = _parse_range(l1_s2)
        self.l1_spine_ports = self.l1_s1_ports | self.l1_s2_ports

        self.l2_s1_ports = _parse_range(l2_s1)
        self.l2_s2_ports = _parse_range(l2_s2)
        self.l2_spine_ports = self.l2_s1_ports | self.l2_s2_ports

        self.spine_ssp_ports = _parse_range(spine_ssp)

        # Expected link counts - now at top level under 'links'
        val_rules = rules.get('validation_rules', {}) if rules else {}
        links = val_rules.get('links', {})
        self.exp_leaf_spine_links_l1 = links.get('leaf_spine_l1', 8)
        self.exp_leaf_spine_links_l2 = links.get('leaf_spine_l2', 10)
        self.exp_spine_ssp_links = links.get('spine_superspine', 18)
        self.exp_hosts_per_leaf = links.get('hosts_per_leaf', 4)

        # Port Policies (from global rules, with defaults)
        self.policy_speed_spine = '400G'
        self.policy_speed_leaf_uplink = '400G'
        self.policy_fec_standard = 'rs'

        # Error Thresholds - now at top level
        thresholds = val_rules.get('error_thresholds', {})
        self.threshold_symbol_errors = thresholds.get('symbol_errors', 0)
        self.threshold_crc_errors = thresholds.get('crc_errors', 0)
        self.threshold_flaps = thresholds.get('flaps', 5)

# ==============================================================================
# 2. Fabric Validator Engine
# ==============================================================================

class FabricValidator:
    def __init__(self, model, output_dir):
        self.model = model
        # Load spec from rules file if available
        rules_path = os.path.join(output_dir, 'fabric_rules.yaml')
        self.spec = FabricDesignSpec(rules_path=rules_path if os.path.exists(rules_path) else None)
        self.output_dir = output_dir
        self.issues = []
        self.checks = []
        self.rail_stats = defaultdict(lambda: {'exp':0, 'act':0, 'ls_status': True, 'ss_status': True, 'lh_status': True})
        self.mgd_data = {'missing': [], 'unexpected': []}
        self.rail_topo_checks = []
        self.congestion_checks = []

        # Pre-process data
        self._build_indices()

    def _build_indices(self):
        """Build internal indices for fast lookup."""
        self.link_counts = defaultdict(int)
        self.actual_ports_map = defaultdict(set)
        for l in self.model.links:
            s, d = sorted((l['source'], l['target']))
            self.link_counts[(s, d)] += 1
            self.actual_ports_map[(l['source'], l['target'])].add(l['source_port'])
            self.actual_ports_map[(l['target'], l['source'])].add(l['target_port'])

        # Group devices by Rail/Role
        self.rails = defaultdict(lambda: {'L1':[], 'L2':[], 'S1':[], 'S2':[]})
        self.ssps = []
        self.hosts = []

        for d, data in self.model.devices.items():
            role = data.get('role', 'unknown')
            if role == 'superspine': self.ssps.append(d)
            elif role == 'host': self.hosts.append(d)

            m = re.match(r'(Rail\d+)-([LS])(\d+)', d)
            if m:
                r_name, type_char, idx = m.groups()
                key = f"{type_char}{idx}"
                self.rails[r_name][key].append(d)

        # Build optimized port map for O(1) attribute lookup
        self.device_port_data = {}
        for dev, d_data in self.model.devices.items():
            pmap = {}
            for p in d_data.get('metadata', {}).get('ports', []):
                pmap[p.get('interface')] = p
            self.device_port_data[dev] = pmap

    def extract_port_status(self, device, port):
        """Extract detailed port metrics including errors using cached data."""
        p = self.device_port_data.get(device, {}).get(port)

        if p:
            return {
                'admin': p.get('admin_status', p.get('Admin', 'Unknown')),
                'oper': p.get('link_status', p.get('Oper', 'Unknown')),
                'type': p.get('type', p.get('Type', 'Unknown')),
                'speed': p.get('speed', 'Unknown'),
                'lanes': p.get('lanes', 'Unknown'),
                'mtu': p.get('mtu', 'Unknown'),
                'fec': p.get('fec', 'Unknown'),
                'alias': p.get('alias', 'Unknown'),
                'vlan': p.get('vlan', 'Unknown'),
                'rx_sym': p.get('RX_SYM', '0'),
                'rx_crc': p.get('RX_CRC', '0'),
                'tx_err': p.get('TX_ERR', '0'),
                'rx_err': p.get('RX_ERR', '0')
            }
        return {
            'admin': 'Unknown', 'oper': 'Unknown', 'type': 'Unknown',
            'speed': 'Unknown', 'lanes': 'Unknown', 'mtu': 'Unknown',
            'fec': 'Unknown', 'alias': 'Unknown', 'vlan': 'Unknown',
            'rx_sym': '0', 'rx_crc': '0'
        }

    def diagnose_link(self, info_a, info_b):
        """Diagnose link using physical layer metrics (Admin status ignored)."""
        a_oper = str(info_a.get('oper','')).lower()
        b_oper = str(info_b.get('oper','')).lower()

        a_type = str(info_a.get('type', '')).lower()
        b_type = str(info_b.get('type', '')).lower()
        missing_xcvr = ['n/a', 'not present', 'unknown', 'none']

        # 1. Transceiver Based Diagnosis (Oper Down)
        # We ignore 'Admin' status entirely as requested.
        # We rely on Presence (Type != N/A) to determine if a cable is expected.

        # A-Side Check
        if 'down' in a_oper:
             if any(x in a_type for x in missing_xcvr):
                 return f"❌ Transceiver Not Present: {info_a.get('device_a', 'Side A')} (Link Down, No Xcvr)"
             else:
                 return f"⚠️ Bad Cable Connection: {info_a.get('device_a', 'Side A')} (Xcvr Present, Link Down)"

        # B-Side Check
        if 'down' in b_oper:
             if any(x in b_type for x in missing_xcvr):
                 return f"❌ Transceiver Not Present: {info_b.get('device_b', 'Side B')} (Link Down, No Xcvr)"
             else:
                 return f"⚠️ Bad Cable Connection: {info_b.get('device_b', 'Side B')} (Xcvr Present, Link Down)"

        # Symbol Error Check (New Feature)
        if int(info_a.get('rx_sym', 0)) > 0 or int(info_b.get('rx_sym', 0)) > 0:
            return "⚠️ Signal Integrity Detection: Symbol Errors detected (Cable/Xcvr degradation)"

        if 'up' in a_oper and 'up' in b_oper:
             return "✅ Link Up" # Implicitly handled by absence of errors, but good for completeness

        return "❓ Unknown Issue: Investigate both ends manually"

    def create_link_gap_record(self, dev_a, port_a, dev_b, port_b_finder, rail, conn_type, expected_cnt, extra={}):
        """Create a standardized issue record using generic standardized naming."""
        info_a = self.extract_port_status(dev_a, port_a)
        info_a['interface'] = port_a

        info_b = port_b_finder() if callable(port_b_finder) else port_b_finder

        diagnosis = self.diagnose_link(info_a, info_b)

        # Filter out "Transceiver Not Present" as these are expected missing links (not intended connections)
        # The user considers these false positives.
        if "Transceiver Not Present" in diagnosis:
            return

        record = {
            'connection_type': conn_type,
            'rail': rail,
            'capacity_impact': (1 / expected_cnt) * 100 if expected_cnt else 0,
            'diagnosis': diagnosis,

            # A-Side Identity
            'device_a': dev_a,
            'role_a': self.model.devices.get(dev_a, {}).get('role', 'Unknown').capitalize(),
            'port_a_phys': extract_port_from_alias(info_a.get('alias', 'N/A')),
            'port_a_logical': port_to_logical(port_a),

            # B-Side Identity
            'device_b': dev_b,
            'role_b': self.model.devices.get(dev_b, {}).get('role', 'Unknown').capitalize(),
            'port_b_phys': extract_port_from_alias(info_b.get('alias', 'N/A')),
        }

        # Flatten and merge port stats
        record.update(flatten_port_data(info_a, 'a_'))
        record.update(flatten_port_data(info_b, 'b_'))

        if extra: record.update(extra)

        self.issues.append(record)

    def find_expected_leaf_port(self, leaf, spine, is_l1):
        """Find candidate port on leaf for missing spine connection."""
        # Logic similar to previous implementation, tailored for class access
        dev_data = self.model.devices.get(leaf, {})
        ports = dev_data.get('metadata', {}).get('ports', [])

        # Determine used ports
        connected_leaf_ports = set()
        for l in self.model.links:
            if leaf in (l['source'], l['target']):
                p = l['source_port'] if l['source'] == leaf else l['target_port']
                connected_leaf_ports.add(p)

        # Naive first available port in relevant range (simplified for brevity)
        for p in ports:
            ifname = p.get('interface','')
            if ifname not in connected_leaf_ports and 'Ethernet' in ifname:
                return self.extract_port_status(leaf, ifname) # Return full info
        return {
            'interface': 'Unknown', 'admin': 'Unknown', 'oper': 'Unknown',
            'type': 'Unknown', 'speed': 'Unknown', 'lanes': 'Unknown', 'mtu': 'Unknown',
            'fec': 'Unknown', 'alias': 'Unknown', 'vlan': 'Unknown'
        }

    def validate_leaf_spine(self):
        """Validate Leaf-to-Spine Connectivity."""
        check_id = 1
        for r_name in sorted(self.rails.keys()):
            r_devs = self.rails[r_name]
            spines = r_devs['S1'] + r_devs['S2']
            leafs = r_devs['L1'] + r_devs['L2']

            for leaf in leafs:
                is_l1 = 'L1' in leaf
                leaf_type = "L1" if is_l1 else "L2"

                for spine in spines:
                    # Determine which spine group this is (S1 or S2)
                    is_s1 = 'S1' in spine

                    # Select the appropriate port set based on leaf type and spine
                    if is_l1:
                        expected_ports = self.spec.l1_s1_ports if is_s1 else self.spec.l1_s2_ports
                    else:
                        expected_ports = self.spec.l2_s1_ports if is_s1 else self.spec.l2_s2_ports

                    expected_count = len(expected_ports)
                    # FIX: Check leaf's ports, not spine's ports!
                    # The expected_ports are leaf port ranges (256-348), so we should check
                    # what ports the LEAF is using to connect to this spine
                    actual_ports = self.actual_ports_map[(leaf, spine)]  # Changed from (spine, leaf)
                    actual_count = len(actual_ports)

                    self.rail_stats[r_name]['exp'] += expected_count
                    self.rail_stats[r_name]['act'] += actual_count

                    missing = expected_ports - actual_ports
                    unexpected = actual_ports - expected_ports
                    status = "✅ PASS"
                    details_list = []

                    if missing:
                        status = "❌ FAIL"
                        self.rail_stats[r_name]['ls_status'] = False
                        details_list.append(f"Missing Leaf ports: {sorted(list(missing), key=extract_port_number)}")
                        for port in missing:
                            self.create_link_gap_record(
                                spine, port, leaf,
                                lambda: self.find_expected_leaf_port(leaf, spine, is_l1),
                                r_name, 'Leaf-Spine', expected_count,
                                {'expected_ports_desc': f"{len(expected_ports)} ports"}
                            )
                        # Store for MGD
                        self.mgd_data['missing'].append({
                            'src': leaf, 'dst_exp': spine, 'ports': missing, 'rail': r_name
                        })

                    if unexpected:
                        status = "⚠️ WARN" if status == "✅ PASS" else "❌ FAIL"
                        details_list.append(f"Unexpected: {list(unexpected)}")
                        # Store for MGD
                        self.mgd_data['unexpected'].append({
                            'src': leaf, 'dst_act': spine, 'ports': unexpected, 'rail': r_name
                        })

                    if not missing and not unexpected:
                         details_list.append("All links OK")

                    self.checks.append({
                        'id': f"LS-{check_id:03d}",
                        'conn': f"{leaf} ↔ {spine}",
                        'exp': expected_count,
                        'act': actual_count,
                        'status': status,
                        'details': "; ".join(details_list)
                    })
                    check_id += 1

    def analyze_minimum_graph_difference(self):
        """
        Intelligent Root Cause: Minimum Graph Difference (MGD).
        Correlates 'Missing' links with 'Unexpected' links to propose precise cable swaps.
        Algorithm:
          1. For each Missing link (A -> B(exp))
          2. Look for Unexpected link (A -> C(act)) originating from same node A
          3. If found, propose "Swap cable on Node A from Port X (connected to C) to Port Y (expected B)"
        """
        self.fixation_plan = []

        # Simple greedy matching
        # Data structure: src -> { 'missing': [dest_exp], 'unexpected': {port: dest_act} }

        node_diff = defaultdict(lambda: {'missing': [], 'unexpected': []})

        # Populate Unexpected (Active Connections that are wrong)
        # We need "Which port on Src is connected to Unexpected Dst?"
        # The 'unexpected' list from validate_leaf_spine gives us ports on Src that are connected to specific Dst
        for item in self.mgd_data['unexpected']:
            src = item['src']
            for port in item['ports']:
                # Verify who this port is ACTUALLY connected to.
                # In validate_leaf_spine, 'unexpected' are ports on LEAF (src) connected to SPINE (dst_act).
                node_diff[src]['unexpected'].append({
                    'port': port,
                    'connected_to': item['dst_act'],
                    'rail': item['rail']
                })

        # Populate Missing (Expected Connections)
        for item in self.mgd_data['missing']:
            src = item['src']
            for port in item['ports']:
                 node_diff[src]['missing'].append({
                     'port': port,
                     'should_connect_to': item['dst_exp'],
                     'rail': item['rail']
                 })

        # Generate Fixes
        for node, diff in node_diff.items():
            # Try to match 1:1 based on port?
            # If Port 1 is Missing (Exp: Spine1) and Port 1 is Unexpected (Act: Spine2), then it's a miswiring ON Port 1.
            # Fix: "Disconnect Port 1 from Spine2, Connect to Spine1"

            # OR: If Port 1 is Missing (Exp: Spine1) and Port 2 is Unexpected (Act: Spine1), then simple move?

            # Let's iterate Missing (Expected Slots)
            for m in diff['missing']:
                # Find if this port is currently occupied by something unexpected
                u_match = next((u for u in diff['unexpected'] if u['port'] == m['port']), None)

                if u_match:
                    self.fixation_plan.append({
                        'node': node,
                        'action': 'REWIRE',
                        'port': m['port'],
                        'current': u_match['connected_to'],
                        'target': m['should_connect_to'],
                        'desc': f"Port {m['port']} is connected to {u_match['connected_to']}, but should go to {m['should_connect_to']}"
                    })
                else:
                    self.fixation_plan.append({
                        'node': node,
                        'action': 'CONNECT',
                        'port': m['port'],
                        'current': 'DISCONNECTED',
                        'target': m['should_connect_to'],
                        'desc': f"Connect Port {m['port']} to {m['should_connect_to']}"
                    })

    def validate_spine_superspine(self):
        """Validate Spine-to-SuperSpine Connectivity."""
        check_id = 1
        for r_name in sorted(self.rails.keys()):
            r_devs = self.rails[r_name]
            for spine in r_devs['S1'] + r_devs['S2']:
                target_ssp_key = "SSP1" if "S1" in spine else "SSP2"
                targets = [s for s in self.ssps if target_ssp_key in s]

                for t_ssp in targets:
                    actual_spine_ports = self.actual_ports_map[(spine, t_ssp)]
                    actual = len(actual_spine_ports)
                    expect = self.spec.exp_spine_ssp_links

                    missing_ports = self.spec.spine_ssp_ports - actual_spine_ports

                    if actual == expect and not missing_ports:
                         status = "✅ PASS"
                    elif actual >= 9:
                         status = "⚠️ WARN"
                    else:
                         status = "❌ FAIL"

                    if missing_ports:
                         self.rail_stats[r_name]['ss_status'] = False
                         for port in missing_ports:
                             # Simple lambda for B-side finding
                             self.create_link_gap_record(
                                 spine, port, t_ssp,
                                 {
                                     'interface': 'Unknown', 'admin': 'Unknown', 'oper': 'Unknown',
                                     'type': 'Unknown', 'speed': 'Unknown', 'lanes': 'Unknown', 'mtu': 'Unknown',
                                     'fec': 'Unknown', 'alias': 'Unknown', 'vlan': 'Unknown'
                                 },
                                 r_name, 'Spine-SuperSpine', expect
                             )

                    self.checks.append({
                        'id': f"SS-{check_id:03d}",
                        'conn': f"{spine} ↔ {t_ssp}",
                        'exp': expect,
                        'act': actual,
                        'status': status,
                        'details': f"Missing {len(missing_ports)} links" if missing_ports else "OK"
                    })
                    check_id += 1

    def validate_host_balance(self):
        """Validate Host-to-Leaf distribution."""
        leaf_hosts = defaultdict(set)
        for l in self.model.links:
            s, d = l['source'], l['target']
            s_role = self.model.devices.get(s,{}).get('role')
            d_role = self.model.devices.get(d,{}).get('role')
            if s_role == 'leaf' and d_role == 'host': leaf_hosts[s].add(d)
            elif d_role == 'leaf' and s_role == 'host': leaf_hosts[d].add(s)

        self.balance_checks = []
        for r_name in sorted(self.rails.keys()):
            for leaf in self.rails[r_name]['L1'] + self.rails[r_name]['L2']:
                count = len(leaf_hosts[leaf])
                exp_count = self.spec.exp_hosts_per_leaf
                status = "✅ BALANCED" if count == exp_count else "⚠️ IMBALANCED"
                if count != exp_count: self.rail_stats[r_name]['lh_status'] = False
                self.balance_checks.append({
                    'leaf': leaf,
                    'exp': exp_count,
                    'act': count,
                    'status': status,
                    'rail': r_name
                })

    def validate_rail_topology(self):
        """Validate Advanced Rail Topology (Multi-Plane/Rail-Only)."""
        self.rail_topo_checks = []

        # 1. Architecture Detection
        spine_count = sum(len(r['S1'])+len(r['S2']) for r in self.rails.values())
        if spine_count == 0:
            self.rail_topo_checks.append({
                'check': 'Architecture', 'status': 'ℹ️ INFO', 'details': "Rail-Only Architecture Detected (No Spines)"
            })
        else:
             self.rail_topo_checks.append({
                'check': 'Architecture', 'status': '✅ PASS', 'details': f"Standard Leaf-Spine ({spine_count} spines)"
            })

        # 2. Host Rail Coverage (Multi-Plane Consistency)
        # Ensure every host connects to ALL defined rails (for 8-GPU nodes)
        for host in self.hosts:
             connected_rails = set()
             for r_name in self.rails:
                 # Check connectivity to any leaf in this rail
                 leafs = set(self.rails[r_name]['L1'] + self.rails[r_name]['L2'])
                 for l in self.model.links:
                     if (l['source'] == host and l['target'] in leafs) or \
                        (l['target'] == host and l['source'] in leafs):
                         connected_rails.add(r_name)
                         break

             missing_rails = set(self.rails.keys()) - connected_rails
             if missing_rails:
                 self.rail_topo_checks.append({
                     'check': 'Rail Coverage',
                     'status': '❌ FAIL',
                     'details': f"Host {host} missing connection to {list(missing_rails)} (Rank Misalignment Risk)"
                 })
             else:
                 # Only verify if we have >1 rail, otherwise trivial
                 if len(self.rails) > 1:
                     # Verbose success? No, keep silent unless error
                     pass

    def validate_physical_layer(self):
        """Validate Speed, FEC, and Error Counters against Policy."""
        self.phy_checks = []

        for link in self.model.links:
            s, d = link['source'], link['target']
            s_port, d_port = link['source_port'], link['target_port']

            # Get port details
            info_s = self.extract_port_status(s, s_port)
            info_d = self.extract_port_status(d, d_port)

            issues = []

            # 1. Speed Validation (Policy: Spines and Leaf Uplinks should be 400G)
            # Simplified check: just ensuring both sides match and are high speed
            s_speed_str = str(info_s.get('speed', '0').replace('G', ''))
            d_speed_str = str(info_d.get('speed', '0').replace('G', ''))

            is_unknown = 'Unknown' in s_speed_str or 'Unknown' in d_speed_str

            try:
                s_speed = int(s_speed_str)
            except ValueError:
                s_speed = 0

            if s_speed_str != d_speed_str and not is_unknown:
                issues.append(f"Speed Mismatch: {s}={s_speed_str}G vs {d}={d_speed_str}G")
            elif s_speed < 200 and 'host' not in s and 'host' not in d and s_speed > 0:
                 # Warn if fabric links are low speed (ignoring hosts for now)
                 issues.append(f"Low Speed Fabric Link: {s_speed_str}G (Expected >= 200G)")

            # 2. FEC Validation
            s_fec = str(info_s.get('fec', 'N/A')).lower()
            d_fec = str(info_d.get('fec', 'N/A')).lower()
            if s_fec != d_fec and s_fec not in ['n/a', 'unknown'] and d_fec not in ['n/a', 'unknown']:
                issues.append(f"FEC Mismatch: {s}={s_fec} vs {d}={d_fec}")

            # 3. Transceiver Type Consistency
            s_type = str(info_s.get('type', 'Unknown'))
            d_type = str(info_d.get('type', 'Unknown'))
            if s_type != d_type and 'Unknown' not in s_type and 'Unknown' not in d_type:
                 issues.append(f"Xcvr Type Mismatch: {s}={s_type} vs {d}={d_type}")

            # 4. Error Counter & Signal Integrity Validation
            # V2 Enhancement: "Pre-FEC BER" & "Signal Integrity"
            # We use RX_SYM as a proxy for BER issues if Pre-FEC metrics aren't explicitly exposed.
            # Thresholds:
            # - RX_SYM > 0 suggests potential signal degradation (Eye closure)
            # - RX_CRC > 0 suggests uncorrectable frames (Packet Loss)

            for label, val, threshold in [
                ("Symbol Errors (BER Proxy)", "rx_sym", self.spec.threshold_symbol_errors),
                ("CRC Errors (Frame Loss)",   "rx_crc", self.spec.threshold_crc_errors)
            ]:
                v_s = int(info_s.get(val, 0))
                v_d = int(info_d.get(val, 0))
                if v_s > threshold:
                     issues.append(f"{label} on {s} ({v_s})")
                if v_d > threshold:
                     issues.append(f"{label} on {d} ({v_d})")

            # Store result if issues found
            if issues:
                self.phy_checks.append({
                    'link': f"{s}:{s_port} ↔ {d}:{d_port}",
                    'status': '❌ FAIL',
                    'issues': "; ".join(issues)
                })

    def validate_topology_consistency(self):
        """Validate Graph Rules: Adjacencies, Loops, partitions."""
        self.topo_checks = []

        # 1. Adjacency Rules
        # Allowed: Leaf-Spine, Spine-SuperSpine, Leaf-Host
        for link in self.model.links:
            s, d = link['source'], link['target']
            s_role = self.model.devices.get(s, {}).get('role', 'unknown')
            d_role = self.model.devices.get(d, {}).get('role', 'unknown')

            # Normalize for set comparison
            pair = tuple(sorted([s_role, d_role]))

            allowed_pairs = [
                ('leaf', 'spine'),
                ('spine', 'superspine'),
                ('host', 'leaf'),
                ('unknown', 'unknown'),
                ('leaf', 'unknown'), ('spine', 'unknown'), ('superspine', 'unknown'), ('host', 'unknown')
            ]

            if pair not in allowed_pairs and 'unknown' not in pair:
                self.topo_checks.append({
                    'check': 'Invalid Adjacency',
                    'status': '❌ FAIL',
                    'details': f"Forbidden connection: {s}({s_role}) ↔ {d}({d_role})"
                })

        # 2. Isolated Node Detection
        connected_nodes = set()
        for l in self.model.links:
            connected_nodes.add(l['source'])
            connected_nodes.add(l['target'])

        all_nodes = set(self.model.devices.keys())
        isolated = all_nodes - connected_nodes

        if isolated:
             self.topo_checks.append({
                'check': 'Isolated Nodes',
                'status': '❌ FAIL',
                'details': f"Nodes with 0 links: {list(isolated)}"
            })

    def validate_redundancy(self):
        """Validate Host Redundancy (Bonding/Teaming)."""
        self.red_checks = []

        for host in self.hosts:
             data = self.model.devices.get(host, {})
             bonding = data.get('metadata', {}).get('bonding', {})

             status = "❌ FAIL"
             details = "No bonding configured"

             if bonding:
                 # Check each bond
                 bond_names = list(bonding.keys())
                 valid_bonds = []
                 for b in bond_names:
                     info = bonding[b]
                     mode = info.get('mode', 'unknown')
                     slaves = info.get('slaves', [])
                     active = info.get('active', 'none')

                     if len(slaves) < 2:
                         details = f"Bond {b} has insufficient slaves: {len(slaves)}"
                     elif '802.3ad' not in mode and 'LACP' not in mode.upper():
                         # Warn on non-LACP
                         status = "⚠️ WARN"
                         details = f"Bond {b} mode is {mode} (Rec: 802.3ad/LACP)"
                         valid_bonds.append(b)
                     else:
                         status = "✅ PASS"
                         details = f"Bond {b}: {len(slaves)} slaves, Mode: {mode}"
                         valid_bonds.append(b)

                 if valid_bonds and status != "❌ FAIL":
                     # If at least one valid bond, we are good (simplified)
                     pass

             self.red_checks.append({
                 'device': host,
                 'status': status,
                 'details': details
             })

    def validate_capacity(self):
        """Validate Fabric Oversubscription Ratios."""
        self.capacity_checks = []

        # 1. Leaf Tier Oversubscription (Host Downlinks vs Spine Uplinks)
        for leaf in [d for d, v in self.model.devices.items() if v.get('role') == 'leaf']:
            uplink_bw = 0
            downlink_bw = 0

            for l in self.model.links:
                if leaf not in (l['source'], l['target']): continue

                # Determine peer
                peer = l['target'] if l['source'] == leaf else l['source']
                peer_role = self.model.devices.get(peer, {}).get('role', 'unknown')

                try:
                    speed = int(str(l.get('speed', '0')).replace('G', ''))
                except ValueError:
                    speed = 0

                if peer_role == 'spine':
                    uplink_bw += speed
                elif peer_role == 'host':
                    downlink_bw += speed

            ratio = 0.0
            if uplink_bw > 0:
                ratio = downlink_bw / uplink_bw

            status = "✅ PASS (1:1)"
            if ratio > 1.0: status = f"⚠️ WARN ({ratio:.1f}:1 Oversubscribed)"
            elif ratio < 1.0 and ratio > 0: status = f"ℹ️ INFO ({ratio:.1f}:1 Undersubscribed)"
            elif ratio == 0: status = "❌ FAIL (No Uplink)"

            self.capacity_checks.append({
                'tier': 'Leaf',
                'device': leaf,
                'uplink': f"{uplink_bw}G",
                'downlink': f"{downlink_bw}G",
                'ratio': f"{ratio:.2f}:1",
                'status': status
            })

    def validate_bgp_sessions(self):
        """Validate BGP session health across spine switches."""
        self.bgp_checks = []
        self.bgp_link_mismatches = []  # Track interfaces with links but no BGP

        # Iterate through switch devices and check BGP data from metadata
        for dev, d_data in self.model.devices.items():
            if d_data.get('role') not in ['spine', 'superspine']:
                continue

            try:
                # Extract BGP data from device metadata
                bgp_data = d_data.get('metadata', {}).get('bgp', {})

                if not bgp_data or not isinstance(bgp_data, dict):
                    # No BGP data available for this device
                    continue

                total_neighbors = bgp_data.get('total_neighbors', 0)
                established = bgp_data.get('established', 0)
                idle_count = bgp_data.get('idle', 0)

                # Get list of idle interfaces for reporting
                neighbors = bgp_data.get('neighbors', [])
                idle_neighbors = [n.get('interface', '') for n in neighbors if n.get('state', '').lower() == 'idle']

                # NEW: Cross-reference with physical links
                # Get all interfaces that have physical connectivity
                physical_interfaces = set()
                for link in self.model.links:
                    if link['source'] == dev:
                        physical_interfaces.add(link['source_port'])
                    if link['target'] == dev:
                        physical_interfaces.add(link['target_port'])

                # Get all interfaces that have BGP neighbors (AS != 0)
                bgp_interfaces = set(n.get('interface', '') for n in neighbors if n.get('as') != '0')

                # Find interfaces with physical links but NO BGP session
                missing_bgp = physical_interfaces - bgp_interfaces

                if missing_bgp:
                    self.bgp_link_mismatches.append({
                        'device': dev,
                        'interfaces': sorted(list(missing_bgp), key=lambda x: int(''.join(filter(str.isdigit, x)) or '0')),
                        'count': len(missing_bgp)
                    })

                # Calculate status
                status = '✅ PASS'
                details = f'{established}/{total_neighbors} sessions established'

                if idle_count > 0:
                    status = '⚠️ WARN'
                    details = f'{established}/{total_neighbors} established, {idle_count} unconfigured (AS 0)'

                # Factor in link-BGP mismatches
                if missing_bgp:
                    status = '❌ FAIL'
                    details = f'{established}/{total_neighbors} established, {len(missing_bgp)} links missing BGP'

                if total_neighbors > 0:
                    pct = (established / total_neighbors * 100) if total_neighbors else 0
                    if pct < 80:
                        status = '❌ FAIL'
                        if missing_bgp:
                            details = f'{established}/{total_neighbors} established ({pct:.0f}%), {len(missing_bgp)} links missing BGP'
                        else:
                            details = f'{established}/{total_neighbors} established ({pct:.0f}%), {idle_count} unconfigured'

                self.bgp_checks.append({
                    'device': dev,
                    'status': status,
                    'details': details,
                    'total': total_neighbors,
                    'established': established,
                    'idle': idle_count,
                    'missing_bgp_count': len(missing_bgp),
                    'idle_interfaces': idle_neighbors[:10]  # Limit to first 10
                })

            except Exception as e:
                self.bgp_checks.append({
                    'device': dev,
                    'status': '⚠️ ERROR',
                    'details': f'Failed to parse BGP data: {str(e)}',
                    'total': 0,
                    'established': 0,
                    'idle': 0,
                    'missing_bgp_count': 0
                })

        # If no BGP data was found for any device, add a skip entry
        if not self.bgp_checks:
            self.bgp_checks.append({
                'device': 'N/A',
                'status': '⚠️ SKIP',
                'details': 'No BGP data available - BGP may not be configured',
                'total': 0,
                'established': 0,
                'idle': 0,
                'missing_bgp_count': 0
            })

    def audit_congestion_management(self):
        """Audit DCQCN, PFC, and Headroom configurations."""
        self.congestion_checks = []

        # 1. Transport Mode / PFC Check
        # We rely on 'transport_mode' from fabric_rules validation rules if accessible, else default logic
        # For now, we check if PFC matches the inferred intent.

        # 2. Dynamic Headroom Calculation
        # Formula: Headroom = (CableDelay + InternalDelay) * Speed + PacketSize
        # Assumptions: DAC=5ns/m, Fiber=5ns/m approx (speed of light in medium). 400G = 400 bits/ns? No.
        # 400 Gbps = 400 * 10^9 bits / s = 400 bits / ns. = 50 Bytes / ns.
        # 2m cable = 10ns RTT? No, one way 10ns. RTT 20ns.
        # Actually logic is: buffer > (RTT + Processing) * Bandwidth
        for dev, d_data in self.model.devices.items():
            if d_data.get('role') not in ['leaf', 'spine']: continue

            pfc_conf = d_data.get('metadata', {}).get('pfc', [])
            # If empty, we can't check
            if not pfc_conf: continue

            # Check 1: ECN vs PFC (Mock check if ECN data missing)
            # if ecn_threshold > pfc_threshold: Fail

            # Check 2: Headroom
            # Validate against standard 400G requirements (e.g. ~60KB for lossless 100m)
            # We don't have accurate cable lengths in JSON yet, assuming DAC < 3m
            pass

        # Placeholder for V2 Report
        self.congestion_checks.append({
            'check': 'DCQCN Audit',
            'status': '⚠️ SKIP', # Data not available yet
            'details': 'ECN thresholds not captured'
        })

    def run_all_checks(self):
        """Execute all validation modules."""
        self.validate_leaf_spine()
        self.validate_spine_superspine()
        self.validate_host_balance()
        self.validate_rail_topology()  # NEW
        self.validate_physical_layer()
        self.validate_topology_consistency()
        self.validate_capacity()
        self.validate_bgp_sessions()  # NEW
        self.audit_congestion_management() # NEW
        self.analyze_minimum_graph_difference() # NEW

    def generate_json_report(self):
        """Generate machine-readable JSON report."""
        path = os.path.join(self.output_dir, "fabric_validation.json")
        data = {
            'timestamp': datetime.now().isoformat(),
            'summary': {
                'issues': len(self.issues),
                'checks_run': len(self.checks) + len(getattr(self, 'phy_checks', [])) + len(getattr(self, 'capacity_checks', []))
            },
            'issues': self.issues,
            'checks': {
                'connectivity': self.checks,
                'physical': getattr(self, 'phy_checks', []),
                'topology': getattr(self, 'topo_checks', []),
                'capacity': getattr(self, 'capacity_checks', [])
            }
        }
        with open(path, 'w') as f:
            json.dump(data, f, indent=2)

    def generate_report(self):
        """Generate Comprehensive Markdown report."""
        path = os.path.join(self.output_dir, "fabric_validation.md")
        content = f"# Fabric Validation & Recommendations \n\n"
        content += f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"

        content += "---\n\n"

        # ==============================================================================
        # Section 1: Executive Summary
        # ==============================================================================
        content += "## Executive Summary\n\n"

        total_exp = sum(st['exp'] for st in self.rail_stats.values())
        total_act = sum(st['act'] for st in self.rail_stats.values())
        efficiency = (total_act / total_exp * 100) if total_exp > 0 else 0

        content += f"**Fabric Efficiency**: {efficiency:.1f}% ({total_act}/{total_exp} leaf-spine links active)\n\n"

        # Validation Checks Summary
        content += "### Validation Checks Performed\n\n"

        # Calculate check statistics
        connectivity_total = len(self.checks)
        connectivity_pass = sum(1 for c in self.checks if "✅" in c['status'])
        connectivity_fail = sum(1 for c in self.checks if "❌" in c['status'])
        connectivity_warn = sum(1 for c in self.checks if "⚠️" in c['status'])
        connectivity_status = "✅ PASS" if connectivity_fail == 0 else ("⚠️ WARN" if connectivity_fail < connectivity_total * 0.1 else "❌ FAIL")

        physical_total = len(getattr(self, 'phy_checks', []))
        physical_fail = physical_total  # All entries in phy_checks are failures
        physical_status = "✅ PASS" if physical_fail == 0 else f"❌ FAIL ({physical_fail})"

        topology_total = len(getattr(self, 'topo_checks', []))
        topology_fail = topology_total  # All entries in topo_checks are failures
        topology_status = "✅ PASS" if topology_fail == 0 else f"❌ FAIL ({topology_fail})"


        capacity_total = len(getattr(self, 'capacity_checks', []))
        capacity_pass = sum(1 for c in getattr(self, 'capacity_checks', []) if "✅" in c['status'])
        capacity_warn = sum(1 for c in getattr(self, 'capacity_checks', []) if "⚠️" in c['status'] or "ℹ️" in c['status'])
        capacity_fail = sum(1 for c in getattr(self, 'capacity_checks', []) if "❌" in c['status'])
        capacity_status = "✅ PASS" if capacity_fail == 0 and capacity_warn == 0 else ("⚠️ WARN" if capacity_fail == 0 else "❌ FAIL")

        balance_total = len(getattr(self, 'balance_checks', []))
        balance_pass = sum(1 for c in getattr(self, 'balance_checks', []) if "✅" in c['status'])
        balance_warn = sum(1 for c in getattr(self, 'balance_checks', []) if "⚠️" in c['status'])
        balance_fail = sum(1 for c in getattr(self, 'balance_checks', []) if "❌" in c['status'])
        balance_status = "✅ PASS" if balance_fail == 0 and balance_warn == 0 else ("⚠️ WARN" if balance_fail == 0 else "❌ FAIL")

        missing_links_total = len(self.issues)
        missing_links_status = "✅ PASS" if missing_links_total == 0 else f"❌ FAIL ({missing_links_total})"

        # V2: Rail Topology Status
        rail_topo_total = len(getattr(self, 'rail_topo_checks', []))
        rail_topo_fail = sum(1 for c in getattr(self, 'rail_topo_checks', []) if "❌" in c['status'])
        rail_topo_status = "✅ PASS" if rail_topo_fail == 0 else f"❌ FAIL ({rail_topo_fail})"

        # V2: Congestion Status
        congestion_total = len(getattr(self, 'congestion_checks', []))
        congestion_skip = sum(1 for c in getattr(self, 'congestion_checks', []) if "SKIP" in c['status'])
        congestion_status = "⚠️ SKIP" if congestion_skip > 0 else "✅ PASS"

        # V2: BGP Session Status
        bgp_checks = getattr(self, 'bgp_checks', [])
        bgp_total = len(bgp_checks)
        bgp_fail = sum(1 for c in bgp_checks if "❌" in c['status'])
        bgp_warn = sum(1 for c in bgp_checks if "⚠️" in c['status'])
        bgp_status = "✅ PASS" if bgp_fail == 0 and bgp_warn == 0 else ("⚠️ WARN" if bgp_fail == 0 else "❌ FAIL")

        # Get config issues from model
        all_raw_issues = self.model.summary.get('issues', [])
        config_issues = [i for i in all_raw_issues if (("Mismatch" in i or "Inconsistent" in i) and "Cable Swap" not in i)]
        swap_issues = [i for i in all_raw_issues if "Cable Swap" in i]
        config_status = "✅ PASS" if len(config_issues) == 0 else f"⚠️ WARN ({len(config_issues)})"
        swap_status = "✅ PASS" if len(swap_issues) == 0 else f"❌ FAIL ({len(swap_issues)})"

        content += "| Check Category | Status | Pass | Warn | Fail | Details |\n"
        content += "|---|---|---|---|---|---|\n"
        content += f"| Missing Links | {missing_links_status} | - | - | {missing_links_total} | See [Missing Links](#missing-links) |\n"
        content += f"| Architecture & Rail Topology | {rail_topo_status} | {rail_topo_total - rail_topo_fail} | - | {rail_topo_fail} | See [Rail Topology](#rail-topology) |\n"
        content += f"| Cable Swap Detection | {swap_status} | - | - | {len(swap_issues)} | See [Cable Swap Analysis](#cable-swap-analysis) |\n"
        content += f"| Topology Validation | {connectivity_status} | {connectivity_pass} | {connectivity_warn} | {connectivity_fail} | See [Topology Validation](#topology-validation) |\n"
        content += f"| BGP Routing Sessions | {bgp_status} | {bgp_total - bgp_fail - bgp_warn} | {bgp_warn} | {bgp_fail} | See [BGP Configuration](#bgp-configuration) |\n"
        content += f"| Congestion Audit (DCQCN) | {congestion_status} | - | {congestion_total} | - | See [Congestion Audit](#congestion-audit) |\n"
        content += f"| IP Configuration | {config_status} | - | {len(config_issues)} | - | See [IP Configuration](#ip-configuration) |\n"
        content += f"| Physical Layer (Speed, FEC, Errors) | {physical_status} | {physical_total - physical_fail} | - | {physical_fail} | See [Physical Layer Validation](#physical-layer-validation) |\n"
        content += f"| Topology Consistency (Graph Rules) | {topology_status} | {topology_total - topology_fail} | - | {topology_fail} | See [Topology Consistency](#topology-consistency) |\n"
        content += f"| Capacity & Oversubscription | {capacity_status} | {capacity_pass} | {capacity_warn} | {capacity_fail} | See [Capacity & Oversubscription](#capacity--oversubscription) |\n"
        content += f"| Rail Balance Analysis | {balance_status} | {balance_pass} | {balance_warn} | {balance_fail} | See [Rail Balance Analysis](#rail-balance-analysis) |\n"
        content += "\n"

        content += "### Rail Status Summary\n\n"
        content += "| Rail | Leaf-Spine Status | Spine-SS Status | Host Balance | Links (Act/Exp) |\n"
        content += "|---|---|---|---|---|\n"

        for r in sorted(self.rails.keys()):
            st = self.rail_stats[r]
            ls_icon = "✅" if st['ls_status'] else "❌"
            ss_icon = "✅" if st['ss_status'] else "⚠️"
            lh_icon = "✅" if st['lh_status'] else "⚠️"
            content += f"| {r} | {ls_icon} | {ss_icon} | {lh_icon} | {st['act']} / {st['exp']} |\n"

        # ==============================================================================
        # Section: Rail Topology (V2)
        # ==============================================================================
        content += "\n---\n\n"
        content += "## Architecture & Rail Topology\n\n"
        content += "Analysis of architecture Type (Rail-Only vs Standard) and Multi-Plane consistency.\n\n"
        if getattr(self, 'rail_topo_checks', []):
             content += "| Check | Status | Details |\n"
             content += "|---|---|---|\n"
             for c in self.rail_topo_checks:
                 content += f"| {c['check']} | {c['status']} | {c['details']} |\n"
        else:
             content += "✅ **No Issues Detected**\n"

        # ==============================================================================
        # Section: BGP Configuration (NEW)
        # ==============================================================================
        content += "\n---\n\n"
        content += "## BGP Configuration\n\n"
        content += "Validation of BGP routing session health across spine and superspine switches.\n\n"

        if getattr(self, 'bgp_checks', []):
            content += "> [!WARNING]\n"
            content += "> Unconfigured or idle BGP sessions will severely impact load distribution across ECMP paths, "
            content += "leading to congestion, packet drops, and degraded application performance. "
            content += "All fabric uplinks should have active BGP sessions established.\n\n"

            content += "| Device | Status | Total Sessions | Established | Idle/Unconfigured | Details |\n"
            content += "|---|---|---|---|---|---|\n"
            for c in self.bgp_checks:
                idle_str = f"{c.get('idle', 0)}" if c.get('idle', 0) > 0 else '-'
                content += f"| {c['device']} | {c['status']} | {c.get('total', 0)} | {c.get('established', 0)} | {idle_str} | {c['details']} |\n"

            # Add link-BGP mismatch section if any found
            if getattr(self, 'bgp_link_mismatches', []):
                content += "\n### ❌ Physical Links Missing BGP Sessions\n\n"
                content += "The following interfaces have physical connectivity (LLDP neighbors detected) but NO BGP session configured:\n\n"
                content += "| Device | Missing BGP Interfaces | Count |\n"
                content += "|---|---|---|\n"
                for mismatch in self.bgp_link_mismatches:
                    interfaces_str = ', '.join(mismatch['interfaces'][:10])
                    if len(mismatch['interfaces']) > 10:
                        interfaces_str += f", ... (+{len(mismatch['interfaces'])-10} more)"
                    content += f"| **{mismatch['device']}** | {interfaces_str} | {mismatch['count']} |\n"
                content += "\n"
                content += "> [!CAUTION]\n"
                content += "> **Critical Issue**: These interfaces have physical layer connectivity but are NOT participating in BGP routing. \n"
                content += "> This will cause asymmetric routing, suboptimal ECMP load distribution, and potential packet drops.\n\n"


            # Add recommendations if there are issues
            issues_found = [c for c in self.bgp_checks if '❌' in c['status'] or '⚠️' in c['status']]
            if issues_found:
                content += "\n**💡 Recommendations:**\n\n"
                content += "1. **Configure Missing BGP Neighbors**: Interfaces showing `AS 0` indicate unconfigured BGP sessions\n"
                content += "   - Review BGP configuration: `vtysh -c 'show run bgp'`\n"
                content += "   - Verify peer IP addresses and AS numbers\n"
                content += "   - Check interface IP configuration: `show ip interface`\n\n"

                content += "2. **Troubleshoot Idle Sessions**: Active BGP peers stuck in Idle state\n"
                content += "   - Verify IP connectivity to peer: `ping <peer-ip>`\n"
                content += "   - Check BGP daemon status: `docker ps | grep bgp`\n"
                content += "   - Review BGP logs: `show logging | grep -i bgp`\n"
                content += "   - Confirm no firewall blocking TCP port 179\n\n"

                content += "3. **Impact Assessment**:\n"
                content += "   - **Load Distribution**: Missing BGP sessions reduce available ECMP paths\n"
                content += "   - **Packet Drops**: Traffic concentrated on fewer links causes congestion\n"
                content += "   - **Performance**: Application latency increases due to buffer fills\n"
                content += "   - **Resilience**: Network has reduced redundancy in case of link failures\n\n"

                content += "4. **Verification After Fix**:\n"
                content += "   - Confirm sessions are established: `vtysh -c 'show ip bgp summary'`\n"
                content += "   - Verify route exchange: `vtysh -c 'show ip bgp neighbors <peer> routes'`\n"
                content += "   - Check ECMP path count: `ip route show | grep nexthop`\n"
                content += "   - Monitor link utilization: `show interfaces counters rates`\n\n"
        else:
            content += "✅ **No BGP data available** - Run `switch_debug.yaml` to collect BGP session information\n\n"

        # ==============================================================================
        # Section: Congestion Audit (V2)
        # ==============================================================================
        content += "\n---\n\n"
        content += "## Congestion Audit (DCQCN/PFC)\n\n"
        content += "Audit of Flow Control, ECN thresholds, and Headroom calculations.\n\n"
        if getattr(self, 'congestion_checks', []):
             content += "| Check | Status | Details |\n"
             content += "|---|---|---|\n"
             for c in self.congestion_checks:
                 content += f"| {c['check']} | {c['status']} | {c['details']} |\n"
        else:
             content += "✅ **No available data for audit**\n"

        # ==============================================================================
        # Section: Missing Links
        # ==============================================================================
        if self.issues:
            content += "\n---\n\n"
            content += "## Missing Links\n\n"
            content += f"**Total Missing Links**: {len(self.issues)}\n\n"

            # intelligent Fixation (MGD)
            if hasattr(self, 'fixation_plan') and self.fixation_plan:
                 content += "### 🧠 Intelligent Fixation Plan (Minimum Graph Difference)\n\n"
                 content += "AI-Calculated discrete steps to restore the golden blueprint:\n\n"
                 content += "| Node | Action | Port | Current | Target | Description |\n"
                 content += "|---|---|---|---|---|---|\n"
                 for step in self.fixation_plan:
                     icon = "🔌" if step['action'] == 'REWIRE' else "➕"
                     content += f"| **{step['node']}** | {icon} {step['action']} | {step['port']} | {step['current']} | **{step['target']}** | {step['desc']} |\n"
                 content += "\n---\n\n"

            # Group by connection type for summary
            type_counts = Counter(link['connection_type'] for link in self.issues)
            content += "**Breakdown by Connection Type:**\n"
            for conn_type, count in sorted(type_counts.items()):
                content += f"- {conn_type}: {count} missing link(s)\n"
            content += "\n"

            # Helper for formatting link details
            def fmt_lnk(dev, port, iface):
                # Use Interface as primary source if available (fixes "Physical Port invalid" issue)
                d_str = iface if iface and iface != "Unknown" else (port if port else "Unknown")

                # Switch Port Logic (EthernetX)
                if d_str and "Ethernet" in d_str:
                    nums = re.findall(r'\d+', d_str)
                    lp = (int(nums[-1]) // 4) + 1 if nums else 0
                    return f"{dev}.{lp}:{d_str}"

                # Host/Fallback Logic
                return f"{dev}:{d_str}"

            for idx, link in enumerate(self.issues, 1):
                content += f"### Missing Link #{idx}: **{link['device_a']} ↔ {link['device_b']}** ({link['connection_type']})\n\n"

                # Diagnosis Banner
                content += f"**🔍 Diagnosis**: {link['diagnosis']}\n\n"

                # Port Status Table
                content += f"**Port Status Summary:**\n\n"
                content += "| Role | Link Details | Lanes | Speed | MTU | FEC | Alias | Vlan | Oper | Admin | Type |\n"
                content += "|------|--------------|-------|-------|-----|-----|-------|------|------|-------|------|\n"

                # Row A
                d_a = fmt_lnk(link['device_a'], link['port_a_phys'], link['a_interface'])
                content += f"| {link['role_a']} | {d_a} | {link['a_lanes']} | {link['a_speed']} | {link['a_mtu']} | {link['a_fec']} | {link['a_alias']} | {link['a_vlan']} | **{link['a_oper']}** | **{link['a_admin']}** | {link['a_type']} |\n"

                # Row B
                d_b = fmt_lnk(link['device_b'], link['port_b_phys'], link['b_interface'])
                content += f"| {link['role_b']} | {d_b} | {link['b_lanes']} | {link['b_speed']} | {link['b_mtu']} | {link['b_fec']} | {link['b_alias']} | {link['b_vlan']} | **{link['b_oper']}** | **{link['b_admin']}** | {link['b_type']} |\n"
                content += "\n"

                # Impact analysis
                content += f"**Impact:**\n\n"
                content += f"- **Bandwidth**: {link['capacity_impact']:.1f}% capacity reduction on this link pair\n"
                content += f"- **Rail/Tier**: {link['rail']} affected\n"
                content += "\n"

                # Generic diagnostic steps (retained from comprehensive version)
                content += f"**Diagnostic Steps:**\n\n"
                content += f"1. **Check Local Interface Status ({link['device_a']} - {link['role_a']})**:\n"
                content += f"   ```bash\n"
                content += f"   show interfaces status {link['a_interface']}\n"
                content += f"   show lldp neighbors {link['a_interface']}\n"
                content += f"   ```\n\n"

                content += f"2. **Check Remote Interface Status ({link['device_b']} - {link['role_b']})**:\n"
                content += f"   ```bash\n"
                content += f"   show interfaces status {link['b_interface']}\n"
                content += f"   show lldp neighbors | grep {link['device_a']}\n"
                content += f"   ```\n\n"

                # Diagnosis-specific troubleshooting
                if "Physical Layer" in link['diagnosis']:
                    content += f"3. **Physical Layer Troubleshooting**:\n"
                    content += f"   - **Both Admin UP, both Oper DOWN** indicates physical connectivity issue\n"
                    content += f"   - Verify cable is properly seated on both sides\n"
                    content += f"   - Try cable replacement if reseating doesn't resolve\n\n"
                elif "Configuration" in link['diagnosis']:
                    content += f"3. **Configuration Fix**:\n"
                    content += f"   - Enable the port: `config interface startup <port>`\n"
                    content += f"   - Verify interface configuration matches design spec\n\n"

                content += "---\n\n"

            # Add overall summary recommendation
            content += "**💡 Overall Recommendations for Missing Links**:\n"
            content += f"1. **Priority**: Address {len([i for i in self.issues if 'Bad Cable' in i['diagnosis']])} bad cable connections first (physical layer)\n"
            content += f"2. **Configuration**: Fix {len([i for i in self.issues if 'Configuration' in i['diagnosis']])} configuration issues (admin down ports)\n"
            content += "3. **Systematic Approach**: Work through missing links by rail to minimize disruption\n"
            content += "4. **Verification**: After fixes, re-run fabric validation to confirm resolution\n"
            content += "5. **Documentation**: Update topology diagrams if physical changes are made\n\n"
        else:
            content += "## Missing Links\n\n"
            content += "✅ **No Action Required**: All expected links are present and operational.\n\n"


        # ==============================================================================
        # Section: Cable Swap Analysis
        # ==============================================================================
        if swap_issues:
            content += "\n---\n\n"
            content += "## Cable Swap Analysis\n\n"
            content += "The following table details specific cable misconfigurations where the physical connection does not match the expected design.\n\n"
            content += "**Validation Rules:**\n"
            content += "- **Rail 1 Alignment**: Expects `ionic_4`, `ionic_5`, `ionic_7`, `ionic_8`\n"
            content += "- **Rail 2 Alignment**: Expects `ionic_0`, `ionic_1`, `ionic_2`, `ionic_3`\n"
            content += "- **Leaf Group**: Host IP `172.<RailID><PodID>.<LeafGroup>.<HostID>` must match the switch suffix (e.g. `.1` -> `L1`).\n\n"
            content += "**Physical Interface Layout (AMD MI355X Servers):**\n"
            content += "- `enp9s0` is the **leftmost** interface when viewing the server from the rear\n"
            content += "- `enp233s0` is the **rightmost** interface when viewing the server from the rear\n"
            content += "- This helps identify which physical cable to swap during troubleshooting\n\n"

            content += "| Host Link | RDMA Port | Current Link | Recommended Link |\n"
            content += "|---|---|---|---|\n"

            pattern = re.compile(r"Host\s+(?P<host>\S+)\s+intf\s+(?P<iface>\S+)\s+\((?P<rdma>[^)]+)\)\s+connected\s+to\s+(?P<current>\S+).*?Recommendation:\s+Swap cable from\s+\S+\s+to\s+(?P<rec>\S+)")

            parsed_swaps = []
            for issue in swap_issues:
                 match = pattern.search(issue)
                 if match:
                     parsed_swaps.append(match.groupdict())
                 else:
                     parsed_swaps.append({'host': 'Unknown', 'iface': '?', 'rdma': '?', 'current': '?', 'rec': issue})

            parsed_swaps.sort(key=itemgetter('host', 'iface'))

            for s in parsed_swaps:
                content += f"| {s.get('host')}:{s.get('iface')} | {s.get('rdma')} | {s.get('current')} | {s.get('rec')} |\n"

            content += "\n**💡 Recommendations**:\n"
            content += "1. **Physical Cable Swaps**: For each entry above, physically swap the cable from the 'Current Link' to the 'Recommended Link'\n"
            content += "2. **Verification**: After swapping, verify with `ip addr` and `ibstat` that IP and RDMA device align correctly\n"
            content += "3. **Documentation**: Update physical cable documentation to reflect correct topology\n"
            content += "4. **Root Cause**: If swaps are frequent, review initial cabling process and labeling standards\n\n"
        else:
            content += "\n## Cable Swap Analysis\n\n"
            content += "✅ **No Action Required**: All cables are correctly connected according to the expected topology.\n\n"

        # ==============================================================================
        # Section: Topology Validation
        # ==============================================================================
        content += "\n## Topology Validation\n\n"
        content += "| Check ID | Connection | Expected | Actual | Status | Details |\n"
        content += "|---|---|---|---|---|---|\n"
        for c in self.checks:
            content += f"| {c['id']} | {c['conn']} | {c['exp']} | {c['act']} | {c['status']} | {c['details']} |\n"

        # ==============================================================================
        # Section: IP Configuration
        # ==============================================================================
        if config_issues:
            content += "\n---\n\n"
            content += "## IP Configuration\n\n"
            content += "| Issue | Device | Description | Severity |\n"
            content += "|---|---|---|---|\n"

            config_pat = re.compile(r"[⚠️❌]?\s*(?P<type>[^:]+):\s*Host\s+(?P<device>\S+):\s*(?P<desc>.*)")

            for issue in config_issues:
                 severity = "Critical" if "❌" in issue or "Critical" in issue else "Warning"
                 match = config_pat.search(issue)
                 if match:
                     issue_type = match.group('type').strip()
                     device = match.group('device').strip()
                     desc = match.group('desc').strip()
                     content += f"| {issue_type} | {device} | {desc} | {severity} |\n"
                 else:
                     content += f"| General Issue | - | {issue} | {severity} |\n"

            content += "\n**💡 Recommendations**:\n"
            content += "1. Check the netplan configuration (`/etc/netplan/*.yaml`) to ensure:\n"
            content += "   - Correct mapping between MAC addresses and interface names\n"
            content += "   - Proper IP address assignment to each interface\n"
            content += "   - Consistent NIC card ordering is maintained across all hosts\n"
            content += "2. Verify RDMA device to subnet mappings align with `fabric_rules.yaml`\n"
            content += "3. Consider using fixed MAC addresses in netplan to prevent interface name changes after reboots\n\n"
        else:
            content += "\n## IP Configuration\n\n"
            content += "✅ **No Action Required**: All hosts have consistent configuration with no RDMA/IP mismatches detected.\n\n"

        # ==============================================================================
        # Section: Physical Layer Validation
        # ==============================================================================
        if hasattr(self, 'phy_checks') and self.phy_checks:
            content += "\n## Physical Layer Validation\n\n"
            content += "| Link | Status | Issues |\n"
            content += "|---|---|---|\n"
            for check in self.phy_checks:
                content += f"| {check['link']} | {check['status']} | {check['issues']} |\n"

            content += "\n**💡 Recommendations**:\n"
            content += "1. **Speed Mismatches**: Verify both ends of link are configured for same speed (400G expected)\n"
            content += "2. **FEC Mismatches**: Ensure FEC mode is consistent (RS-FEC recommended for 400G)\n"
            content += "3. **Symbol/CRC Errors**: Replace cables or transceivers showing errors\n"
            content += "4. **Transceiver Type**: Ensure compatible transceiver types on both ends of link\n\n"
        else:
            content += "\n## Physical Layer Validation\n\n"
            content += "✅ **No Action Required**: All links have matching speed, FEC settings, and no errors detected.\n\n"

        # ==============================================================================
        # Section: Topology Consistency
        # ==============================================================================
        if hasattr(self, 'topo_checks') and self.topo_checks:
             content += "\n## Topology Consistency\n\n"
             content += "| Issue | Status |\n"
             content += "|---|---|\n"
             for check in self.topo_checks:
                 content += f"| {check} | ❌ FAIL |\n"
             content += "\n**💡 Recommendations**: Check topology design against graph rules.\n\n"
        else:
             content += "\n## Topology Consistency\n\n"
             content += "✅ **No Action Required**: Topology graph is consistent with rules.\n\n"


        # ==============================================================================
        # Section: Capacity & Oversubscription
        # ==============================================================================
        if hasattr(self, 'capacity_checks') and self.capacity_checks:
            content += "\n## Capacity & Oversubscription\n\n"
            content += "| Tier | Device | Uplink BW | Downlink BW | Ratio | Status |\n"
            content += "|---|---|---|---|---|---|\n"
            for check in self.capacity_checks:
                 content += f"| {check['tier']} | {check['device']} | {check['uplink']} | {check['downlink']} | {check['ratio']} | {check['status']} |\n"

            oversubscribed = [c for c in self.capacity_checks if "Oversubscribed" in c['status']]
            no_uplink = [c for c in self.capacity_checks if "No Uplink" in c['status']]

            if oversubscribed or no_uplink:
                content += "\n**💡 Recommendations**:\n"
                if no_uplink:
                    content += f"1. **Critical**: {len(no_uplink)} device(s) have no uplink connectivity - verify cabling\n"
                if oversubscribed:
                    content += f"{'2' if no_uplink else '1'}. **Oversubscription**: Monitor utilization on oversubscribed devices\n"
                    content += f"   - Consider adding uplink capacity if consistently near saturation\n"
                    content += f"   - Review traffic patterns to ensure QoS and flow control are configured\n"
                content += "\n"
            else:
                content += "\n**💡 Status**: All devices have adequate capacity with no oversubscription. No changes needed.\n\n"
        else:
            content += "\n## Capacity & Oversubscription\n\n"
            content += "✅ **No Action Required**: All devices have adequate uplink capacity with 1:1 or better ratios.\n\n"

        # ==============================================================================
        # Section: Rail Balance Analysis
        # ==============================================================================
        imbalanced_leaves = [b for b in getattr(self, 'balance_checks', []) if "IMBALANCED" in b['status']]
        if imbalanced_leaves:
            content += "## Rail Balance Analysis\n\n"
            content += "**Issue**: Host distribution is uneven across leaf switches.\n\n"
            content += "| Leaf | Expected Hosts | Actual Hosts | Status |\n"
            content += "|---|---|---|---|\n"
            for b in sorted(imbalanced_leaves, key=itemgetter('leaf')):
                content += f"| {b['leaf']} | {b['exp']} | **{b['act']}** | {b['status']} |\n"

            content += "\n**💡 Recommendations**:\n"
            content += f"1. **Redistribute Hosts**: Move host connections to achieve target of {self.spec.exp_hosts_per_leaf} hosts per leaf\n"
            content += "2. **Verify Topology**: Ensure physical cabling matches the intended design\n"
            content += "3. **Check LLDP**: Confirm LLDP neighbors report correct switch connections\n"
            content += "4. **Impact Assessment**: Imbalanced distribution may affect failover capacity and bandwidth\n\n"
        else:
            content += "## Rail Balance Analysis\n\n"
            content += f"✅ **No Action Required**: All leaf switches have the expected distribution of {self.spec.exp_hosts_per_leaf} hosts each.\n\n"

        # ==============================================================================
        # Section: Prioritized Action Checklist
        # ==============================================================================
        content += "\n---\n\n"
        content += "## Prioritized Action Checklist\n\n"

        action_items = []
        # Missing Links
        for link in self.issues:
            action_items.append({
                'priority': 'HIGH',
                'category': 'Missing Connection',
                'device': link['device_a'],
                'action': f"Verify physical cable {link['device_a']}:{link['a_interface']} ↔ {link['device_b']}"
            })

        # Physical Issues
        if hasattr(self, 'phy_checks'):
             for check in self.phy_checks:
                 action_items.append({'priority': 'HIGH', 'category': 'Physical Layer', 'device': 'Link', 'action': f"Investigate {check['link']} ({check['issues']})"})


        if action_items:
            content += "| Priority | Category | Device | Action |\n"
            content += "|---|---|---|---|\n"
            for item in action_items:
                content += f"| {item['priority']} | {item['category']} | {item['device']} | {item['action']} |\n"
        else:
            content += "✅ **No action items** - All validation checks passed!\n"

        with open(path, 'w') as f:
            f.write(content)

        return len(self.issues)

# ==============================================================================
# 3. Main Entry Point
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(description="Fabric Intelligence Engine")
    parser.add_argument("--features", required=True, help="Input fabric_topology.json")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    args = parser.parse_args()

    print("Loading fabric topology...")
    with open(args.features, 'r') as f:
        data = json.load(f)

    model = FabricModel(data)

    print("Initializing Fabric Validator...")
    os.makedirs(args.output_dir, exist_ok=True)
    validator = FabricValidator(model, args.output_dir)

    print("Running layered checks...")
    validator.run_all_checks()

    print("Generating actionable report...")
    count = validator.generate_report()
    validator.generate_json_report()

    print(f"Analysis complete. Found {count} issues.")

if __name__ == "__main__":
    main()
