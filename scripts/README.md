# Scripts Directory - Reference Guide

This directory contains automation scripts for RDMA/RCCL testing, system configuration, and diagnostics for AMD GPU + AI-NIC environments.

## Directory Structure

| Directory | Description |
|-----------|-------------|
| **[`install/`](install/README.md)** | Installation and upgrade scripts for AI-NIC, ROCm, MPI/UCX, and system utilities. |
| **[`networking/`](networking/README.md)** | Fabric discovery, switch configuration, network diagnostics, and RAP service. |
| **[`test/`](test/README.md)** | High-performance benchmarking (RCCL, IB), validation suites, and tuning scripts. |

---

## Installation & Setup (`install/`)

Scripts for deploying software stacks and basic system configuration.

| Script | Description |
|--------|-------------|
| [`ainic_install.sh`](install/ainic_install.sh) | Install AI-NIC software package and drivers |
| [`ainic_upgrade.sh`](install/ainic_upgrade.sh) | Upgrade AI-NIC software package |
| [`amd_anp_install.sh`](install/amd_anp_install.sh) | Install AMD ANP (Accelerated Network Plugin) for RCCL |
| [`anp_install.sh`](install/anp_install.sh) | Helper/Alternative script for ANP installation |
| [`metrics_install.sh`](install/metrics_install.sh) | Install Prometheus node exporters and metric collectors |
| [`mpi_ucx_install.sh`](install/mpi_ucx_install.sh) | Install MPI and UCX libraries with ROCm support |
| [`rccl_install.sh`](install/rccl_install.sh) | Install RCCL library from source |
| [`rccl_test_install.sh`](install/rccl_test_install.sh) | Install RCCL test suite |
| [`perftest_install.sh`](install/perftest_install.sh) | Install RDMA perftest tools (ib_write_bw, ib_write_lat) |
| [`agfhc_test.sh`](install/agfhc_test.sh) | Run AMD GPU Fabric Health Check installation test |
| [`create_udev_rules.sh`](install/create_udev_rules.sh) | Create udev rules for persistent network device naming |
| [`bios_settings.sh`](install/bios_settings.sh) | Display or configure BIOS settings |
| [`compare_bios.py`](install/compare_bios.py) | Compare BIOS settings across multiple nodes |
| [`smc_busscan.sh`](install/smc_busscan.sh) | Scan SMC bus for device topology |
| [`parseAllLogs_NDA.py`](install/parseAllLogs_NDA.py) | Parse and analyze installation/diagnostic logs |
| [`smci_pci_crawler_parser_mi355x_onsite.py`](install/smci_pci_crawler_parser_mi355x_onsite.py) | Parse PCIe topology for MI355x systems |

---

## Networking & Fabric Management (`networking/`)

Tools for fabric discovery, switch management, and network troubleshooting.

### RAP (RDMA Auto-Provisioning)
Located in `networking/rap/`.
| Script | Description |
|--------|-------------|
| [`qos_config_pfc.sh`](networking/rap/qos_config_pfc.sh) | Configure QoS and PFC settings for AI-NIC devices |
| [`dcqcn_config.sh`](networking/rap/dcqcn_config.sh) | Configure DCQCN congestion control parameters |
| [`disable_acs.sh`](networking/rap/disable_acs.sh) | Disable ACS on all PCIe devices that support it |

### Diagnostics & Analysis
| Script | Description |
|--------|-------------|
| [`fabric_discovery.py`](networking/fabric_discovery.py) | Main engine for discovering fabric topology |
| [`fabric_analyzer.py`](networking/fabric_analyzer.py) | Analyzes collected fabric data for faults |
| [`fabric_check.py`](networking/fabric_check.py) | Validates fabric consistency and topology |
| [`fabric_report.py`](networking/fabric_report.py) | Generates summary reports from fabric analysis |
| [`fabric_dashboard.py`](networking/fabric_dashboard.py) | visualization dashboard generator |
| [`ainic_debug.sh`](networking/ainic_debug.sh) | Rapid diagnostic tool for local AI-NIC status |
| [`check_nic_speed.sh`](networking/check_nic_speed.sh) | Verify NIC link speed and status |
| [`rdma_client_debug.sh`](networking/rdma_client_debug.sh) | Debug RDMA client connectivity |
| [`rdma_server_debug.sh`](networking/rdma_server_debug.sh) | Debug RDMA server connectivity |
| [`rdma-tune.sh`](networking/rdma-tune.sh) | Apply kernel tuning for RDMA performance |
| [`connection_breakdown.py`](networking/connection_breakdown.py) | Analyze heavy connections and errors |
| [`count_connections.py`](networking/count_connections.py) | Count active RDMA/TCP connections |
| [`net_summary.py`](networking/net_summary.py) | Summarize host network health |
| [`net_matrix_parser.py`](networking/net_matrix_parser.py) | Parse network latency/bandwidth matrices |
| [`scaleout_net.fact`](networking/scaleout_net.fact) | Ansible custom fact for topology detection |

### Switch Management
| Script | Description |
|--------|-------------|
| [`sonic_parser.py`](networking/sonic_parser.py) | Parse SONiC switch output into structured data |
| [`switch_config.py`](networking/switch_config.py) | Generate switch configurations from specs |
| [`switch_compare.py`](networking/switch_compare.py) | Compare running config against golden config |
| [`switch_summary.py`](networking/switch_summary.py) | Aggregate switch health metrics |
| [`switch_port_info.py`](networking/switch_port_info.py) | Extract detailed switch port counters/errors |
| [`topology_parser.py`](networking/topology_parser.py) | Parser for graph-based topology definitions |

---

## Benchmarking & Verification (`test/`)

Scripts for running performance tests and validating cluster health.

### Benchmarks
| Script | Description |
|--------|-------------|
| [`run-rccl.sh`](test/run-rccl.sh) | Run RCCL benchmarks (all_reduce, etc.) |
| [`test-rccl.sh`](test/test-rccl.sh) | Orchestrate comprehensive RCCL benchmark suites |
| [`run-ib.sh`](test/run-ib.sh) | Run InfiniBand bandwidth and latency tests |
| [`test-ib.sh`](test/test-ib.sh) | Orchestrate multiple IB verification tests |
| [`run-rdma.sh`](test/run-rdma.sh) | Run RDMA performance matrix tests |
| [`run-mpi.sh`](test/run-mpi.sh) | Generic wrapper for MPI jobs |
| [`client.sh`](test/client.sh) | Simple RDMA client test script |
| [`server.sh`](test/server.sh) | Simple RDMA server test script |
| [`pPerftest.sh`](test/pPerftest.sh) | Performance test wrapper with logging |
| [`arp-rccl-test.sh`](test/arp-rccl-test.sh) | ARP-specific RCCL test configuration |

### Utilities & Tuning
| Script | Description |
|--------|-------------|
| [`setup_env.sh`](test/setup_env.sh) | Set environment variables for benchmarks |
| [`config-perf.sh`](test/config-perf.sh) | Apply runtime performance optimizations |
| [`rccl_diag.sh`](test/rccl_diag.sh) | Collect deep system diagnostics for workload validation |
| [`plot-rccl.py`](test/plot-rccl.py) | Generate performance plots from benchmark data |
| [`rccl_minimal.sh`](test/rccl_minimal.sh) | Minimal RCCL validation runner |
| [`rccl_exec.sh`](test/rccl_exec.sh) | Execute RCCL tests with environment prep |
| [`run_rccl_test.sh`](test/run_rccl_test.sh) | Alternative RCCL test wrapper |

---

## Environment Setup

Most scripts expect the following environment variables. Use `test/setup_env.sh` to configure these automatically.

```bash
export ROCM_PATH=/opt/rocm
export OMPI_INSTALL_DIR=/opt/ompi-5.0.8/install
export RCCL_HOME_DIR=/opt/rccl
export ANP_HOME_DIR=/opt/amd-anp
export RCCL_TESTS=/opt/rccl-tests
export PATH=${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH}
export LD_LIBRARY_PATH=${OMPI_INSTALL_DIR}/lib:${RCCL_HOME_DIR}/build/release:${ANP_HOME_DIR}/build:${LD_LIBRARY_PATH}
export LD_PRELOAD=${ANP_HOME_DIR}/build/librccl-net.so:${RCCL_HOME_DIR}/build/release/librccl.so.1.0
```

## Common Usage Examples

### Apply Performance Tuning
```bash
sudo ./test/config-perf.sh
```

### Run System Diagnostics
```bash
sudo ./test/rccl_diag.sh
```

### Run IB Bandwidth Test
```bash
./test/run-ib.sh --device rdma0 --server 10.24.16.109 --client 10.24.16.110 --qp 4
```

### Run RCCL All_Reduce Benchmark
```bash
./test/run-rccl.sh --nodes 8 --collective all_reduce
```

### Configure NIC QoS and PFC
```bash
sudo ./networking/rap/qos_config_pfc.sh
sudo ./networking/rap/dcqcn_config.sh
```

## Prerequisites

- ROCm 6.3+ or 7.0+
- AMD MI300X or newer GPUs
- Pollara AI-NICs with RDMA support
- OpenMPI 4.1.6 or 5.0.8 with UCX
- RCCL and AMD-ANP plugin

## Documentation

For a complete index of documentation, see [`docs/README.md`](../docs/README.md).

### Key Guides
- **Installation**: [`AINIC_INSTALL.md`](../docs/AINIC_INSTALL.md)
- **Testing**: [`AINIC_TEST.md`](../docs/AINIC_TEST.md)
- **Troubleshooting**: [`AINIC_DEBUG.md`](../docs/AINIC_DEBUG.md)
- **Fabric Management**: [`FABRIC_DISCOVERY.md`](../docs/FABRIC_DISCOVERY.md)
- **Switch Configuration**: [`SWITCH_GUIDE.md`](../docs/SWITCH_GUIDE.md)
