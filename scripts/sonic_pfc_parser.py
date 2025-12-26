#!/usr/bin/env python3
import sys
import json
import re

def parse_pfc_counters(input_file, output_file):
    data = []

    try:
        with open(input_file, 'r') as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Error: Input file {input_file} not found.")
        sys.exit(1)

    start_idx = 0
    header_found = False

    # Locate header
    for i, line in enumerate(lines):
        line_strip = line.strip()
        if not line_strip: continue
        # PFC counters usually have Port/Interface and Rx/Tx columns
        if ("Port" in line or "Interface" in line) and ("Rx" in line or "Tx" in line):
             start_idx = i
             header_found = True
             break

    if not header_found:
        # Save empty list
        with open(output_file, 'w') as f:
            json.dump([], f)
        return

    # Parse headers
    header_line = lines[start_idx].strip()
    headers = re.split(r'\s{2,}', header_line)
    if len(headers) < 2:
        headers = header_line.split()

    # Identify Rx and Tx column indices
    # We will simply sum up all Rx* columns and Tx* columns for each row
    rx_indices = []
    tx_indices = []

    for idx, h in enumerate(headers):
        h_upper = h.upper()
        if h_upper.startswith("RX"):
            rx_indices.append(idx)
        elif h_upper.startswith("TX"):
            tx_indices.append(idx)

    # Parse rows
    for line in lines[start_idx+1:]:
        line = line.strip()
        if not line or line.startswith("-"): continue

        # Clean comma
        line_clean = line.replace(',', '')
        parts = line_clean.split()

        if len(parts) == 0: continue

        # Assume first column is Port
        port = parts[0]

        pfc_rx = 0
        pfc_tx = 0

        # Careful with indices as parts[0] corresponds to headers[0] (Port)
        # But split() might not align if some columns are empty (unlikely for counters which are usually 0)
        # Assuming standard tabular output where every column has a value.

        if len(parts) != len(headers):
            # Fallback: strict alignment failed, try to be smart or skip?
            # SONiC show pfc counters usually is well behaved.
            # If mismatch, maybe just skip or log.
            pass

        # Calculate sums
        for i in rx_indices:
            if i < len(parts):
                try:
                    val = float(parts[i])
                    pfc_rx += val
                except ValueError:
                    pass

        for i in tx_indices:
            if i < len(parts):
                try:
                    val = float(parts[i])
                    pfc_tx += val
                except ValueError:
                    pass

        data.append({
            "Port": port,
            "PFC_RX": int(pfc_rx),
            "PFC_TX": int(pfc_tx)
        })

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 sonic_pfc_parser.py <input_txt> <output_json>")
        sys.exit(1)

    parse_pfc_counters(sys.argv[1], sys.argv[2])
