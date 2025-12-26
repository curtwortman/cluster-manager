#!/usr/bin/env python3
import sys
import json
import re

def parse_counters(input_file, output_file):
    data = []

    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: Input file {input_file} not found.")
        sys.exit(1)

    # Simple fixed-width or whitespace separator parser
    # Strategy: Find the header line, determine column indices or just split by whitespace if valid.
    # "show interface counters" usually gives a nice table with headers.

    # Skip empty lines at start
    start_idx = 0
    for i, line in enumerate(lines):
        line_strip = line.strip()
        if not line_strip: continue
        if line_strip.startswith("Command") or line_strip.startswith("show"): continue
        if line_strip.startswith("Last cached"): continue

        # Heuristic: headers usually contain "Port" or "Interface" or "Rx"
        if "Port" in line or "Interface" in line or "Rx" in line or "IFACE" in line:
                 start_idx = i
                 break

    if start_idx >= len(lines):
        # Fallback or empty
        with open(output_file, 'w') as f:
            json.dump([], f)
        return

    # Get headers
    header_line = lines[start_idx].strip()
    # Split headers by multiple spaces to get keys
    headers = re.split(r'\s{2,}', header_line)
    # If headers are single words separated by single spaces, this might fail,
    # but usually CLI tables have wider separation. Fallback to simple split if needed.
    if len(headers) < 2:
        headers = header_line.split()

    # Parse rows
    for line in lines[start_idx+1:]:
        line = line.strip()
        if not line or line.startswith("-"): # Skip separator lines
            continue

        # Strip ANSI escape codes (colors, etc.) which might interfere with parsing
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        line = ansi_escape.sub('', line)

        # Clean specific units that might cause split issues
        # Remove B/s, KB/s, MB/s, GB/s and % characters
        # Matches space + unit to avoid merging numbers if spacing was tight
        line_clean = re.sub(r'\s+[KMGT]?B/s', '', line, flags=re.IGNORECASE)
        line_clean = re.sub(r'%', '', line_clean)
        # Also clean commas in numbers just in case (e.g. 1,000)
        line_clean = re.sub(r',', '', line_clean)

        # SONiC output can be tricky with spaces in values.
        parts = line_clean.split()

        # If parts count matches headers, great.
        row_dict = {}
        for i, header in enumerate(headers):
            key = header
            # Normalize keys for consistency
            # Map common variations to standard keys
            key_upper = key.upper().replace('/', '_').replace('-', '_').replace('.', '')
            if 'RX' in key_upper and ('ERR' in key_upper or 'ERROR' in key_upper):
                key = 'RX_ERR'
            elif 'TX' in key_upper and ('ERR' in key_upper or 'ERROR' in key_upper):
                key = 'TX_ERR'
            elif 'RX' in key_upper and ('DRP' in key_upper or 'DROP' in key_upper):
                key = 'RX_DRP'
            elif 'TX' in key_upper and ('DRP' in key_upper or 'DROP' in key_upper):
                key = 'TX_DRP'
            elif 'RX' in key_upper and ('OVR' in key_upper or 'OVER' in key_upper):
                key = 'RX_OVR'
            elif 'TX' in key_upper and ('OVR' in key_upper or 'OVER' in key_upper):
                key = 'TX_OVR'

            if i < len(parts):
                row_dict[key] = parts[i]
            else:
                row_dict[key] = "0"

        # Ensure we have our required keys, default to 0 if missing
        for req_key in ['RX_ERR','TX_ERR','RX_DRP','TX_DRP','RX_OVR','TX_OVR']:
            if req_key not in row_dict:
                 row_dict[req_key] = "0"
            else:
                 # Sanitize value to only numbers/dot
                 row_dict[req_key] = re.sub(r'[^\d\.]', '', row_dict[req_key])
                 if not row_dict[req_key]: row_dict[req_key] = "0"

        data.append(row_dict)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file}")

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 sonic_counters_parser.py <input_txt> <output_json>")
        sys.exit(1)

    parse_counters(sys.argv[1], sys.argv[2])
