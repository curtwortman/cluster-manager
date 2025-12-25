#!/usr/bin/env python3
import subprocess
import json
import re
import socket
import sys

def get_command_output(cmd):
    try:
        # Run command and capture output
        return subprocess.check_output(cmd, shell=True, stderr=subprocess.DEVNULL).decode('utf-8')
    except Exception:
        return ""

def parse_table(output):
    """
    Parses a fixed-width table.
    Assumes the second line is a separator line (e.g. "----  ----").
    Returns a list of dictionaries.
    """
    lines = output.splitlines()
    if len(lines) < 2:
        return []

    header = lines[0]
    separator = lines[1]

    # Check if separator looks like "-----  -----"
    if not re.match(r'^[\s\-]+$', separator):
        # Fallback: maybe no separator or different format?
        # Try to find the separator line
        found = False
        for i, line in enumerate(lines):
            if re.match(r'^[\s\-]+$', line) and len(line) > 5:
                header = lines[i-1]
                separator = lines[i]
                data_lines = lines[i+1:]
                found = True
                break
        if not found:
            return []
    else:
        data_lines = lines[2:]

    # Determine column spans from separator
    col_ranges = []
    for match in re.finditer(r'-+', separator):
        col_ranges.append((match.start(), match.end()))

    # Map headers to these ranges
    headers = []
    for start, end in col_ranges:
        h_name = header[start:end].strip()
        headers.append((h_name, start, end))

    results = []
    for line in data_lines:
        if not line.strip(): continue
        item = {}
        for h_name, start, end in headers:
            # For the last column, read until end of line
            val = line[start:end].strip()
            item[h_name] = val
        results.append(item)
    return results

def get_system_guid():
    try:
        # Try finding the MAC of eth0
        return get_command_output("cat /sys/class/net/eth0/address").strip()
    except:
        return "unknown"

def get_interface_macs():
    """
    Returns a dictionary of interface -> mac address using 'ip -br link'
    """
    macs = {}
    try:
        output = get_command_output("ip -br link")
        for line in output.splitlines():
            parts = line.split()
            if len(parts) >= 3:
                # Format: Interface Status MAC ...
                macs[parts[0]] = parts[2]
            else:
                 # Standard ip link fallback if -br not supported well
                 # But usually we can rely on -br in modern sonic/deb
                 pass
    except:
        pass
    return macs

def main():
    hostname = socket.gethostname()
    system_guid = get_system_guid()
    if not system_guid:
        system_guid = "unknown"

    # Get specific MACs for all interfaces
    iface_macs = get_interface_macs()

    ports_data = []

    # 1. Parse 'show ip interfaces'
    ip_out = get_command_output("show ip interfaces")
    ip_interfaces = parse_table(ip_out)

    # 2. Parse 'show lldp table'
    lldp_out = get_command_output("show lldp table")
    lldp_table = parse_table(lldp_out)

    # Create a lookup for LLDP
    lldp_map = {}
    for entry in lldp_table:
        local = entry.get('LocalPort') or entry.get('Interface')
        remote = entry.get('RemoteDevice') or entry.get('Device')
        remote_p = entry.get('RemotePort') or entry.get('Port')

        if local:
            lldp_map[local] = {'neighbor_host': remote, 'neighbor_port': remote_p}

    # Combine data
    # Let's collect ALL unique interfaces seen in either command.
    all_ifaces = set()
    for i in ip_interfaces:
        iface = i.get('Interface')
        if iface: all_ifaces.add(iface)
    for i in lldp_table:
        iface = i.get('LocalPort')
        if iface: all_ifaces.add(iface)

    # Also ensure eth0 is there if it wasn't in the lists (mgmt port)
    if 'eth0' not in all_ifaces and 'Management0' not in all_ifaces:
         pass

    final_ports = []

    # We need to map field names to uniform JSON keys
    for iface in sorted(list(all_ifaces)):
        # Determine GUID for this specific port
        # Use the specific interface MAC if available, else fallback to system GUID (eth0 MAC)
        port_guid = iface_macs.get(iface, system_guid)

        port_entry = {
            'host': hostname,
            'guid': port_guid,
            'port': iface
        }

        # Add IP info
        matching_ip = next((x for x in ip_interfaces if x.get('Interface') == iface), None)
        if matching_ip:
            ipv4 = matching_ip.get('IPv4 address/mask')
            if ipv4:
                port_entry['ip'] = ipv4

        # Add LLDP info
        if iface in lldp_map:
            port_entry.update(lldp_map[iface])

        final_ports.append(port_entry)

    # Output
    print(json.dumps({'ports': final_ports}, indent=2))

if __name__ == "__main__":
    main()
