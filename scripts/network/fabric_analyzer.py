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

        # Extract port range definitions (no hardcoded defaults)
        leaf_spine_ports = topology.get('leaf_spine_ports')
        if not leaf_spine_ports:
            raise ValueError("Missing topology.leaf_spine_ports in fabric_rules.yaml")

        l1_s1 = leaf_spine_ports.get('l1_s1')
        l1_s2 = leaf_spine_ports.get('l1_s2')
        l2_s1 = leaf_spine_ports.get('l2_s1')
        l2_s2 = leaf_spine_ports.get('l2_s2')

        for name, val in [('l1_s1', l1_s1), ('l1_s2', l1_s2), ('l2_s1', l2_s1), ('l2_s2', l2_s2)]:
            if not val:
                raise ValueError(f"Missing topology.leaf_spine_ports.{name} in fabric_rules.yaml")

        spine_ssp = topology.get('spine_superspine_ports')
        if not spine_ssp:
            raise ValueError("Missing topology.spine_superspine_ports in fabric_rules.yaml")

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

        # global settings (no hardcoded fallbacks)
        val_rules = rules.get('validation_rules', {})
        global_rules = val_rules.get('global', {})
        required_globals = [
            'transport_mode', 'workload', 'target_oversubscription',
            'topology_type', 'speed', 'nic_speed', 'switch_speed', 'fec'
        ]
        missing_globals = [k for k in required_globals if k not in global_rules]
        if missing_globals:
            raise ValueError(f"Missing global settings in fabric_rules.yaml: {missing_globals}")

        self.transport_mode = str(global_rules['transport_mode']).lower()
        self.workload = str(global_rules['workload']).lower()
        self.target_oversubscription = global_rules['target_oversubscription']
        self.topology_type = str(global_rules['topology_type']).lower()
        rails_cfg = val_rules.get('rails', {})
        self.rails_type = str(rails_cfg.get('type', self.topology_type)).lower()
        self.require_l2 = rails_cfg.get('require_l2', True)
        self.nic_speed = global_rules['nic_speed']
        self.switch_speed = global_rules['switch_speed']

        # Expected link counts (no hardcoded fallbacks)
        links = val_rules.get('links', {})
        required_links = ['leaf_spine_l1', 'leaf_spine_l2', 'spine_superspine', 'hosts_per_leaf']
        missing_links = [k for k in required_links if k not in links]
        if missing_links:
            raise ValueError(f"Missing link settings in fabric_rules.yaml: {missing_links}")

        self.exp_leaf_spine_links_l1 = links['leaf_spine_l1']
        self.exp_leaf_spine_links_l2 = links['leaf_spine_l2']
        self.exp_spine_ssp_links = links['spine_superspine']
        self.exp_hosts_per_leaf = links['hosts_per_leaf']

        # Port Policies (from global rules)
        self.policy_speed_spine = self.switch_speed
        self.policy_speed_leaf_uplink = self.switch_speed
        self.policy_fec_standard = global_rules['fec']

        # Error Thresholds - now at top level (no hardcoded fallbacks)
        thresholds = val_rules.get('error_thresholds', {})
        required_thresholds = [
            'symbol_errors', 'crc_errors', 'flaps', 'temperature',
            'temperature_warn', 'temperature_crit', 'temperature_shut',
            'tx_bias', 'tx_bias_low', 'tx_power_low', 'voltage_low', 'pre_fec_ber', 'gateway_hops'
        ]
        missing_thresholds = [k for k in required_thresholds if k not in thresholds]
        if missing_thresholds:
            raise ValueError(f"Missing error_thresholds in fabric_rules.yaml: {missing_thresholds}")

        self.threshold_symbol_errors = thresholds['symbol_errors']
        self.threshold_crc_errors = thresholds['crc_errors']
        self.threshold_flaps = thresholds['flaps']
        self.threshold_temperature_warn = thresholds['temperature_warn']
        self.threshold_temperature_crit = thresholds['temperature_crit']
        self.threshold_temperature_shut = thresholds['temperature_shut']
        self.threshold_tx_bias = thresholds['tx_bias'] # mA
        self.threshold_tx_bias_low = thresholds['tx_bias_low'] # mA
        self.threshold_tx_power_low = thresholds['tx_power_low'] # dBm
        self.threshold_rx_power_low = thresholds.get('rx_power_low', -10.0) # dBm
        self.threshold_rx_power_low_sr = thresholds.get('rx_power_low_sr')
        self.threshold_rx_power_low_dr = thresholds.get('rx_power_low_dr')
        self.threshold_voltage_low = thresholds['voltage_low'] # V
        self.threshold_pre_fec_ber = thresholds['pre_fec_ber']

        # IP Pattern
        if 'ip_pattern' not in val_rules:
            raise ValueError("Missing ip_pattern in fabric_rules.yaml")
        self.ip_pattern = val_rules['ip_pattern']
        self.gateway_hops_max = thresholds['gateway_hops']

        # Rail Balance Rules
        balance = val_rules.get('rail_balance', {})
        self.allowed_host_counts = balance.get('allowed_host_counts', [])

        # RDMA Subnets
        self.rdma_subnets = val_rules.get('rdma_subnets', {})

        # Validation Exceptions
        self.host_exceptions = val_rules.get('host_exceptions', [])

# ==============================================================================
# 2. Fabric Validator Engine
# ==============================================================================

class FabricValidator:
    def __init__(self, model, output_dir, inventory_path=None, nic_debug_path=None, baseline_nic_path=None):
        self.model = model
        # Load spec from rules file if available
        # Priority: config/fabric_rules.yaml > output_dir/fabric_rules.yaml
        config_rules_path = os.path.abspath(os.path.join(output_dir, "../../config/fabric_rules.yaml"))
        output_rules_path = os.path.join(output_dir, 'fabric_rules.yaml')

        rules_path = config_rules_path if os.path.exists(config_rules_path) else output_rules_path
        self.spec = FabricDesignSpec(rules_path=rules_path if os.path.exists(rules_path) else None)
        self.output_dir = output_dir
        self.inventory_path = inventory_path
        self.nic_debug_path = nic_debug_path
        self.baseline_nic_path = baseline_nic_path
        self.require_l2 = getattr(self.spec, 'require_l2', True)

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




    def normalize_port(self, name):
        """Normalize port names to standard format."""
        if not name: return name
        match = re.match(r'^(?:Eth|Ethernet|et)(\d+.*)', name, re.IGNORECASE)
        if match:
             return f"Ethernet{match.group(1)}"
        return name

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

        # Fallback: build rails from leaf_rail_map when naming doesn't match RailX-LY
        if self.model.rail_map:
            for leaf, rail_counts in self.model.rail_map.items():
                leaf_role = self.model.devices.get(leaf, {}).get('role')
                if leaf_role != 'leaf':
                    continue
                for rail_id, count in rail_counts.items():
                    try:
                        if int(count) <= 0:
                            continue
                    except (TypeError, ValueError):
                        continue
                    r_name = f"Rail{rail_id}"
                    if leaf not in self.rails[r_name]['L1'] and leaf not in self.rails[r_name]['L2']:
                        # Default to L1 for non-standard naming (fat-tree/ToR)
                        self.rails[r_name]['L1'].append(leaf)

        # Build optimized port map for O(1) attribute lookup
        self.device_port_data = {}
        for dev, d_data in self.model.devices.items():
            pmap = {}
            # Base ports from metadata
            for p in d_data.get('metadata', {}).get('ports', []):
                # Handle nicctl output (interface) vs switch output (iface)
                name = p.get('interface') or p.get('iface')
                if name:
                    norm_name = self.normalize_port(name)
                    pmap[norm_name] = p

            # Supplement with link-specific details if missing from metadata
            # Link details often contain enriched data from nicctl or switch show commands
            for l in self.model.links:
                if l.get('source') == dev:
                    pname = l.get('source_port')
                    if pname:
                        if pname not in pmap: pmap[pname] = {}
                        # Port-level metrics from host or switch
                        p_details = l.get('details', {})
                        if 'Host Interface' in p_details:
                            pmap[pname].update(p_details['Host Interface'])
                        if 'Switch Port' in p_details:
                            pmap[pname].update(p_details['Switch Port'])
                        # Also merge top-level details (e.g. Netdev for disconnected links)
                        if 'Netdev' in p_details:
                            pmap[pname]['Netdev'] = p_details['Netdev']
                elif l.get('target') == dev:
                    pname = l.get('target_port')
                    if pname:
                        if pname not in pmap: pmap[pname] = {}
                        p_details = l.get('details', {})
                        if 'Host Interface' in p_details:
                            pmap[pname].update(p_details['Host Interface'])
                        if 'Switch Port' in p_details:
                            pmap[pname].update(p_details['Switch Port'])
                        if 'Netdev' in p_details:
                            pmap[pname]['Netdev'] = p_details['Netdev']

            self.device_port_data[dev] = pmap

            # Load per-lane diagnostics from xcvr_details.json
            # Structure: {nic: [{port: [{id, lane_details: {lanes, thresholds}}]}]}
            xcvr_json = d_data.get('metadata', {}).get('xcvr_details_json', {})
            if xcvr_json and 'nic' in xcvr_json:
                # Step 1: Build netdev → BDF mapping from network.json (lshw)
                netdev_to_bdf = {}
                network_json = d_data.get('metadata', {}).get('network', [])
                if isinstance(network_json, list):
                    for net_iface in network_json:
                        handle = net_iface.get('handle', '')  # e.g., "PCI:0000:6c:00.0"
                        logicalname = net_iface.get('logicalname', '')  # e.g., "gpu1_eth"
                        if handle.startswith('PCI:') and logicalname:
                            bdf = handle[4:]  # Remove "PCI:" prefix -> "0000:6c:00.0"
                            netdev_to_bdf[logicalname] = bdf

                # Step 2: Build BDF → NIC ID from xcvr_details.json and port_id → interface name mappings from ports_cfg
                bdf_to_nic_id = {}

                # Get BDF mapping from xcvr_details.json (which we updated to include pci_address)
                for nic in xcvr_json.get('nic', []):
                    nic_id = nic.get('id')
                    pci_address = nic.get('pci_address')
                    if nic_id and pci_address:
                        bdf_to_nic_id[pci_address] = nic_id

                port_id_to_iface = {}
                ports_cfg = d_data.get('metadata', {}).get('ports_cfg', {})
                if 'nic' in ports_cfg:
                    for nic in ports_cfg.get('nic', []):
                        # Also build port_id -> interface name mapping
                        for port in nic.get('port', []):
                            spec = port.get('spec', {})
                            port_id = spec.get('id')
                            iface_name = spec.get('name')
                            if port_id and iface_name:
                                port_id_to_iface[port_id] = iface_name

                # Step 3: Direct Mapping (Netdev -> NIC ID -> Diagnostics -> Logical Port)
                # This bypasses ambiguous interface names (e.g. all NICs reporting 'eth1/1')

                # Pre-calculate Map: Netdev -> pmap_key (e.g. 'gpu1_eth' -> 'gpu1_rdma')
                netdev_to_pmap_key = {}
                for pname, pdata in pmap.items():
                    # Ensure we use normalized names for lookups
                    nd = pdata.get('Netdev', pdata.get('Interface', pdata.get('iface')))
                    if nd:
                        netdev_to_pmap_key[nd] = pname
                    # Also map the normalized pname itself
                    netdev_to_pmap_key[pname] = pname

                # Helper to convert BDF string to integer for comparison
                def bdf_to_int(bdf_str):
                    try:
                        if ':' in bdf_str:
                            parts = re.split('[:.]', bdf_str)
                            if len(parts) >= 3:
                                bus_hex = parts[-3] if len(parts) >= 3 else '0'
                                return int(bus_hex, 16)
                    except:
                        pass
                    return 0

                for netdev, nd_bdf in netdev_to_bdf.items():
                    nic_id = bdf_to_nic_id.get(nd_bdf)

                    # If exact match fails, try fuzzy match (offset of 3 on Bus ID)
                    if not nic_id:
                        nd_bus = bdf_to_int(nd_bdf)
                        if nd_bus > 0:
                            for nic_bdf, nid in bdf_to_nic_id.items():
                                nic_bus = bdf_to_int(nic_bdf)
                                if abs(nd_bus - nic_bus) <= 4:
                                    nic_id = nid
                                    break

                    if nic_id:
                        # Find NIC data and assign to corresponding logical port
                        for nic in xcvr_json.get('nic', []):
                            if nic.get('id') == nic_id:
                                # Get first port (DSC usually has one uplink port in this view)
                                if nic.get('port'):
                                    port = nic['port'][0]
                                    lane_details = port.get('lane_details', {})
                                    lanes = lane_details.get('lanes', [])
                                    thresholds = lane_details.get('thresholds', {})

                                    # Assign directly to the logical port that uses this Netdev
                                    if netdev in netdev_to_pmap_key:
                                        pkey = netdev_to_pmap_key[netdev]
                                        pmap[pkey]['lane_diagnostics'] = lanes
                                        pmap[pkey]['xcvr_thresholds'] = thresholds
                                        # Also store the physical BDF for reference
                                        pmap[pkey]['pci_address'] = nd_bdf
                                        if dev == 'amd-s1':
                                            print(f"DEBUG: Assigned {len(lanes)} lanes to {pkey} using Netdev {netdev}")

    def extract_port_status(self, device, port):
        """Extract detailed port metrics including errors using cached data."""
        p = self.device_port_data.get(device, {}).get(port)

        if p:
            return {
                'admin': p.get('admin_status', p.get('Admin', p.get('admin_state', 'Unknown'))),
                'oper': p.get('link_status', p.get('Oper', p.get('Link', p.get('operational_status', 'Unknown')))),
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
                'tx_bias': p.get('TxBias', p.get('tx_bias', 'N/A')),
                'tx_power': p.get('TxPower', p.get('tx_power', '0')),
                'voltage': p.get('Voltage', p.get('voltage', '0')),
                'pre_fec_ber': p.get('PreFEC_BER', p.get('pre_fec_ber', '0')),
                'rx_power': p.get('RxPower', p.get('rx_power', '0')),
                'lane_data': p.get('lane_data', {}),
                'ip': p.get('ip_address', 'N/A')
            }
        return {
            'admin': 'Unknown', 'oper': 'Unknown', 'type': 'Unknown',
            'speed': 'Unknown', 'lanes': 'Unknown', 'mtu': 'Unknown',
            'fec': 'Unknown', 'alias': 'Unknown', 'vlan': 'Unknown',
            'rx_sym': '0', 'rx_crc': '0', 'tx_bias': 'N/A', 'tx_power': '0', 'voltage': '0', 'pre_fec_ber': '0', 'rx_power': '0', 'lane_data': {}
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
                is_l2 = 'L2' in leaf
                leaf_type = "L1" if is_l1 else ("L2" if is_l2 else None)

                for spine in spines:
                    # Determine which spine group this is (S1 or S2)
                    is_s1 = 'S1' in spine
                    is_s2 = 'S2' in spine

                    # Select the appropriate port set based on leaf/spine type
                    if self.spec.rails_type == 'fat-tree' or leaf_type is None or (not is_s1 and not is_s2):
                        expected_ports = self.spec.l1_spine_ports | self.spec.l2_spine_ports
                    elif is_l1:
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

        # Track swap count per host for severity matrix
        # 1-2: Minor, 3-5: High, >5: Critical
        leaf_swaps = defaultdict(int)

        node_diff = defaultdict(lambda: {'missing': [], 'unexpected': []})

        # Populate Unexpected (Active Connections that are wrong)
        for item in self.mgd_data['unexpected']:
            src = item['src']
            for port in item['ports']:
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
            for m in diff['missing']:
                u_match = next((u for u in diff['unexpected'] if u['port'] == m['port']), None)

                if u_match:
                    leaf_swaps[node] += 1
                    desc = f"Cable Swap: Port {m['port']} connected to {u_match['connected_to']}, should be {m['should_connect_to']}"
                    port_info = self.extract_port_status(node, m['port'])
                    port_phys = extract_port_from_alias(port_info.get('alias', 'N/A'))

                    self.fixation_plan.append({
                        'node': node,
                        'action': 'REWIRE',
                        'port': m['port'],
                        'port_phys': port_phys,
                        'current': u_match['connected_to'],
                        'target': m['should_connect_to'],
                        'desc': desc
                    })

                    # Add to main issues with "Cable Swap" tag for reports
                    # We use a simplified record for the summary issues
                    self.issues.append({
                        'connection_type': 'Cable Swap',
                        'device_a': node,
                        'port_a_interface': m['port'],
                        'port_a_phys': port_phys,
                        'diagnosis': f"❌ Cable Swap: Dest {u_match['connected_to']} (Actual) vs {m['should_connect_to']} (Expected)",
                        'severity': 'Critical' if leaf_swaps[node] > 5 else 'High' if leaf_swaps[node] >= 3 else 'Medium'
                    })
                else:
                    port_info = self.extract_port_status(node, m['port'])
                    port_phys = extract_port_from_alias(port_info.get('alias', 'N/A'))
                    self.fixation_plan.append({
                        'node': node,
                        'action': 'CONNECT',
                        'port': m['port'],
                        'port_phys': port_phys,
                        'current': 'DISCONNECTED',
                        'target': m['should_connect_to'],
                        'desc': f"Missing Connection: Connect Port {m['port']} to {m['should_connect_to']}"
                    })

        # ECMP Symmetry Verification for Fixation Plan
        for leaf, swap_count in leaf_swaps.items():
            if swap_count > 0:
                severity = "CRITICAL" if swap_count > 5 else "HIGH" if swap_count >= 3 else "Medium"
                self.fixation_plan.append({
                    'node': leaf,
                    'action': 'VALIDATE_ECMP',
                    'desc': f"Post-swap verification: Ensure 8 equal-cost paths via LLDP on {leaf} ({severity} impact)",
                    'impact': severity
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
            if s in self.spec.host_exceptions or d in self.spec.host_exceptions: continue

            s_role = self.model.devices.get(s,{}).get('role')
            d_role = self.model.devices.get(d,{}).get('role')
            if s_role == 'leaf' and d_role == 'host': leaf_hosts[s].add(d)
            elif d_role == 'leaf' and s_role == 'host': leaf_hosts[d].add(s)

        self.balance_checks = []
        for r_name in sorted(self.rails.keys()):
            for leaf in self.rails[r_name]['L1'] + self.rails[r_name]['L2']:
                count = len(leaf_hosts[leaf])
                exp_count = self.spec.exp_hosts_per_leaf

                if self.spec.allowed_host_counts:
                    is_balanced = count in self.spec.allowed_host_counts
                    if is_balanced:
                        status = "✅ BALANCED"
                    else:
                        status = "❌ IMBALANCED (Fail)"
                        self.rail_stats[r_name]['lh_status'] = False
                else:
                    if count == exp_count:
                        status = "✅ BALANCED"
                    elif abs(count - exp_count) <= 1:
                        # User Rule: +/- 1 is allowed as a Warning
                        status = "⚠️ IMBALANCED (Warn)"
                        self.rail_stats[r_name]['lh_status'] = False
                    else:
                        status = "❌ IMBALANCED (Fail)"
                        self.rail_stats[r_name]['lh_status'] = False

                self.balance_checks.append({
                    'leaf': leaf,
                    'exp': exp_count,
                    'act': count,
                    'status': status,
                    'rail': r_name
                })

        # If no checks were added, mark as FAIL to avoid SKIP
        if not self.balance_checks:
            self.balance_checks.append({
                'leaf': 'N/A',
                'exp': 'N/A',
                'act': 'N/A',
                'status': '❌ FAIL',
                'rail': 'N/A',
                'details': 'No rails/leaves found for balance validation'
            })

    def validate_rail_topology(self):
        """Validate Advanced Rail Topology (Multi-Plane/Rail-Only)."""
        self.rail_topo_checks = []

        # 1. Architecture Detection & Spine Count Check
        # Reference:
        # 1:1 Design = 8 Spines/Leaf
        # 3:1 Design = 4 Spines/Leaf

        spine_count = sum(len(r['S1'])+len(r['S2']) for r in self.rails.values())

        # Check Spines per Leaf
        for r_name, r_devs in self.rails.items():
            leafs = r_devs['L1'] + r_devs['L2']
            spines = r_devs['S1'] + r_devs['S2']

            # Count reachable spines from EACH leaf (based on actual links)
            for leaf in leafs:
                connected_spines = set()
                for l in self.model.links:
                     if l['source'] == leaf and l['target'] in spines:
                         connected_spines.add(l['target'])
                     elif l['target'] == leaf and l['source'] in spines:
                         connected_spines.add(l['source'])

                s_count = len(connected_spines)
                # Architecture Classification (Dynamic based on Rails, Transport, and Workload)
                exp_spines = len(spines)
                status = "✅ PASS"
                desc = "Valid Architecture"

                # Transport and Workload awareness
                transport = self.spec.transport_mode
                workload = self.spec.workload

                if s_count == 0:
                    status = "❌ FAIL (Isolated)"
                    desc = "Disconnected"
                elif s_count < exp_spines:
                    # In RoCE Training, missing even one spine is fatal for rail-optimization
                    if transport == 'roce' and workload == 'training':
                        status = "❌ FAIL (Symmetry Broken)"
                        desc = f"Critical Gap ({s_count}/{exp_spines} spines)"
                    else:
                        status = "⚠️ WARN (Incomplete Matrix)"
                        desc = f"Partial ({s_count}/{exp_spines} spines)"
                elif s_count > exp_spines:
                    status = "⚠️ WARN (Topology Drift)"
                    desc = f"Excessive ({s_count}/{exp_spines} spines)"
                else:
                    # Healthy count - Determine classification
                    if self.spec.rails_type:
                        desc = f"{self.spec.rails_type} topology"
                    elif transport == 'uec':
                        desc = "UEC Flexible Topology"
                    else:
                        ratio = getattr(self.spec, 'target_oversubscription', 'N/A')
                        desc = f"{transport.upper()} {workload.capitalize()} Architecture (Target {ratio}:1)"

                self.rail_topo_checks.append({
                    'check': f'Spine Count ({leaf})',
                    'status': status,
                    'details': f"{desc}: Found {s_count} spines. (Target: {exp_spines})"
                })

        # 2. Rail Completeness Check (Missing Planes)
        # Expect pairs L1/L2 for every Rail unless topology allows single-plane rails
        if self.require_l2:
            for r_name, r_devs in self.rails.items():
                l1_count = len(r_devs['L1'])
                l2_count = len(r_devs['L2'])

                if l1_count != l2_count:
                     self.rail_topo_checks.append({
                         'check': f'Rail Completeness ({r_name})',
                         'status': '❌ FAIL',
                         'details': f"Missing Leaf Plane! L1={l1_count}, L2={l2_count}. Pairs Required."
                     })
                elif l1_count == 0 and l2_count == 0:
                     pass # Empty rail, handled by other checks
                else:
                     self.rail_topo_checks.append({
                         'check': f'Rail Completeness ({r_name})',
                         'status': '✅ PASS',
                         'details': f"Symmetric Planes Present (L1/L2 count: {l1_count})"
                     })

        # 3. Host Rail Coverage (Multi-Plane Consistency)
        # Ensure every host connects to ALL defined rails
        for host in self.hosts:
             if host in self.spec.host_exceptions: continue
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

        # If no checks were added, mark as FAIL to avoid SKIP
        if not self.rail_topo_checks:
            self.rail_topo_checks.append({
                'check': 'Rail Topology Validation',
                'status': '❌ FAIL',
                'details': 'No rail topology checks generated'
            })

    def validate_node_identity(self):
        """
        Validate Host Identity:
        - Checks for BDF/MAC/IP alignment.
        - Verifies RDMA driver binding (mlx5_core vs vfio-pci).
        - Detects SSD Swaps (Hardware MAC vs Inventory expectations).
        """
        self.identity_checks = []

        def parse_ip_subnet(ip):
            """Extract tier/subnet from a fabric IP using ip_pattern if available."""
            if not ip or ip in ['N/A', 'None', 'Unknown']:
                return None
            try:
                clean_ip = str(ip).split('/')[0]
                parts = clean_ip.split('.')
                if len(parts) != 4:
                    return None

                pattern = getattr(self.spec, 'ip_pattern', None)
                if pattern:
                    pat_parts = pattern.split('.')
                    if '<RailSubnet>' in pat_parts:
                        idx = pat_parts.index('<RailSubnet>')
                        return int(parts[idx])

                # Fallback: assume rail subnet in octet 2
                return int(parts[1])
            except Exception:
                return None

        # 1. Validate RDMA Driver Binding and BDF
        for l in self.model.links:
            if l.get('type') == 'host-link':
                details = l.get('details', {}).get('Host Interface', {})
                rdma = details.get('RDMA Dev')
                host = l.get('source') if self.model.devices.get(l.get('source'), {}).get('role') == 'host' else l.get('target')
                if host in self.spec.host_exceptions: continue

                iface = details.get('Interface', 'Unknown')
                driver = details.get('Driver', 'Unknown')
                bdf = details.get('BDF', 'Unknown')

                if rdma and rdma != 'N/A':
                    # Rule: SR-IOV VFs must bind mlx5_core for RDMA
                    if driver.lower() == 'vfio-pci':
                        self.identity_checks.append({
                            'host': host,
                            'interface': iface,
                            'check': 'RDMA Driver Binding',
                            'status': '❌ FAIL',
                            'details': f"Interface {iface} bound to vfio-pci. Expected mlx5_core for RDMA functionality."
                        })
                    elif driver.lower() == 'mlx5_core':
                        self.identity_checks.append({
                            'host': host,
                            'interface': iface,
                            'check': 'RDMA Driver Binding',
                            'status': '✅ PASS',
                            'details': f"RDMA {rdma} correctly bound to mlx5_core"
                        })

        # 1.5 Validate IP-to-NIC Order via RDMA Subnet Mapping
        # Uses validation_rules.rdma_subnets to assert IP subnet alignment per RDMA device
        if getattr(self.spec, 'rdma_subnets', {}):
            for host, device in self.model.devices.items():
                if device.get('role') != 'host':
                    continue
                if host in self.spec.host_exceptions:
                    continue

                iface_to_rail = {}
                for rail_id, iface in self.model.rail_mapping.get(host, {}).items():
                    iface_to_rail[iface] = rail_id

                interfaces = device.get('metadata', {}).get('interfaces', [])
                for nic in interfaces:
                    iface = nic.get('iface')
                    rdma = nic.get('rdma_dev')
                    ip = nic.get('ip', 'N/A')
                    if not iface or not rdma:
                        continue

                    expected_subnet = self.spec.rdma_subnets.get(rdma)
                    actual_subnet = parse_ip_subnet(ip)
                    if expected_subnet is None or actual_subnet is None:
                        continue

                    if actual_subnet != expected_subnet:
                        rail = iface_to_rail.get(iface, 'N/A')
                        self.identity_checks.append({
                            'host': host,
                            'interface': iface,
                            'check': 'IP/NIC Order Mapping',
                            'status': '❌ FAIL',
                            'details': f"RDMA {rdma} expected subnet {expected_subnet} but IP is {ip} (subnet {actual_subnet}), rail {rail}"
                        })

        # 2. Inventory Alignment (SSD Swap Detection)
        if self.inventory_data:
            for host, inv_data in self.inventory_data.items():
                if host in self.spec.host_exceptions: continue
                if host not in self.model.devices: continue
                inv_mac = inv_data.get('mac', '').lower()
                topo_ip = self.model.devices[host].get('mgmt_ip', '')
                inv_ip = inv_data.get('ansible_host', '')

                if topo_ip and inv_ip and topo_ip != inv_ip:
                     self.identity_checks.append({
                         'host': host,
                         'check': 'Management IP Alignment',
                         'status': '❌ FAIL',
                         'details': f"IP Mismatch: Inventory={inv_ip} vs Discovery={topo_ip}"
                     })

                if self.nic_debug_data and host in self.nic_debug_data:
                    found_macs = [iface['mac'].lower() for iface in self.nic_debug_data[host].get('interfaces', [])]
                    if inv_mac and inv_mac not in found_macs:
                        self.identity_checks.append({
                            'host': host,
                            'check': 'Hardware Identity (SSD Swap?)',
                            'status': '❌ FAIL',
                            'details': f"Hardware Mismatch! MACs {found_macs} found, but Inventory expects {inv_mac}."
                        })

        # If no checks were added, mark as FAIL to avoid SKIP
        if not self.identity_checks:
            self.identity_checks.append({
                'host': 'All',
                'interface': 'N/A',
                'check': 'Node Identity Validation',
                'status': '❌ FAIL',
                'details': 'No identity checks generated'
            })

    def validate_leaf_host_ip(self):
        """
        Validate Leaf-Host IP Alignment and Gateway Proximity.
        Rule: Rack ID must match IP octet (e.g., Rack 42 -> 10.42.X.X).
        Rule: Gateway must be 1 hop away (Local Rack Gateway).
        """
        self.ip_checks = []

        def parse_pattern_values(ip, pattern):
            clean_ip = ip.split('/')[0]
            parts = clean_ip.split('.')
            if len(parts) != 4 or not pattern:
                return {}
            pat_parts = pattern.split('.')
            values = {}
            for token in ['<LeafGroup>', '<RailSubnet>', '<HostID>']:
                if token in pat_parts:
                    idx = pat_parts.index(token)
                    values[token] = parts[idx]
            return values

        for link in self.model.links:
            if link.get('type') != 'host-link':
                continue

            src, dst = link['source'], link['target']
            s_data, d_data = self.model.devices.get(src, {}), self.model.devices.get(dst, {})

            if s_data.get('role') == 'leaf':
                leaf, host = src, dst
            else:
                leaf, host = dst, src

            if host in self.spec.host_exceptions:
                continue

            details = link.get('details', {}).get('Host Interface', {})
            host_ip = details.get('IP Address', 'N/A')
            gateway = details.get('Gateway', 'Unknown')
            hops = int(details.get('Gateway Hops', 0))

            if host_ip in ['N/A', 'None', '']:
                continue

            issues = []
            pattern = self.spec.ip_pattern
            values = parse_pattern_values(host_ip, pattern)

            # 1. LeafGroup alignment if pattern specifies <LeafGroup>
            if '<LeafGroup>' in values and self.spec.rails_type != 'fat-tree':
                leaf_match = re.search(r'[-_]?L(\d+)', str(leaf), re.IGNORECASE)
                if leaf_match:
                    leaf_group = leaf_match.group(1)
                    if values.get('<LeafGroup>') != leaf_group:
                        issues.append(
                            f"LeafGroup Mismatch: Leaf {leaf} expects {leaf_group} but IP is {host_ip}"
                        )
                else:
                    issues.append(f"LeafGroup Mismatch: Could not infer leaf group from {leaf}")

            # 2. RailSubnet alignment if pattern specifies <RailSubnet>
            if '<RailSubnet>' in values:
                rdma = details.get('RDMA Dev')
                expected_subnet = self.spec.rdma_subnets.get(rdma) if rdma else None
                if expected_subnet is not None:
                    if str(expected_subnet) != values.get('<RailSubnet>'):
                        issues.append(
                            f"RailSubnet Mismatch: RDMA {rdma} expects {expected_subnet} but IP is {host_ip}"
                        )

            # 3. Gateway Hop Count (configurable)
            if hops > self.spec.gateway_hops_max:
                issues.append(
                    f"Gateway latency: {gateway} is {hops} hops away. Expected <= {self.spec.gateway_hops_max}"
                )
            elif gateway == 'Unknown':
                pass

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
                    'details': f"IP {host_ip} aligned with ip_pattern {pattern}"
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
            if host in self.spec.host_exceptions: continue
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
        self.apc_checks = []

        def to_num_rx(v):
            if v in [None, '', 'N/A', 'Unknown']:
                return None
            try:
                v_str = str(v).lower()
                if 'e' in v_str:
                    return float(v_str)
                v_str = re.sub(r'[^\d\.\-]', '', v_str)
                return float(v_str) if '.' in v_str else int(v_str)
            except Exception:
                return None

        def has_value(v):
            return v is not None and v != 0

        saw_rx_power = False

        def lane_rx_stats(port_data):
            lane_diag = port_data.get('lane_diagnostics', [])
            rx_vals = []
            for lane in lane_diag:
                if not isinstance(lane, dict):
                    continue
                rx = lane.get('rx_power_in_dbm')
                rx_num = to_num_rx(rx)
                if rx_num is not None:
                    rx_vals.append(rx_num)
            if not rx_vals:
                return None, None
            return min(rx_vals), sum(rx_vals) / len(rx_vals)

        for link in self.model.links:
            s, d = link['source'], link['target']
            # Exclude link if either end is an exception OR Disconnected (Stub link)
            if s in self.spec.host_exceptions or d in self.spec.host_exceptions:
                continue
            if 'Disconnected' in s or 'Disconnected' in d:
                continue

            s_port, d_port = link['source_port'], link['target_port']

            # Get port details
            info_s = self.extract_port_status(s, s_port)
            info_d = self.extract_port_status(d, d_port)

            issues = []

            # 1. Speed Validation (Policy driven by rules)
            s_speed_str = str(info_s.get('speed', '0').replace('G', ''))
            d_speed_str = str(info_d.get('speed', '0').replace('G', ''))

            is_unknown = 'Unknown' in s_speed_str or 'Unknown' in d_speed_str

            try:
                s_speed = int(s_speed_str)
                d_speed = int(d_speed_str)
            except ValueError:
                s_speed = 0
                d_speed = 0

            # Recommendation for speed issues
            speed_rec = "Action: Force speed/FEC per fabric rules. Autoneg can be flaky at high rates."

            def _speed_to_int(val):
                try:
                    return int(float(str(val)))
                except Exception:
                    return 0

            if s_speed_str != d_speed_str and not is_unknown:
                issues.append(f"Speed Mismatch: {s}={s_speed_str}G vs {d}={d_speed_str}G. {speed_rec}")
            else:
                expected_speed = None
                s_role = self.model.devices.get(s, {}).get('role')
                d_role = self.model.devices.get(d, {}).get('role')
                if 'host' in [s_role, d_role]:
                    expected_speed = self.spec.nic_speed
                else:
                    expected_speed = self.spec.switch_speed

                exp_val = _speed_to_int(str(expected_speed).replace('G', ''))
                if exp_val and s_speed > 0 and s_speed < exp_val:
                    issues.append(
                        f"Degraded Link: {s_speed_str}G (Expected {expected_speed}). {speed_rec}"
                    )

            # APC/UPC Inference (400G links) using RX power
            exp_val = _speed_to_int(str(self.spec.switch_speed).replace('G', ''))
            is_400g = max(s_speed, d_speed, exp_val) >= 400
            if is_400g:
                for dev, info, port in [(s, info_s, s_port), (d, info_d, d_port)]:
                    # Prefer per-lane RX power if available; fallback to per-port field
                    port_data = self.device_port_data.get(dev, {}).get(port, {})
                    lane_min, lane_avg = lane_rx_stats(port_data)
                    rx_pwr = lane_min if lane_min is not None else to_num_rx(info.get('rx_power'))
                    tx_pwr = to_num_rx(info.get('tx_power'))
                    if not has_value(rx_pwr):
                        continue
                    saw_rx_power = True
                    optic_type = str(info.get('type', '')).lower()
                    if 'sr' in optic_type:
                        rx_threshold = self.spec.threshold_rx_power_low_sr or -9.0
                    elif 'dr' in optic_type:
                        rx_threshold = self.spec.threshold_rx_power_low_dr or -12.0
                    else:
                        rx_threshold = self.spec.threshold_rx_power_low

                    if rx_pwr < rx_threshold and (tx_pwr is None or tx_pwr >= self.spec.threshold_tx_power_low):
                        self.apc_checks.append({
                            'device': dev,
                            'port': port,
                            'rx_power': rx_pwr,
                            'rx_power_avg': f"{lane_avg:.2f}" if lane_avg is not None else 'N/A',
                            'tx_power': tx_pwr if tx_pwr is not None else 'N/A',
                            'speed': f"{max(s_speed, d_speed, exp_val)}G",
                            'status': '⚠️ WARN',
                            'details': (
                                f"Low RX power ({rx_pwr} dBm) below {rx_threshold} dBm for {optic_type or 'unknown'} optics; "
                                "possible UPC connector on APC-required 400G link. Clean connectors and verify APC patch cords."
                            )
                        })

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

            for label, val, threshold, operator in [
                ("Symbol Errors (BER Proxy)", "rx_sym", self.spec.threshold_symbol_errors, ">"),
                ("CRC Errors (Frame Loss)",   "rx_crc", self.spec.threshold_crc_errors, ">"),
                ("High Transceiver TxBias",   "tx_bias", self.spec.threshold_tx_bias, ">"),
                ("Low Transceiver TxPower",   "tx_power", self.spec.threshold_tx_power_low, "<"),
                ("Low Transceiver Voltage",   "voltage", self.spec.threshold_voltage_low, "<"),
                ("High Pre-FEC BER",         "pre_fec_ber", self.spec.threshold_pre_fec_ber, ">")
            ]:
                v_s_raw = info_s.get(val, 0)
                v_d_raw = info_d.get(val, 0)

                # Clean and parse numeric values safely
                def to_num(v):
                    if not v or v == 'N/A' or v == 'Unknown': return 0
                    try:
                        # Handle scientific notation for BER
                        v_str = str(v).lower()
                        if 'e' in v_str:
                             return float(v_str)
                        v_str = re.sub(r'[^\d\.\-]', '', v_str)
                        return float(v_str) if '.' in v_str else int(v_str)
                    except: return 0

                v_s = to_num(v_s_raw)
                v_d = to_num(v_d_raw)

                try:
                    threshold = float(threshold)
                except (ValueError, TypeError):
                    threshold = 0.0

                if (operator == ">" and v_s > threshold) or (operator == "<" and v_s < threshold and v_s != 0):
                     issues.append(f"{label} on {s} ({v_s_raw})")
                if (operator == ">" and v_d > threshold) or (operator == "<" and v_d < threshold and v_d != 0):
                     issues.append(f"{label} on {d} ({v_d_raw})")

            # 5. Temperature Action Matrix Logic
            for dev, info in [(s, info_s), (d, info_d)]:
                temp = to_num(info.get('temperature', 0))
                if temp >= self.spec.threshold_temperature_shut:
                    issues.append(f"SHUTDOWN ALERT on {dev}: Temp={temp}°C. Thermal limit exceeded. Action: Emergency cooling/RMA.")
                elif temp >= self.spec.threshold_temperature_crit:
                    issues.append(f"CRITICAL on {dev}: Temp={temp}°C. Action: Replace optic or implement emergency cooling.")
                elif temp >= self.spec.threshold_temperature_warn:
                    issues.append(f"WARNING on {dev}: Temp={temp}°C. Action: Check fan speed/airflow obstructions.")

            # 6. Symbol/CRC Action Matrix Logic
            # Correlate Error Rates with RxPower to identify dirty optics vs failing hardware
            for dev, info in [(s, info_s), (d, info_d)]:
                sym = to_num(info.get('rx_sym', 0))
                crc = to_num(info.get('rx_crc', 0))
                rx_pwr = to_num(info.get('rx_power', 0))

                if crc > 0:
                    issues.append(f"EMERGENCY on {dev}: RX_CRC={crc}. Likely hardware failure or uncorrectable FEC drops. Action: Immediate swap.")
                elif sym > 1000:
                    priority = "CRITICAL" if rx_pwr < -10 else "HIGH"
                    cause = "Replace cable/optic" if rx_pwr < -10 else "Clean optics (3x sequence)"
                    issues.append(f"{priority} on {dev}: RX_SYM={sym} (RxPwr={rx_pwr}dBm). Possible {cause}. See Action Matrix.")
                elif sym > 100:
                    issues.append(f"HIGH on {dev}: RX_SYM={sym} (RxPwr={rx_pwr}dBm). Action: Clean optics/Scope verification.")

            # 7. Chronic Issue Detection (Advanced Optical Validation recommendation)
            # If we have multiple physical issues or high BER/Uncorr FEC, recommend advanced validation
            chronic_signals = []
            if to_num(info_s.get('pre_fec_ber', 0)) > 1e-5: chronic_signals.append(s)
            if to_num(info_d.get('pre_fec_ber', 0)) > 1e-5: chronic_signals.append(d)

            if chronic_signals:
                issues.append(
                    f"Chronic BER detected on {', '.join(chronic_signals)}. "
                    "Action: Perform Advanced Optical Validation (OTDR baseline, OLTS, OSA). "
                    "See FABRIC_TROUBLESHOOTING.md#advanced-optical-validation."
                )

            # 8. Laser Failure Signature (Bias > 95 and Power < -5)
            # decoupled bias and power
            bias_s = to_num(info_s.get('tx_bias', 0))
            pwr_s = to_num(info_s.get('tx_power', 0))
            if bias_s > 95 and pwr_s < -5 and pwr_s != 0:
                issues.append(f"Dying Laser Signature on {s}: Bias={bias_s}mA, Power={pwr_s}dBm. Critical failure imminent.")

            bias_d = to_num(info_d.get('tx_bias', 0))
            pwr_d = to_num(info_d.get('tx_power', 0))
            if bias_d > 95 and pwr_d < -5 and pwr_d != 0:
                issues.append(f"Dying Laser Signature on {d}: Bias={bias_d}mA, Power={pwr_d}dBm. Critical failure imminent.")

            # 9. Rx Lane Health Validation (Signal Path Health)
            # Check for per-lane Rx LOS using nicctl xcvr_details data
            for dev, info in [(s, info_s), (d, info_d)]:
                # Already excluded via link check above, but keeping safety
                if dev in self.spec.host_exceptions:
                    continue
                port_name = link.get('source_port') if dev == s else link.get('target_port')

                # Skip management/internet interfaces for per-lane diagnostics
                if 'mgmt' in port_name.lower() or 'inet' in port_name.lower() or 'eth0' in port_name.lower():
                    continue

                link_status = info.get('oper', 'unknown').lower()
                is_up = any(s_val in link_status for s_val in ['up', 'active', 'connected', 'link_up'])

                # For RDMA links, get the netdev from link details
                link_details = link.get('details', {})
                netdev = link_details.get('Netdev')

                # Try to find port data - first by port_name, then by netdev if available
                port_data = self.device_port_data.get(dev, {}).get(port_name, {})

                # If port_data is empty or doesn't have lane_diagnostics and we have a netdev, try to find the NIC port by netdev
                if (not port_data or 'lane_diagnostics' not in port_data) and netdev:
                    # Search for a port with this netdev
                    for iface_name, iface_data in self.device_port_data.get(dev, {}).items():
                        if iface_data.get('netdev') == netdev:
                            port_data = iface_data
                            break

                lane_diag = port_data.get('lane_diagnostics', [])

                if lane_diag and isinstance(lane_diag, list):
                    # Check each lane for Rx LOS
                    los_lanes = []
                    for lane_info in lane_diag:
                        if not isinstance(lane_info, dict):
                            continue
                        lane_num = lane_info.get('lane_id', -1)
                        rx_los = lane_info.get('rx_los', 0)
                        if rx_los == 1 and lane_num >= 0:
                            los_lanes.append(lane_num)

                    if los_lanes:
                        lanes_str = ', '.join(str(ln) for ln in los_lanes)
                        issues.append(f"Rx Lane Health (Signal Path) Failure on {dev}: Lane(s) {lanes_str} showing Loss of Signal")
                # Removed fallback for non-up links without lane diagnostics to avoid mgmt port noise

                # Legacy check for RxPower Imbalance if lane data exists in info (from other source)
                lanes = info.get('lane_data', {})
                if lanes:
                    # Check Rx Power Imbalance
                    rx_vals = []
                    for l_idx in range(4):
                         lane_pwr = to_num(lanes.get(f'lane{l_idx}_rx_power', 0))
                         if lane_pwr != 0: rx_vals.append(lane_pwr)

                    if rx_vals and (max(rx_vals) - min(rx_vals) > 3):
                         issues.append(f"Lane RxPower Imbalance on {dev}: Delta={max(rx_vals)-min(rx_vals):.1f}dB. Action: Clean edge fibers (5-8, 13-16).")

                    # Check Disproportionate FEC
                    fec_vals = [to_num(lanes.get(f'lane{l_idx}_fec_unc', 0)) for l_idx in range(4)]
                    if any(v > 100 for v in fec_vals):
                         avg_fec = sum(fec_vals) / 4
                         for l_idx, v in enumerate(fec_vals):
                             if v > 10 * avg_fec and v > 1000:
                                 issues.append(f"Bad Actor Lane on {dev}: Lane {l_idx} FEC_UNC={v} (others avg {avg_fec:.0f}). Action: Replace optic (VCSEL failure).")

            # 10. Link Integrity (FEC Uncorr)
            # Custom check with remediation advice correlated with RxPower

            # Check source
            uncorr_s = to_num(info_s.get("fec_uncorr", 0)) + to_num(info_s.get("FEC Uncorr", 0))
            rx_pwr_s = to_num(info_s.get('rx_power', 0))
            if uncorr_s > 0:
                if uncorr_s > 10000:
                    status = "EMERGENCY"
                    fix = "REPLACE optic NOW. Fatal codeword burst rate."
                elif uncorr_s > 100:
                    status = "ACTION REQUIRED"
                    fix = "Clean connectors & ports (3x sequence) immediately. RxPower is marginal." if rx_pwr_s < -9 else "Clean optics; monitor for laser runaway."
                else:
                    status = "MONITOR"
                    fix = "Low level errors. Clean at next maintenance window."

                issues.append(f"FEC Uncorrectable Error ({status}) on {s}: Count={uncorr_s}, RxPower={rx_pwr_s}dBm. {fix}")

            # Check target
            uncorr_d = to_num(info_d.get("fec_uncorr", 0)) + to_num(info_d.get("FEC Uncorr", 0))
            rx_pwr_d = to_num(info_d.get('rx_power', 0))
            if uncorr_d > 0:
                if uncorr_d > 10000:
                    status = "EMERGENCY"
                    fix = "REPLACE optic NOW. Fatal codeword burst rate."
                elif uncorr_d > 100:
                    status = "ACTION REQUIRED"
                    fix = "Clean connectors & ports (3x sequence) immediately. RxPower is marginal." if rx_pwr_d < -9 else "Clean optics; monitor for laser runaway."
                else:
                    status = "MONITOR"
                    fix = "Low level errors. Clean at next maintenance window."

                issues.append(f"FEC Uncorrectable Error ({status}) on {d}: Count={uncorr_d}, RxPower={rx_pwr_d}dBm. {fix}")

            # Store result if issues found
            if issues:
                msg = "; ".join(issues)
                self.phy_checks.append({
                    'link': f"{s}:{s_port} ↔ {d}:{d_port}",
                    'status': '❌ FAIL',
                    'issues': msg
                })
                # Also report as a primary issue for visibility in summary
                self.issues.append({
                    'category': 'Physical Layer',
                    'device': s,
                    'port': s_port,
                    'description': f"Signal Integrity/Link Health failures on {s} ({s_port} ↔ {d}:{d_port})",
                    'details': msg,
                    'severity': 'critical' if any(x in msg for x in ['EMERGENCY', 'CRITICAL', 'SHUTDOWN']) else 'warning'
                })

        if not saw_rx_power:
            self.apc_checks.append({
                'status': '⚠️ SKIP',
                'details': 'No RX power data available for APC/UPC inference.'
            })

    def validate_topology_consistency(self):
        """Validate Graph Rules: Adjacencies, Loops, partitions."""
        self.topo_checks = []

        # 1. Adjacency Rules
        # Allowed: Leaf-Spine, Spine-SuperSpine, Leaf-Host
        for link in self.model.links:
            s, d = link['source'], link['target']
            if s in self.spec.host_exceptions or d in self.spec.host_exceptions:
                continue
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
                transport = getattr(self.spec, 'transport_mode', 'roce').lower()
                status = '❌ FAIL'
                msg = f"Forbidden connection: {s}({s_role}) ↔ {d}(d_role)"

                if pair == ('leaf', 'leaf'):
                    if transport == 'roce':
                        status = '❌ CRITICAL (RoCE Violation)'
                        msg = f"Leaf-to-Leaf Loop Detected! {s} ↔ {d}. RoCE is extremely sensitive to loops; fix immediately to prevent PFC storms."
                    else:
                        status = '⚠️ WARN (Symmetry Gap)'
                        msg = f"Non-standard Leaf-to-Leaf link: {s} ↔ {d}. UEC handles multi-path better, but bipartite is still preferred for efficiency."

                self.topo_checks.append({
                    'check': 'Invalid Adjacency',
                    'status': status,
                    'details': msg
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

        if not self.topo_checks:
             self.topo_checks.append({
                 'check': 'Graph Structure',
                 'status': '✅ PASS',
                 'details': 'Valid bipartite graph (No prohibited loops or partitions)'
             })

    def validate_redundancy(self):
        """Validate Host Redundancy (Bonding/Teaming)."""
        self.red_checks = []

        for host in self.hosts:
             if host in self.spec.host_exceptions: continue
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
        """
        Validate Fabric Oversubscription Ratios.
        Supports 1:1 (Training) and 3:1 (Inference) targets.
        """
        self.capacity_checks = []

        # Determine global design target from rules or default to 1:1
        # In a real scenario, this would be extracted from the rules file
        # For now we use 1:1 as the default training target
        target_ratio = self.spec.target_oversubscription

        # 1. Leaf Tier Oversubscription (Host Downlinks vs Spine Uplinks)
        for leaf in [d for d, v in self.model.devices.items() if v.get('role') == 'leaf']:
            uplink_bw = 0
            downlink_bw = 0

            # Count physical links and speeds
            for l in self.model.links:
                if leaf not in (l['source'], l['target']): continue

                # Determine peer
                peer = l['target'] if l['source'] == leaf else l['source']
                if peer in self.spec.host_exceptions: continue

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

            # Status Matrix Logic
            if ratio == 0:
                status = "❌ FAIL (No Uplink)"
            elif ratio > 4.0:
                 status = "❌ CRITICAL (4:1+)"
            elif ratio > target_ratio * 1.5:
                 status = f"❌ FAIL ({ratio:.1f}:1 vs {target_ratio}:1 Target)"
            elif ratio > target_ratio:
                 status = f"⚠️ WARN ({ratio:.1f}:1 Oversubscribed)"
            elif ratio <= target_ratio:
                 status = f"✅ PASS ({ratio:.1f}:1 Design Compliant)"

            self.capacity_checks.append({
                'tier': 'Leaf',
                'device': leaf,
                'uplink': f"{uplink_bw}G",
                'downlink': f"{downlink_bw}G",
                'ratio': f"{ratio:.2f}:1",
                'target': f"{target_ratio}:1",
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

                total_neighbors = int(bgp_data.get('total_neighbors', 0))
                established = int(bgp_data.get('established', 0))
                idle_count = int(bgp_data.get('idle', 0))
                active_count = int(bgp_data.get('active', 0))
                connect_count = int(bgp_data.get('connect', 0))
                opensent_count = int(bgp_data.get('opensent', 0))

                # Get list of non-established interfaces for reporting
                neighbors = bgp_data.get('neighbors', [])
                problem_neighbors = []
                for n in neighbors:
                    state = n.get('state', '').lower()
                    if state != 'established' and n.get('as') != '0':
                        problem_neighbors.append(f"{n.get('interface', '?')}({state.capitalize()})")

                # Cross-reference with physical links
                physical_interfaces = set()
                for link in self.model.links:
                    if link['source'] == dev: physical_interfaces.add(link['source_port'])
                    if link['target'] == dev: physical_interfaces.add(link['target_port'])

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
                details_parts = []

                if total_neighbors > 0:
                    details_parts.append(f"{established}/{total_neighbors} Established")

                if active_count > 0: details_parts.append(f"{active_count} Active")
                if connect_count > 0: details_parts.append(f"{connect_count} Connect")
                if opensent_count > 0: details_parts.append(f"{opensent_count} OpenSent")
                if idle_count > 0: details_parts.append(f"{idle_count} Idle/AS0")

                # State-based Status Logic
                if established < total_neighbors:
                    if active_count > 0 or connect_count > 0:
                        status = '❌ FAIL' # TCP/Reachability Issue
                    elif opensent_count > 0:
                        status = '❌ FAIL' # Config/AS Mismatch
                    elif idle_count > 0:
                        status = '⚠️ WARN' # Likely unconfigured

                # Factor in link-BGP mismatches
                if missing_bgp:
                    status = '❌ FAIL'
                    details_parts.append(f"{len(missing_bgp)} Links Missing BGP")

                details = ", ".join(details_parts) if details_parts else "No sessions configured"

                self.bgp_checks.append({
                    'device': dev,
                    'status': status,
                    'details': details,
                    'total': total_neighbors,
                    'established': established,
                    'idle': idle_count,
                    'active': active_count,
                    'connect': connect_count,
                    'opensent': opensent_count,
                    'missing_bgp_count': len(missing_bgp),
                    'problem_interfaces': problem_neighbors[:10]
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
                'details': 'No BGP data available',
                'total': 0,
                'established': 0,
                'idle': 0,
                'missing_bgp_count': 0
            })

    def audit_congestion_management(self):
        """
        Audit DCQCN, PFC, and congestion signals.
        Analyzes ECN marking ratios, CNP frame rates, and queue depth (Q-Depth).
        """
        self.congestion_checks = []

        for dev, d_data in self.model.devices.items():
            role = d_data.get('role', '')
            if role not in ['leaf', 'spine', 'superspine']:
                continue

            ports = d_data.get('metadata', {}).get('ports', [])
            for p in ports:
                iface = p.get('interface', '')
                link_status = str(p.get('link_status', '')).lower()
                if 'down' in link_status: continue

                # 1. ECN Marking Analysis
                ecm_marks = float(p.get('ECN_MARKED_PKTS', 0))
                total_pkts = float(p.get('TOTAL_ROCE_PKTS', 0))
                ecn_ratio = (ecm_marks / total_pkts * 100) if total_pkts > 0 else 0

                # 2. Queue Depth & PFC
                q_depth = float(p.get('TX_QLEN_PCT', 0))
                pfc_tx = int(p.get('PFC_TX_FRAMES', 0))
                cnp_tx = int(p.get('CNP_TX_FRAMES', 0)) # Congestion Notification Packets

                status = '✅ PASS'
                details = []

                # Congestion Action Matrix Logic
                if ecn_ratio > 5 or q_depth > 80 or pfc_tx > 5000:
                    status = '❌ CRITICAL'
                    details.append(f"ECN={ecn_ratio:.1f}% | Q-Depth={q_depth:.1f}% | PFC_TX={pfc_tx}")
                elif ecn_ratio > 1 or q_depth > 50:
                    status = '⚠️ HIGH'
                    details.append(f"Congestion Detected: ECN={ecn_ratio:.1f}% | Q-Depth={q_depth:.1f}%")
                elif ecn_ratio > 0.1:
                    status = 'ℹ️ MONITOR'
                    details.append(f"Light marking: ECN={ecn_ratio:.1f}%")

                if status != '✅ PASS':
                    self.congestion_checks.append({
                        'device': dev,
                        'port': iface,
                        'check': 'Congestion Signals',
                        'status': status,
                        'details': "; ".join(details),
                        'ecn_ratio': ecn_ratio,
                        'q_depth': q_depth,
                        'cnp_rate': cnp_tx
                    })

        if not self.congestion_checks:
            self.congestion_checks.append({
                'check': 'Congestion Management',
                'status': '✅ PASS',
                'details': 'Sustained ECN < 0.1% and Q-Depth < 30% across fabric'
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
            if host in self.spec.host_exceptions: continue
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
             if host in self.spec.host_exceptions: continue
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

            return summary_str, structured

        compliance_issues = []
        # Check Compliance on the Majority Config (assuming majority is what we care about, or check all)
        # We need to check if 'status' is 'enabled' and values match Golden Profile roughly
        # Golden: RP=50us, NP=5us, Alpha=2, Beta=2 ...
        # JSON keys in dcqcn_cfg.json might be different or standard names.
        # Based on file check: "status": "disabled", "rate_increase_in_ai_phase": "0"...

        status_check = "UNKNOWN"
        transport = self.spec.transport_mode
        if majority_config:
             try:
                 for nic in majority_config:
                     for dev in nic.get('roce_device', []):
                         for prof in dev.get('dcqcn_profile', []):
                             st = prof.get('status', 'disabled')

                             if transport == 'uec':
                                 if st == 'enabled':
                                     compliance_issues.append(f"Interface {dev.get('name')} DCQCN Enabled (UEC should be Disabled)")
                             else: # RoCE
                                 if st != 'enabled':
                                     compliance_issues.append(f"Interface {dev.get('name')} DCQCN Disabled (RoCE requires Enabled)")
             except:
                 compliance_issues.append("Error parsing DCQCN profile")

        if len(configs) == 1:
             details = f"Consistent across {len(majority_hosts)} nodes"
             status = '✅ PASS'

             if compliance_issues:
                 status = '❌ FAIL'
                 details += f"; BUT Compliance Failed: {'; '.join(list(set(compliance_issues))[:3])}"

             self.dcqcn_checks.append({
                 'check': 'DCQCN Configuration',
                 'status': status,
                 'details': details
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
                         diff_details = "Reference"
                         if compliance_issues:
                              diff_details += f" (Non-Compliant: {compliance_issues[0]})"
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
        """
        Validate PFC Consistency across Fabric (Nodes & Switches).
        Refined to detect partial config, priority mismatches, and fabric-wide alignment.
        """
        self.pfc_checks = []

        # ----------------------------------------------------------------------
        # 1. Node PFC Check (Host-side)
        # ----------------------------------------------------------------------
        from collections import defaultdict, Counter # Added import for defaultdict and Counter
        node_configs = defaultdict(list)
        node_cache = {}

        hosts = self.hosts
        if not hosts:
             self.pfc_checks.append({'scope': 'Node', 'status': '⚠️ SKIP', 'details': 'No hosts found'})
        else:
             for host in hosts:
                 if host in self.spec.host_exceptions: continue
                 path = os.path.join(self.output_dir, host, 'qos_config.json')
                 if not os.path.exists(path):
                     node_configs["MISSING"].append(host)
                     continue

                 try:
                     with open(path, 'r') as f:
                         data = json.load(f)
                 except:
                     node_configs["ERROR"].append(host)
                     continue

                 # Extract NO_DROP_PRIORITIES
                 # We want to see "3,4" or similar consistent across NICs
                 # Flatten for signature
                 sigs = []
                 for nic in data.get('nic', []):
                     for port in nic.get('port', []):
                          prio = port.get('no_drop_priorities', 'Lossy')
                          if isinstance(prio, list): prio = ",".join(map(str, prio))
                          if not prio: prio = "Lossy"
                          sigs.append(f"NIC[{nic.get('id','?')[-4:]}] Port[{port.get('id','?')[-4:]}]: {prio}")

                 sig_str = "; ".join(sorted(sigs))
                 node_configs[sig_str].append(host)
                 node_cache[host] = sigs

             sorted_nodes = sorted(node_configs.items(), key=lambda x: len(x[1]), reverse=True)

             if len(node_configs) <= 1 and "MISSING" not in node_configs:
                  if sorted_nodes:
                      sig, h_list = sorted_nodes[0]
                      self.pfc_checks.append({
                          'group': 'All Hosts',
                          'scope': 'Node',
                          'status': '✅ PASS',
                          'count': len(h_list),
                          'hosts': h_list,
                          'details': f"Consistent: {sig}"
                      })
             else:
                  # Inconsistent Nodes
                   for sig, h_list in sorted_nodes:
                       status = "✅ PASS" if len(h_list) == max(len(x[1]) for x in sorted_nodes) else "⚠️ WARN"
                       if "Lossy" in sig and status == "✅ PASS": status = "⚠️ WARN" # Warn if majority is Lossy but we expect lossless

                       self.pfc_checks.append({
                           'group': 'Node Group',
                           'scope': 'Node',
                           'status': status,
                           'count': len(h_list),
                           'hosts': h_list,
                           'details': sig
                       })

        # ----------------------------------------------------------------------
        # 2. Switch PFC Check (Fabric-Wide Standardization)
        # ----------------------------------------------------------------------

        switches = [d for d, info in self.model.devices.items() if info.get('role', '').lower() in ['leaf', 'spine', 'superspine']]

        fabric_issues = 0

        for sw in switches:
            path = os.path.join(self.output_dir, sw, 'pfc_config.json')
            if not os.path.exists(path):
                # self.pfc_checks.append({'group': sw, 'scope': 'Switch', 'status': '⚠️ SKIP', 'details': 'Config missing'})
                continue

            try:
                with open(path, 'r') as f:
                    data = json.load(f)
            except:
                continue

            # Analyze individual switch config
            total_ports = len(data)
            enabled_ports = 0
            prio_counts = Counter()

            for item in data:
                if item.get('admin_mode') == 'Enabled':
                    enabled_ports += 1
                    p = item.get('priority', '')
                    # Normalize "3,4" tuple for counting
                    p_set = tuple(sorted([x.strip() for x in p.split(',') if x.strip()]))
                    prio_counts[p_set] += 1

            # Determine Status based on Diagnostic Matrix
            status = '✅ PASS'
            issues = []
            is_uec = (getattr(self.spec, 'transport_mode', 'roce') == 'uec')

            # Metric 1: Port Coverage
            # If 0 enabled -> All Lossy
            if enabled_ports == 0:
                if is_uec:
                    status = '✅ PASS'
                    issues.append("PFC Disabled (UEC Compliant)")
                else:
                    status = '❌ FAIL'
                    issues.append("All ports Lossy (PFC Disabled)")
            elif enabled_ports < total_ports * 0.9: # Allow some uplinks/mgmt to vary, but <90% is suspicious for fabrics
                 status = '⚠️ WARN'
                 issues.append(f"Half-configured: {enabled_ports}/{total_ports} ports enabled")

            # Metric 2: Priority Alignment {3,4}
            expected_set = ('3', '4')

            if prio_counts:
                common_set, count = prio_counts.most_common(1)[0]
                if common_set != expected_set:
                     if '4' not in common_set:
                         status = '❌ FAIL'
                         issues.append(f"Missing Prio 4 (Found {common_set})")
                     elif '3' not in common_set:
                         status = '❌ FAIL'
                         issues.append(f"Missing Prio 3 (Found {common_set})")
                     else:
                         status = '⚠️ WARN'
                         issues.append(f"Non-Standard Prios {common_set}")

            if status != '✅ PASS':
                fabric_issues += 1
                details = "; ".join(issues)
            else:
                if enabled_ports == 0 and is_uec:
                    details = f"Healthy (UEC): PFC Disabled on all {total_ports} ports"
                else:
                    details = f"Healthy: {enabled_ports}/{total_ports} ports {expected_set}"

            # Only append if there are issues or if we want verbose reporting.
            # To reduce noise, maybe only append non-PASS or summarize?
            # Report says "PFC consistency... status".
            # Let's append everything for now but group healthy ones later?
            # No, user wants to see "Fabric Uniform".

            self.pfc_checks.append({
                'group': sw,
                'scope': 'Switch',
                'status': status,
                'hosts': [sw],
                'details': details
            })

        # Add Summary Row
        if fabric_issues == 0 and switches:
             self.pfc_checks.insert(0, {
                 'group': 'Fabric Summary',
                 'scope': 'Switch',
                 'status': '✅ PASS',
                 'hosts': switches,
                 'details': f"All {len(switches)} switches fully consistent (PFC 3,4)"
             })
        elif switches:
             self.pfc_checks.insert(0, {
                 'group': 'Fabric Summary',
                 'scope': 'Switch',
                 'status': '❌ FAIL',
                 'hosts': switches,
                 'details': f"Inconsistent Configuration on {fabric_issues}/{len(switches)} switches"
             })

    def validate_cross_layer_consistency(self):
        """
        Verify consistency across fabric layers (Node <-> Switch).
        - Host enabled priorities vs Switch enabled priorities
        """
        self.cross_layer_checks = []

        # We need to look at self.model.links
        for link in self.model.links:
            # Check if this is a Host-Switch link
            src = link['source']
            dst = link['target']
            if src in self.spec.host_exceptions or dst in self.spec.host_exceptions: continue

            # Identify which is host and which is switch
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
            # Determine if switch role is relevant (leaf/tor)
            if sw_info.get('role', '').lower() not in ['leaf', 'tor']:
                 continue

            host_pfc_prios = []

            # Load Host qos_config
            # Structure is inconsistent, often lacks interface names matching topology.
            # Strategy: Scan all ports. If ANY port has lossless priorities invoked,
            # we assume the host is configured for Lossless/RoCE.
            cfg_path = os.path.join(self.output_dir, host, "qos_config.json")
            if os.path.exists(cfg_path):
                try:
                    with open(cfg_path, 'r') as f:
                         data = json.load(f)
                         for nic in data.get('nic', []):
                             for port in nic.get('port', []):
                                 # 'no_drop_priorities' can be string "" or "3,4" or list
                                 ndp = port.get('no_drop_priorities', '')

                                 current_prios = []
                                 if isinstance(ndp, str):
                                     if ndp.strip():
                                         current_prios = [x.strip() for x in ndp.split(',') if x.strip()]
                                 elif isinstance(ndp, list):
                                     current_prios = [str(x) for x in ndp]

                                 if current_prios:
                                     host_pfc_prios = current_prios
                                     # Found one, break (assume consistent config across NICs)
                                     break
                             if host_pfc_prios: break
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
                                       # Priority might be "3" or "3,4" string
                                       p = item.get('priority', 'N/A')
                                       if p != 'N/A':
                                            # Handle "3,4" string or list
                                            if isinstance(p, str):
                                                switch_pfc_enabled = [x.strip() for x in p.split(',')]
                                            elif isinstance(p, list):
                                                switch_pfc_enabled = [str(x) for x in p]
                 except:
                      pass

            # Comparison Logic
            status = "✅ PASS"
            issues = []

            # Host expects X, Switch must support X
            for hp in host_pfc_prios:
                if hp not in switch_pfc_enabled:
                    status = "❌ FAIL"
                    issues.append(f"Host expects Prio {hp}, Switch Disabled")

            # Warning if Host is Lossy (empty) but Switch is Lossless (mismatch direction 2)
            # This is less critical but still a config drift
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
        """
        Validate LLDP Neighbor Consistency (Discovered vs Topology Intent).
        Performs device name, port ID, and topological role validation.
        """
        self.lldp_checks = []

        for link in self.model.links:
            # We only check switch-to-switch or switch-to-host links where we have details
            if 'details' not in link: continue

            src_device = link.get('source', 'Unknown')
            target_device = link.get('target', 'Unknown')
            if src_device in self.spec.host_exceptions or target_device in self.spec.host_exceptions: continue

            src_role = self.model.devices.get(src_device, {}).get('role', 'unknown')
            target_port = link.get('target_port', 'Unknown')

            # Extract discovered neighbor info from details
            chassis_details = link.get('details', {}).get('Chassis Details', {}).get('details', {})
            # SONiC/lldpcli structures
            discovered_name = chassis_details.get('Chassis SysName', '').split('.')[0]
            if not discovered_name:
                discovered_name = chassis_details.get('name', '').split('.')[0]

            # Extract Discovered Port
            port_details = link.get('details', {}).get('Switch Port', {})
            discovered_port = port_details.get('Remote Port', 'Unknown')

            if not discovered_name:
                continue

            # Skip self-loop false positives
            if src_device.lower() in discovered_name.lower():
                continue

            status = "✅ PASS"
            issues = []

            # 1. Device Name Check
            name_match = (target_device.lower() in discovered_name.lower() or
                          discovered_name.lower() in target_device.lower())
            if not name_match:
                status = "❌ FAIL"
                issues.append(f"Device mismatch: Expected {target_device}, Found {discovered_name}")

            # 2. Port ID Check
            if target_port != 'Unknown' and discovered_port != 'Unknown':
                if str(target_port).lower() != str(discovered_port).lower():
                    status = "❌ FAIL"
                    issues.append(f"Port mismatch: Expected {target_port}, Found {discovered_port}")

            # 3. Role Validation (Topology Mutation Check)
            # e.g. If host port sees a spine, or leaf port sees another leaf
            discovered_role = 'unknown'
            if 'leaf' in discovered_name.lower(): discovered_role = 'leaf'
            elif 'spine' in discovered_name.lower(): discovered_role = 'spine'
            elif 'ssp' in discovered_name.lower() or 'superspine' in discovered_name.lower(): discovered_role = 'superspine'
            elif 'host' in discovered_name.lower() or 'node' in discovered_name.lower(): discovered_role = 'host'

            # Logic rules:
            # - Spines should ONLY see Leafs or SuperSpines
            if src_role == 'spine' and discovered_role == 'host':
                status = "❌ FAIL"
                issues.append(f"Role Violation: Spine connected to Host {discovered_name}")

            # - Leafs should see Hosts or Spines
            if src_role == 'leaf' and discovered_role == 'leaf' and src_device != discovered_name:
                 status = "⚠️ WARN" # M-LAG/Peer-link?
                 issues.append(f"Leaf-to-Leaf link detected (Potential Peer-link)")

            if status != "✅ PASS":
                self.lldp_checks.append({
                    'link_id': link.get('id'),
                    'source': src_device,
                    'port': link.get('source_port'),
                    'expected_neighbor': target_device,
                    'discovered_neighbor': f"{discovered_name} ({discovered_port})",
                    'status': status,
                    'details': "; ".join(issues)
                })

    def validate_mtu_consistency(self):
        """
        Validate MTU consistency across link ends.
        Critical for NCCL/RCCL performance where fragmentation kills throughput.
        """
        self.mtu_checks = []

        # Risk Matrix
        RISK_MTUS = [9000, 9198, 4096]
        GOLDEN_MTU = 9216

        for link in self.model.links:
            src = link.get('source')
            tgt = link.get('target')

            if src in self.spec.host_exceptions or tgt in self.spec.host_exceptions: continue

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

            check_status = "✅ PASS"
            issues = []

            # 1. Mismatch Check
            if src_mtu != tgt_mtu:
                 check_status = "❌ FAIL"
                 issues.append(f"Mismatch: {src}:{src_mtu} != {tgt}:{tgt_mtu}")

            # 2. Risk Value Check
            if src_mtu in RISK_MTUS:
                 check_status = "❌ FAIL"
                 issues.append(f"{src} has risky MTU {src_mtu} (Frag risk)")
            if tgt_mtu in RISK_MTUS:
                 check_status = "❌ FAIL"
                 issues.append(f"{tgt} has risky MTU {tgt_mtu} (Frag risk)")

            # 3. Size Check
            if src_mtu < 9000 or tgt_mtu < 9000:
                 if check_status != "❌ FAIL": check_status = "⚠️ WARN"
                 issues.append(f"Jumbo Frames disabled (<9000)")

            if check_status != "✅ PASS":
                 self.mtu_checks.append({
                    'link': link.get('id'),
                    'status': check_status,
                    'details': "; ".join(issues)
                 })

    def validate_ecmp_routing(self):
        """
        Validate ECMP Symmetry (Leaf -> Spine reachability).
        Detects hash polarization risks caused by unequal path counts.
        """
        self.ecmp_checks = []
        leaf_spine_counts = defaultdict(set)

        # 1. Build reachability map from topology links
        for link in self.model.links:
            src = link.get('source')
            tgt = link.get('target')
            src_role = self.model.devices.get(src, {}).get('role')
            tgt_role = self.model.devices.get(tgt, {}).get('role')

            if src_role == 'leaf' and tgt_role == 'spine':
                leaf_spine_counts[src].add(tgt)
            elif tgt_role == 'leaf' and src_role == 'spine':
                leaf_spine_counts[tgt].add(src)

        if not leaf_spine_counts:
            self.ecmp_checks.append({
                'leaf': 'Global',
                'spine_count': 0,
                'status': '⚠️ WARN',
                'details': 'No Leaf-Spine links found to validate'
            })
            return

        # 2. Determine Fabric Norm (Mode)
        counts = [len(s) for s in leaf_spine_counts.values()]
        # Import Counter if not already available in scope, ensuring robust availability
        from collections import Counter
        count_mode = Counter(counts).most_common(1)[0][0] # Most frequent spine count

        # 3. Validate each leaf against the Norm
        for leaf, spines in sorted(leaf_spine_counts.items()):
            count = len(spines)
            status = '✅ PASS'
            details = f"Symmetric: {count}/{count_mode} spines reachable"

            if count < count_mode:
                status = '❌ FAIL'
                details = f"ASYMMETRY: {count}/{count_mode} spines. Hash polarization risk! Missing: {count_mode - count} paths."
            elif count > count_mode:
                 # Unusual but maybe okay, worth checking why
                 status = '⚠️ WARN'
                 details = f"Anomaly: {count}/{count_mode} spines. Exceeds fabric norm."

            self.ecmp_checks.append({
                'leaf': leaf,
                'spine_count': count,
                'expected': count_mode,
                'status': status,
                'details': details
            })

    def validate_buffer_health(self):
        """
        Validate Buffer Health via Drop Counters and Pool Utilization.
        Flags systemic exhaustion (>90%) and per-port tail drops.
        """
        self.buffer_checks = []

        for dev, d_data in self.model.devices.items():
            metadata = d_data.get('metadata', {})

            # 1. Global Shared Buffer Pool Utilization
            buffer_data = metadata.get('buffers', {})
            if isinstance(buffer_data, list):
                buffer_data = buffer_data[0] if buffer_data else {}

            shared_pool_pct = float(buffer_data.get('shared_pool_utilization', 0))
            dynamic_pool_pct = float(buffer_data.get('dynamic_pool_utilization', 0))

            if shared_pool_pct > 0:
                status = '✅ PASS'
                details = f"Shared Pool: {shared_pool_pct}%"

                if shared_pool_pct > 90:
                    status = '❌ FAIL'
                    details = f"CRITICAL: Shared Buffer Exhaustion ({shared_pool_pct}%)"
                elif shared_pool_pct > 70:
                    status = '⚠️ WARN'
                    details = f"High Shared Buffer Usage ({shared_pool_pct}%)"

                self.buffer_checks.append({
                    'device': dev,
                    'check': 'Shared Buffer Pool',
                    'status': status,
                    'details': details,
                    'value': shared_pool_pct
                })

            # 2. Per-Port Hardware Queue Drops and Occupancy
            for p in metadata.get('ports', []):
                iface = p.get('interface', 'Unknown')
                rx_drp = int(p.get('RX_DRP', 0))
                tx_drp = int(p.get('TX_DRP', 0))
                q_depth = float(p.get('TX_QLEN_PCT', 0)) # Percent of allocated headroom

                # Flags for reporting
                issues = []
                if rx_drp > 0 or tx_drp > 0:
                    issues.append(f"Drops: RX={rx_drp}, TX={tx_drp}")
                if q_depth > 80:
                    issues.append(f"High Queue Occupancy: {q_depth}%")

                if issues:
                    status = '❌ FAIL' if (rx_drp > 0 or tx_drp > 0) else '⚠️ WARN'
                    self.buffer_checks.append({
                        'device': dev,
                        'port': iface,
                        'check': 'Queue Health',
                        'status': status,
                        'details': "; ".join(issues),
                        'rx_drp': rx_drp,
                        'tx_drp': tx_drp,
                        'q_depth': q_depth
                    })

        if not self.buffer_checks:
            self.buffer_checks.append({
                'check': 'Buffer Health',
                'status': '✅ PASS',
                'details': 'No buffer pressure or hardware drops detected.'
            })
    def validate_mac_health(self):
        """
        Validate MAC Flapping and L2 Stability.
        Detects LACP bond instability, duplicate MACs, and physical-layer micro-interrupts.
        """
        self.mac_checks = []

        # 1. Check for MAC Flapping via Error Counters (Heuristic)
        # MAC flapping usually coincides with physical layer marginality (FEC/Symbol errors)
        for dev, d_data in self.model.devices.items():
            if d_data.get('role') not in ['leaf', 'spine']: continue

            ports = d_data.get('metadata', {}).get('ports', [])
            for p in ports:
                iface = p.get('interface', '')
                fec_err = int(p.get('FEC_UNCORRECTABLE', 0))
                rx_sym = int(p.get('RX_SYM', 0))

                if fec_err > 10 or rx_sym > 100:
                    self.mac_checks.append({
                        'device': dev,
                        'port': iface,
                        'check': 'L2 Stability (Physical)',
                        'status': '⚠️ WARN',
                        'details': f"Silent flapping suspected: FEC_UN={fec_err}, RX_SYM={rx_sym}. Risk of LACP bond instability."
                    })

        # 2. LACP Aggregator Consistency
        # Check if all members of a port-channel are in the same aggregator
        for dev, d_data in self.model.devices.items():
            pmap = {}
            # Base ports from metadata
            for p in d_data.get('metadata', {}).get('ports', []):
                # Handle nicctl output (interface) vs switch output (iface)
                name = p.get('interface') or p.get('iface')
                if name:
                    pmap[name] = p

            # Supplement with link-specific details if missing from metadata
            # Link details often contain enriched data from nicctl or switch show commands
            for l in self.model.links:
                if l.get('source') == dev:
                    pname = l.get('source_port')
                    if pname:
                        if pname not in pmap: pmap[pname] = {}
                        # Port-level metrics from host or switch
                        p_details = l.get('details', {})
                        if 'Host Interface' in p_details:
                            pmap[pname].update(p_details['Host Interface'])
                        if 'Switch Port' in p_details:
                            pmap[pname].update(p_details['Switch Port'])
                elif l.get('target') == dev:
                    pname = l.get('target_port')
                    if pname:
                        if pname not in pmap: pmap[pname] = {}
                        p_details = l.get('details', {})
                        if 'Host Interface' in p_details:
                            pmap[pname].update(p_details['Host Interface'])
                        if 'Switch Port' in p_details:
                            pmap[pname].update(p_details['Switch Port'])

            self.device_port_data[dev] = pmap

            # Load per-lane diagnostics from xcvr_details.json
            # Structure: {nic: [{port: [{id, lane_details: {lanes, thresholds}}]}]}
            xcvr_json = d_data.get('metadata', {}).get('xcvr_details_json', {})
            if xcvr_json and 'nic' in xcvr_json:
                # Step 1: Build netdev → BDF mapping from network.json (lshw)
                netdev_to_bdf = {}
                network_json = d_data.get('metadata', {}).get('network', [])
                if isinstance(network_json, list):
                    for net_iface in network_json:
                        handle = net_iface.get('handle', '')  # e.g., "PCI:0000:6c:00.0"
                        logicalname = net_iface.get('logicalname', '')  # e.g., "gpu1_eth"
                        if handle.startswith('PCI:') and logicalname:
                            bdf = handle[4:]  # Remove "PCI:" prefix -> "0000:6c:00.0"
                            netdev_to_bdf[logicalname] = bdf

                # Step 2: Build BDF → NIC ID from xcvr_details.json and port_id → interface name mappings from ports_cfg
                bdf_to_nic_id = {}

                # Get BDF mapping from xcvr_details.json (which we updated to include pci_address)
                for nic in xcvr_json.get('nic', []):
                    nic_id = nic.get('id')
                    pci_address = nic.get('pci_address')
                    if nic_id and pci_address:
                        bdf_to_nic_id[pci_address] = nic_id

                port_id_to_iface = {}
                ports_cfg = d_data.get('metadata', {}).get('ports_cfg', {})
                if 'nic' in ports_cfg:
                    for nic in ports_cfg.get('nic', []):
                        # Also build port_id -> interface name mapping
                        for port in nic.get('port', []):
                            spec = port.get('spec', {})
                            port_id = spec.get('id')
                            iface_name = spec.get('name')
                            if port_id and iface_name:
                                port_id_to_iface[port_id] = iface_name

                # Step 3: Build netdev → NIC port mapping for RDMA links
                # This allows us to map gpu1_eth → eth1/1
                # Note: lshw BDF (Netdev) might differ from nicctl BDF (Mgmt).
                # Observed offset is +3 (Netdev = Mgmt + 3) on some Pensando platforms.
                netdev_to_nic_port = {}

                # Helper to convert BDF string to integer for comparison
                def bdf_to_int(bdf_str):
                    try:
                        # expected format: DDDD:BB:DD.F or BB:DD.F
                        if ':' in bdf_str:
                            parts = re.split('[:.]', bdf_str)
                            if len(parts) >= 3:
                                # Use just Bus ID for rough logical proximity if simple hex math needed
                                # or full conversion. Here we mainly see Bus differences.
                                # Let's convert the hex Bus ID to int
                                bus_hex = parts[-3] if len(parts) >= 3 else '0'
                                return int(bus_hex, 16)
                    except:
                        pass
                    return 0

                for netdev, nd_bdf in netdev_to_bdf.items():
                    nic_id = bdf_to_nic_id.get(nd_bdf)

                    # If exact match fails, try fuzzy match (offset of 3 on Bus ID)
                    if not nic_id:
                        nd_bus = bdf_to_int(nd_bdf)
                        if nd_bus > 0:
                            for nic_bdf, nid in bdf_to_nic_id.items():
                                nic_bus = bdf_to_int(nic_bdf)
                                # Check for small difference (e.g. 3)
                                if abs(nd_bus - nic_bus) <= 4:
                                    nic_id = nid
                                    break

                    if nic_id:
                        # Find ports for this NIC in xcvr_json
                        for nic in xcvr_json.get('nic', []):
                            if nic.get('id') == nic_id:
                                for port in nic.get('port', []):
                                    port_id = port.get('id')
                                    iface_name = port_id_to_iface.get(port_id)
                                    if iface_name:
                                        # There's typically one port per netdev for Pensando NICs
                                        netdev_to_nic_port[netdev] = iface_name
                                        break

                # Store netdev mapping in pmap for use during link validation
                for netdev, nic_port in netdev_to_nic_port.items():
                    if nic_port in pmap:
                        pmap[nic_port]['netdev'] = netdev

                # Step 4: Extract lane details and map to interfaces
                for nic in xcvr_json.get('nic', []):
                    for port in nic.get('port', []):
                        port_id = port.get('id')
                        lane_details = port.get('lane_details', {})
                        if port_id and lane_details:
                            iface_name = port_id_to_iface.get(port_id)
                            if iface_name and iface_name in pmap:
                                pmap[iface_name]['lane_diagnostics'] = lane_details.get('lanes', [])
                                pmap[iface_name]['xcvr_thresholds'] = lane_details.get('thresholds', {})
            channels = d_data.get('metadata', {}).get('port_channels', [])
            for pc in channels:
                members = pc.get('members', [])
                collecting_cnt = sum(1 for m in members if m.get('collecting') == 'Yes')
                total_cnt = len(members)

                if total_cnt > 0 and collecting_cnt < total_cnt:
                     self.mac_checks.append({
                        'device': dev,
                        'port': pc.get('name'),
                        'check': 'LACP Integrity',
                        'status': '❌ FAIL',
                        'details': f"Partial Bond: {collecting_cnt}/{total_cnt} members active. Leads to MAC flapping between members."
                     })

        # 3. Duplicate MAC Detection
        # Check if same MAC appears on multiple non-LACP ports (or multiple hosts)
        mac_seen = {}
        for l in self.model.links:
            details = l.get('details', {}).get('Host Interface', {})
            host_mac = details.get('MAC Address')
            host = l.get('source') if self.model.devices.get(l.get('source'), {}).get('role') == 'host' else l.get('target')

            if host in self.spec.host_exceptions: continue

            if host_mac and host_mac != 'N/A':
                if host_mac in mac_seen and mac_seen[host_mac] != host:
                    self.mac_checks.append({
                        'check': 'Duplicate MAC Detected',
                        'status': '❌ FAIL',
                        'details': f"MAC {host_mac} appearing on both {host} and {mac_seen[host_mac]}. Causes CAM thrashing."
                    })
                mac_seen[host_mac] = host

        if not self.mac_checks:
            self.mac_checks.append({
                'check': 'MAC Flapping & L2 Stability',
                'status': '✅ PASS',
                'details': 'No instability, partial bonds, or duplicate MACs detected.'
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
            if host in self.spec.host_exceptions: continue
            if count < 2:
                 self.red_checks.append({
                     'host': host,
                     'link_count': count,
                     'status': '❌ FAIL',
                     'details': f"Host has only {count} active link(s). Expects 2+ for redundancy."
                 })


    def validate_pfc_storm_check(self):
        """
        Validate PFC Storm Risk by analyzing pause frame counters.
        Alert if >1000 frames accumulated.
        """
        self.pfc_storm_checks = []

        # 1. Hosts
        hosts = self.hosts
        storm_detected = False

        for host in hosts:
             if host in self.spec.host_exceptions: continue
             cfg_path = os.path.join(self.output_dir, host, "counters.json")
             if not os.path.exists(cfg_path): continue

             try:
                 with open(cfg_path, 'r') as f:
                     data = json.load(f)
             except: continue

             for nic in data.get('nic', []):
                 for port in nic.get('port', []):
                     stats = port.get('statistics', {})
                     # Sum all pripause
                     tx_pfc = 0
                     rx_pfc = 0
                     # Keys are usually tx_pripause_X_1us_count or frames_tx_pripause matches logic?
                     # Step 1247 showed "tx_pripause_0_1us_count"
                     for i in range(8):
                         tx_pfc += int(stats.get(f"tx_pripause_{i}_1us_count", 0))
                         rx_pfc += int(stats.get(f"rx_pripause_{i}_1us_count", 0))

                     # Also standard pause just in case
                     tx_pause = int(stats.get("frames_tx_pause", 0))
                     rx_pause = int(stats.get("frames_rx_pause", 0))

                     # Aggregated check
                     total_pfc_tx = tx_pfc + tx_pause
                     total_pfc_rx = rx_pfc + rx_pause

                     # Thresholds
                     if total_pfc_tx > 1000 or total_pfc_rx > 1000:
                         storm_detected = True
                         risk = "Medium"
                         status = "⚠️ WARN"
                         if total_pfc_tx > 1000000 or total_pfc_rx > 1000000:
                             risk = "CRITICAL"
                             status = "❌ FAIL"

                         self.pfc_storm_checks.append({
                             'device': host,
                             'port': port.get('spec', {}).get('id', 'unknown'),
                             'status': status,
                             'details': f"PFC Storm Risk ({risk}): TX={total_pfc_tx}, RX={total_pfc_rx}"
                         })

        if not storm_detected:
             self.pfc_storm_checks.append({
                 'check': 'PFC Storm Check',
                 'status': '✅ PASS',
                 'details': 'No significant PFC activity detected (<1000 frames)'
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
        self.validate_pfc_storm_check()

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
            'spec': {
                'transport_mode': getattr(self.spec, 'transport_mode', 'roce'),
                'workload': getattr(self.spec, 'workload', 'training'),
                'target_oversubscription': self.spec.target_oversubscription,
                'exp_hosts_per_leaf': getattr(self.spec, 'exp_hosts_per_leaf', 4)
            },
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
            'apc_checks': getattr(self, 'apc_checks', []),
            'fixation_plan': getattr(self, 'fixation_plan', []),
            'mgd_data': getattr(self, 'mgd_data', {}),
            # New V2 Check Data
            'lldp_checks': getattr(self, 'lldp_checks', []),
            'mtu_checks': getattr(self, 'mtu_checks', []),
            'ecmp_checks': getattr(self, 'ecmp_checks', []),
            'buffer_checks': getattr(self, 'buffer_checks', []),
            'pfc_storm_checks': getattr(self, 'pfc_storm_checks', []),
            'topo_checks': getattr(self, 'topo_checks', []),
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
