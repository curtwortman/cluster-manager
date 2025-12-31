#!/usr/bin/env python3
"""
Parse nicctl outputs to generate a consolidated network matrix for net_debug.
"""
import sys
import json
import re


def parse_port_status(file_path):
    """Parse nicctl show port JSON output."""
    port_data = {}
    try:
        with open(file_path, 'r') as f:
            data = json.load(f)

        # Structure: {'nic': [{'id': 'uuid', 'port': [{'status': {...}}]}]}
        for nic in data.get('nic', []):
            port_uuid = nic.get('id', 'N/A')
            for p in nic.get('port', []):
                status = p.get('status', {})
                mac = status.get('mac_address', 'N/A').strip().lower()
                link = status.get('operational_status', 'N/A')
                speed = status.get('port_speed', 'N/A')

                port_data[port_uuid] = {
                    'mac': mac,
                    'link': link,
                    'speed': speed
                }
    except Exception as e:
        print(f"Error parsing port status: {e}", file=sys.stderr)
    return port_data


def parse_port_stats(file_path):
    """Parse nicctl show port statistics JSON output."""
    stats_data = {}
    try:
        with open(file_path, 'r') as f:
            data = json.load(f)

        # Structure: {'nic': [{'id': 'uuid', 'port': [{'statistics': {...}}]}]}
        for nic in data.get('nic', []):
            port_uuid = nic.get('id', 'N/A')
            for p in nic.get('port', []):
                stats = p.get('statistics', {})
                stats_data[port_uuid] = {
                    'RX_ERR': str(stats.get('rsfec_uncorrectable_word', '0')),
                    'TX_BAD': str(stats.get('frames_tx_bad', '0')),
                    'RX_BAD': str(stats.get('frames_rx_bad_all', '0')),
                    'TX_PAUSE': str(stats.get('frames_tx_pause', '0')),
                    'RX_PAUSE': str(stats.get('frames_rx_pause', '0')),
                    'RX_DRP': str(stats.get('frames_rx_drop', '0')),
                    'TX_DRP': str(stats.get('frames_tx_drop', '0'))
                }
    except Exception as e:
        print(f"Error parsing port stats: {e}", file=sys.stderr)
    return stats_data


def parse_interfaces(file_path):
    """Parse system interfaces JSON."""
    iface_data = {}
    try:
        with open(file_path, 'r') as f:
            data = json.load(f)

        # Format: [{'iface': 'enp193s0', 'ip': '1.2.3.4', 'mac': '00:11:22...',
        #           'rdma_dev': 'ioni_0', 'pci': '0000:c1:00.0'}]
        for iface in data:
            mac = iface.get('mac', 'N/A').strip().lower()
            if mac != 'n/a':
                iface_data[mac] = {
                    'interface': iface.get('iface', 'N/A'),
                    'ip_address': iface.get('ip', 'N/A'),
                    'bdf': iface.get('pci', 'N/A'),
                    'rdma_dev': iface.get('rdma_dev', 'N/A')
                }
    except Exception as e:
        print(f"Error parsing interfaces: {e}", file=sys.stderr)
    return iface_data


def main():
    if len(sys.argv) < 5:
        print("Usage: net_matrix_parser.py <port_json> <stats_json> <interfaces_json> <output_json>")
        sys.exit(1)

    port_file = sys.argv[1]
    stats_file = sys.argv[2]
    interfaces_file = sys.argv[3]
    output_json = sys.argv[4]

    # Parse all inputs
    port_data = parse_port_status(port_file)
    stats_data = parse_port_stats(stats_file)
    iface_data = parse_interfaces(interfaces_file)

    # Merge all data by MAC address
    matrix = []

    for port_uuid, port_info in port_data.items():
        mac = port_info['mac']

        # Default values
        row = {
            "interface": "Unknown",
            "bdf": "Unknown",
            "ip_address": "N/A",
            "rdma_dev": "N/A",
            "mac": mac,
            "port_uuid": port_uuid,
            "link_status": port_info['link'],
            "speed": port_info['speed'],
            "RX_ERR": "0",
            "TX_BAD": "0",
            "RX_BAD": "0",
            "TX_PAUSE": "0",
            "RX_PAUSE": "0",
            "RX_DRP": "0",
            "TX_DRP": "0"
        }

        # Match with system interface
        if mac in iface_data:
            details = iface_data[mac]
            row['interface'] = details['interface']
            row['bdf'] = details['bdf']
            row['ip_address'] = details['ip_address']
            row['rdma_dev'] = details['rdma_dev']

        # Add statistics
        if port_uuid in stats_data:
            stats = stats_data[port_uuid]
            row.update(stats)

        # Determine status
        if row['link_status'].lower() == 'down':
            row['status'] = 'DOWN'
        else:
            is_bad = (int(float(row['RX_ERR'])) > 0 or
                      int(float(row['TX_BAD'])) > 0 or
                      int(float(row['RX_BAD'])) > 0 or
                      int(float(row['RX_DRP'])) > 0 or
                      int(float(row['TX_DRP'])) > 0 or
                      int(float(row['TX_PAUSE'])) > 0 or
                      int(float(row['RX_PAUSE'])) > 0)

            row['status'] = 'BAD' if is_bad else 'GOOD'

        matrix.append(row)

    with open(output_json, 'w') as f:
        json.dump(matrix, f, indent=2)


if __name__ == "__main__":
    main()
