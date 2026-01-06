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
    """
    def __init__(self):
        # Expected port ranges
        self.l1_spine_ports = {f"Ethernet{i}" for i in range(0, 32, 4)}  # Ports 0-28
        self.l2_spine_ports = {f"Ethernet{i}" for i in range(56, 96, 4)} # Ports 56-92
        self.spine_ssp_ports = {f"Ethernet{i}" for i in range(32, 72, 4)} # Ports 32-68

        # Expected Counts
        self.exp_leaf_spine_links_l1 = 8
        self.exp_leaf_spine_links_l2 = 10
        self.exp_spine_ssp_links = 18
        self.exp_hosts_per_leaf = 4

        # Port Policies
        self.policy_speed_spine = '400G'
        self.policy_speed_leaf_uplink = '400G'
        self.policy_fec_standard = 'rs'

        # Error Thresholds
        self.threshold_symbol_errors = 0
        self.threshold_crc_errors = 0
        self.threshold_flaps = 5

# ==============================================================================
# 2. Fabric Validator Engine
# ==============================================================================

class FabricValidator:
    def __init__(self, model, output_dir):
        self.model = model
        self.spec = FabricDesignSpec()
        self.output_dir = output_dir
        self.issues = []
        self.checks = []
        self.rail_stats = defaultdict(lambda: {'exp':0, 'act':0, 'ls_status': True, 'ss_status': True, 'lh_status': True})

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

    def extract_port_status(self, device, port):
        """Extract detailed port metrics including errors."""
        dev_data = self.model.devices.get(device, {})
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
                expected_ports = self.spec.l1_spine_ports if is_l1 else self.spec.l2_spine_ports
                expected_count = len(expected_ports)
                leaf_type = "L1" if is_l1 else "L2"

                for spine in spines:
                    actual_ports = self.actual_ports_map[(spine, leaf)]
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
                        details_list.append(f"Missing Spine ports: {sorted(list(missing), key=extract_port_number)}")
                        for port in missing:
                            self.create_link_gap_record(
                                spine, port, leaf,
                                lambda: self.find_expected_leaf_port(leaf, spine, is_l1),
                                r_name, 'Leaf-Spine', expected_count,
                                {'expected_ports_desc': f"{len(expected_ports)} ports"}
                            )

                    if unexpected:
                        status = "⚠️ WARN" if status == "✅ PASS" else "❌ FAIL"
                        details_list.append(f"Unexpected: {list(unexpected)}")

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
                status = "✅ Balanced" if count == 4 else "⚠️ Imbalanced"
                if count != 4: self.rail_stats[r_name]['lh_status'] = False
                self.balance_checks.append({
                    'leaf': leaf,
                    'exp': 4,
                    'act': count,
                    'status': status,
                    'rail': r_name
                })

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

            # 4. Error Counter Validation
            sym_s = int(info_s.get('rx_sym', 0))
            sym_d = int(info_d.get('rx_sym', 0))
            crc_s = int(info_s.get('rx_crc', 0))
            crc_d = int(info_d.get('rx_crc', 0))

            if sym_s > self.spec.threshold_symbol_errors:
                issues.append(f"Symbol Errors on {s} ({sym_s})")
            if sym_d > self.spec.threshold_symbol_errors:
                 issues.append(f"Symbol Errors on {d} ({sym_d})")

            if crc_s > self.spec.threshold_crc_errors:
                issues.append(f"CRC Errors on {s} ({crc_s})")
            if crc_d > self.spec.threshold_crc_errors:
                issues.append(f"CRC Errors on {d} ({crc_d})")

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

            status = "✅ 1:1"
            if ratio > 1.0: status = f"⚠️ {ratio:.1f}:1 (Oversubscribed)"
            elif ratio < 1.0 and ratio > 0: status = f"ℹ️ {ratio:.1f}:1 (Undersubscribed)"
            elif ratio == 0: status = "❌ No Uplink"

            self.capacity_checks.append({
                'tier': 'Leaf',
                'device': leaf,
                'uplink': f"{uplink_bw}G",
                'downlink': f"{downlink_bw}G",
                'ratio': f"{ratio:.2f}:1",
                'status': status
            })

    def run_all_checks(self):
        """Execute all validation modules."""
        self.validate_leaf_spine()
        self.validate_spine_superspine()
        self.validate_host_balance()
        self.validate_physical_layer()
        self.validate_topology_consistency()
        self.validate_redundancy()
        self.validate_capacity()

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
                'redundancy': getattr(self, 'red_checks', []),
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
        content += "## 1. Executive Summary\n\n"

        total_exp = sum(st['exp'] for st in self.rail_stats.values())
        total_act = sum(st['act'] for st in self.rail_stats.values())
        efficiency = (total_act / total_exp * 100) if total_exp > 0 else 0

        content += f"**Fabric Efficiency**: {efficiency:.1f}% ({total_act}/{total_exp} leaf-spine links active)\n\n"

        content += "| Rail | Leaf-Spine Status | Spine-SS Status | Host Balance | Links (Act/Exp) |\n"
        content += "|---|---|---|---|---|\n"

        for r in sorted(self.rails.keys()):
            st = self.rail_stats[r]
            ls_icon = "✅" if st['ls_status'] else "❌"
            ss_icon = "✅" if st['ss_status'] else "⚠️"
            lh_icon = "✅" if st['lh_status'] else "⚠️"
            content += f"| {r} | {ls_icon} | {ss_icon} | {lh_icon} | {st['act']} / {st['exp']} |\n"

        # ==============================================================================
        # Section 2: Configuration & Health Issues
        # ==============================================================================
        # ==============================================================================
        # Section 2: Configuration & Health Issues
        # ==============================================================================
        all_raw_issues = self.model.summary.get('issues', [])

        # Split issues into Swaps and General
        swap_issues = [i for i in all_raw_issues if "Cable Swap" in i]
        config_issues = [i for i in all_raw_issues if ("Mismatch" in i or "Inconsistent" in i) and "Cable Swap" not in i]

        if config_issues:
            content += "\n---\n\n"
            content += "## 2. Configuration & Health Issues\n\n"
            content += "| Issue | Device | Description | Severity |\n"
            content += "|---|---|---|---|\n"

            # Regex to parse generic configuration issues formatted in fabric_discovery.py
            # Ex: "⚠️ RDMA/IP Mismatch: Host <device>:<iface>: <desc>"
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
                     # Fallback for unformatted issues
                     content += f"| General Issue | - | {issue} | {severity} |\n"

        # ==============================================================================
        # Section 2b: Cable Swap Analysis (Summarized)
        # ==============================================================================
        if swap_issues:
            content += "\n---\n\n"
            content += "## 3. Cable Swap Analysis\n\n"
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

            # Regex to parse the structured error message from fabric_discovery.py
            # Msg: "❌ Cable Swap Detected: Host <host> intf <iface> (<rdma>) connected to <curr> (Wrong X) -> Recommendation: Swap cable from <curr> to <rec>"
            pattern = re.compile(r"Host\s+(?P<host>\S+)\s+intf\s+(?P<iface>\S+)\s+\((?P<rdma>[^)]+)\)\s+connected\s+to\s+(?P<current>\S+).*?Recommendation:\s+Swap cable from\s+\S+\s+to\s+(?P<rec>\S+)")

            parsed_swaps = []
            for issue in swap_issues:
                 match = pattern.search(issue)
                 if match:
                     parsed_swaps.append(match.groupdict())
                 else:
                     parsed_swaps.append({'host': 'Unknown', 'iface': '?', 'rdma': '?', 'current': '?', 'rec': issue})

            # Sort by Host then Interface
            parsed_swaps.sort(key=itemgetter('host', 'iface'))

            for s in parsed_swaps:
                content += f"| {s.get('host')}:{s.get('iface')} | {s.get('rdma')} | {s.get('current')} | {s.get('rec')} |\n"


        # ==============================================================================
        # Section 2: Detailed Analysis of Missing Links
        # ==============================================================================
        if self.issues:
            content += "\n---\n\n"
            content += "## 4. Detailed Analysis of Missing Links\n\n"
            content += f"**Total Missing Links**: {len(self.issues)}\n\n"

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

        # ==============================================================================
        # Section 3: Rail Balance Analysis
        # ==============================================================================
        imbalanced_leaves = [b for b in getattr(self, 'balance_checks', []) if "Imbalanced" in b['status']]
        if imbalanced_leaves:
            content += "## 5. Rail Balance Imbalance Analysis\n\n"
            content += "**Issue**: Host distribution is uneven across leaf switches.\n\n"
            content += "| Leaf | Expected Hosts | Actual Hosts | Status |\n"
            content += "|---|---|---|---|\n"
            for b in sorted(imbalanced_leaves, key=itemgetter('leaf')):
                content += f"| {b['leaf']} | {b['exp']} | **{b['act']}** | {b['status']} |\n"
            content += "\n"

        # ==============================================================================
        # Section 4: Physical Layer Validation
        # ==============================================================================
        if hasattr(self, 'phy_checks') and self.phy_checks:
            content += "\n## 6. Physical Layer Validation\n\n"
            content += "| Link | Status | Issues |\n"
            content += "|---|---|---|\n"
            for check in self.phy_checks:
                content += f"| {check['link']} | {check['status']} | {check['issues']} |\n"

        # ==============================================================================
        # Section 5: Host Redundancy & Bonding
        # ==============================================================================
        if hasattr(self, 'red_checks') and self.red_checks:
            content += "\n## 7. Host Redundancy & Bonding\n\n"
            content += "| Host | Status | Details |\n"
            content += "|---|---|---|\n"
            for check in self.red_checks:
                 content += f"| {check['device']} | {check['status']} | {check['details']} |\n"

        # ==============================================================================
        # Section 6: Capacity & Oversubscription
        # ==============================================================================
        if hasattr(self, 'capacity_checks') and self.capacity_checks:
            content += "\n## 7. Capacity & Oversubscription\n\n"
            content += "| Tier | Device | Uplink BW | Downlink BW | Ratio | Status |\n"
            content += "|---|---|---|---|---|---|\n"
            for check in self.capacity_checks:
                 content += f"| {check['tier']} | {check['device']} | {check['uplink']} | {check['downlink']} | {check['ratio']} | {check['status']} |\n"

        # ==============================================================================
        # Section 8: Topology Validation Table
        # ==============================================================================
        content += "\n## 8. Topology Validation: Expected vs Actual\n\n"
        content += "| Check ID | Connection | Expected | Actual | Status | Details |\n"
        content += "|---|---|---|---|---|---|\n"
        for c in self.checks:
            content += f"| {c['id']} | {c['conn']} | {c['exp']} | {c['act']} | {c['status']} | {c['details']} |\n"

        # ==============================================================================
        # Section 9: Prioritized Action Checklist
        # ==============================================================================
        content += "\n---\n\n"
        content += "## 9. Prioritized Action Checklist\n\n"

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

        # Redundancy
        if hasattr(self, 'red_checks'):
            for check in self.red_checks:
                if 'FAIL' in check['status']:
                    action_items.append({'priority': 'HIGH', 'category': 'Redundancy', 'device': check['device'], 'action': f"Configure bonding on {check['device']}"})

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
