#!/usr/bin/env python3
"""
Generate consolidated system information summary report.
Parses the basic_summary text files or similar output and creates a consolidated log file.
"""
import glob
import sys
import os
from datetime import datetime

def parse_basic_summary(content):
    """Parses the text output of the basic system summary."""
    data = {}
    for line in content.splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            data[key.strip()] = value.strip()
    return data

def generate_report(results_dir, timestamp, report_type='sys_info'):
    """Generate the consolidated summary report."""
    report_file = f"{results_dir}/{report_type}_summary.{timestamp}.log"

    patterns = [
        f"{results_dir}/*/sys_info.{timestamp}.log",
        f"{results_dir}/*/gpu_info.{timestamp}.log",
        f"{results_dir}/*/ipmi_info.{timestamp}.log",
        f"{results_dir}/*/{report_type}.*.log"
    ]

    files = []
    for p in patterns:
        files.extend(glob.glob(p))

    # Sort files by directory/hostname
    files.sort()

    with open(report_file, 'w') as out_f:
        out_f.write("=" * 80 + "\n")
        out_f.write(f"   CONSOLIDATED SYSTEM SUMMARY REPORT\n")
        out_f.write(f"   Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
        out_f.write(f"   Run ID: {timestamp}\n")
        out_f.write("=" * 80 + "\n\n")

        for filepath in files:
            hostname = os.path.basename(os.path.dirname(filepath))
            out_f.write(f"--- Host: {hostname} ---\n")

            try:
                with open(filepath, 'r') as f:
                    content = f.read()

                    # Extract the Basic Summary block if present
                    if "======= BASIC SYSTEM SUMMARY =======" in content:
                         start = content.find("======= BASIC SYSTEM SUMMARY =======")
                         end = content.find("=======", start + 30)
                    elif "===================== GPU INFO =====================" in content:
                         start = content.find("===================== GPU INFO =====================")
                         end = content.find("=================== End of Summary", start + 30)
                         # Include the end marker line for context or stop before
                         if end != -1:
                             end += len("=================== End of Summary ==================")
                    elif "======= IPMI INFO SUMMARY =======" in content:
                         start = content.find("======= IPMI INFO SUMMARY =======")
                         end = content.find("---------------------------------", start + 30)
                         # IPMI Header is small, we probably want to capture until the first section or just the header info?
                         # The user likely wants to see the "Hostname/IP/Timestamp" block and maybe some summary status?
                         # Actually, let's capture the whole header block.
                         if end != -1:
                             end += len("---------------------------------")
                    else:
                        start = -1

                    if start != -1:
                        if end == -1:
                            end = len(content)

                        summary_block = content[start:end].strip()
                        # Clean up the header line itself if desired, or keep it.
                        lines = summary_block.splitlines()
                        for line in lines:
                             if "=======" not in line and line.strip():
                                 out_f.write(f"  {line.strip()}\n")
                    else:
                        out_f.write("  No basic summary block found in log.\n")

            except Exception as e:
                out_f.write(f"  Error reading log: {e}\n")

            out_f.write("\n")

        out_f.write("=" * 80 + "\n")
        out_f.write("END OF REPORT\n")

    return report_file

def main():
    if len(sys.argv) < 3:
        print("Usage: sys_summary.py <results_dir> <timestamp>")
        sys.exit(1)

    results_dir = sys.argv[1]
    timestamp = sys.argv[2]

    report_file = generate_report(results_dir, timestamp)
    print(f"Summary Report: {report_file}")

if __name__ == "__main__":
    main()
