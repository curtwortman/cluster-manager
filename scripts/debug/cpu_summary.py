#!/usr/bin/env python3
"""
Generate consolidated cpu_debug summary report from individual node JSON files.
Displays all nodes in a unified table format.
"""
import json
import glob
import sys
from datetime import datetime


def load_reports(results_dir, timestamp, report_prefix):
    """Load all report JSON files for the given timestamp and prefix."""
    reports = []
    pattern = f"{results_dir}/*/{report_prefix}_summary.{timestamp}.json"

    for json_file in glob.glob(pattern):
        try:
            with open(json_file, 'r') as f:
                reports.append(json.load(f))
        except Exception as e:
            print(f"Error reading {json_file}: {e}", file=sys.stderr)

    # Sort by hostname
    reports.sort(key=lambda x: x.get('hostname', 'unknown'))
    return reports


def get_status_summary(report):
    """Determine node status and return (status_code, status_label, check_summary)."""
    # Debug Info (No failure keys)
    if 'has_failures' not in report:
        return ('INFO', 'ℹ', 'node info collected')

    # Counts
    all_checks = report.get('all_checks', [])
    num_fail = len(report.get('failed_checks', []))
    num_warn = len(report.get('warning_checks', []))
    num_skip = sum(1 for c in all_checks if 'SKIP' in c)
    # Count PASS as everything that's not FAIL, WARN, or SKIP
    num_pass = len(all_checks) - num_fail - num_warn - num_skip

    summary = f"{num_pass} PASS, {num_fail} FAIL, {num_warn} WARN, {num_skip} SKIP"

    # Status Determination
    if report['has_failures']:
        return ('FAIL', '❌', summary)
    elif report['has_warnings']:
        return ('WARN', '⚠️', summary)
    else:
        return ('PASS', '✅', summary)


def write_check_details(f, report, status_code):
    """Write failed/warning check details if applicable."""
    if status_code == 'FAIL':
        if report.get('failed_checks'):
            f.write(f"    FAILED ({len(report['failed_checks'])}):\n")
            for check in report['failed_checks']:
                f.write(f"      ❌ {check}\n")
        if report.get('warning_checks'):
            f.write(f"    WARNINGS ({len(report['warning_checks'])}):\n")
            for check in report['warning_checks']:
                f.write(f"      ⚠️ {check}\n")
    elif status_code == 'WARN':
        if report.get('warning_checks'):
            f.write(f"    WARNINGS ({len(report['warning_checks'])}):\n")
            for check in report['warning_checks']:
                f.write(f"      ⚠️ {check}\n")

    # Display all checks for reference
    if report.get('all_checks'):
        f.write(f"    All Checks ({len(report['all_checks'])}):\n")
        for check in report['all_checks']:
            check_status = '❌' if 'FAIL' in check else ('⚠️' if 'WARN' in check else ('ℹ️' if 'SKIP' in check else '✅'))
            f.write(f"      {check_status} {check}\n")


def generate_report(results_dir, timestamp, report_type='cpu_debug'):
    """Generate the consolidated summary report."""
    report_file = f"{results_dir}/{report_type}_summary.{timestamp}.log"
    reports = load_reports(results_dir, timestamp, report_type)

    if not reports:
        print(f"No reports found in {results_dir} matching {report_type} and {timestamp}", file=sys.stderr)
        return None

    # Calculate statistics
    total_nodes = len(reports)

    failed_nodes = sum(1 for r in reports if r.get('has_failures'))
    warning_nodes = sum(1 for r in reports if r.get('has_warnings'))
    passing_nodes = total_nodes - failed_nodes

    title = report_type.replace('_', ' ').upper()

    # Generate report
    with open(report_file, 'w') as f:
        # Header (match cpu_debug_summary style: 80 =, 3-space indent)
        f.write("=" * 80 + "\n")
        f.write(f"{title} REPORT\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
        f.write(f"Run ID: {timestamp}\n")
        f.write("=" * 80 + "\n\n")

        # Summary statistics
        f.write("SUMMARY STATISTICS:\n")
        f.write("----------------------------------------\n")
        f.write(f"  Total Nodes Checked: {total_nodes}\n")
        f.write(f"  Nodes with FAILURES: {failed_nodes}\n")
        f.write(f"  Nodes with WARNINGS: {warning_nodes}\n")
        f.write(f"  Nodes PASSING: {passing_nodes}\n")
        f.write("----------------------------------------\n")
        f.write("\n")
        f.write("=" * 80 + "\n\n")

        # Unified node table
        f.write("ALL NODES:\n")
        f.write("=" * 80 + "\n\n")

        for i, report in enumerate(reports, 1):
            status_code, status_icon, status_summary = get_status_summary(report)

            # Node header
            f.write(f"{i}. [{status_code}] {status_icon} {report['hostname']} ({report['host']})\n")
            f.write(f"    Status: {status_summary}\n")
            f.write(f"    Detail Log: {report.get('detail_log', 'N/A')}\n")

            # Check details (for failures and warnings)
            if status_code in ('FAIL', 'WARN'):
                write_check_details(f, report, status_code)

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
        print("Usage: cpu_summary.py <results_dir> <timestamp> [report_type]")
        sys.exit(1)

    results_dir = sys.argv[1]
    timestamp = sys.argv[2]
    report_type = sys.argv[3] if len(sys.argv) > 3 else 'cpu_debug'

    report_file = generate_report(results_dir, timestamp, report_type)

    if report_file:
        print(f"Summary Report: {report_file}")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
