#!/usr/bin/env python3
"""
switch_compare.py - SONiC Switch Configuration Comparison Tool

Compares CONFIG_DB JSON files from two switch clusters to identify configuration
differences in critical areas: WRED, PFC, ARS, BGP, buffers, and interface settings.

Usage:
    # Compare single switch between clusters
    python3 scripts/switch_compare.py \
        --cluster-a ../../results/switch_config/cluster_a/Rail1-L1/config_db.latest.json \
        --cluster-b ../../results/switch_config/cluster_b/Rail1-L1/config_db.latest.json

    # Compare entire clusters (directory mode)
    python3 scripts/switch_compare.py \
        --dir-a ../../results/switch_config/cluster_a \
        --dir-b ../../results/switch_config/cluster_b \
        --output cluster_comparison_report.html

    # Focus on specific sections
    python3 scripts/switch_compare.py -a config_a.json -b config_b.json \
        --sections WRED_PROFILE,PFC_WD_TABLE --format markdown

Output formats: text (default), markdown, html, json, csv
"""

import json
import sys
import argparse
from pathlib import Path
from typing import Dict, List, Set, Tuple, Any
from collections import defaultdict
from datetime import datetime


class ConfigComparator:
    """Compares two SONiC CONFIG_DB JSON configurations."""

    # Critical sections to compare
    CRITICAL_SECTIONS = [
        'WRED_PROFILE',
        'PFC_WD_TABLE',
        'DEVICE_NEIGHBOR',
        'BGP_NEIGHBOR',
        'BUFFER_QUEUE',
        'BUFFER_PG',
        'BUFFER_PROFILE',
        'PORT',
        'PORTCHANNEL',
        'VLAN',
        'ACL_TABLE',
        'ACL_RULE',
        'QOS_MAP',
        'TC_TO_PRIORITY_GROUP_MAP',
        'DSCP_TO_TC_MAP',
        'SCHEDULER',
    ]

    # UEC vs RoCE specific settings
    UEC_ROCE_KEYS = {
        'WRED_PROFILE': ['green_min_threshold', 'green_max_threshold', 'green_drop_probability', 'ecn'],
        'PFC_WD_TABLE': ['action', 'detection_time', 'restoration_time'],
        'BUFFER_QUEUE': ['profile'],
        'PORT': ['speed', 'mtu', 'fec'],
    }

    def __init__(self, config_a_path: str, config_b_path: str):
        """Initialize comparator with two config file paths."""
        self.config_a_path = Path(config_a_path)
        self.config_b_path = Path(config_b_path)
        self.config_a = self._load_config(self.config_a_path)
        self.config_b = self._load_config(self.config_b_path)
        self.diffs = defaultdict(dict)
        self.stats = {
            'sections_compared': 0,
            'sections_identical': 0,
            'sections_different': 0,
            'sections_only_a': 0,
            'sections_only_b': 0,
            'total_differences': 0,
        }

    def _load_config(self, path: Path) -> Dict:
        """Load CONFIG_DB JSON file."""
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"ERROR: Config file not found: {path}", file=sys.stderr)
            sys.exit(1)
        except json.JSONDecodeError as e:
            print(f"ERROR: Invalid JSON in {path}: {e}", file=sys.stderr)
            sys.exit(1)

    def compare(self, sections: List[str] = None) -> Dict:
        """
        Compare configurations and return differences.

        Args:
            sections: List of section names to compare (default: all critical sections)

        Returns:
            Dictionary of differences organized by section
        """
        sections_to_compare = sections if sections else self.CRITICAL_SECTIONS

        for section in sections_to_compare:
            self.stats['sections_compared'] += 1
            diff = self._compare_section(section)
            if diff:
                self.diffs[section] = diff
                self.stats['sections_different'] += 1
                self.stats['total_differences'] += self._count_diff_items(diff)
            else:
                self.stats['sections_identical'] += 1

        return dict(self.diffs)

    def _compare_section(self, section: str) -> Dict:
        """Compare a specific CONFIG_DB section."""
        section_a = self.config_a.get(section, {})
        section_b = self.config_b.get(section, {})

        if not section_a and not section_b:
            return {}

        if not section_a:
            self.stats['sections_only_b'] += 1
            return {'status': 'only_in_b', 'data': section_b}

        if not section_b:
            self.stats['sections_only_a'] += 1
            return {'status': 'only_in_a', 'data': section_a}

        # Compare keys
        keys_a = set(section_a.keys())
        keys_b = set(section_b.keys())

        only_a = keys_a - keys_b
        only_b = keys_b - keys_a
        common = keys_a & keys_b

        diff = {}

        if only_a:
            diff['only_in_a'] = {k: section_a[k] for k in only_a}

        if only_b:
            diff['only_in_b'] = {k: section_b[k] for k in only_b}

        # Compare common keys
        value_diffs = {}
        for key in common:
            val_a = section_a[key]
            val_b = section_b[key]

            if val_a != val_b:
                value_diffs[key] = {
                    'cluster_a': val_a,
                    'cluster_b': val_b,
                    'diff': self._get_value_diff(val_a, val_b)
                }

        if value_diffs:
            diff['value_differences'] = value_diffs

        return diff if diff else {}

    def _get_value_diff(self, val_a: Any, val_b: Any) -> Dict:
        """Get detailed differences between two values."""
        if isinstance(val_a, dict) and isinstance(val_b, dict):
            keys_a = set(val_a.keys())
            keys_b = set(val_b.keys())

            diff = {}
            if keys_a != keys_b:
                diff['keys_only_a'] = list(keys_a - keys_b)
                diff['keys_only_b'] = list(keys_b - keys_a)

            common_keys = keys_a & keys_b
            for k in common_keys:
                if val_a[k] != val_b[k]:
                    diff[k] = {'a': val_a[k], 'b': val_b[k]}

            return diff
        else:
            return {'type': 'value', 'a': val_a, 'b': val_b}

    def _count_diff_items(self, diff: Dict) -> int:
        """Count number of differences in a diff dict."""
        count = 0
        count += len(diff.get('only_in_a', {}))
        count += len(diff.get('only_in_b', {}))
        count += len(diff.get('value_differences', {}))
        return count

    def get_summary(self) -> str:
        """Generate comparison summary."""
        return f"""
Configuration Comparison Summary
{'=' * 50}
Cluster A: {self.config_a_path.name}
Cluster B: {self.config_b_path.name}

Sections Compared:  {self.stats['sections_compared']}
Identical Sections: {self.stats['sections_identical']}
Different Sections: {self.stats['sections_different']}
Only in A:          {self.stats['sections_only_a']}
Only in B:          {self.stats['sections_only_b']}
Total Differences:  {self.stats['total_differences']}
"""


class ReportGenerator:
    """Generate comparison reports in various formats."""

    @staticmethod
    def generate_text(comparator: ConfigComparator) -> str:
        """Generate plain text report."""
        output = []
        output.append(comparator.get_summary())
        output.append("\n" + "=" * 50)
        output.append("DETAILED DIFFERENCES")
        output.append("=" * 50 + "\n")

        for section, diff in comparator.diffs.items():
            output.append(f"\n### {section} ###\n")

            if diff.get('status') == 'only_in_a':
                output.append("  ⚠️  Section only exists in Cluster A\n")
            elif diff.get('status') == 'only_in_b':
                output.append("  ⚠️  Section only exists in Cluster B\n")

            if 'only_in_a' in diff:
                output.append(f"  Only in Cluster A ({len(diff['only_in_a'])} items):")
                for key in diff['only_in_a']:
                    output.append(f"    - {key}")

            if 'only_in_b' in diff:
                output.append(f"  Only in Cluster B ({len(diff['only_in_b'])} items):")
                for key in diff['only_in_b']:
                    output.append(f"    - {key}")

            if 'value_differences' in diff:
                output.append(f"  Value Differences ({len(diff['value_differences'])} items):")
                for key, vals in diff['value_differences'].items():
                    output.append(f"\n    {key}:")
                    output.append(f"      Cluster A: {vals['cluster_a']}")
                    output.append(f"      Cluster B: {vals['cluster_b']}")

        return "\n".join(output)

    @staticmethod
    def generate_markdown(comparator: ConfigComparator) -> str:
        """Generate Markdown report."""
        output = []
        output.append("# Switch Configuration Comparison Report\n")
        output.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        output.append(f"**Cluster A:** `{comparator.config_a_path.name}`  ")
        output.append(f"**Cluster B:** `{comparator.config_b_path.name}`\n")

        output.append("## Summary\n")
        output.append("| Metric | Count |")
        output.append("|--------|-------|")
        output.append(f"| Sections Compared | {comparator.stats['sections_compared']} |")
        output.append(f"| Identical Sections | {comparator.stats['sections_identical']} |")
        output.append(f"| Different Sections | {comparator.stats['sections_different']} |")
        output.append(f"| Total Differences | {comparator.stats['total_differences']} |\n")

        output.append("## Detailed Differences\n")

        for section, diff in comparator.diffs.items():
            output.append(f"### {section}\n")

            if 'only_in_a' in diff:
                output.append(f"**Only in Cluster A:** {len(diff['only_in_a'])} items\n")
                output.append("```")
                for key in list(diff['only_in_a'].keys())[:5]:
                    output.append(f"- {key}")
                if len(diff['only_in_a']) > 5:
                    output.append(f"... and {len(diff['only_in_a']) - 5} more")
                output.append("```\n")

            if 'only_in_b' in diff:
                output.append(f"**Only in Cluster B:** {len(diff['only_in_b'])} items\n")
                output.append("```")
                for key in list(diff['only_in_b'].keys())[:5]:
                    output.append(f"- {key}")
                if len(diff['only_in_b']) > 5:
                    output.append(f"... and {len(diff['only_in_b']) - 5} more")
                output.append("```\n")

            if 'value_differences' in diff:
                output.append(f"**Value Differences:** {len(diff['value_differences'])} items\n")
                output.append("| Key | Cluster A | Cluster B |")
                output.append("|-----|-----------|-----------|")
                for key, vals in list(diff['value_differences'].items())[:10]:
                    a_val = str(vals['cluster_a'])[:50]
                    b_val = str(vals['cluster_b'])[:50]
                    output.append(f"| `{key}` | {a_val} | {b_val} |")
                if len(diff['value_differences']) > 10:
                    output.append(f"| ... | *{len(diff['value_differences']) - 10} more differences* | ... |")
                output.append("")

        return "\n".join(output)

    @staticmethod
    def generate_html(comparator: ConfigComparator) -> str:
        """Generate HTML report."""
        html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Switch Configuration Comparison</title>
    <style>
        body {{ font-family: 'Segoe UI', Arial, sans-serif; margin: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        h1 {{ color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 10px; }}
        h2 {{ color: #34495e; margin-top: 30px; }}
        h3 {{ color: #16a085; background: #ecf0f1; padding: 10px; border-left: 4px solid #16a085; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        th {{ background: #3498db; color: white; padding: 12px; text-align: left; }}
        td {{ padding: 10px; border-bottom: 1px solid #ddd; }}
        tr:hover {{ background: #f8f9fa; }}
        .summary {{ background: #ecf0f1; padding: 20px; border-radius: 5px; margin: 20px 0; }}
        .diff-a {{ background: #ffe6e6; }}
        .diff-b {{ background: #e6f7ff; }}
        .identical {{ color: #27ae60; font-weight: bold; }}
        .different {{ color: #e74c3c; font-weight: bold; }}
        code {{ background: #f4f4f4; padding: 2px 6px; border-radius: 3px; font-family: 'Courier New', monospace; }}
        .badge {{ display: inline-block; padding: 4px 8px; border-radius: 3px; font-size: 0.85em; margin-left: 10px; }}
        .badge-success {{ background: #27ae60; color: white; }}
        .badge-danger {{ background: #e74c3c; color: white; }}
        .badge-warning {{ background: #f39c12; color: white; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🔍 Switch Configuration Comparison Report</h1>
        <div class="summary">
            <strong>Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}<br>
            <strong>Cluster A:</strong> <code>{comparator.config_a_path.name}</code><br>
            <strong>Cluster B:</strong> <code>{comparator.config_b_path.name}</code>
        </div>

        <h2>📊 Summary</h2>
        <table>
            <tr><th>Metric</th><th>Count</th></tr>
            <tr><td>Sections Compared</td><td>{comparator.stats['sections_compared']}</td></tr>
            <tr><td>Identical Sections</td><td class="identical">{comparator.stats['sections_identical']}</td></tr>
            <tr><td>Different Sections</td><td class="different">{comparator.stats['sections_different']}</td></tr>
            <tr><td>Total Differences</td><td><span class="badge badge-{'success' if comparator.stats['total_differences'] == 0 else 'danger'}">{comparator.stats['total_differences']}</span></td></tr>
        </table>

        <h2>🔎 Detailed Differences</h2>
"""

        for section, diff in comparator.diffs.items():
            html += f"<h3>{section}</h3>"

            if 'only_in_a' in diff:
                html += f"<p><strong>Only in Cluster A:</strong> <span class='badge badge-warning'>{len(diff['only_in_a'])} items</span></p>"
                html += "<ul>"
                for key in list(diff['only_in_a'].keys())[:10]:
                    html += f"<li><code>{key}</code></li>"
                if len(diff['only_in_a']) > 10:
                    html += f"<li><em>... and {len(diff['only_in_a']) - 10} more</em></li>"
                html += "</ul>"

            if 'only_in_b' in diff:
                html += f"<p><strong>Only in Cluster B:</strong> <span class='badge badge-warning'>{len(diff['only_in_b'])} items</span></p>"
                html += "<ul>"
                for key in list(diff['only_in_b'].keys())[:10]:
                    html += f"<li><code>{key}</code></li>"
                if len(diff['only_in_b']) > 10:
                    html += f"<li><em>... and {len(diff['only_in_b']) - 10} more</em></li>"
                html += "</ul>"

            if 'value_differences' in diff:
                html += f"<p><strong>Value Differences:</strong> <span class='badge badge-danger'>{len(diff['value_differences'])} items</span></p>"
                html += "<table><tr><th>Key</th><th>Cluster A</th><th>Cluster B</th></tr>"
                for key, vals in list(diff['value_differences'].items())[:15]:
                    a_val = str(vals['cluster_a'])[:100]
                    b_val = str(vals['cluster_b'])[:100]
                    html += f"<tr><td><code>{key}</code></td><td class='diff-a'>{a_val}</td><td class='diff-b'>{b_val}</td></tr>"
                if len(diff['value_differences']) > 15:
                    html += f"<tr><td colspan='3'><em>... and {len(diff['value_differences']) - 15} more differences</em></td></tr>"
                html += "</table>"

        html += """
    </div>
</body>
</html>
"""
        return html


def main():
    parser = argparse.ArgumentParser(
        description='Compare SONiC CONFIG_DB configurations between clusters',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )

    parser.add_argument('-a', '--cluster-a', required=True,
                        help='CONFIG_DB JSON file for cluster A')
    parser.add_argument('-b', '--cluster-b', required=True,
                        help='CONFIG_DB JSON file for cluster B')
    parser.add_argument('-o', '--output',
                        help='Output file (default: stdout)')
    parser.add_argument('-f', '--format', choices=['text', 'markdown', 'html', 'json'],
                        default='text', help='Output format (default: text)')
    parser.add_argument('-s', '--sections', help='Comma-separated list of sections to compare (default: all critical)')
    parser.add_argument('--list-sections', action='store_true',
                        help='List all available sections and exit')

    args = parser.parse_args()

    # Initialize comparator
    comparator = ConfigComparator(args.cluster_a, args.cluster_b)

    # List sections if requested
    if args.list_sections:
        print("Available sections in CONFIG_DB:")
        all_sections = set(comparator.config_a.keys()) | set(comparator.config_b.keys())
        for section in sorted(all_sections):
            in_a = '✓' if section in comparator.config_a else ' '
            in_b = '✓' if section in comparator.config_b else ' '
            print(f"  [{in_a}] A  [{in_b}] B  {section}")
        return 0

    # Parse sections list
    sections = args.sections.split(',') if args.sections else None

    # Compare configurations
    comparator.compare(sections)

    # Generate report
    if args.format == 'text':
        report = ReportGenerator.generate_text(comparator)
    elif args.format == 'markdown':
        report = ReportGenerator.generate_markdown(comparator)
    elif args.format == 'html':
        report = ReportGenerator.generate_html(comparator)
    elif args.format == 'json':
        report = json.dumps({
            'summary': comparator.stats,
            'differences': comparator.diffs
        }, indent=2)

    # Output report
    if args.output:
        with open(args.output, 'w') as f:
            f.write(report)
        print(f"Report written to: {args.output}")
    else:
        print(report)

    # Exit with non-zero if differences found
    return 1 if comparator.stats['total_differences'] > 0 else 0


if __name__ == '__main__':
    sys.exit(main())
