#!/usr/bin/env python3
"""
Unified SONiC/Switch Data Parser
Handles counters, PFC, and matrix parsing with JSON/text support.

Usage:
    sonic_parser.py counters <input> <output>    # Parse interface counters
    sonic_parser.py pfc <input> <output>          # Parse PFC counters
    sonic_parser.py matrix <status> <ip> <counters> <output>  # Generate matrix
    sonic_parser.py port-info > output.json       # Generate port info
"""
import sys
import json
import re
import datetime
import subprocess


# ============================================================
# Utility Functions (from sonic_parser_utils.py)
# ============================================================

def try_parse_json(file_path):
    """Try to parse file as JSON with optional marker line support."""
    try:
        with open(file_path, 'r') as f:
            content = f.read().strip()

        # Handle marker lines from playbook output
        if content.startswith("Collected JSON format") or content.startswith("Using"):
            json_start = content.find('\n')
            if json_start > 0:
                content = content[json_start+1:].strip()

        return json.loads(content)
    except (json.JSONDecodeError, FileNotFoundError, ValueError):
        return None


def clean_ansi_codes(text):
    """Remove ANSI escape codes from text."""
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    return ansi_escape.sub('', text)


def clean_numeric_units(text):
    """Remove common units for easier numeric parsing."""
    text = re.sub(r'\s+[KMGT]?B/s', '', text, flags=re.IGNORECASE)
    text = re.sub(r'%', '', text)
    text = re.sub(r',', '', text)
    return text


def sanitize_numeric_value(value, default="0"):
    """Sanitize value to contain only numeric characters."""
    if not isinstance(value, str):
        value = str(value)
    sanitized = re.sub(r'[^\d\.]', '', value)
    return sanitized if sanitized else default


def parse_table_headers(header_line, min_spacing=2):
    """Parse table headers from CLI output."""
    headers = re.split(r'\s{' + str(min_spacing) + ',}', header_line.strip())
    if len(headers) < 2:
        headers = header_line.strip().split()
    return headers


def normalize_counter_key(key):
    """Normalize counter key names to standard format."""
    key_upper = key.upper().replace('/', '_').replace('-', '_').replace('.', '')

    mappings = {
        ('RX', 'ERR'): 'RX_ERR', ('TX', 'ERR'): 'TX_ERR',
        ('RX', 'DRP'): 'RX_DRP', ('RX', 'DROP'): 'RX_DRP',
        ('TX', 'DRP'): 'TX_DRP', ('TX', 'DROP'): 'TX_DRP',
        ('RX', 'OVR'): 'RX_OVR', ('RX', 'OVER'): 'RX_OVR',
        ('TX', 'OVR'): 'TX_OVR', ('TX', 'OVER'): 'TX_OVR',
        ('TX', 'OVR'): 'TX_OVR', ('TX', 'OVER'): 'TX_OVR',
        ('RX', 'SYM'): 'RX_SYM', ('RX', 'SYMBOL'): 'RX_SYM',
        ('RX', 'CRC'): 'RX_CRC',
    }

    for (prefix, suffix), standard_key in mappings.items():
        if prefix in key_upper and suffix in key_upper:
            return standard_key
    return key


def extract_counter_value(json_obj, *keys, default=0):
    """Extract counter value from JSON, trying multiple key names."""
    for key in keys:
        for try_key in [key, key.lower()]:
            if try_key in json_obj:
                try:
                    return int(json_obj[try_key])
                except (ValueError, TypeError):
                    pass
    return default


def find_table_header(lines, header_markers=None):
    """Find the index of table header line in CLI output."""
    if header_markers is None:
        header_markers = ['Port', 'Interface', 'IFACE', 'Rx', 'Tx']

    for i, line in enumerate(lines):
        line_strip = line.strip()
        if not line_strip or line_strip.startswith(("Command", "show", "Last cached")):
            continue
        if any(marker in line for marker in header_markers):
            return i
    return -1


# ============================================================
# Counter Parsing (from sonic_counters_parser.py)
# ============================================================

def normalize_json_counters(json_data):
    """Normalize SONiC JSON counter format."""
    normalized = []

    if isinstance(json_data, dict):
        for iface, counters in json_data.items():
            row = {
                'Interface': iface,
                'RX_ERR': str(extract_counter_value(counters, 'RX_ERR', 'rx_err')),
                'TX_ERR': str(extract_counter_value(counters, 'TX_ERR', 'tx_err')),
                'RX_DRP': str(extract_counter_value(counters, 'RX_DRP', 'rx_drp')),
                'TX_DRP': str(extract_counter_value(counters, 'TX_DRP', 'tx_drp')),
                'RX_OVR': str(extract_counter_value(counters, 'RX_OVR', 'rx_ovr')),
                'TX_OVR': str(extract_counter_value(counters, 'TX_OVR', 'tx_ovr')),
                'RX_SYM': str(extract_counter_value(counters, 'RX_SYM', 'rx_sym', 'rx_symbol')),
                'RX_CRC': str(extract_counter_value(counters, 'RX_CRC', 'rx_crc')),
            }
            normalized.append(row)
    elif isinstance(json_data, list):
        for item in json_data:
            row = {
                'Interface': item.get('interface', item.get('Interface', 'N/A')),
                'RX_ERR': str(extract_counter_value(item, 'RX_ERR', 'rx_err')),
                'TX_ERR': str(extract_counter_value(item, 'TX_ERR', 'tx_err')),
                'RX_DRP': str(extract_counter_value(item, 'RX_DRP', 'rx_drp')),
                'TX_DRP': str(extract_counter_value(item, 'TX_DRP', 'tx_drp')),
                'RX_OVR': str(extract_counter_value(item, 'RX_OVR', 'rx_ovr')),
                'TX_OVR': str(extract_counter_value(item, 'TX_OVR', 'tx_ovr')),
                'RX_SYM': str(extract_counter_value(item, 'RX_SYM', 'rx_sym', 'rx_symbol')),
                'RX_CRC': str(extract_counter_value(item, 'RX_CRC', 'rx_crc'))
            }
            normalized.append(row)

    return normalized


def parse_text_counters(lines):
    """Parse text format counters."""
    data = []
    start_idx = find_table_header(lines)
    if start_idx < 0:
        return []

    headers = parse_table_headers(lines[start_idx])

    for line in lines[start_idx+1:]:
        line = line.strip()
        if not line or line.startswith("-"):
            continue

        line = clean_ansi_codes(line)
        line = clean_numeric_units(line)
        parts = line.split()
        if not parts:
            continue

        row_dict = {}
        for i, header in enumerate(headers):
            key = normalize_counter_key(header)
            row_dict[key] = parts[i] if i < len(parts) else "0"

        for req_key in ['RX_ERR', 'TX_ERR', 'RX_DRP', 'TX_DRP', 'RX_OVR', 'TX_OVR']:
            if req_key not in row_dict:
                row_dict[req_key] = "0"
            else:
                row_dict[req_key] = sanitize_numeric_value(row_dict[req_key])

        data.append(row_dict)

    return data


def parse_counters(input_file, output_file):
    """Parse interface counters from JSON or text."""
    json_data = try_parse_json(input_file)

    if json_data:
        print(f"Detected JSON format in {input_file}")
        data = normalize_json_counters(json_data)
    else:
        print(f"Using text parsing for {input_file}")
        try:
            with open(input_file, 'r') as f:
                lines = f.readlines()
        except FileNotFoundError:
            print(f"Error: Input file {input_file} not found.")
            sys.exit(1)
        data = parse_text_counters(lines)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file} ({len(data)} interfaces)")


# ============================================================
# PFC Parsing (from sonic_pfc_parser.py)
# ============================================================

def normalize_json_pfc(json_data):
    """Normalize SONiC JSON PFC format."""
    normalized = []

    if isinstance(json_data, dict):
        for iface, counters in json_data.items():
            pfc_rx = pfc_tx = 0
            for key, value in counters.items():
                key_upper = key.upper()
                if 'RX' in key_upper and 'PFC' in key_upper:
                    pfc_rx += extract_counter_value({key: value}, key)
                elif 'TX' in key_upper and 'PFC' in key_upper:
                    pfc_tx += extract_counter_value({key: value}, key)
            normalized.append({"Port": iface, "PFC_RX": pfc_rx, "PFC_TX": pfc_tx})
    elif isinstance(json_data, list):
        for item in json_data:
            port = item.get('port', item.get('Port', item.get('interface', 'N/A')))
            pfc_rx = extract_counter_value(item, 'PFC_RX', 'pfc_rx')
            pfc_tx = extract_counter_value(item, 'PFC_TX', 'pfc_tx')

            if pfc_rx == 0 and pfc_tx == 0:
                for key, value in item.items():
                    key_upper = key.upper()
                    if 'RX' in key_upper and 'PFC' in key_upper:
                        pfc_rx += extract_counter_value({key: value}, key)
                    elif 'TX' in key_upper and 'PFC' in key_upper:
                        pfc_tx += extract_counter_value({key: value}, key)

            normalized.append({"Port": port, "PFC_RX": pfc_rx, "PFC_TX": pfc_tx})

    return normalized


def parse_text_pfc(lines):
    """Parse text format PFC counters."""
    data = []
    start_idx = find_table_header(lines, header_markers=['Port', 'Interface', 'Rx', 'Tx'])
    if start_idx < 0:
        return []

    headers = parse_table_headers(lines[start_idx])
    rx_indices = [i for i, h in enumerate(headers) if h.upper().startswith("RX")]
    tx_indices = [i for i, h in enumerate(headers) if h.upper().startswith("TX")]

    for line in lines[start_idx+1:]:
        line = line.strip()
        if not line or line.startswith("-"):
            continue

        parts = line.replace(',', '').split()
        if not parts:
            continue

        port = parts[0]
        pfc_rx = sum(float(parts[i]) for i in rx_indices if i < len(parts) and parts[i].replace('.', '').isdigit())
        pfc_tx = sum(float(parts[i]) for i in tx_indices if i < len(parts) and parts[i].replace('.', '').isdigit())

        data.append({"Port": port, "PFC_RX": int(pfc_rx), "PFC_TX": int(pfc_tx)})

    return data


def parse_pfc(input_file, output_file):
    """Parse PFC counters from JSON or text."""
    json_data = try_parse_json(input_file)

    if json_data:
        print(f"Detected JSON format in {input_file}")
        data = normalize_json_pfc(json_data)
    else:
        print(f"Using text parsing for {input_file}")
        try:
            with open(input_file, 'r') as f:
                lines = f.readlines()
        except FileNotFoundError:
            print(f"Error: Input file {input_file} not found.")
            sys.exit(1)
        data = parse_text_pfc(lines)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file} ({len(data)} interfaces)")


# ============================================================
# Matrix Parsing (from switch_matrix_parser.py)
# ============================================================

def parse_status(file_path):
    """Parse 'show interfaces status' output."""
    status_data = {}
    json_path = file_path.replace('.txt', '.json')
    json_data = try_parse_json(json_path)

    if json_data:
        for iface, data in json_data.items():
            status_data[iface] = {
                'link': data.get('oper', data.get('oper_state', 'N/A')),
                'admin': data.get('admin', data.get('admin_state', 'N/A')),
                'speed': data.get('speed', 'N/A'),
                'type': data.get('type', data.get('transceiver_type', 'N/A')),
                'lanes': data.get('lanes', 'N/A'),
                'mtu': data.get('mtu', 'N/A'),
                'fec': data.get('fec', 'N/A'),
                'alias': data.get('alias', 'N/A'),
                'vlan': data.get('vlan', 'N/A')
            }
        return status_data

    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        return status_data

    header_idx = find_table_header(lines, header_markers=['Interface', 'Port', 'Oper', 'Status'])
    if header_idx < 0:
        return status_data

    headers = parse_table_headers(lines[header_idx])

    for line in lines[header_idx+2:]:
        parts = line.split()
        if len(parts) >= 8:
            iface = parts[0]
            try:
                # Try to find indices for all fields
                oper_idx = headers.index("Oper")
                admin_idx = headers.index("Admin")
                speed_idx = headers.index("Speed")
                type_idx = headers.index("Type") if "Type" in headers else -1
                lanes_idx = headers.index("Lanes") if "Lanes" in headers else -1
                mtu_idx = headers.index("MTU") if "MTU" in headers else -1
                fec_idx = headers.index("FEC") if "FEC" in headers else -1
                alias_idx = headers.index("Alias") if "Alias" in headers else -1
                vlan_idx = headers.index("Vlan") if "Vlan" in headers else -1

                status_data[iface] = {
                    'link': parts[oper_idx],
                    'admin': parts[admin_idx],
                    'speed': parts[speed_idx],
                    'type': parts[type_idx] if type_idx >= 0 and type_idx < len(parts) else 'N/A',
                    'lanes': parts[lanes_idx] if lanes_idx >= 0 and lanes_idx < len(parts) else 'N/A',
                    'mtu': parts[mtu_idx] if mtu_idx >= 0 and mtu_idx < len(parts) else 'N/A',
                    'fec': parts[fec_idx] if fec_idx >= 0 and fec_idx < len(parts) else 'N/A',
                    'alias': parts[alias_idx] if alias_idx >= 0 and alias_idx < len(parts) else 'N/A',
                    'vlan': parts[vlan_idx] if vlan_idx >= 0 and vlan_idx < len(parts) else 'N/A'
                }
            except (ValueError, IndexError):
                # Fallback for non-standard format
                # Standard SONiC format: Interface Lanes Speed MTU FEC Alias Vlan Oper Admin Type
                # Positions: 0=Interface, 1=Lanes, 2=Speed, 3=MTU, 4=FEC, 5=Alias, 6=Vlan, 7=Oper, 8=Admin, 9=Type
                status_data[iface] = {
                    'link': parts[7] if len(parts) > 7 else 'N/A',
                    'admin': parts[8] if len(parts) > 8 else 'N/A',
                    'speed': parts[2] if len(parts) > 2 else 'N/A',
                    'type': parts[9] if len(parts) > 9 else 'N/A',
                    'lanes': parts[1] if len(parts) > 1 else 'N/A',
                    'mtu': parts[3] if len(parts) > 3 else 'N/A',
                    'fec': parts[4] if len(parts) > 4 else 'N/A',
                    'alias': parts[5] if len(parts) > 5 else 'N/A',
                    'vlan': parts[6] if len(parts) > 6 else 'N/A'
                }

    return status_data


def parse_ip(file_path):
    """Parse 'show ip interfaces' output."""
    ip_data = {}
    json_path = file_path.replace('.txt', '.json')
    json_data = try_parse_json(json_path)

    if json_data:
        for iface, data in json_data.items():
            ip_addr = data.get('ipv4', data.get('ip', 'N/A'))
            if isinstance(ip_addr, dict):
                ip_addr = list(ip_addr.keys())[0] if ip_addr else 'N/A'
            ip_data[iface] = ip_addr
        return ip_data

    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        return ip_data

    for line in lines:
        parts = line.split()
        if len(parts) >= 2 and parts[1].count('.') == 3 and '/' in parts[1]:
            ip_data[parts[0]] = parts[1]

    return ip_data


def parse_counters_for_matrix(file_path):
    """Parse counters for matrix generation."""
    counters_data = {}
    json_path = file_path.replace('.txt', '.json')
    json_data = try_parse_json(json_path)

    if json_data:
        for iface, data in json_data.items():
            counters_data[iface] = {
                'RX_ERR': str(extract_counter_value(data, 'RX_ERR', 'rx_err')),
                'TX_ERR': str(extract_counter_value(data, 'TX_ERR', 'tx_err')),
                'RX_DRP': str(extract_counter_value(data, 'RX_DRP', 'rx_drp')),
                'TX_DRP': str(extract_counter_value(data, 'TX_DRP', 'tx_drp')),
                'RX_OVR': str(extract_counter_value(data, 'RX_OVR', 'rx_ovr')),
                'TX_OVR': str(extract_counter_value(data, 'TX_OVR', 'tx_ovr')),
                'RX_OK': str(extract_counter_value(data, 'RX_OK', 'rx_ok')),
                'TX_OK': str(extract_counter_value(data, 'TX_OK', 'tx_ok')),
                'RX_BPS': str(extract_counter_value(data, 'RX_BPS', 'rx_bps')),
                'TX_BPS': str(extract_counter_value(data, 'TX_BPS', 'tx_bps')),
                'RX_UTIL': str(extract_counter_value(data, 'RX_UTIL', 'rx_util')),
                'RX_UTIL': str(extract_counter_value(data, 'RX_UTIL', 'rx_util')),
                'TX_UTIL': str(extract_counter_value(data, 'TX_UTIL', 'tx_util')),
                'RX_SYM': str(extract_counter_value(data, 'RX_SYM', 'rx_sym'))
            }
        return counters_data

    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        return counters_data

    header_idx = find_table_header(lines, header_markers=['IFACE', 'Interface', 'Port'])
    if header_idx < 0:
        return counters_data

    headers = parse_table_headers(lines[header_idx])
    header_map = {}
    for idx, h in enumerate(headers):
        key = normalize_counter_key(h)
        # Map all relevant keys
        if key in ['RX_ERR', 'TX_ERR', 'RX_DRP', 'TX_DRP', 'RX_OVR', 'TX_OVR', 'RX_OK', 'TX_OK', 'RX_BPS', 'TX_BPS', 'RX_UTIL', 'TX_UTIL', 'RX_SYM', 'RX_CRC']:
            header_map[key] = idx

    for line in lines[header_idx+2:]:
        line = clean_ansi_codes(line)
        line = clean_numeric_units(line)
        parts = line.split()
        if not parts:
            continue

        iface = parts[0]
        iface_counters = {}
        for key, idx in header_map.items():
            iface_counters[key] = sanitize_numeric_value(parts[idx]) if idx < len(parts) else "0"
        counters_data[iface] = iface_counters

    return counters_data


def parse_matrix(status_file, ip_file, counters_file, output_file):
    """Generate switch matrix from status, IP, and counter files."""
    status = parse_status(status_file)
    ips = parse_ip(ip_file)
    counters = parse_counters_for_matrix(counters_file)

    matrix = []
    all_ifaces = sorted(list(set(status.keys()) | set(ips.keys()) | set(counters.keys())))

    for iface in all_ifaces:
        if not iface.startswith("Ethernet"):
            continue

        row = {
            "interface": iface,
            "ip_address": ips.get(iface, "N/A"),
            "link_status": status.get(iface, {}).get('link', "N/A"),
            "admin_status": status.get(iface, {}).get('admin', "N/A"),
            "speed": status.get(iface, {}).get('speed', "N/A"),
            "type": status.get(iface, {}).get('type', "N/A"),
            "lanes": status.get(iface, {}).get('lanes', "N/A"),
            "mtu": status.get(iface, {}).get('mtu', "N/A"),
            "fec": status.get(iface, {}).get('fec', "N/A"),
            "alias": status.get(iface, {}).get('alias', "N/A"),
            "vlan": status.get(iface, {}).get('vlan', "N/A"),
            "RX_ERR": counters.get(iface, {}).get("RX_ERR", "0"),
            "TX_ERR": counters.get(iface, {}).get("TX_ERR", "0"),
            "RX_DRP": counters.get(iface, {}).get("RX_DRP", "0"),
            "TX_DRP": counters.get(iface, {}).get("TX_DRP", "0"),
            "RX_OVR": counters.get(iface, {}).get("RX_OVR", "0"),
            "TX_OVR": counters.get(iface, {}).get("TX_OVR", "0"),
            "RX_OK": counters.get(iface, {}).get("RX_OK", "0"),
            "TX_OK": counters.get(iface, {}).get("TX_OK", "0"),
            "RX_BPS": counters.get(iface, {}).get("RX_BPS", "0"),
            "TX_BPS": counters.get(iface, {}).get("TX_BPS", "0"),
            "RX_UTIL": counters.get(iface, {}).get("RX_UTIL", "0"),
            "TX_UTIL": counters.get(iface, {}).get("TX_UTIL", "0"),
            "RX_SYM": counters.get(iface, {}).get("RX_SYM", "0"),
            "RX_CRC": counters.get(iface, {}).get("RX_CRC", "0")
        }

        if row['link_status'].lower() == 'down':
            row['status'] = 'DOWN'
        else:
            is_bad = any(int(float(row[k])) > 0 for k in ['RX_ERR', 'TX_ERR', 'RX_DRP', 'TX_DRP', 'RX_OVR', 'TX_OVR', 'RX_SYM'])
            row['status'] = 'BAD' if is_bad else 'GOOD'

        matrix.append(row)

    with open(output_file, 'w') as f:
        json.dump(matrix, f, indent=2)
    print(f"Generated matrix with {len(matrix)} interfaces")


# ============================================================
# Port Info (from switch_port_info.py)
# ============================================================

def generate_port_info():
    """Generate port info JSON (SONiC command wrapper)."""
    try:
        result = subprocess.run(['show', 'interfaces', 'status'],
                              capture_output=True, text=True, timeout=30)
        print(json.dumps({"status": result.stdout}, indent=2))
    except Exception as e:
        print(json.dumps({"error": str(e)}, indent=2))
        sys.exit(1)


# ============================================================
# LLDP Parsing
# ============================================================

def parse_text_lldp(lines):
    """
    Parse 'show lldp neighbors --verbose' text output.
    SONiC style has indented blocks:
    ------------------------------------------------
    Interface:    Ethernet12, via: LLDP, RID: 506, ...
      Chassis:
        ChassisID:    mac 90:5a:08:9c:39:be
        SysName:      smci355-ccs-aus-g12-10.cs-aus.dcgpu
        SysDescr:     Ubuntu 22.04.5 LTS Linux...
        MgmtIP:       172.17.0.1
      Port:
        PortID:       mac 04:90:81:63:dc:f8
        PortDescr:    enp9s0
        TTL:          120
    """
    data = []
    entry = {}
    in_chassis = False
    in_port = False

    for line in lines:
        if line.startswith("Interface:"):
            # Save previous entry if exists
            if entry.get('local_if'):
                # Resolve remote port priority
                rid = entry.get('_remote_port_id')
                rdesc = entry.get('_port_descr')
                if rid and str(rid).startswith('Ethernet'):
                    entry['remote_port'] = rid
                elif rdesc:
                    entry['remote_port'] = rdesc
                elif rid:
                    entry['remote_port'] = rid

                # Cleanup temp keys
                entry.pop('_remote_port_id', None)
                entry.pop('_port_descr', None)

                data.append(entry)

            # Start new entry
            entry = {'details': {}}
            in_chassis = False
            in_port = False
            remote_port_id = None
            remote_port_desc = None

            # Parse interface name: "Interface:    Ethernet12, via: LLDP, ..."
            parts = line.split(',')
            if parts:
                iface_part = parts[0].split(':')
                if len(iface_part) > 1:
                    entry['local_if'] = iface_part[1].strip()
                    entry['details']['Interface Line'] = line.strip()

        # Check for section markers
        elif line.strip() == "Chassis:":
            in_chassis = True
            in_port = False

        elif line.strip() == "Port:":
            in_chassis = False
            in_port = True

        # Parse Chassis section attributes
        elif in_chassis and ':' in line:
            stripped = line.strip()
            parts = stripped.split(':', 1)
            if len(parts) > 1:
                key = parts[0].strip()
                val = parts[1].strip()
                entry['details'][f"Chassis {key}"] = val

                if key == "SysName":
                    entry['remote_device'] = val
                elif key == "SysDescr":
                    entry['remote_desc'] = val
                elif key == "MgmtIP" and 'mgmt_ip' not in entry:
                    entry['mgmt_ip'] = val

        # Parse Port section attributes
        elif in_port and ':' in line:
            stripped = line.strip()
            parts = stripped.split(':', 1)
            if len(parts) > 1:
                key = parts[0].strip()
                val = parts[1].strip()
                entry['details'][f"Port {key}"] = val

                if key == "PortDescr":
                    entry['_port_descr'] = val
                elif key == "PortID":
                    # Clean ID
                    pid = val
                    if val.startswith("ifname "):
                        pid = val.replace("ifname ", "").strip()
                    elif val.startswith("local "):
                        pid = val.replace("local ", "").strip()

                    # Store if not MAC or if explicitly needed
                    if not pid.startswith("mac "):
                        entry['_remote_port_id'] = pid

    # Save last entry
    if entry.get('local_if'):
        # Resolve remote port priority
        rid = entry.get('_remote_port_id')
        rdesc = entry.get('_port_descr')
        if rid and str(rid).startswith('Ethernet'):
            entry['remote_port'] = rid
        elif rdesc:
            entry['remote_port'] = rdesc
        elif rid:
            entry['remote_port'] = rid

        # Cleanup temp keys
        entry.pop('_remote_port_id', None)
        entry.pop('_port_descr', None)

        data.append(entry)

    return data

def parse_lldp(input_file, output_file):
    """Parse LLDP neighbors from text."""
    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: Input file {input_file} not found.")
        sys.exit(1)

    data = parse_text_lldp(lines)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file} ({len(data)} neighbors)")


def parse_text_ios_lldp(lines):
    """
    Parse Cisco IOS 'show lldp neighbors detail' text output.
    """
    data = []
    entry = {'details': {}}

    # regex for "Local Intf: Gi1/0/1" or "Local Interface: GigabitEthernet1/0/1" or "Local Port id: Eth1/1/1"
    local_intf_re = re.compile(r'Local (?:Int(?:erface|f)|Port id):\s+(.+)', re.IGNORECASE)

    for line in lines:
        line = line.strip()
        if not line: continue

        # Detect new block via Separator or Duplicate Fields
        # If we encounter a key that is already in the current entry, it implies a new neighbor block.
        start_new_entry = False

        if line.startswith('-----'):
            # Separator often precedes a block, but let's be careful not to create empty entries
            # If we utilize separators, we should flag that next data line starts entry.
            # But duplicate key detection is more robust against formatting variations.
            pass

        # Check for field triggers
        is_chassis_line = line.lower().startswith('chassis id:')
        is_local_intf_match = local_intf_re.match(line)

        # If we see Chassis ID and we ALREADY have one, it's a new entry
        if is_chassis_line and 'Chassis ChassisID' in entry['details']:
            start_new_entry = True

        # If we see Local Intf and we ALREADY have one, it's a new entry
        if is_local_intf_match and 'local_if' in entry:
            start_new_entry = True

        if start_new_entry:
            # Save previous
            if entry.get('local_if') and (entry.get('remote_device') or entry.get('remote_port')):
                data.append(entry)
            entry = {'details': {}}

        # Parse fields
        # Local Interface
        if is_local_intf_match:
            entry['local_if'] = is_local_intf_match.group(1).strip()
            continue

        # Chassis ID (Standard Field)
        if is_chassis_line:
             parts = line.split(':', 1)
             if len(parts) > 1:
                 entry['details']['Chassis ChassisID'] = parts[1].strip()
             continue

        if ':' in line:
            parts = line.split(':', 1)
            key = parts[0].strip()
            val = parts[1].strip()

            # Map common IOS fields to SONiC-like structure (for compatibility with fabric_discovery.py)
            if key.lower() == 'port id':
                entry['details']['Port PortID'] = val
                entry['remote_port'] = val
            elif key.lower() == 'port description':
                entry['details']['Port PortDescr'] = val
            elif key.lower() == 'system name':
                entry['details']['Chassis SysName'] = val
                entry['remote_device'] = val
            elif key.lower() == 'system description':
                # Sys desc usually spans multiple lines in IOS, simplified here or needs multi-line handling
                entry['details']['Chassis SysDescr'] = val
                entry['remote_desc'] = val
            elif key.lower() == 'time remaining':
                entry['details']['TTL'] = val
            elif key.lower() == 'management address':
                 entry['details']['Chassis MgmtIP'] = val
                 entry['mgmt_ip'] = val
            elif key.lower() == 'ip':
                entry['details']['Chassis MgmtIP'] = val
                entry['mgmt_ip'] = val

            # Store raw in details too just in case
            entry['details'][f"IOS {key}"] = val

    # Save last entry
    if entry.get('local_if') and (entry.get('remote_device') or entry.get('remote_port')):
        data.append(entry)

    return data


def parse_ios_lldp(input_file, output_file):
    """Parse IOS LLDP neighbors from text."""
    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: Input file {input_file} not found.")
        sys.exit(1)

    data = parse_text_ios_lldp(lines)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file} ({len(data)} neighbors)")


# ============================================================
# Buffer Profile Parsing
# ============================================================

def parse_text_buffer_profile(lines):
    """Parse 'show buffer profile' text output."""
    profiles = []
    # Skip header lines until we see the table
    start_idx = find_table_header(lines, header_markers=['Profile', 'Pool', 'Size', 'Threshold'])
    if start_idx < 0:
        return []

    headers = parse_table_headers(lines[start_idx])

    for line in lines[start_idx+1:]:
        line = line.strip()
        if not line or line.startswith("-"): continue

        parts = line.split()
        if len(parts) >= 2:
            profiles.append({
                "profile": parts[0],
                "pool": parts[1] if len(parts) > 1 else "",
                "size": parts[2] if len(parts) > 2 else "0",
                "type": parts[3] if len(parts) > 3 else "static",
                "mode": parts[4] if len(parts) > 4 else "rw",
            })
    return profiles

def parse_buffer(input_file, output_file):
    """Parse buffer profile from text."""
    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: Input file {input_file} not found.")
        sys.exit(1)

    data = parse_text_buffer_profile(lines)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file}")


# ============================================================
# WRED Policy Parsing
# ============================================================

def parse_text_wred(lines):
    """Parse 'show qos wred-policy' output."""
    policies = {}
    current_policy = None

    for line in lines:
        line = line.strip()
        if not line: continue

        if line.startswith("Policy"):
            current_policy = line.split()[-1]
            policies[current_policy] = {}
        elif current_policy and "Green" in line:
            # Green: min 100 KB, max 300 KB, drop 50%
            parts = line.split(',')
            color_data = {}
            for part in parts:
                p = part.strip().split()
                if len(p) >= 2:
                    color_data[p[0]] = p[1]
            policies[current_policy]['green'] = color_data
        elif current_policy and "Yellow" in line:
            parts = line.split(',')
            color_data = {}
            for part in parts:
                p = part.strip().split()
                if len(p) >= 2:
                    color_data[p[0]] = p[1]
            policies[current_policy]['yellow'] = color_data
        elif current_policy and "Red" in line:
            parts = line.split(',')
            color_data = {}
            for part in parts:
                p = part.strip().split()
                if len(p) >= 2:
                    color_data[p[0]] = p[1]
            policies[current_policy]['red'] = color_data

    return policies

def parse_wred(input_file, output_file):
    """Parse WRED policy from text."""
    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: Input file {input_file} not found.")
        sys.exit(1)

    data = parse_text_wred(lines)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file}")


# ============================================================
# Transceiver Detail Parsing
# ============================================================

def parse_text_xcvr(lines):
    """
    Parse 'show interface transceiver eeprom --dom' output.
    Captures all fields including MonitorData and ThresholdData.
    """
    interfaces = {}
    current_iface = None
    current_section = None  # Track sections like MonitorData, ThresholdData

    for line in lines:
        line_clean = line.strip()
        if not line_clean: continue

        # New interface start: "Ethernet256: SFP EEPROM detected"
        if line_clean.startswith("Ethernet") and ':' in line_clean:
            current_iface = line_clean.split(':')[0]
            interfaces[current_iface] = {}
            current_section = None
            continue

        if not current_iface: continue

        # Detect section headers (no colon, ends with colon in actual format)
        # MonitorData:, ThresholdData:, Application Advertisement:, etc.
        if line_clean.endswith(':') and not line_clean.count(':') > 1:
            # This is a section header
            section_name = line_clean.rstrip(':').strip()
            current_section = section_name
            interfaces[current_iface][section_name] = {}
            continue

        # Parse Key: Value pairs
        if ':' in line_clean:
            parts = line_clean.split(':', 1)
            key = parts[0].strip()
            val = parts[1].strip()

            # Determine where to store the value
            if current_section:
                target = interfaces[current_iface][current_section]
            else:
                target = interfaces[current_iface]

            # Store the value (preserve original with unit)
            target[key] = val

    return interfaces

def parse_xcvr(input_file, output_file):
    """Parse Transceiver Details."""
    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: Input file {input_file} not found.")
        sys.exit(1)

    data = parse_text_xcvr(lines)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file}")


# ============================================================
# PFC Config Parsing
# ============================================================

def parse_text_pfc_config(lines):
    """
    Parse 'show pfc priority' output.
    Format:
    Interface    Lossless priorities
    -----------  ---------------------
    Ethernet0    N/A
    Ethernet4    3,4
    """
    config = []
    # Header usually: Interface    Lossless priorities
    start_idx = find_table_header(lines, header_markers=['Interface', 'Lossless'])

    if start_idx < 0:
        return []

    for line in lines[start_idx+2:]:
        parts = line.split()
        if not parts: continue

        # Simple column parsing:
        # parts[0] = Interface
        # parts[1] = Priorities (or N/A)
        # Note: Valid priorities might be "3,4", so one token.

        if len(parts) >= 2:
            iface = parts[0]
            prio = parts[1]

            admin_status = "Disabled"
            if prio != "N/A":
                admin_status = "Enabled"

            config.append({
                "interface": iface,
                "admin_mode": admin_status,
                "priority": prio
            })
    return config

def parse_pfc_config(input_file, output_file):
    """Parse PFC Config from text."""
    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: Input file {input_file} not found.")
        sys.exit(1)

    data = parse_text_pfc_config(lines)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file}")

def parse_queue(input_file, output_file):
    """Parse queue counters from JSON or text."""
    json_data = try_parse_json(input_file)

    if json_data:
        print(f"Detected JSON format in {input_file}")
        data = normalize_json_queue(json_data)
    else:
        print(f"Using text parsing for {input_file}")
        try:
            with open(input_file, 'r') as f:
                lines = f.readlines()
        except FileNotFoundError:
            print(f"Error: Input file {input_file} not found.")
            sys.exit(1)
        data = parse_text_queue(lines)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file} ({len(data)} entries)")

def normalize_json_queue(json_data):
    """Normalize SONiC JSON queue counter format."""
    normalized = []
    # Handle list of dicts (common in some SONiC versions)
    if isinstance(json_data, list):
        for item in json_data:
            normalized.append(item)
    # Handle dict of dicts (e.g. Ethernet0:0 as key)
    elif isinstance(json_data, dict):
        for key, stats in json_data.items():
            parts = key.split(':')
            if len(parts) >= 2:
                iface = parts[0]
                queue = parts[-1]
            else:
                iface = key
                queue = "N/A"

            # Create a flattened row, preserving existing keys but standardizing some
            row = {"Interface": iface, "TxQ": queue}
            for k, v in stats.items():
                row[k] = str(v)
            normalized.append(row)
    return normalized

def parse_text_queue(lines):
    """Parse text format queue counters."""
    data = []
    start_idx = find_table_header(lines)
    if start_idx < 0:
        return []

    headers = parse_table_headers(lines[start_idx])

    # Identify key column indices
    port_idx = -1
    txq_idx = -1

    for i, h in enumerate(headers):
        if h.lower() == 'port':
            port_idx = i
        elif h.lower() == 'txq':
            txq_idx = i

    for line in lines[start_idx+1:]:
        line = line.strip()
        if not line or line.startswith("-"):
            continue

        line = clean_ansi_codes(line)
        line = clean_numeric_units(line)
        parts = line.split()
        if not parts:
            continue

        row_dict = {}
        for i, header in enumerate(headers):
            key = normalize_counter_key(header)
            # Basic mapping
            if i < len(parts):
                row_dict[key] = parts[i]
            else:
                row_dict[key] = "0"

        # Ensure we have Interface and TxQ
        if port_idx != -1 and port_idx < len(parts):
             row_dict['Interface'] = parts[port_idx]
        if txq_idx != -1 and txq_idx < len(parts):
             row_dict['TxQ'] = parts[txq_idx]

        data.append(row_dict)

    return data

def generate_metrics_summary(counters_file, queue_file, output_file):
    """Generate a summary text file from parsed counters and queue data."""
    try:
        with open(counters_file, 'r') as f:
            counters = json.load(f)
        with open(queue_file, 'r') as f:
            queues = json.load(f)
    except Exception as e:
        print(f"Error loading input files: {e}")
        return

    summary = []
    summary.append("=== Switch Metrics Summary ===")
    summary.append(f"Generated at: {datetime.datetime.now().isoformat()}\\n")

    # Interface Health
    issues_found = False
    summary.append("--- Interface Issues (Drops/Errors) ---")
    header_fmt = "{:<15} {:<10} {:<10} {:<10} {:<10}"
    summary.append(header_fmt.format("Interface", "Rx_Err", "Tx_Err", "Rx_Drp", "Tx_Drp"))
    summary.append("-" * 60)

    for iface in counters:
        name = iface.get('Interface', 'Unknown')
        rx_err = float(iface.get('RX_ERR', '0').replace(',',''))
        tx_err = float(iface.get('TX_ERR', '0').replace(',',''))
        rx_drp = float(iface.get('RX_DRP', '0').replace(',',''))
        tx_drp = float(iface.get('TX_DRP', '0').replace(',',''))

        if rx_err > 0 or tx_err > 0 or rx_drp > 0 or tx_drp > 0:
            issues_found = True
            summary.append(header_fmt.format(name, int(rx_err), int(tx_err), int(rx_drp), int(tx_drp)))

    if not issues_found:
        summary.append("No interface errors or drops detected.")
    summary.append("")

    # Queue Congestion
    congestion_found = False
    summary.append("--- Queue Congestion (Drops/Watermarks) ---")
    # Dynamic header detection for queue stats often involves 'Drop' or 'Watermark'
    q_header_fmt = "{:<15} {:<5} {:<15} {:<15}"
    summary.append(q_header_fmt.format("Interface", "Q", "Drops", "Watermark"))
    summary.append("-" * 60)

    for q in queues:
        name = q.get('Interface', 'Unknown')
        txq = q.get('TxQ', 'N/A')

        # Try to find drop/watermark keys
        drops = 0
        watermark = 0

        for k, v in q.items():
            k_lower = k.lower()
            if 'drop' in k_lower and 'pkt' in k_lower:
                try:
                    drops += float(v.strip().replace(',',''))
                except ValueError:
                    pass
            if 'watermark' in k_lower and 'byte' in k_lower:
                try:
                    watermark = max(watermark, float(v.strip().replace(',','')))
                except ValueError:
                    pass

        if drops > 0 or watermark > 0:
            congestion_found = True
            summary.append(q_header_fmt.format(name, txq, int(drops), int(watermark)))

    if not congestion_found:
        summary.append("No queue congestion detected (0 drops, 0 watermark).")

    with open(output_file, 'w') as f:
        f.write("\\n".join(summary))
    print(f"Summary generated at {output_file}")

# ============================================================
# Main Entry Point
# ============================================================


# ============================================================
# IOS/NX-OS Parsing Extensions
# ============================================================

def parse_text_ios_bgp(lines):
    result = {'neighbors': [], 'total_neighbors': 0, 'established': 0, 'idle': 0}
    for line in lines:
        parts = line.split()
        if len(parts) >= 10 and '.' in parts[0] and parts[2].isdigit():
             # Neighbor V AS MsgRcvd MsgSent TblVer InQ OutQ Up/Down State/PfxRcd
             peer = parts[0]
             asn = parts[2]
             state_field = parts[-1]

             state = "Established" if state_field.isdigit() else state_field

             result['neighbors'].append({
                 'neighbor': peer,
                 'as': asn,
                 'state': state,
                 'pfx_rcd': state_field if state_field.isdigit() else "0",
                 'up_down': parts[-2]
             })

    result['total_neighbors'] = len(result['neighbors'])
    result['established'] = len([n for n in result['neighbors'] if n['state'] == 'Established'])
    result['idle'] = len([n for n in result['neighbors'] if n['state'].lower() == 'idle'])
    return result

def parse_ios_bgp(input_file, output_file):
    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except:
        lines = []
    data = parse_text_ios_bgp(lines)
    with open(output_file, 'w') as f:
        import json
        json.dump(data, f, indent=2)

def parse_text_ios_status(lines):
    data = {}
    start = False
    for line in lines:
        if 'Port' in line and 'Status' in line:
            start = True
            continue
        if not start: continue
        if line.startswith('---'): continue
        if not line.strip(): continue

        parts = line.split()
        if len(parts) >= 4:
            port = parts[0]
            data[port] = {
                'interface': port,
                'status': parts[2],
                'vlan': parts[3],
                'speed': parts[5] if len(parts) > 5 else 'N/A',
                'type': parts[6] if len(parts) > 6 else 'N/A'
            }
    return data

def parse_text_ios_counters(lines):
    data = {}
    current_headers = []

    for line in lines:
        line = line.strip()
        if not line or line.startswith('---'): continue

        if 'Port' in line:
            current_headers = line.split()
            continue

        parts = line.split()
        if not parts or not current_headers: continue

        port = parts[0]
        if port not in data: data[port] = {'Interface': port}

        for i, val in enumerate(parts[1:]):
            h_idx = i + 1
            if h_idx < len(current_headers):
                header = current_headers[h_idx]
                if header == 'InOctets': data[port]['RX_OK'] = val
                elif header == 'OutOctets': data[port]['TX_OK'] = val
                elif header == 'InDiscards': data[port]['RX_DRP'] = val
                elif header == 'InErrors': data[port]['RX_ERR'] = val
                elif header == 'OutErrors': data[port]['TX_ERR'] = val
                elif header == 'InUcastPkts': data[port]['RX_PKT'] = val
                elif header == 'OutUcastPkts': data[port]['TX_PKT'] = val

    return list(data.values())

def parse_ios_counters(input_file, output_file):
    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except:
        lines = []
    data = parse_text_ios_counters(lines)
    with open(output_file, 'w') as f:
        import json
        json.dump(data, f, indent=2)

def parse_ios_matrix(status_file, counters_file, output_file):
    try:
        with open(status_file, 'r') as f:
            lines1 = f.readlines()
        with open(counters_file, 'r') as f:
            lines2 = f.readlines()
    except:
        lines1 = []
        lines2 = []

    status_data = parse_text_ios_status(lines1)
    counter_data = parse_text_ios_counters(lines2)
    counter_map = {c['Interface']: c for c in counter_data}

    matrix = []
    for port, s in status_data.items():
        c = counter_map.get(port, {})
        row = {
            'interface': port,
            'link_status': s['status'],
            'speed': s['speed'],
            'type': s['type'],
            'vlan': s['vlan'],
            'RX_ERR': c.get('RX_ERR', '0'),
            'TX_ERR': c.get('TX_ERR', '0'),
            'RX_DRP': c.get('RX_DRP', '0'),
            'TX_DRP': c.get('TX_DRP', '0'),
            'status': 'GOOD'
        }
        # Determine Status
        if row['link_status'] not in ['connected', 'up']:
             row['status'] = 'DOWN'
        elif int(row['RX_ERR']) > 0 or int(row['TX_ERR']) > 0:
             row['status'] = 'BAD'

        matrix.append(row)

    with open(output_file, 'w') as f:
        import json
        json.dump(matrix, f, indent=2)

def parse_ios_xcvr(input_file, output_file):
    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except:
        lines = []

    data = {}
    current_iface = None

    intf_re = re.compile(r'^(?:GigabitEthernet|TenGigabitEthernet|TwentyFiveGigE|FortyGigabitEthernet|HundredGigE|Ethernet|FastEthernet|Gi|Te|Hu|Et|Fa)[\d/]+')

    for line in lines:
        line = line.strip()
        if intf_re.match(line):
            current_iface = line
        elif current_iface:
            # Look for Temperature Row: "Temperature   33.7 C ..."
            # Ensure we don't match headers
            if 'Temperature' in line and 'C' in line and not line.startswith('Current'):
                 parts = line.split()
                 try:
                     # Find first number ending in C or number followed by C
                     # Simple approach: look for parts
                     idx = -1
                     for i, p in enumerate(parts):
                         if 'Temperature' in p: idx = i

                     if idx != -1 and len(parts) > idx + 1:
                         temp = parts[idx+1] # basic assumption: Value matches
                         # Handle "33.7 C" vs "33.7C"
                         if temp == 'C' and len(parts) > idx+2:
                              # idx+1 was empty? No, likely parts split "33.7" "C"
                              # Actually if "Temperature" is key, value is next.
                              # If split by space: ["Temperature", "33.7", "C", ...]
                              temp = parts[idx+1]

                         if current_iface not in data: data[current_iface] = {}
                         if 'MonitorData' not in data[current_iface]:
                             data[current_iface]['MonitorData'] = {}
                         data[current_iface]['MonitorData']['Temperature'] = temp

                         current_iface = None
                 except:
                     pass

    # Return dictionary keyed by interface, not a list
    with open(output_file, 'w') as f:
        import json
        json.dump(data, f, indent=2)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    command = sys.argv[1]

    if command == "counters":
        if len(sys.argv) != 4:
            print("Usage: sonic_parser.py counters <input> <output>")
            sys.exit(1)
        parse_counters(sys.argv[2], sys.argv[3])

    elif command == "pfc":
        parse_pfc(sys.argv[2], sys.argv[3])

    elif command == "matrix":
        parse_matrix(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])

    elif command == "port-info":
        generate_port_info()

    elif command == "lldp":
        parse_lldp(sys.argv[2], sys.argv[3])

    elif command == "ios-lldp":
        parse_ios_lldp(sys.argv[2], sys.argv[3])

    elif command == "buffer":
        parse_buffer(sys.argv[2], sys.argv[3])

    elif command == "wred":
        parse_wred(sys.argv[2], sys.argv[3])

    elif command == "xcvr":
        parse_xcvr(sys.argv[2], sys.argv[3])

    elif command == "bgp":
        parse_bgp(sys.argv[2], sys.argv[3])

    elif command == "pfc_config":
        parse_pfc_config(sys.argv[2], sys.argv[3])

    elif command == "queue":
        parse_queue(sys.argv[2], sys.argv[3])

    elif command == "metrics_summary":
        generate_metrics_summary(sys.argv[2], sys.argv[3], sys.argv[4])

    # --- IOS Extensions ---
    elif command == "ios-bgp":
        parse_ios_bgp(sys.argv[2], sys.argv[3])

    elif command == "ios-counters":
        parse_ios_counters(sys.argv[2], sys.argv[3])

    elif command == "ios-matrix":
        parse_ios_matrix(sys.argv[2], sys.argv[3], sys.argv[4])

    elif command == "ios-xcvr":
        parse_ios_xcvr(sys.argv[2], sys.argv[3])

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
