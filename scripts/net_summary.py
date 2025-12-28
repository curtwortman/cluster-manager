#!/usr/bin/env python3
"""
Generate consolidated net_debug summary report from individual node JSON files.
Displays all nodes in a unified table format with NIC hardware details.
"""
import json
import glob
import sys
from datetime import datetime


def load_reports(results_dir, timestamp):
    """Load all failure report JSON files for the given timestamp."""
    reports = []
    pattern = f"{results_dir}/*/net_debug_summary.{timestamp}.json"

    for json_file in glob.glob(pattern):
        try:
            with open(json_file, 'r') as f:
                reports.append(json.load(f))
        except Exception as e:
            print(f"Error reading {json_file}: {e}", file=sys.stderr)

    # Sort by hostname
    reports.sort(key=lambda x: x['hostname'])
    return reports


def get_status_summary(report):
    """Determine node status and return (status_code, status_label, check_summary)."""
    if report['has_failures']:
        num_fails = len(report['failed_checks'])
        num_warns = len(report['warning_checks'])
        if num_warns > 0:
            summary = f"{num_fails} FAIL, {num_warns} WARN"
        else:
            summary = f"{num_fails} FAIL"
        return ('FAIL', '✗', summary)
    elif report['has_warnings']:
        num_warns = len(report['warning_checks'])
        return ('WARN', '⚠', f"{num_warns} WARN")
    else:
        return ('PASS', '✓', 'All checks PASS')


def write_nic_table(f, report):
    """Write NIC details table for a node."""
    if not report['nic_interfaces']:
        f.write("      (No Pollara NICs detected)\n")
        return

    # Table header
    f.write("      Interface    BDF           MAC Address        RDMA Dev  Port UUID                             IP Address       Link   FEC Uncorr\n")
    f.write("      ───────────  ────────────  ─────────────────  ────────  ────────────────────────────────────  ───────────────  ─────  ──────────\n")

    # Table rows
    for nic in report['nic_interfaces']:
        parts = nic.split('|')
        if len(parts) >= 9:
            f.write(f"      {parts[0]:<12} {parts[1]:<13} {parts[2]:<18} {parts[3]:<9} {parts[8]:<37} {parts[5]:<16} {parts[6]:<6} {parts[7]:<10}\n")
        elif len(parts) >= 4:
            f.write(f"      {parts[0]:<12} {parts[1]:<13} {parts[2]:<18} {parts[3]:<9} N/A            N/A           N/A           N/A\n")


def write_check_details(f, report, status_code):
    """Write failed/warning check details if applicable."""
    if status_code == 'FAIL':
        if report['failed_checks']:
            f.write(f"    FAILED ({len(report['failed_checks'])}):\n")
            for check in report['failed_checks']:
                f.write(f"      ✗ {check}\n")
        if report['warning_checks']:
            f.write(f"    WARNINGS ({len(report['warning_checks'])}):\n")
            for check in report['warning_checks']:
                f.write(f"      ⚠ {check}\n")
    elif status_code == 'WARN':
        if report['warning_checks']:
            f.write(f"    WARNINGS ({len(report['warning_checks'])}):\n")
            for check in report['warning_checks']:
                f.write(f"      ⚠ {check}\n")


def generate_report(results_dir, timestamp):
    """Generate the consolidated summary report."""
    report_file = f"{results_dir}/net_debug_summary.{timestamp}.log"
    reports = load_reports(results_dir, timestamp)

    if not reports:
        print(f"No reports found in {results_dir}", file=sys.stderr)
        return None

    # Calculate statistics
    total_nodes = len(reports)
    failed_nodes = sum(1 for r in reports if r['has_failures'])
    warning_nodes = sum(1 for r in reports if r['has_warnings'])
    passing_nodes = total_nodes - failed_nodes

    # Generate report
    with open(report_file, 'w') as f:
        # Header
        f.write("=" * 100 + "\n")
        f.write("   NET DEBUG SUMMARY REPORT\n")
        f.write(f"   Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
        f.write(f"   Run ID: {timestamp}\n")
        f.write("=" * 100 + "\n\n")

        # Summary statistics
        f.write("SUMMARY STATISTICS:\n")
        f.write(f"  Total Nodes Checked: {total_nodes}\n")
        f.write(f"  Nodes with FAILURES: {failed_nodes}\n")
        f.write(f"  Nodes with WARNINGS: {warning_nodes}\n")
        f.write(f"  Nodes PASSING: {passing_nodes}\n\n")
        f.write("=" * 100 + "\n\n")

        # Unified node table
        f.write("ALL NODES:\n")
        f.write("=" * 100 + "\n\n")

        for i, report in enumerate(reports, 1):
            status_code, status_icon, status_summary = get_status_summary(report)

            # Node header
            f.write(f"{i}. [{status_code}] {status_icon} {report['hostname']} ({report['host']})\n")
            f.write(f"    Status: {status_summary}\n")
            f.write(f"    Detail Log: {report['detail_log']}\n")

            # Check details (for failures and warnings)
            if status_code in ('FAIL', 'WARN'):
                write_check_details(f, report, status_code)

            # NIC details table
            f.write("    NIC Details:\n")
            write_nic_table(f, report)

            # Separator between nodes
            if i < total_nodes:
                f.write("\n" + "-" * 100 + "\n\n")

        # Footer
        f.write("\n" + "=" * 100 + "\n")
        f.write("END OF SUMMARY REPORT\n")
        f.write("=" * 100 + "\n")

    return report_file


def main():
    """Main entry point."""
    if len(sys.argv) < 3:
        print("Usage: net_summary.py <results_dir> <timestamp>")
        sys.exit(1)

    results_dir = sys.argv[1]
    timestamp = sys.argv[2]

    report_file = generate_report(results_dir, timestamp)

    if report_file:
        print(report_file)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
