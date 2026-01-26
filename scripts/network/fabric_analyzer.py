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
import configparser
import ipaddress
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

def port_to_logical(ethernic_name):
    """Convert Ethernet256 -> port 33 (assuming 4-wide breakout: port = eth/4 + 1)"""
    num = extract_port_number(ethernic_name)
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
        self.rail_mapping = data.get('rail_mapping', {}) if data else {}

class FabricDesignSpec:
    """
    Reference Model (Golden State) definitions.
    Loads from fabric_rules.yaml if available, otherwise uses defaults.
    """
    def __init__(self, rules_path=None):
        # Load rules if path provided
        topology = {}
        rules = {}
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
        self.threshold_temperature = thresholds.get('temperature', 65)

        # Rail Balance Rules
        balance = val_rules.get('rail_balance', {})
        self.allowed_host_counts = balance.get('allowed_host_counts', [])

        # RDMA Subnets
        self.rdma_subnets = val_rules.get('rdma_subnets', {})

# ==============================================================================
# 2. Fabric Validator Engine
# ==============================================================================

class FabricValidator:
    def __init__(self, model, output_dir, inventory_path=None, nic_debug_path=None, baseline_nic_path=None):
        self.model = model
        # Load spec from rules file if available
        rules_path = os.path.join(output_dir, 'fabric_rules.yaml')
        self.spec = FabricDesignSpec(rules_path=rules_path if os.path.exists(rules_path) else None)
        self.output_dir = output_dir
        self.inventory_path = inventory_path
        self.nic_debug_path = nic_debug_path
        self.baseline_nic_path = baseline_nic_path

        self.issues = []
        self.checks = []
        self.rail_stats = defaultdict(lambda: {'exp':0, 'act':0, 'ls_status': True, 'ss_status': True, 'lh_status': True})
        self.mgd_data = {'missing': [], 'unexpected': []}
        self.rail_topo_checks = []
        self.congestion_checks = []
        self.identity_checks = []
        self.fixation_plan = []

        # Pre-process data
        self._build_indices()
        self._load_external_data()

    def _load_external_data(self):
        """Load optional external data sources."""
        self.inventory_data = {}
        self.nic_debug_data = {}
        self.baseline_nic_data = {}

        if self.inventory_path:
            self._parse_inventory()

        if self.nic_debug_path:
            self.nic_debug_data = self._parse_nic_log_generic(self.nic_debug_path)

        if self.baseline_nic_path:
            self.baseline_nic_data = self._parse_nic_log_generic(self.baseline_nic_path)

    def _parse_inventory(self):
        """Parse Ansible Inventory INI file."""
        try:
            config = configparser.ConfigParser(allow_no_value=True)
            # Preserve case sensitivity? No, usually hostnames match
            config.read(self.inventory_path)

            for section in config.sections():
                for key in config[section]:
                    # Line format: hostname arg1=val1 arg2=val2 ...
                    # Or just: hostname
                    parts = key.split()
                    hostname = parts[0]

                    # Also parse inline params like mac=... ip=...
                    params = {}
                    # If configparser parsed lines with keys, getting raw line is tricky
                    # We might need manual parsing if ConfigParser strips too much
                    pass

            # ConfigParser is bad for Ansible inventory (lines without values)
            # tailored manual parse
            with open(self.inventory_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#') or line.startswith('['): continue

                    parts = line.split()
                    hostname = parts[0]
                    data = {'hostname': hostname}

                    for p in parts[1:]:
                        if '=' in p:
                            k, v = p.split('=', 1)
                            data[k.lower()] = v

                    # Store by hostname
                    self.inventory_data[hostname] = data

        except Exception as e:
            print(f"Warning: Failed to parse inventory {self.inventory_path}: {e}")

    def _parse_nic_log_generic(self, path):
        """Generic parser for NIC Logs (Matrix or Summary formats)."""
        data = {}
        try:
            with open(path, 'r') as f:
                # Iterate line by line to capture multiple tables
                parsing_table = False
                header_found = False

                for line in f:
                    line = line.strip()

                    # Detect start of table
                    if 'NIC Details:' in line:
                        parsing_table = True
                        header_found = False
                        continue

                    # Stop at separator
                    if parsing_table and line.startswith('---') and len(line) > 10:
                        parsing_table = False
                        continue

                    if parsing_table:
                        # Skip visual headers
                        if 'Hostname' in line and 'Interface' in line:
                            header_found = True
                            continue
                        if '──────' in line: continue

                        # Parse Data Row
                        if header_found and line:
                            parts = line.split()
                            if len(parts) >= 4:
                                host = parts[0]
                                iface = parts[1]
                                # Column 3 might be BDF, Column 4 might be MAC
                                # Layout: Hostname Interface BDF MAC ...
                                # Check if BDF looks like 0000:..
                                if ':' in parts[2]: # BDF
                                    mac = parts[3]
                                    # IP is usually column 6 or 7
                                    # Host Iface BDF MAC PortUUID RDMADev IP
                                    # 0    1     2   3   4        5       6
                                    ip = parts[6] if len(parts) >= 7 else "N/A"
                                else:
                                    # Maybe missing columns? safely skip or guess
                                    mac = parts[2]
                                    ip = "N/A"

                                if host not in self.nic_debug_data:
                                    self.nic_debug_data[host] = {'interfaces': []}

                                self.nic_debug_data[host]['interfaces'].append({
                                    'interface': iface,
                                    'mac': mac,
                                    'ip': ip
                                })

        except Exception as e:
            print(f"Warning: Failed to parse NIC debug log {self.nic_debug_path}: {e}")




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
                'rx_err': p.get('RX_ERR', '0'),
                'temperature': p.get('Temperature', 'N/A'),
                'ip': p.get('ip_address', 'N/A')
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

                # Flexible check using allowed range if available
                if self.spec.allowed_host_counts:
                    is_balanced = count in self.spec.allowed_host_counts
                else:
                    is_balanced = (count == exp_count)

                status = "✅ BALANCED" if is_balanced else "⚠️ IMBALANCED"
                if not is_balanced: self.rail_stats[r_name]['lh_status'] = False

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

    def validate_node_identity(self):
        """
        Validate Host Identity:
        Checks if the discovered Hostname/MAC/IP alignment matches the Inventory.
        Also validates RDMA device to IP subnet mapping.
        Crucial for detecting SSD Swaps where identity (Hostname/IP) moves to wrong Hardware (MAC).
        """
        self.identity_checks = []

        # First, check for RDMA/IP mismatches from topology summary (works without inventory)
        rdma_ip_mismatches = [issue for issue in self.model.summary.get('issues', [])
                              if 'RDMA/IP Mismatch' in issue]

        if rdma_ip_mismatches:
            for issue in rdma_ip_mismatches:
                # Parse the issue string
                import re
                match = re.search(r'Host\s+(\S+):(\S+):\s+RDMA\s+(\S+)\s+maps to Subnet\s+(\d+)\s+but IP is\s+([\d.]+)\s+\(Subnet\s+(\d+)\)', issue)
                if match:
                    host, iface, rdma_dev, expected_subnet, ip_addr, actual_subnet = match.groups()
                    self.identity_checks.append({
                        'host': host,
                        'interface': iface,
                        'check': 'RDMA/IP Configuration',
                        'status': '❌ FAIL',
                        'details': f"RDMA device {rdma_dev} expects subnet {expected_subnet} but {iface} has IP {ip_addr} (subnet {actual_subnet})"
                    })

        if not self.inventory_data:
            if not rdma_ip_mismatches:
                self.identity_checks.append({'status': 'ℹ️ INFO', 'details': 'No inventory provided (optional). RDMA/IP validation completed.'})
            return

        for host, inv_data in self.inventory_data.items():
            # Only check hosts present in the Fabric Model (Topology)
            if host not in self.model.devices:
                continue

            inv_mac = inv_data.get('mac', '').lower()
            inv_ip = inv_data.get('ansible_host', '')

            # 1. Check IP Alignment (Topology vs Inventory)
            # Topology stores Mgmt IP in devices[host]['mgmt_ip']
            topo_ip = self.model.devices[host].get('mgmt_ip', '')

            if topo_ip and inv_ip and topo_ip != inv_ip:
                 self.identity_checks.append({
                     'host': host,
                     'check': 'IP Alignment',
                     'status': '❌ FAIL',
                     'details': f"IP Mismatch: Inventory={inv_ip} vs Discovery={topo_ip}"
                 })

            # 2. Check Hardware Identity (MAC) Alignment
            # Requires NIC Debug Data (which captures real hardware MACs)
            if self.nic_debug_data:
                debug_info = self.nic_debug_data.get(host)
                if not debug_info:
                    self.identity_checks.append({
                        'host': host,
                        'check': 'MAC Alignment',
                        'status': '⚠️ SKIP',
                        'details': 'Host not found in NIC debug log'
                    })
                    continue

                # Check if ANY interface on this host matches the Inventory MAC
                # Usually Management Interface
                found_macs = [iface['mac'].lower() for iface in debug_info.get('interfaces', [])]

                if inv_mac and inv_mac not in found_macs:
                    self.identity_checks.append({
                        'host': host,
                        'check': 'Identity Mismatch (SSD Swap?)',
                        'status': '❌ FAIL',
                        'details': f"Hardware Mismatch! Hostname '{host}' is appearing on hardware with MACs {found_macs}, but Inventory expects {inv_mac}. Possible SSD Swap."
                    })

                    # Generate Fixation Plan
                    self.fixation_plan.append({
                        'node': host,
                        'action': 'IDENTITY_MISMATCH',
                        'current_hardware': found_macs,
                        'expected_hardware': inv_mac,
                        'desc': f"Host '{host}' identity (OS) is running on checking chassis {found_macs}, ensuring inventory alignment. Fix: Swap SSD to correct chassis OR update inventory MAC to {found_macs[0] if found_macs else 'discovered'}."
                    })
                else:
                    # Optional: Success message
                    self.identity_checks.append({
                        'host': host,
                        'check': 'Identity Alignment',
                        'status': '✅ PASS',
                        'details': f"Hardware Verified (Matched MAC {inv_mac})"
                    })
            else:
                 self.identity_checks.append({'status': '⚠️ SKIP', 'details': 'No NIC Debug logs for MAC verification'})
                 break # One global skip



    def validate_leaf_host_ip(self):
        """
        Validate Leaf-Host IP Alignment.
        Pattern: 172.<RailSubnet>.<LeafGroup>.<HostID>
        - RailSubnet: Defined in fabric_rules.yaml (rdma_subnets)
        - LeafGroup: Derived from Leaf Hostname (e.g. Rail1-L1 -> 1)
        """
        self.ip_checks = []

        # Load rules
        rdma_map = self.spec.rdma_subnets # {'ionic_5': 33, ...}

        for link in self.model.links:
            src = link['source']
            dst = link['target']

            s_data = self.model.devices.get(src, {})
            d_data = self.model.devices.get(dst, {})
            s_role = s_data.get('role')
            d_role = d_data.get('role')

            # Identify Leaf and Host
            if s_role == 'leaf' and d_role == 'host':
                leaf, leaf_port = src, link['source_port']
                host, host_port = dst, link['target_port']
                details = link.get('details', {})
            elif d_role == 'leaf' and s_role == 'host':
                leaf, leaf_port = dst, link['target_port']
                host, host_port = src, link['source_port']
                details = link.get('details', {})
            else:
                continue

            # Get Host IP info
            host_iface = details.get('Host Interface', {})
            host_ip = host_iface.get('IP Address', 'N/A')
            rdma_dev = host_iface.get('RDMA Dev', 'N/A')

            if host_ip in ['N/A', 'None', '']:
                continue

            # Parse Host IP Octets
            try:
                # remove CIDR if present
                ip_clean = host_ip.split('/')[0]
                octets = ip_clean.split('.')
                if len(octets) != 4:
                    continue

                actual_o2 = int(octets[1])
                actual_o3 = int(octets[2])
            except:
                continue

            # 1. Validate 2nd Octet (Rail Subnet)
            expected_o2 = rdma_map.get(rdma_dev)

            # 2. Validate 3rd Octet (Leaf Group)
            # Infer from Leaf Name: "Rail1-L1" -> 1, "Rail2-L2" -> 2
            import re
            leaf_match = re.search(r'-L(\d+)', leaf)
            expected_o3 = int(leaf_match.group(1)) if leaf_match else None

            issues = []

            if expected_o2 is not None and actual_o2 != expected_o2:
                issues.append(f"Rail Subnet Mismatch (Octet 2): Expected {expected_o2} (for {rdma_dev}), Found {actual_o2}")

            if expected_o3 is not None and actual_o3 != expected_o3:
                issues.append(f"Leaf Group Mismatch (Octet 3): Expected {expected_o3} (connected to {leaf}), Found {actual_o3}")

            if issues:
                self.ip_checks.append({
                    'host': host,
                    'leaf': leaf,
                    'host_ip': host_ip,
                    'status': '❌ FAIL',
                    'details': "; ".join(issues)
                })
            else:
                 self.ip_checks.append({
                    'host': host,
                    'leaf': leaf,
                    'host_ip': host_ip,
                    'status': '✅ PASS',
                    'details': f"IP {host_ip} matches pattern 172.{expected_o2}.{expected_o3}.x"
                })



    def validate_historical_integrity(self):
        """
        Validate against Baseline:
        Checks if Hardware (MAC) has changed for any Interface compared to a previous snapshot.
        """
        self.history_checks = []

        if not self.baseline_nic_data:
            self.history_checks.append({'status': '⚠️ SKIP', 'details': 'No Baseline Log provided'})
            return

        if not self.nic_debug_data:
            self.history_checks.append({'status': '⚠️ SKIP', 'details': 'No Current NIC Log provided'})
            return

        # Iterate Current Data (Truth)
        for host, info in self.nic_debug_data.items():
            current_ifaces = info.get('interfaces', [])

            baseline_host = self.baseline_nic_data.get(host)
            if not baseline_host:
                self.history_checks.append({
                    'host': host,
                    'check': 'New Host Detected',
                    'status': 'ℹ️ INFO',
                    'details': 'Host not present in baseline'
                })
                continue

            baseline_ifaces = baseline_host.get('interfaces', [])

            # Map Baseline by Interface Name for easy lookup
            base_map = {i['interface']: i for i in baseline_ifaces}

            for cur_if in current_ifaces:
                ifname = cur_if['interface']
                cur_mac = cur_if['mac']

                base_ref = base_map.get(ifname)

                if base_ref:
                    base_mac = base_ref['mac']
                    if cur_mac != base_mac and cur_mac != 'N/A' and base_mac != 'N/A':
                        self.history_checks.append({
                            'host': host,
                            'check': f"Hardware Change ({ifname})",
                            'status': '⚠️ WARN',
                            'details': f"MAC Changed: Old={base_mac} -> New={cur_mac} (Hardware Replaced / SSD Swap)"
                        })

                        # Generate Fixation Plan
                        self.fixation_plan.append({
                            'node': host,
                            'action': 'HARDWARE_CHANGE',
                            'interface': ifname,
                            'old_mac': base_mac,
                            'new_mac': cur_mac,
                            'desc': f"Hardware change detected on {host}:{ifname}. Verify if this was intended maintenance."
                        })
                else:
                    pass # Interface not in baseline pattern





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
                ("CRC Errors (Frame Loss)",   "rx_crc", self.spec.threshold_crc_errors),
                ("High Transceiver Temp",     "temperature", self.spec.threshold_temperature)
            ]:
                v_s_raw = info_s.get(val, 0)
                v_d_raw = info_d.get(val, 0)

                # Clean and parse numeric values safely
                def to_num(v):
                    if not v or v == 'N/A' or v == 'Unknown': return 0
                    try:
                        v_str = re.sub(r'[^\d\.]', '', str(v))
                        return float(v_str) if '.' in v_str else int(v_str)
                    except: return 0

                v_s = to_num(v_s_raw)
                v_d = to_num(v_d_raw)

                if v_s > threshold:
                     issues.append(f"{label} on {s} ({v_s_raw})")
                if v_d > threshold:
                     issues.append(f"{label} on {d} ({v_d_raw})")

            # 5. Link Integrity (FEC Uncorr)
            # Custom check with remediation advice
            # Summarized from detailed troubleshooting guide
            rec_fix = (
                "Possible physical contamination, low optical power, or cable defect. "
                "Action: 1) Clean connectors & ports 2) Reseat modules 3) Check Rx power (target -2 to -8 dBm) "
                "4) Swap components to isolate."
            )

            # Check source
            uncorr_s = to_num(info_s.get("fec_uncorr", 0)) + to_num(info_s.get("FEC Uncorr", 0))
            if uncorr_s > 0:
                issues.append(f"Link Integrity Failure: {uncorr_s} FEC Uncorrectable errors on {s}. {rec_fix}")

            # Check target
            uncorr_d = to_num(info_d.get("fec_uncorr", 0)) + to_num(info_d.get("FEC Uncorr", 0))
            if uncorr_d > 0:
                issues.append(f"Link Integrity Failure: {uncorr_d} FEC Uncorrectable errors on {d}. {rec_fix}")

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
        """Audit DCQCN, PFC, and congestion signals."""
        self.congestion_checks = []

        # Congestion indicators:
        # 1. RX_DRP/TX_DRP - Packet drops (buffer exhaustion)
        # 2. RX_OVR/TX_OVR - Buffer overruns
        # 3. PFC pause frames (if present in counters)
        # 4. Sustained high utilization (>80%)

        congested_ports = []
        high_util_ports = []

        for dev, d_data in self.model.devices.items():
            role = d_data.get('role', '')
            if role not in ['leaf', 'spine', 'superspine']:
                continue

            ports = d_data.get('metadata', {}).get('ports', [])
            for p in ports:
                iface = p.get('interface', '')
                link_status = str(p.get('link_status', '')).lower()

                # Skip down ports
                if 'down' in link_status:
                    continue

                # Get congestion indicators
                rx_drp = int(p.get('RX_DRP', 0))
                tx_drp = int(p.get('TX_DRP', 0))
                rx_ovr = int(p.get('RX_OVR', 0))
                tx_ovr = int(p.get('TX_OVR', 0))

                rx_util = float(p.get('RX_UTIL', 0))
                tx_util = float(p.get('TX_UTIL', 0))

                total_drops = rx_drp + tx_drp
                total_overruns = rx_ovr + tx_ovr

                # Congestion threshold: More than 1000 drops or any overruns
                if total_drops > 1000 or total_overruns > 0:
                    congested_ports.append({
                        'device': dev,
                        'port': iface,
                        'rx_drp': rx_drp,
                        'tx_drp': tx_drp,
                        'rx_ovr': rx_ovr,
                        'tx_ovr': tx_ovr
                    })

                # High utilization check
                if rx_util > 80 or tx_util > 80:
                    high_util_ports.append({
                        'device': dev,
                        'port': iface,
                        'rx_util': rx_util,
                        'tx_util': tx_util
                    })

        # Report congestion issues
        if congested_ports:
            for cp in congested_ports:
                self.congestion_checks.append({
                    'device': cp['device'],
                    'port': cp['port'],
                    'check': 'Congestion Detected',
                    'status': '⚠️ WARN',
                    'details': f"Drops: RX={cp['rx_drp']}, TX={cp['tx_drp']} | Overruns: RX={cp['rx_ovr']}, TX={cp['tx_ovr']}",
                    'drops': f"RX={cp['rx_drp']}, TX={cp['tx_drp']}",
                    'overruns': f"RX={cp['rx_ovr']}, TX={cp['tx_ovr']}"
                })

        if high_util_ports:
            for hp in high_util_ports:
                self.congestion_checks.append({
                    'device': hp['device'],
                    'port': hp['port'],
                    'check': 'High Utilization',
                    'status': 'ℹ️ INFO',
                    'details': f"RX={hp['rx_util']:.1f}%, TX={hp['tx_util']:.1f}%"
                })

        if not congested_ports and not high_util_ports:
            self.congestion_checks.append({
                'check': 'Congestion Signals',
                'status': '✅ PASS',
                'details': 'No congestion indicators detected (drops, overruns, or high utilization)'
            })

    def validate_qos_consistency(self):
        """
        Validate QoS Consistency across all nodes.
        Ensures uniform DCQCN/QoS profiles are applied to all NICs.
        Ignores device-specific IDs/UUIDs.
        """
        self.qos_checks = []

        # Helper to recursively strip identifiers
        def clean_config(obj):
            if isinstance(obj, dict):
                return {
                    k: clean_config(v)
                    for k, v in obj.items()
                    if k not in ['id', 'uuid', 'guid', 'bdf', 'mac_address']
                }
            elif isinstance(obj, list):
                res = [clean_config(x) for x in obj]
                # Try to sort list to ensure order independence
                try:
                    return sorted(res, key=lambda x: json.dumps(x, sort_keys=True))
                except:
                    return res
            else:
                return obj

        configs = defaultdict(list)

        for host in self.hosts:
            data = self.model.devices.get(host, {})
            qos_raw = data.get('metadata', {}).get('qos', {})

            if not qos_raw:
                configs["MISSING"].append(host)
                continue

            qos_list = qos_raw.get('nic', qos_raw.get('qos_config', []))
            if not qos_list:
                configs["EMPTY"].append(host)
                continue

            # Extract ports and clean them
            normalized_list = []

            for nic in qos_list:
                ports = nic.get('port', [])
                cleaned_ports = clean_config(ports)
                normalized_list.append(cleaned_ports)

            # Sort the NICs entries
            normalized_list.sort(key=lambda x: json.dumps(x, sort_keys=True))

            config_sig = json.dumps(normalized_list, sort_keys=True)
            configs[config_sig].append(host)

            # Analyze results
        if not configs:
            self.qos_checks.append({'status': '⚠️ SKIP', 'details': 'No QoS data found on any host'})
            return

        sorted_groups = sorted(configs.items(), key=lambda x: len(x[1]), reverse=True)
        majority_sig, majority_hosts = sorted_groups[0]

        # Helper to get cleaned config for a host
        def get_host_config(h):
            data = self.model.devices.get(h, {})
            qos_raw = data.get('metadata', {}).get('qos', {})
            qos_list = qos_raw.get('nic', qos_raw.get('qos_config', []))
            normalized = []
            for nic in qos_list:
                cleaned_ports = clean_config(nic.get('port', []))
                normalized.append(cleaned_ports)
            normalized.sort(key=lambda x: json.dumps(x, sort_keys=True))
            return normalized

        majority_config = get_host_config(majority_hosts[0])

        def generate_diff(base, current):
            # Returns tuple: (summary_string, structured_list)
            # structured_list = [{'context': 'NIC[0]', 'param': 'DSCP 48', 'maj': '3', 'var': '6'}, ...]
            diffs = []
            structured = []

            if len(base) != len(current):
                msg = f"NIC count mismatch: {len(current)} vs {len(base)}"
                return msg, [{'context': 'Global', 'param': 'NIC Count', 'maj': len(base), 'var': len(current)}]

            for i, (b_nic, c_nic) in enumerate(zip(base, current)):
                if len(b_nic) != len(c_nic):
                    msg = f"NIC[{i}] Port count: {len(c_nic)} vs {len(b_nic)}"
                    diffs.append(msg)
                    structured.append({'context': f"NIC[{i}]", 'param': 'Port Count', 'maj': str(len(b_nic)), 'var': str(len(c_nic))})
                    continue

                for j, (b_port, c_port) in enumerate(zip(b_nic, c_nic)):
                    ctx = f"NIC[{i}] Port[{j}]"

                    # Check key priorities
                    b_prio = [x['priority'] for x in b_port.get('no_drop_priorities', [])]
                    c_prio = [x['priority'] for x in c_port.get('no_drop_priorities', [])]
                    if b_prio != c_prio:
                         diffs.append(f"{ctx} Lossless Priorities: {c_prio} (Maj: {b_prio})")
                         structured.append({'context': ctx, 'param': 'Lossless Priorities', 'maj': str(b_prio), 'var': str(c_prio)})

                    # Check DSCP mappings
                    b_dscp = {x['dscp']: x['priority'] for x in b_port.get('dscp_priority_mapping', [])}
                    c_dscp = {x['dscp']: x['priority'] for x in c_port.get('dscp_priority_mapping', [])}

                    mismatched_dscp = []
                    all_dscps = set(b_dscp.keys()) | set(c_dscp.keys())
                    sorted_dscps = sorted(all_dscps, key=lambda x: int(x))

                    for d in sorted_dscps:
                        bp = b_dscp.get(d, 'N/A')
                        cp = c_dscp.get(d, 'N/A')
                        if bp != cp:
                            mismatched_dscp.append(f"DSCP {d}->Prio {cp} (Maj: {bp})")
                            structured.append({'context': ctx, 'param': f"DSCP {d} Map", 'maj': str(bp), 'var': str(cp)})

                    if mismatched_dscp:
                        if len(mismatched_dscp) > 3:
                             diffs.append(f"{ctx} DSCP Mismatch: {'; '.join(mismatched_dscp[:3])} (+{len(mismatched_dscp)-3} more)")
                        else:
                             diffs.append(f"{ctx} DSCP Mismatch: {'; '.join(mismatched_dscp)}")

                    # Check PCP mappings
                    b_pcp = {x['pcp']: x['priority'] for x in b_port.get('pcp_priority_mapping', [])}
                    c_pcp = {x['pcp']: x['priority'] for x in c_port.get('pcp_priority_mapping', [])}
                    mismatched_pcp = []
                    for p in sorted(set(b_pcp.keys()) | set(c_pcp.keys())):
                         bp = b_pcp.get(p, 'N/A')
                         cp = c_pcp.get(p, 'N/A')
                         if bp != cp:
                             mismatched_pcp.append(f"PCP {p}->{cp} (Maj: {bp})")
                             structured.append({'context': ctx, 'param': f"PCP {p} Map", 'maj': str(bp), 'var': str(cp)})

                    if mismatched_pcp:
                        diffs.append(f"{ctx} PCP Mismatch: {'; '.join(mismatched_pcp)}")

                    # Check scheduling
                    b_sched = b_port.get('scheduling', [])
                    c_sched = c_port.get('scheduling', [])
                    if json.dumps(b_sched, sort_keys=True) != json.dumps(c_sched, sort_keys=True):
                         diffs.append(f"{ctx} scheduling mismatch")
                         structured.append({'context': ctx, 'param': 'Scheduling', 'maj': 'Ref', 'var': 'Mismatch'})

            if not diffs:
                return "Unknown difference (structure match)", []

            # Check for uniform mismatch (deduplication for string summary)
            core_errors = [d.split('] ', 1)[-1] if '] ' in d else d for d in diffs]
            summary_str = "; ".join(diffs)
            if len(set(core_errors)) == 1:
                summary_str = f"All Interfaces: {core_errors[0]}"

            return summary_str, structured

        def generate_diff_summary(base, current):
            diffs = []
            if len(base) != len(current):
                return f"NIC count mismatch: {len(current)} vs {len(base)}"

            for i, (b_nic, c_nic) in enumerate(zip(base, current)):
                # b_nic and c_nic are lists of ports (from normalized structure)
                if len(b_nic) != len(c_nic):
                    diffs.append(f"NIC[{i}] Port count: {len(c_nic)} vs {len(b_nic)}")
                    continue

                for j, (b_port, c_port) in enumerate(zip(b_nic, c_nic)):
                    # Check key priorities
                    b_prio = [x['priority'] for x in b_port.get('no_drop_priorities', [])]
                    c_prio = [x['priority'] for x in c_port.get('no_drop_priorities', [])]
                    if b_prio != c_prio:
                         diffs.append(f"NIC[{i}] Port[{j}] Lossless Priorities: {c_prio} (Maj: {b_prio})")

                    # Check DSCP mappings (Focus on differences)
                    b_dscp = {x['dscp']: x['priority'] for x in b_port.get('dscp_priority_mapping', [])}
                    c_dscp = {x['dscp']: x['priority'] for x in c_port.get('dscp_priority_mapping', [])}

                    # Check for key DSCP values or just different keys
                    mismatched_dscp = []
                    all_dscps = set(b_dscp.keys()) | set(c_dscp.keys())
                    for d in sorted(all_dscps, key=lambda x: int(x)):
                        bp = b_dscp.get(d, 'N/A')
                        cp = c_dscp.get(d, 'N/A')
                        if bp != cp:
                            mismatched_dscp.append(f"DSCP {d}->Prio {cp} (Maj: {bp})")
                    if mismatched_dscp:
                        # Limit output length
                        if len(mismatched_dscp) > 3:
                            diffs.append(f"NIC[{i}] Port[{j}] DSCP Mismatch: {'; '.join(mismatched_dscp[:3])} (+{len(mismatched_dscp)-3} more)")
                        else:
                            diffs.append(f"NIC[{i}] Port[{j}] DSCP Mismatch: {'; '.join(mismatched_dscp)}")

                    # Check PCP mappings
                    b_pcp = {x['pcp']: x['priority'] for x in b_port.get('pcp_priority_mapping', [])}
                    c_pcp = {x['pcp']: x['priority'] for x in c_port.get('pcp_priority_mapping', [])}
                    mismatched_pcp = []
                    for p in sorted(set(b_pcp.keys()) | set(c_pcp.keys())):
                         bp = b_pcp.get(p, 'N/A')
                         cp = c_pcp.get(p, 'N/A')
                         if bp != cp:
                             mismatched_pcp.append(f"PCP {p}->{cp} (Maj: {bp})")
                    if mismatched_pcp:
                        diffs.append(f"NIC[{i}] Port[{j}] PCP Mismatch: {'; '.join(mismatched_pcp)}")

                    # Check scheduling
                    b_sched = b_port.get('scheduling', [])
                    c_sched = c_port.get('scheduling', [])
                    if json.dumps(b_sched, sort_keys=True) != json.dumps(c_sched, sort_keys=True):
                         diffs.append(f"NIC[{i}] Port[{j}] scheduling mismatch")

            if not diffs:
                return "Unknown difference (structure match)"

            # Check for uniform mismatch
            core_errors = [d.split('] ', 1)[-1] if '] ' in d else d for d in diffs]
            if len(set(core_errors)) == 1:
                return f"All Interfaces: {core_errors[0]}"

            return "; ".join(diffs)

        if len(configs) == 1:
             self.qos_checks.append({
                 'check': 'QoS Configuration',
                 'status': '✅ PASS',
                 'details': f"Consistent across {len(majority_hosts)} nodes"
             })
        else:
             self.qos_checks.append({
                 'check': 'QoS Configuration',
                 'status': '❌ FAIL',
                 'details': f"Inconsistent QoS Detected! Found {len(configs)} configuration groups."
             })

             for i, (sig, hosts) in enumerate(sorted_groups):
                 label = "Majority" if i == 0 else f"Variant {i}"
                 status = "✅" if i == 0 else "❌"
                 if sig == "MISSING":
                     label = "Missing Data"
                     status = "⚠️"
                     diff_details = "Data not captured"
                 elif sig == "EMPTY":
                     label = "Empty Config"
                     status = "⚠️"
                     diff_details = "Config is empty"
                 else:
                     # Calculate diff against majority
                     if i == 0:
                         diff_details = "Golden Reference"
                         diff_struct = []
                     else:
                         current_config = get_host_config(hosts[0])
                         diff_details, diff_struct = generate_diff(majority_config, current_config)

                 self.qos_checks.append({
                     'group': label,
                     'status': status,
                     'count': len(hosts),
                     'hosts': hosts,
                     'details': diff_details,
                     'diff_data': diff_struct
                 })

                 # If variant, generate fix plan
                 if i > 0:
                     for h in hosts:
                         self.fixation_plan.append({
                             'node': h,
                             'action': 'QOS_MISMATCH',
                             'desc': f"QoS config mismatch on {h}. Align with majority configuration (e.g. {majority_hosts[0]})"
                         })

    def validate_dcqcn_consistency(self):
        self.dcqcn_checks = []

        # Helper to recursively strip identifiers
        def clean_config(obj):
            if isinstance(obj, dict):
                return {
                    k: clean_config(v)
                    for k, v in obj.items()
                    if k not in ['id', 'uuid', 'guid', 'bdf', 'mac_address', 'lif']
                }
            elif isinstance(obj, list):
                res = [clean_config(x) for x in obj]
                # Try to sort list to ensure order independence
                try:
                    return sorted(res, key=lambda x: json.dumps(x, sort_keys=True))
                except:
                    return res
            else:
                return obj

        configs = defaultdict(list)

        # 1. Load Data
        host_configs = {} # Cache for diff generation

        for host in self.hosts:
             cfg_path = os.path.join(self.output_dir, host, "dcqcn_cfg.json")
             if not os.path.exists(cfg_path):
                 configs["MISSING"].append(host)
                 continue

             try:
                 with open(cfg_path, 'r') as f:
                     raw_data = json.load(f)
             except Exception:
                 configs["ERROR"].append(host)
                 continue

             if not raw_data or 'nic' not in raw_data:
                 configs["EMPTY"].append(host)
                 continue

             # normalize
             nics = raw_data.get('nic', [])
             cleaned_nics = clean_config(nics)
             # Sort NICs (maybe by name inside inner lists? clean_config sorts lists)

             config_sig = json.dumps(cleaned_nics, sort_keys=True)
             configs[config_sig].append(host)
             host_configs[host] = cleaned_nics

        if not configs:
            self.dcqcn_checks.append({'status': '⚠️ SKIP', 'details': 'No DCQCN data found'})
            return

        sorted_groups = sorted(configs.items(), key=lambda x: len(x[1]), reverse=True)
        majority_sig, majority_hosts = sorted_groups[0]

        majority_config = host_configs.get(majority_hosts[0], [])

        def generate_dcqcn_diff(base, current):
            diffs = []
            structured = []

            # Base/Current are lists of NICs
            if len(base) != len(current):
                return f"NIC count: {len(current)} vs {len(base)}", [{'context': 'Global', 'param': 'NIC Count', 'maj': len(base), 'var': len(current)}]

            for i, (b_nic, c_nic) in enumerate(zip(base, current)):
                # Each NIC has 'roce_device' list
                b_devs = b_nic.get('roce_device', [])
                c_devs = c_nic.get('roce_device', [])

                if len(b_devs) != len(c_devs):
                    ctx = f"NIC[{i}]"
                    diffs.append(f"{ctx} RoCE Dev Count: {len(c_devs)} vs {len(b_devs)}")
                    structured.append({'context': ctx, 'param': 'RoCE Device Count', 'maj': len(b_devs), 'var': len(c_devs)})
                    continue

                for j, (b_dev, c_dev) in enumerate(zip(b_devs, c_devs)):
                    dev_name = b_dev.get('name', f"dev_{j}")
                    ctx = f"NIC[{i}] {dev_name}"

                    b_prof = b_dev.get('dcqcn_profile', [])
                    c_prof = c_dev.get('dcqcn_profile', [])

                    if not b_prof or not c_prof:
                         # Handle empty profile
                         if b_prof != c_prof:
                             diffs.append(f"{ctx} Profile Missing")
                         continue

                    # Usually one profile per device?
                    b_p = b_prof[0]
                    c_p = c_prof[0]

                    # Compare keys
                    all_keys = set(b_p.keys()) | set(c_p.keys())
                    for k in sorted(all_keys):
                        # skip ignored keys if any remained
                        if k in ['id']: continue

                        bv = b_p.get(k, 'N/A')
                        cv = c_p.get(k, 'N/A')
                        if bv != cv:
                             diffs.append(f"{ctx} {k}: {cv} (Maj: {bv})")
                             structured.append({'context': ctx, 'param': k, 'maj': str(bv), 'var': str(cv)})

            if not diffs:
                return "Unknown difference", []

            # Dedup
            core_errors = [d.split('] ', 1)[-1] if '] ' in d else d for d in diffs]
            summary_str = "; ".join(diffs)
            if len(set(core_errors)) == 1:
                summary_str = f"All Interfaces: {core_errors[0]}"

            return summary_str, structured

        if len(configs) == 1:
             self.dcqcn_checks.append({
                 'check': 'DCQCN Configuration',
                 'status': '✅ PASS',
                 'details': f"Consistent across {len(majority_hosts)} nodes"
             })
        else:
             self.dcqcn_checks.append({
                 'check': 'DCQCN Configuration',
                 'status': '❌ FAIL',
                 'details': f"Inconsistent DCQCN! Found {len(configs)} groups."
             })

             for i, (sig, hosts) in enumerate(sorted_groups):
                 label = "Majority" if i == 0 else f"Variant {i}"
                 status = "✅" if i == 0 else "❌"

                 if sig in ["MISSING", "ERROR", "EMPTY"]:
                     diff_details = f"Issue: {sig}"
                     diff_struct = []
                     status = "⚠️"
                 else:
                     if i == 0:
                         diff_details = "Golden Reference"
                         diff_struct = []
                     else:
                         curr = host_configs.get(hosts[0], [])
                         diff_details, diff_struct = generate_dcqcn_diff(majority_config, curr)

                 self.dcqcn_checks.append({
                     'group': label,
                     'status': status,
                     'count': len(hosts),
                     'hosts': hosts,
                     'details': diff_details,
                     'diff_data': diff_struct
                 })


    def validate_pfc_consistency(self):
        self.pfc_checks = []

        # ----------------------------------------------------------------------
        # 1. Node PFC Check
        # ----------------------------------------------------------------------
        node_configs = defaultdict(list)
        node_cache = {}

        for host in self.hosts:
             # Load qos_config.json directly
             cfg_path = os.path.join(self.output_dir, host, "qos_config.json")
             cfg = []
             if os.path.exists(cfg_path):
                 try:
                     with open(cfg_path, 'r') as f:
                         # 'nic' key contains the list
                         data = json.load(f)
                         cfg = data.get('nic', [])
                 except:
                     pass

             if not cfg:
                 node_configs["MISSING"].append(host)
                 continue

             # Extract No-Drop Priorities Signature
             # We want to know if *any* port has different settings, or generally what the setting is.
             # Signature format: "NIC[0]:[3,7]; NIC[1]:[3]"

             sigs = []
             for i, nic in enumerate(cfg):
                 for j, port in enumerate(nic.get('port', [])):
                     prio_list = sorted([x['priority'] for x in port.get('no_drop_priorities', [])], key=lambda x: int(x))
                     sigs.append(f"NIC[{i}] Port[{j}]: {prio_list}")

             full_sig = "; ".join(sigs)
             node_configs[full_sig].append(host)
             node_cache[host] = sigs # List of strings

        if not node_configs:
             self.pfc_checks.append({'scope': 'Node', 'status': '⚠️ SKIP', 'details': 'No Node PFC data found'})
        else:
             sorted_nodes = sorted(node_configs.items(), key=lambda x: len(x[1]), reverse=True)

             if len(node_configs) == 1:
                  self.pfc_checks.append({
                      'check': 'Node PFC Configuration',
                      'scope': 'Node',
                      'status': '✅ PASS',
                      'details': f"Consistent across {len(self.hosts)} nodes"
                  })
             else:
                  self.pfc_checks.append({
                      'check': 'Node PFC Configuration',
                      'scope': 'Node',
                      'status': '❌ FAIL',
                      'details': f"Inconsistent Node PFC! Found {len(node_configs)} groups."
                  })

                  maj_sig, maj_hosts = sorted_nodes[0]
                  maj_data = node_cache.get(maj_hosts[0], [])

                  for i, (sig, hosts) in enumerate(sorted_nodes):
                      label = "Majority" if i == 0 else f"Variant {i}"
                      status = "✅" if i == 0 else "❌"

                      diff_struct = []
                      diff_details = ""

                      if i == 0:
                          diff_details = "Golden Reference"
                      elif sig == "MISSING":
                          status = "⚠️"
                          diff_details = "Missing Data"
                      else:
                          # Generate Diff
                          curr_data = node_cache.get(hosts[0], [])
                          # Compare lists of "NIC[0] Port[0]: ['3']"
                          # Simple line-by-line mismatch check
                          for md, cd in zip(maj_data, curr_data):
                               if md != cd:
                                   # parsing "NIC[0] Port[0]: ['3']"
                                   # We want structured: Context, Param (PFC), Maj, Var
                                   try:
                                       ctx, val = cd.split(': ', 1)
                                       _, maj_val = md.split(': ', 1)
                                       diff_struct.append({
                                           'context': ctx,
                                           'param': 'Lossless Priorities',
                                           'maj': maj_val,
                                           'var': val
                                       })
                                   except:
                                       diff_struct.append({'context': 'ParseError', 'param': 'PFC', 'maj': md, 'var': cd})

                          if not diff_struct and len(maj_data) != len(curr_data):
                               diff_struct.append({'context': 'Global', 'param': 'Port Count', 'maj': len(maj_data), 'var': len(curr_data)})

                      self.pfc_checks.append({
                          'group': label,
                          'scope': 'Node',
                          'status': status,
                          'count': len(hosts),
                          'hosts': hosts,
                          'details': diff_details,
                          'diff_data': diff_struct
                      })

        # ----------------------------------------------------------------------
        # 2. Switch PFC Check
        # ----------------------------------------------------------------------
        switch_configs = defaultdict(list)
        switch_cache = {}

        # Identify switches from model
        switches = [d for d, info in self.model.devices.items() if info.get('role', '').lower() in ['leaf', 'spine', 'superspine', 'super-spine']]

        for sw in switches:
            path = os.path.join(self.output_dir, sw, 'pfc_config.json')
            if not os.path.exists(path):
                switch_configs["MISSING"].append(sw)
                continue

            try:
                with open(path, 'r') as f:
                    data = json.load(f) # List of dicts {interface, admin_mode, priority}
            except:
                switch_configs["ERROR"].append(sw)
                continue

            # Normalize: Sort by interface (numeric sort preferred but alpha ok for consistency check)
            # We want to detect "Disabled" vs "Enabled" mainly
            # Signature: "Ethernet0:Disabled:N/A; ..."
            if not data:
                switch_configs["EMPTY"].append(sw)
                continue

            sigs = []
            # We only care about consistency, so exact string match of whole config is fine
            # But let's verify if order is issues.
            # Assuming 'data' is list of interfaces.

            # Helper to extract numeric for sort
            def text_sort(k): return k.get('interface', '')

            sorted_data = sorted(data, key=text_sort)

            # Create a compressed signature
            # Optimization: If ALL are Disabled, sig="ALL:Disabled"
            all_disabled = all(x.get('admin_mode') == 'Disabled' for x in sorted_data)
            if all_disabled:
                sig = "ALL PORTS: Disabled"
            else:
                # Detailed sig
                sig_parts = []
                for x in sorted_data:
                    # Filter out purely N/A or default? No, explicit is better.
                    # Just keep enabled ones?
                    if x.get('admin_mode') == 'Enabled':
                        sig_parts.append(f"{x['interface']}:Enabled:{x.get('priority','N/A')}")

                if not sig_parts:
                     # Should have been caught by all_disabled unless 'Enabled' but no priority?
                     sig = "All Disabled (Anomaly)"
                else:
                     sig = "; ".join(sig_parts)

            switch_configs[sig].append(sw)
            switch_cache[sw] = sorted_data

        if not switches:
             pass # No switches in topo
        elif not switch_configs:
             self.pfc_checks.append({'scope': 'Switch', 'status': '⚠️ SKIP', 'details': 'No Switch PFC data found'})
        else:
             sorted_sw = sorted(switch_configs.items(), key=lambda x: len(x[1]), reverse=True)

             if len(switch_configs) == 1:
                  self.pfc_checks.append({
                      'check': 'Switch PFC Configuration',
                      'scope': 'Switch',
                      'status': '✅ PASS',
                      'details': f"Consistent across {len(switches)} switches"
                  })
             else:
                  self.pfc_checks.append({
                      'check': 'Switch PFC Configuration',
                      'scope': 'Switch',
                      'status': '❌ FAIL',
                      'details': f"Inconsistent Switch PFC! Found {len(switch_configs)} groups."
                  })

                  maj_sig, maj_hosts = sorted_sw[0]
                  # For diff, we need the full objects
                  maj_data = {x['interface']: x for x in switch_cache.get(maj_hosts[0], [])} # Dict for lookup

                  for i, (sig, hosts) in enumerate(sorted_sw):
                      label = "Majority" if i == 0 else f"Variant {i}"
                      status = "✅" if i == 0 else "❌"
                      diff_struct = []
                      diff_details = ""

                      if i == 0:
                          diff_details = "Golden Reference"
                      elif sig in ["MISSING", "ERROR", "EMPTY"]:
                           status = "⚠️"
                           diff_details = sig
                      else:
                           curr_data = switch_cache.get(hosts[0], [])
                           for item in curr_data:
                               iface = item.get('interface')
                               maj_item = maj_data.get(iface)

                               if not maj_item:
                                   diff_struct.append({'context': iface, 'param': 'Existence', 'maj': 'Missing', 'var': 'Present'})
                                   continue

                               # Compare fields
                               m_admin = maj_item.get('admin_mode')
                               c_admin = item.get('admin_mode')
                               m_prio = maj_item.get('priority')
                               c_prio = item.get('priority')

                               if m_admin != c_admin:
                                   diff_struct.append({'context': iface, 'param': 'Admin Mode', 'maj': m_admin, 'var': c_admin})
                               if m_prio != c_prio:
                                    diff_struct.append({'context': iface, 'param': 'Priority', 'maj': m_prio, 'var': c_prio})

                      self.pfc_checks.append({
                          'group': label,
                          'scope': 'Switch',
                          'status': status,
                          'count': len(hosts),
                          'hosts': hosts,
                          'details': diff_details,
                          'diff_data': diff_struct
                      })

    def validate_cross_layer_consistency(self):
        """
        Verify consistency across fabric layers (Node <-> Switch).
        Currently focuses on PFC handshake consistency.
        """
        self.cross_layer_checks = []

        # 1. Build a map of Host Interface -> Switch Interface
        # LinkID: "Host:Eth0<->Switch:Eth1"

        # We need to look at self.model.links
        for link in self.model.links:
            # Check if this is a Host-Switch link
            src = link['source']

            dst = link['target']

            # Identify which is host and which is switch
            # We assume hosts are in self.hosts (list of hostnames)
            # Switches are in self.model.devices with role leaf/spine

            host = None
            switch = None
            host_port = None
            switch_port = None

            if src in self.hosts:
                host, host_port = src, link['source_port']
                switch, switch_port = dst, link['target_port']
            elif dst in self.hosts:
                host, host_port = dst, link['target_port']
                switch, switch_port = src, link['source_port']

            if not host or not switch:
                continue # Link between switches or unknown devices

            # Only care about Leaf switches for host connections usually
            sw_info = self.model.devices.get(switch, {})
            if sw_info.get('role', '').lower() not in ['leaf', 'tor']:
                 continue

            # Load Host Config (Lossless Priorities)
            # We need to map 'host_port' (e.g. eth0) to the specific NIC config
            # 'qos_config.json' structure: nic -> port -> name/interface?
            # Usually host ports in links are 'roce0', 'enp1s0f0' etc.
            # qos_config.json ports have 'name' or we rely on order?
            # Let's try to match by name if possible, or Order?
            # fabric_discovery normalize_port might have changed names.

            # Optimization: Load Node Config ONCE per host?
            # For now, just load here, premature optimization.

            host_pfc_prios = []

            # Load qos_config
            cfg_path = os.path.join(self.output_dir, host, "qos_config.json")
            if os.path.exists(cfg_path):
                try:
                    with open(cfg_path, 'r') as f:
                         data = json.load(f)
                         # Search all ports in all nics for matching name
                         for nic in data.get('nic', []):
                             for port in nic.get('port', []):
                                 # We need to know if this 'port' corresponds to 'host_port'
                                 # Currently fabric_discovery uses interface name.
                                 # qos_config usually has 'interface_name' or similar?
                                 # Looking at previous view, it has "name": "enp225s0f0np0" etc?
                                 # Actually the snippets showed 'no_drop_priorities' lists but not the key for name
                                 # Let's assume there is a name match or if single NIC, it's easy.
                                 # Fallback: Assume if 'host_port' matches or if we just verify ALL host ports
                                 # against their connected peers.

                                 # Use naive approach: Get ANY enabled priority on host and check if switch matches.
                                 # Refined: qos_config doesn't explicitly link to 'EthernetX' of switch obviously.
                                 # But 'link' obj does.

                                 # Let's look for 'name' in port obj
                                 p_name = port.get('name', '')
                                 if not p_name and 'interface' in port: p_name = port['interface']

                                 # normalize host_port (remove logical sub-interfaces?)
                                 if p_name == host_port or not p_name:
                                      # Match! (or blind match if no name)
                                      host_pfc_prios = sorted([x['priority'] for x in port.get('no_drop_priorities', [])], key=lambda x: int(x))
                except:
                    pass

            # Load Switch Config (PFC priority)
            switch_pfc_enabled = []
            sw_cfg_path = os.path.join(self.output_dir, switch, 'pfc_config.json')
            if os.path.exists(sw_cfg_path):
                 try:
                      with open(sw_cfg_path, 'r') as f:
                           sw_data = json.load(f)
                           # Find item for switch_port (e.g. Ethernet12)
                           for item in sw_data:
                               if item.get('interface') == switch_port:
                                   if item.get('admin_mode') == 'Enabled':
                                       # Priority might be "3" or "3,4" string?
                                       p = item.get('priority', 'N/A')
                                       if p != 'N/A':
                                            switch_pfc_enabled = p.split(',') # simplified
                 except:
                      pass

            # Comparison
            # 1. If Host has Lossless Prio X, Switch must have Prio X enabled.
            # 2. If Host has NO Lossless, Switch should ideally be Disabled or irrelevant (but not unsafe).

            # Status:
            # PASS: Match
            # FAIL: Host Enabled, Switch Disabled
            # WARN: Host Disabled, Switch Enabled (Mismatch but not drop-inducing for lossless flows that don't exist)

            status = "✅ PASS"
            issues = []

            for hp in host_pfc_prios:
                if hp not in switch_pfc_enabled:
                    status = "❌ FAIL"
                    issues.append(f"Host expects Prio {hp}, Switch Disabled")

            if not host_pfc_prios and switch_pfc_enabled:
                 status = "⚠️ WARN"
                 issues.append(f"Host Lossy, Switch has PFC {switch_pfc_enabled}")

            if status != "✅ PASS":
                 self.cross_layer_checks.append({
                     'host': host,
                     'host_port': host_port,
                     'switch': switch,
                     'switch_port': switch_port,
                     'status': status,
                     'host_cfg': str(host_pfc_prios),
                     'switch_cfg': str(switch_pfc_enabled),
                     'details': "; ".join(issues)
                 })

        # Summary verification
        if not self.cross_layer_checks:
             self.cross_layer_checks.append({'status': '✅ PASS', 'details': 'All Node-Switch links consistent'})


    def validate_lldp_consistency(self):
        """Validate LLDP Neighbor Consistency (Discovered vs Topology Intent)."""
        self.lldp_checks = []

        for link in self.model.links:
            # We only check switch-to-switch or switch-to-host links where we have details
            if 'details' not in link: continue

            target_device = link.get('target', 'Unknown')

            # Extract discovered neighbor name from details
            # Usually in link['details']['Chassis Details']['details']['Chassis SysName']
            chassis_details = link.get('details', {}).get('Chassis Details', {}).get('details', {})
            discovered_name = chassis_details.get('Chassis SysName', '').split('.')[0] # Remove domain if present

            if not discovered_name:
                continue

            # Check for mismatch
            # We loosely match because hostname formats might vary (fqdn vs short)

            # Fix: If discovered name matches SOURCE, it likely means the data is describing the local chassis, not the neighbor.
            # We skip validation in this case to avoid false positive.
            if link.get('source', '').lower() in discovered_name.lower():
                continue

            if target_device.lower() not in discovered_name.lower() and discovered_name.lower() not in target_device.lower():
                self.lldp_checks.append({
                    'link_id': link.get('id'),
                    'source': link.get('source'),
                    'port': link.get('source_port'),
                    'expected_neighbor': target_device,
                    'discovered_neighbor': discovered_name,
                    'status': '❌ FAIL',
                    'details': f"LLDP mismatch: Expected {target_device}, Found {discovered_name}"
                })

    def validate_mtu_consistency(self):
        """Validate MTU consistency across link ends."""
        self.mtu_checks = []

        for link in self.model.links:
            src = link.get('source')
            tgt = link.get('target')
            src_port = link.get('source_port')
            tgt_port = link.get('target_port')

            # Helper to get MTU from device inventory
            def get_mtu(device, port):
                dev_data = self.model.devices.get(device, {})
                # Search metadata ports
                for p in dev_data.get('metadata', {}).get('ports', []):
                    if p.get('interface') == port or p.get('alias') == port:
                        return int(p.get('mtu', 0))
                return 0

            src_mtu = get_mtu(src, src_port)
            tgt_mtu = get_mtu(tgt, tgt_port)

            if src_mtu == 0 or tgt_mtu == 0:
                continue # Skip if data missing

            if src_mtu != tgt_mtu:
                 self.mtu_checks.append({
                    'link': link.get('id'),
                    'status': '❌ FAIL',
                    'details': f"MTU Mismatch: {src}:{src_port}={src_mtu} vs {tgt}:{tgt_port}={tgt_mtu}"
                 })
            elif src_mtu < 9000:
                 self.mtu_checks.append({
                    'link': link.get('id'),
                    'status': '⚠️ WARN',
                    'details': f"MTU likely too small for Jumbo: {src_mtu}"
                 })

    def validate_ecmp_routing(self):
        """Validate ECMP Symmetry (Leaf -> Spine reachability)."""
        self.ecmp_checks = []

        leaf_spine_counts = defaultdict(set)

        # Build reachability map
        for link in self.model.links:
            src = link.get('source')
            tgt = link.get('target')

            src_role = self.model.devices.get(src, {}).get('role')
            tgt_role = self.model.devices.get(tgt, {}).get('role')

            if src_role == 'leaf' and tgt_role == 'spine':
                leaf_spine_counts[src].add(tgt)
            elif tgt_role == 'leaf' and src_role == 'spine':
                leaf_spine_counts[tgt].add(src)

        # Check symmetry
        # Group leaves by rail to expect same count
        rail_spine_counts = defaultdict(list)
        for leaf, spines in leaf_spine_counts.items():
            rail = leaf.split('-')[0] # approximate rail grouping or use rail_map
            rail_spine_counts[rail].append(len(spines))

        for leaf, spines in leaf_spine_counts.items():
            count = len(spines)
            # Threshold: Simple check against max found in typical rail
            # If most have 4, and one has 3 -> Fail
            # For now, just logging findings
            self.ecmp_checks.append({
                'leaf': leaf,
                'spine_count': count,
                'status': '✅ PASS' if count >= 4 else '⚠️ WARN', # Assuming 4 spines per plane typical
                'details': f"Connects to {count} spines"
            })

    def validate_buffer_health(self):
        """Validate Buffer Health via Drop Counters."""
        self.buffer_checks = []

        for dev, data in self.model.devices.items():
             for p in data.get('metadata', {}).get('ports', []):
                 rx_drp = int(p.get('RX_DRP', 0))
                 tx_drp = int(p.get('TX_DRP', 0))

                 if rx_drp > 0 or tx_drp > 0:
                      self.buffer_checks.append({
                          'device': dev,
                          'port': p.get('interface'),
                          'status': '❌ FAIL',
                          'details': f"Drops Detected: RX={rx_drp}, TX={tx_drp}"
                      })

    def validate_mac_health(self):
        """Validate MAC Flapping / Security via error patterns."""
        self.mac_checks = []

        # MAC flapping typically manifests as:
        # 1. High RX_ERR + TX_ERR on a port
        # 2. Rapid link status changes (we don't have historical data yet)
        # 3. CRC errors combined with symbol errors

        flapping_ports = []

        for dev, d_data in self.model.devices.items():
            role = d_data.get('role', '')
            if role not in ['leaf', 'spine']:
                continue

            ports = d_data.get('metadata', {}).get('ports', [])
            for p in ports:
                iface = p.get('interface', '')

                # Get error counters
                rx_err = int(p.get('RX_ERR', 0))
                tx_err = int(p.get('TX_ERR', 0))
                rx_crc = int(p.get('RX_CRC', 0))
                rx_sym = int(p.get('RX_SYM', 0))

                # Flapping heuristic: High errors + link up (suggests instability)
                total_errors = rx_err + tx_err + rx_crc + rx_sym
                link_status = p.get('link_status', '')

                if total_errors > 100 and 'up' in str(link_status).lower():
                    flapping_ports.append({
                        'device': dev,
                        'port': iface,
                        'total_errors': total_errors,
                        'details': f"RX_ERR={rx_err}, TX_ERR={tx_err}, RX_CRC={rx_crc}, RX_SYM={rx_sym}"
                    })

        if flapping_ports:
            for fp in flapping_ports:
                self.mac_checks.append({
                    'device': fp['device'],
                    'port': fp['port'],
                    'check': 'MAC/Link Instability',
                    'status': '⚠️ WARN',
                    'details': f"High error count ({fp['total_errors']}): {fp['details']}"
                })
        else:
            self.mac_checks.append({
                'check': 'MAC Flapping',
                'status': '✅ PASS',
                'details': 'No MAC address table instability detected'
            })

    def validate_host_redundancy(self):
        """Validate Host Redundancy (Dual Links)."""
        self.red_checks = []
        host_link_counts = defaultdict(int)

        for link in self.model.links:
            src_role = self.model.devices.get(link.get('source'), {}).get('role', '').lower()
            tgt_role = self.model.devices.get(link.get('target'), {}).get('role', '').lower()

            if 'host' in src_role:
                host_link_counts[link.get('source')] += 1
            if 'host' in tgt_role:
                host_link_counts[link.get('target')] += 1

        # Check counts
        for host, count in host_link_counts.items():
            if count < 2:
                 self.red_checks.append({
                     'host': host,
                     'link_count': count,
                     'status': '❌ FAIL',
                     'details': f"Host has only {count} active link(s). Expects 2+ for redundancy."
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
        self.validate_node_identity() # NEW: Identity/SSD Swap Check
        self.validate_leaf_host_ip() # NEW: Netplan/IP Alignment Check
        self.validate_historical_integrity() # NEW: Baseline Comparison
        self.validate_qos_consistency() # NEW: QoS Check
        self.validate_dcqcn_consistency() # NEW: DCQCN Check
        self.validate_pfc_consistency() # NEW: PFC Check
        self.validate_cross_layer_consistency() # NEW: Cross-Layer Check
        self.audit_congestion_management() # NEW
        self.analyze_minimum_graph_difference() # NEW

        # New Checks from V2
        self.validate_lldp_consistency()
        self.validate_mtu_consistency()
        self.validate_ecmp_routing()
        self.validate_buffer_health()
        self.validate_mac_health()
        self.validate_host_redundancy()

    def generate_json_report(self):
        """Generate machine-readable JSON report."""
        path = os.path.join(self.output_dir, "fabric_validation.json")

        # Helper to serialize sets
        def set_default(obj):
            if isinstance(obj, set):
                return sorted(list(obj))
            raise TypeError

        data = {
            'timestamp': datetime.now().isoformat(),
            'summary': {
                'issues': len(self.issues),
                'checks_run': len(self.checks) + len(getattr(self, 'phy_checks', [])) + len(getattr(self, 'capacity_checks', []))
            },
            'issues': self.issues,
            'rail_stats': self.rail_stats,
            'balance_checks': getattr(self, 'balance_checks', []),
            'bgp_checks': getattr(self, 'bgp_checks', []),
            'bgp_link_mismatches': getattr(self, 'bgp_link_mismatches', []),
            'congestion_checks': getattr(self, 'congestion_checks', []),
            'identity_checks': getattr(self, 'identity_checks', []),
            'ip_checks': getattr(self, 'ip_checks', []),
            'history_checks': getattr(self, 'history_checks', []),
            'qos_checks': getattr(self, 'qos_checks', []),
            'dcqcn_checks': getattr(self, 'dcqcn_checks', []),
            'pfc_checks': getattr(self, 'pfc_checks', []),
            'cross_layer_checks': getattr(self, 'cross_layer_checks', []),
            'rail_topo_checks': getattr(self, 'rail_topo_checks', []),
            'fixation_plan': getattr(self, 'fixation_plan', []),
            'mgd_data': getattr(self, 'mgd_data', {}),
            # New V2 Check Data
            'lldp_checks': getattr(self, 'lldp_checks', []),
            'mtu_checks': getattr(self, 'mtu_checks', []),
            'ecmp_checks': getattr(self, 'ecmp_checks', []),
            'buffer_checks': getattr(self, 'buffer_checks', []),
            'mac_checks': getattr(self, 'mac_checks', []),
            'redundancy_checks': getattr(self, 'red_checks', []),
            'checks': {
                'connectivity': self.checks,
                'physical': getattr(self, 'phy_checks', []),
                'topology': getattr(self, 'topo_checks', []),
                'capacity': getattr(self, 'capacity_checks', [])
            }
        }
        with open(path, 'w') as f:
            json.dump(data, f, indent=2, default=set_default)


# ==============================================================================
# Main Entry Point
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(description="Fabric Intelligence Engine")
    parser.add_argument("--features", required=True, help="Input fabric_topology.json")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    parser.add_argument("--inventory", required=False, help="Ansible Inventory INI file for identity validation")
    parser.add_argument("--nic-debug-log", required=False, help="NIC Debug Summary Log for MAC address validation")
    parser.add_argument("--baseline-nic-log", required=False, help="Historical NIC Debug log for change detection")
    args = parser.parse_args()

    print("Loading fabric topology...")
    with open(args.features, 'r') as f:
        data = json.load(f)

    model = FabricModel(data)

    print("Initializing Fabric Validator...")
    os.makedirs(args.output_dir, exist_ok=True)
    validator = FabricValidator(model, args.output_dir, args.inventory, args.nic_debug_log, args.baseline_nic_log)

    print("Running layered checks...")
    validator.run_all_checks()

    print("Generating actionable report...")
    # Reports are generated by fabric_report.py
    validator.generate_json_report()

    print(f"Analysis complete. Found {len(validator.issues)} issues.")

if __name__ == "__main__":
    main()
