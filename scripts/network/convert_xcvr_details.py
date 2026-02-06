#!/usr/bin/env python3
"""
Merge nicctl show port transceiver --detail text output into xcvr.json.
This adds per-lane diagnostic information to the existing transceiver JSON.
"""

import sys
import json
import re


def parse_xcvr_details_text(xcvr_text):
    """
    Parse nicctl show port transceiver --detail text output.
    Returns:
    - lane_data: dict mapping port_id -> {lanes: [{metrics}], thresholds: {}}
    - nic_bdf: dict mapping nic_id -> bdf_string
    """
    if not xcvr_text:
        return {}, {}

    result = {}
    nic_bdf = {}
    current_port_id = None
    current_lane_data = {}
    current_lanes = []
    thresholds = {}

    for line in xcvr_text.split('\n'):
        line_stripped = line.strip()

        # Extract NIC and BDF
        # NIC : 42424650-4c32-3532-3230-423144000000 (0000:09:00.0)
        if line_stripped.startswith('NIC :') and '(' in line_stripped:
            parts = line_stripped.split()
            if len(parts) >= 3:
                nic_id = parts[2]
                match = re.search(r'\(([^)]+)\)', line_stripped)
                if match:
                    nic_bdf[nic_id] = match.group(1)

        # Extract port ID
        elif line_stripped.startswith('Port :') and '(' in line_stripped:
            # Save previous lane if exists
            if current_lane_data:
                current_lanes.append(current_lane_data)
                current_lane_data = {}

            # Save previous port if exists
            if current_port_id and current_lanes:
                result[current_port_id] = {
                    'lanes': current_lanes,
                    'thresholds': thresholds.copy()
                }

            # Extract port ID from: Port : 04908137-b5b8-4242-4242-000011010000 (eth1/1)
            parts = line_stripped.split()
            if len(parts) >= 3:
                current_port_id = parts[2]  # The UUID
                current_lanes = []
                thresholds = {}

        # New lane section
        elif line_stripped.startswith('transceiver lane'):
            # Save previous lane if exists
            if current_lane_data:
                current_lanes.append(current_lane_data)

            # Parse lane number
            match = re.search(r':\s*(\d+)', line_stripped)
            if match:
                lane_id = int(match.group(1))
                current_lane_data = {'lane_id': lane_id}

        # Parse lane metrics or thresholds
        elif current_port_id and ':' in line_stripped:
            # Check if this is a threshold line
            lower_line = line_stripped.lower()
            if any(keyword in lower_line for keyword in ['alarm', 'warning']):
                # If we were parsing a lane, we are done with lanes for this port
                if current_lane_data:
                    current_lanes.append(current_lane_data)
                    current_lane_data = {}

                parts = line_stripped.split(':', 1)
                if len(parts) == 2:
                    key = parts[0].strip()
                    value = parts[1].strip()
                    try:
                        if '.' in value:
                            thresholds[key] = float(value)
                        else:
                            thresholds[key] = int(value)
                    except ValueError:
                        thresholds[key] = value
            elif current_lane_data:  # Lane-specific metric
                parts = line_stripped.split(':', 1)
                if len(parts) == 2:
                    key = parts[0].strip().lower().replace(' ', '_')
                    value = parts[1].strip()
                    try:
                        if '.' in value:
                            current_lane_data[key] = float(value)
                        else:
                            current_lane_data[key] = int(value)
                    except ValueError:
                        current_lane_data[key] = value

    # Save last lane and port
    if current_lane_data:
        current_lanes.append(current_lane_data)
    if current_port_id and current_lanes:
        result[current_port_id] = {
            'lanes': current_lanes,
            'thresholds': thresholds
        }

    return result, nic_bdf


def merge_lane_details(xcvr_json, lane_details, nic_bdf):
    """
    Merge lane details into xcvr.json structure using port IDs.
    Also adds BDF to NICs.
    """
    if 'nic' not in xcvr_json:
        return xcvr_json

    for nic in xcvr_json['nic']:
        nic_id = nic.get('id')
        if nic_id and nic_id in nic_bdf:
            nic['pci_address'] = nic_bdf[nic_id]

        if 'port' not in nic:
            continue

        for port in nic['port']:
            port_id = port.get('id')
            if port_id and port_id in lane_details:
                port['lane_details'] = lane_details[port_id]

    return xcvr_json


def main():
    if len(sys.argv) < 4:
        print("Usage: convert_xcvr_details.py <xcvr.json> <xcvr_details.txt> <output.json>")
        sys.exit(1)

    xcvr_json_file = sys.argv[1]
    xcvr_txt_file = sys.argv[2]
    output_file = sys.argv[3]

    # Load xcvr.json
    try:
        with open(xcvr_json_file, 'r') as f:
            xcvr_data = json.load(f)
    except FileNotFoundError:
        print(f"Error: {xcvr_json_file} not found")
        xcvr_data = {'nic': []}

    # Load and parse xcvr_details.txt
    try:
        with open(xcvr_txt_file, 'r') as f:
            text_content = f.read()
    except FileNotFoundError:
        print(f"Warning: {xcvr_txt_file} not found, creating empty output")
        text_content = ""

    lane_details, nic_bdf = parse_xcvr_details_text(text_content)

    # Merge
    merged_data = merge_lane_details(xcvr_data, lane_details, nic_bdf)

    # Write output
    with open(output_file, 'w') as f:
        json.dump(merged_data, f, indent=2)

    print(f"✅ Merged {len(lane_details)} ports with lane details and {len(nic_bdf)} NIC BDFs into {output_file}")


if __name__ == '__main__':
    main()
