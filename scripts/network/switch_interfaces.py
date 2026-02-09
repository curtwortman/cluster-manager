#!/usr/bin/env python3
"""
Generate switch_interfaces.csv from fabric_topology.json.
Standalone extractor matching fabric_discovery.py output.
"""
import argparse
import csv
import json
import os
import re


def natural_sort_key(value):
    """Natural sort for interface names (e.g., Eth1/1 before Eth1/10)."""
    if value is None:
        return []
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r'(\d+)', str(value))]


def build_switch_rows(topology):
    devices = topology.get('devices', {})
    rows = []
    for hostname, dev in devices.items():
        if dev.get('role') not in ['leaf', 'spine', 'superspine']:
            continue
        ports = dev.get('metadata', {}).get('ports', [])
        for port in ports:
            iface = port.get('interface') or port.get('iface') or 'N/A'
            rows.append({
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
    rows.sort(key=lambda r: (r['Hostname'], natural_sort_key(r['Interface'])))
    return rows


def main():
    parser = argparse.ArgumentParser(description="Generate switch_interfaces.csv from fabric_topology.json")
    parser.add_argument("--topology", required=True, help="Path to fabric_topology.json")
    parser.add_argument("--output", help="Output CSV path (default: <topology_dir>/exports/switch_interfaces.csv)")
    args = parser.parse_args()

    with open(args.topology, 'r') as f:
        topology = json.load(f)

    rows = build_switch_rows(topology)

    if args.output:
        output_path = args.output
    else:
        topo_dir = os.path.dirname(os.path.abspath(args.topology))
        output_path = os.path.join(topo_dir, "exports", "switch_interfaces.csv")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    fieldnames = [
        'Hostname', 'Interface', 'Physical', 'IP Address', 'Link', 'Speed',
        'RX_OK', 'TX_OK', 'RX_ERR', 'TX_ERR', 'RX_DRP', 'TX_DRP', 'RX_OVR', 'TX_OVR'
    ]

    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Generated switch interface CSV: {output_path}")


if __name__ == "__main__":
    main()
