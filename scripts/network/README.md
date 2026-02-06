# Network & Fabric Scripts

Tools for fabric configuration, discovery, and network-specific monitoring.

## Available Scripts

### Fabric & Discovery

| Script                | Description                                     |
| --------------------- | ----------------------------------------------- |
| `fabric_discovery.py` | Main engine for discovering fabric topology.    |
| `fabric_analyzer.py`  | Analyzes collected fabric data for faults.      |
| `fabric_report.py`    | Generates summary reports from fabric analysis. |
| `fabric_check.py`     | Validates fabric consistency.                   |
| `fabric_dashboard.py` | Visualization dashboard generator.              |
| `topology_parser.py`  | Parser for graph-based topology definitions.    |

### Configuration & Tuning

| Script              | Description                                   |
| ------------------- | --------------------------------------------- |
| `switch_config.py`  | Generate switch configurations from specs.    |
| `switch_compare.py` | Compare running config against golden config. |
| `rdma-tune.sh`      | Apply kernel tuning for RDMA performance.     |
| `scaleout_net.fact` | Ansible custom fact for topology detection.   |

### Monitoring & Status

| Script                    | Description                                      |
| ------------------------- | ------------------------------------------------ |
| `nic_summary.py`          | Summarize host network health.                   |
| `check_nic_speed.sh`      | Verify NIC link speed and status.                |
| `switch_summary.py`       | Aggregate switch health metrics.                 |
| `switch_port_info.py`     | Extract detailed switch port counters/errors.    |
| `sonic_parser.py`         | Parse SONiC switch throughput and register data. |
| `connection_breakdown.py` | Analyze heavy connections and errors.            |
| `count_connections.py`    | Count active RDMA/TCP connections.               |
| `nic_matrix_parser.py`    | Parse latency and bandwidth matrix results.      |

Note: RDMA Auto-Provisioning (RAP) scripts have been moved to `scripts/rap/`.
