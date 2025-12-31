#!/usr/bin/env python3
import sys
import json
import re

def parse_status(file_path):
    """Parse 'show interfaces status' output."""
    status_data = {}
    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()

        # Find header
        header_idx = -1
        for i, line in enumerate(lines):
            if ("Interface" in line or "Port" in line) and ("Oper" in line or "Status" in line):
                header_idx = i
                break

        if header_idx == -1:
            return status_data

        for line in lines[header_idx+2:]:
            parts = line.split()
            if len(parts) >= 8:
                iface = parts[0]
                # EthernetX: { 'link': 'up/down', 'speed': '400G' }
                # show interfaces status columns: Interface, Lane, Alias, Vlan, Oper, Admin, Type, Asym, Speed
                # Wait, columns might vary. Let's look at split.
                # Example: Ethernet0    0    Ethernet0    10    up    up    400G    N/A    400G
                # Actually $7 is Oper, $8 is Admin? No, $5 is Oper, $6 is Admin in some versions.
                # Let's find index by header.
                headers = lines[header_idx].split()
                try:
                    oper_idx = headers.index("Oper")
                    speed_idx = headers.index("Speed")
                    status_data[iface] = {
                        'link': parts[oper_idx],
                        'speed': parts[speed_idx]
                    }
                except ValueError:
                    # Fallback
                    status_data[iface] = {
                        'link': parts[4],
                        'speed': parts[8] if len(parts) > 8 else parts[-1]
                    }
    except Exception as e:
        print(f"Error parsing status: {e}", file=sys.stderr)
    return status_data

def parse_ip(file_path):
    """Parse 'show ip interfaces' output."""
    ip_data = {}
    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()

        for line in lines:
            parts = line.split()
            # Ethernet0             10.0.0.1/31             up/up
            if len(parts) >= 2 and parts[1].count('.') == 3 and '/' in parts[1]:
                iface = parts[0]
                ip_data[iface] = parts[1]
    except Exception as e:
        print(f"Error parsing IP: {e}", file=sys.stderr)
    return ip_data

def parse_counters(file_path):
    """Parse 'show interfaces counters' output."""
    counters_data = {}
    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()

        # Use simple whitespace split after headers
        header_idx = -1
        for i, line in enumerate(lines):
            if "IFACE" in line or "Interface" in line or "Port" in line:
                header_idx = i
                break

        if header_idx == -1:
            return counters_data

        headers = lines[header_idx].split()
        # Normalize headers to map indices
        header_map = {}
        for idx, h in enumerate(headers):
            h_upper = h.upper().replace('/', '_').replace('-', '_')
            if 'RX' in h_upper and 'ERR' in h_upper: header_map['RX_ERR'] = idx
            elif 'TX' in h_upper and 'ERR' in h_upper: header_map['TX_ERR'] = idx
            elif 'RX' in h_upper and ('DRP' in h_upper or 'DROP' in h_upper): header_map['RX_DRP'] = idx
            elif 'TX' in h_upper and ('DRP' in h_upper or 'DROP' in h_upper): header_map['TX_DRP'] = idx
            elif 'RX' in h_upper and ('OVR' in h_upper or 'OVER' in h_upper): header_map['RX_OVR'] = idx
            elif 'TX' in h_upper and ('OVR' in h_upper or 'OVER' in h_upper): header_map['TX_OVR'] = idx

        for line in lines[header_idx+2:]:
            parts = line.split()
            if not parts: continue
            iface = parts[0]
            iface_counters = {}
            for key, idx in header_map.items():
                if idx < len(parts):
                    # Sanitize value
                    val = re.sub(r'[^\d\.]', '', parts[idx])
                    iface_counters[key] = val or "0"
                else:
                    iface_counters[key] = "0"
            counters_data[iface] = iface_counters
    except Exception as e:
        print(f"Error parsing counters: {e}", file=sys.stderr)
    return counters_data

def main():
    if len(sys.argv) < 5:
        print("Usage: switch_matrix_parser.py <status_file> <ip_file> <counters_file> <output_json>")
        sys.exit(1)

    status_file = sys.argv[1]
    ip_file = sys.argv[2]
    counters_file = sys.argv[3]
    output_json = sys.argv[4]

    status = parse_status(status_file)
    ips = parse_ip(ip_file)
    counters = parse_counters(counters_file)

    # Merge all data
    matrix = []
    # Use all discovered interfaces
    all_ifaces = sorted(list(set(status.keys()) | set(ips.keys()) | set(counters.keys())))

    for iface in all_ifaces:
        if not iface.startswith("Ethernet"):
            continue

        row = {
            "interface": iface,
            "ip_address": ips.get(iface, "N/A"),
            "link_status": status.get(iface, {}).get('link', "N/A"),
            "speed": status.get(iface, {}).get('speed', "N/A"),
            "RX_ERR": counters.get(iface, {}).get("RX_ERR", "0"),
            "TX_ERR": counters.get(iface, {}).get("TX_ERR", "0"),
            "RX_DRP": counters.get(iface, {}).get("RX_DRP", "0"),
            "TX_DRP": counters.get(iface, {}).get("TX_DRP", "0"),
            "RX_OVR": counters.get(iface, {}).get("RX_OVR", "0"),
            "TX_OVR": counters.get(iface, {}).get("TX_OVR", "0")
        }

        # Determine status
        if row['link_status'].lower() == 'down':
            row['status'] = 'DOWN'
        else:
            is_bad = (int(float(row['RX_ERR'])) > 0 or
                      int(float(row['TX_ERR'])) > 0 or
                      int(float(row['RX_DRP'])) > 0 or
                      int(float(row['TX_DRP'])) > 0 or
                      int(float(row['RX_OVR'])) > 0 or
                      int(float(row['TX_OVR'])) > 0)

            row['status'] = 'BAD' if is_bad else 'GOOD'
        matrix.append(row)

    with open(output_json, 'w') as f:
        json.dump(matrix, f, indent=2)

if __name__ == "__main__":
    main()
