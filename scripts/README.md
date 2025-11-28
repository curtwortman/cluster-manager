# Scripts Directory - Reference Guide

This directory contains automation scripts for RDMA/RCCL testing, system configuration, and diagnostics for AMD GPU + AI-NIC environments.

## Quick Start Scripts

| Script | Description |
|--------|-------------|
| [`rccl_diag.sh`](rccl_diag.sh) | System diagnostics collector for RDMA and GPU workload validation |
| [`run-ib.sh`](run-ib.sh) | Run InfiniBand bandwidth and latency tests between two nodes |
| [`run-rccl.sh`](run-rccl.sh) | Run RCCL benchmarks (all_reduce, all_gather, etc.) on specified nodes |
| [`test-ib.sh`](test-ib.sh) | Orchestrate multiple IB tests with predefined test cases |
| [`test-rccl.sh`](test-rccl.sh) | Orchestrate comprehensive RCCL benchmark test suites |
| [`run-rdma.sh`](run-rdma.sh) | Run RDMA performance matrix tests |

## Configuration Scripts

| Script | Description |
|--------|-------------|
| [`setup_env.sh`](setup_env.sh) | Set environment variables for RCCL tests (ROCm, MPI, NCCL paths) |
| [`qos_config.sh`](qos_config.sh) | Configure QoS and PFC settings for AI-NIC devices |
| [`dcqcn_config.sh`](dcqcn_config.sh) | Configure DCQCN congestion control parameters |
| [`disable_acs.sh`](disable_acs.sh) | Disable ACS on all PCIe devices that support it (peer-to-peer) |
| [`perf-config.sh`](perf-config.sh) | Apply runtime performance optimizations (CPU governor, hugepages, ulimits) |
| [`rdma-tune.sh`](rdma-tune.sh) | RDMA performance tuning and optimization settings |
| [`create_udev_rules.sh`](create_udev_rules.sh) | Create udev rules for network devices |

## Installation Scripts

| Script | Description |
|--------|-------------|
| [`ainic_install.sh`](ainic_install.sh) | Install AI-NIC software package and drivers |
| [`ainic_upgrade.sh`](ainic_upgrade.sh) | Upgrade AI-NIC software package |
| [`anp_install.sh`](anp_install.sh) | Install ANP software |
| [`amd_anp_install.sh`](amd_anp_install.sh) | Install AMD ANP (Accelerated Network Plugin) for RCCL |
| [`mpi_ucx_install_v1.sh`](mpi_ucx_install_v1.sh) | Install MPI and UCX libraries with ROCm support |
| [`perftest_install.sh`](perftest_install.sh) | Install RDMA perftest tools (ib_write_bw, ib_write_lat) |
| [`rccl_install.sh`](rccl_install.sh) | Install RCCL library from source |
| [`rccl_test_install.sh`](rccl_test_install.sh) | Install RCCL test suite |

## Utility and Analysis Scripts

| Script | Description |
|--------|-------------|
| [`rccl_minimal.sh`](rccl_minimal.sh) | Minimal RCCL test runner for quick validation |
| [`rccl_exec.sh`](rccl_exec.sh) | Execute RCCL tests with pre-configured environment |
| [`run_rccl_test.sh`](run_rccl_test.sh) | Alternative RCCL test execution wrapper |
| [`arp-rccl-test.sh`](arp-rccl-test.sh) | ARP-specific RCCL test configuration |
| [`pPerftest.sh`](pPerftest.sh) | Performance test wrapper with logging |
| [`check_nic_speed.sh`](check_nic_speed.sh) | Verify NIC link speed and status |
| [`debug.sh`](debug.sh) | General debugging helper script |
| [`bios_settings.sh`](bios_settings.sh) | Display or configure BIOS settings |
| [`compare_bios.py`](compare_bios.py) | Compare BIOS settings across multiple nodes |
| [`config-perf.sh`](config-perf.sh) | Alternative performance configuration script |
| [`rdma_client_debug.sh`](rdma_client_debug.sh) | Debug RDMA client connectivity |
| [`rdma_server_debug.sh`](rdma_server_debug.sh) | Debug RDMA server connectivity |
| [`smc_busscan.sh`](smc_busscan.sh) | Scan SMC bus for device topology |

## Analysis and Parsing Scripts

| Script | Description |
|--------|-------------|
| [`plot-rccl.py`](plot-rccl.py) | Generate performance plots from RCCL benchmark JSON output |
| [`parseAllLogs_NDA.py`](parseAllLogs_NDA.py) | Parse and analyze RCCL logs for performance metrics |
| [`smci_pci_crawler_parser_mi355x_onsite.py`](smci_pci_crawler_parser_mi355x_onsite.py) | Parse PCIe topology for MI355x systems |
| [`smci_pci_crawler_parser_mi355x_onsite_v1.py`](smci_pci_crawler_parser_mi355x_onsite_v1.py) | Updated PCIe topology parser for MI355x |

## Environment Setup

Most scripts expect the following environment variables:
- `ROCM_PATH`: ROCm installation path (default: `/opt/rocm`)
- `OMPI_INSTALL_DIR`: OpenMPI installation (default: `/opt/ompi-5.0.8/install`)
- `RCCL_HOME_DIR`: RCCL installation (default: `/opt/rccl`)
- `ANP_HOME_DIR`: AMD ANP plugin (default: `/opt/amd-anp`)
- `RCCL_TESTS`: RCCL tests directory (default: `/opt/rccl-tests`)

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

Use `setup_env.sh` to configure these automatically.
## Common Usage Examples

### Apply Performance Tuning
```bash
sudo ./perf-config.sh
```

### Run System Diagnostics
```bash
sudo ./rccl_diag.sh
```

### Run IB Bandwidth Test
```bash
./run-ib.sh --device rdma0 --server 10.24.16.109 --client 10.24.16.110 --qp 4
```

### Run RCCL All_Reduce Benchmark
```bash
./run-rccl.sh --nodes 8 --collective all_reduce
```

### Configure NIC QoS and PFC
```bash
sudo ./qos_config.sh
sudo ./dcqcn_config.sh
```

## Prerequisites

- ROCm 6.3+ or 7.0+
- AMD MI300X or newer GPUs
- Pollara AI-NICs with RDMA support
- OpenMPI 4.1.6 or 5.0.8 with UCX
- RCCL and AMD-ANP plugin

## See Also

- [AINIC_INSTALL.md](../AINIC_INSTALL.md) - Installation guide
- [AINIC_TEST.md](../AINIC_TEST.md) - Testing procedures
- [AINIC_DEBUG.md](../AINIC_DEBUG.md) - Troubleshooting guide
- [project-instructions.md](../project-instructions.md) - Development standards
