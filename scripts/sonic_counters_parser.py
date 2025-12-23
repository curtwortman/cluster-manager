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
        if line.strip() and not line.startswith("Command") and not line.startswith("show"):
             # Heuristic: headers usually contain "Port" or "Interface" or "Rx"
             if "Port" in line or "Interface" in line or "Rx" in line:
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

        # SONiC output can be tricky with spaces in values, but usually counters are numbers.
        # Let's try simple split first.
        parts = line.split()

        # If parts count matches headers, great.
        # If not, we might need a more sophisticated parser, but for now typical SONiC output is well-aligned.
        # We will map whatever we find.

        row_dict = {}
        for i, header in enumerate(headers):
            if i < len(parts):
                row_dict[header] = parts[i]
            else:
                row_dict[header] = "N/A"

        # Handling the case where parts > headers (unexpected columns or spacing issues)
        # For counters, usually we just want the numbers.

        data.append(row_dict)

    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    print(f"Successfully converted {input_file} to {output_file}")

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 sonic_counters_parser.py <input_txt> <output_json>")
        sys.exit(1)

    parse_counters(sys.argv[1], sys.argv[2])
