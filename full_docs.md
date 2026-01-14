FILE: ./scripts/install/README.md
---
# Installation Scripts

This directory contains scripts for installing and configuring software components, including drivers, libraries, and utilities.

## Scripts

| Script | Description |
|--------|-------------|
| `ainic_install.sh` | Installs the AMD AI-NIC software stack (drivers, firmware, tools). |
| `ainic_upgrade.sh` | Upgrades an existing AI-NIC installation. |
| `amd_anp_install.sh` | Installing AMD ANP (Accelerated Network Plugin). |
| `anp_install.sh` | Helper script for ANP installation. |
| `bios_settings.sh` | Tools for viewing and configuring BIOS settings. |
| `compare_bios.py` | Utility to compare BIOS settings across nodes. |
| `create_udev_rules.sh` | Generates consistent udev rules for network interfaces. |
| `metrics_install.sh` | Installs metrics collection tools (Prometheus exporters, etc.). |
| `mpi_ucx_install.sh` | Installs OpenMPI and UCX with ROCm support. |
| `parseAllLogs_NDA.py` | Helper utility for parsing installation/diagnostic logs. |
| `perftest_install.sh` | Installs standard RDMA performance testing tools (`ib_write_bw`, etc.). |
| `rccl_install.sh` | Installs RCCL library from source. |
| `rccl_test_install.sh` | Installs RCCL test suite. |
| `smc_busscan.sh` | Scans the SMC bus for hardware topology verification. |
| `smci_pci_crawler_parser_mi355x_onsite.py` | specialized parsing tool for MI355x PCIe topology validation. |

## Usage

Most scripts are designed to be run directly on the target node and generally require `sudo` privileges.

### `ainic_install.sh`
Installs the full AI-NIC stack.
```bash
sudo ./ainic_install.sh
```

### `metrics_install.sh`
Installs exporters for Prometheus monitoring.
```bash
sudo ./metrics_install.sh
```

### `create_udev_rules.sh`
Generates persistent naming rules for network interfaces.
```bash
sudo ./create_udev_rules.sh
```

## Documentation

- **Installation Guide**: [`AINIC_INSTALL.md`](../../docs/AINIC_INSTALL.md)
- **Upgrade Guide**: [`AINIC_UPGRADE.md`](../../docs/AINIC_UPGRADE.md)
-e 

FILE: ./scripts/test/README.md
---
# Test & Benchmark Scripts

This directory contains scripts for benchmarking RDMA network performance, RCCL collective performance, and general InfiniBand verification.

## Scripts

### Benchmark Orchestration
| Script | Description |
|--------|-------------|
| `run-rccl.sh` | Primary wrapper for running RCCL collective benchmarks (all_reduce, etc.). |
| `test-rccl.sh` | Comprehensive suite runner for multiple RCCL tests. |
| `run-ib.sh` | Wrapper for running InfiniBand/RDMA bandwidth/latency tests. |
| `test-ib.sh` | Suite runner for IB verification tests. |
| `run_rccl_test.sh` | Alternative wrapper for RCCL testing. |

### Configuration & Setup
| Script | Description |
|--------|-------------|
| `setup_env.sh` | Exports necessary environment variables (MPI, ROCm, RCCL paths). Source this script before running tests manually. |
| `config-perf.sh` | Applies system-level performance tunings (CPU governor, memory settings). |

### Diagnostics & Validation
| Script | Description |
|--------|-------------|
| `rccl_diag.sh` | Collects deep system diagnostics (PCIe, NUMA, GPU state) relevant to RCCL performance. |
| [`rccl_minimal.sh`](rccl_minimal.sh) | Minimal RCCL validation runner |
| [`plot-rccl.py`](plot-rccl.py) | Generates plots from RCCL benchmark JSON output. |

## Documentation

- **Testing Guide**: [`AINIC_TEST.md`](../../docs/AINIC_TEST.md)
-e 

FILE: ./scripts/networking/rap/README.md
---
# RAP - RDMA Auto-Provisioning Service

This service automatically configures RDMA settings (DCQCN, ACS, and QoS) at system startup.

## Installation

Run the installation script:

```bash
cd /path/to/XAI/POC/node_scripts
sudo ./scripts/networking/rap/install-service.sh
```

This will:
- Make all scripts executable
- Create the systemd service with correct paths
- Enable the service to run at boot

## Service Management

### Start the service manually
```bash
sudo systemctl start rap.service
```

### Check service status
```bash
sudo systemctl status rap.service
```

### Restart the service (re-run all scripts)
```bash
sudo systemctl restart rap.service
```

### View service logs
```bash
sudo journalctl -u rap.service
```

### View recent logs with follow
```bash
sudo journalctl -u rap.service -f
```

### Disable auto-start at boot
```bash
sudo systemctl disable rap.service
```

### Enable auto-start at boot
```bash
sudo systemctl enable rap.service
```

## How It Works

The service executes the following scripts in order:

1. **disable_acs.sh** - Disables ACS on all PCIe devices that support it
2. **qos_config_pfc.sh** - Configures QoS settings including PFC and DSCP priorities
3. **dcqcn_config.sh** - Configures DCQCN parameters on all RDMA devices

The service is configured as:
- **Type: oneshot** - Runs once and exits
- **RemainAfterExit: yes** - Allows systemd to track the service and enable restart
- **Restart: no** - Does not automatically restart on failure
- **After: network-online.target** - Waits for network to be available

## Troubleshooting

If the service fails:

1. Check the service status for error messages:
   ```bash
   sudo systemctl status rap.service
   ```

2. View detailed logs:
   ```bash
   sudo journalctl -u rap.service -n 50 --no-pager
   ```

3. Test individual scripts manually:
   ```bash
   sudo ./scripts/networking/rap/disable_acs.sh
   sudo ./scripts/networking/rap/qos_config_pfc.sh
   sudo ./scripts/networking/rap/dcqcn_config.sh
   ```

4. Verify script permissions:
   ```bash
   ls -l *.sh
   ```

## Uninstallation

To remove the service:

```bash
sudo systemctl stop rap.service
sudo systemctl disable rap.service
sudo rm /etc/systemd/system/rap.service
sudo systemctl daemon-reload
```

-e 

FILE: ./scripts/networking/README.md
---
# Networking Scripts

This directory contains diagnostic, configuration, and analysis tools for the high-performance network fabric.

## Subdirectories

- **[rap](rap/README.md)**: (RDMA Auto-Provisioning) Service scripts for automatic QoS and DCQCN configuration.

## Scripts

### Fabric Analysis
| Script | Description |
|--------|-------------|
| `fabric_discovery.py` | Main discovery engine. Connects to switches and collects state. |
| `fabric_check.py` | Validates fabric topology and connectivity consistency. |
| `fabric_analyzer.py` | Analyzes collected data for faults and performance issues. |
| `fabric_report.py` | Generates human-readable reports from analysis logic. |
| `fabric_dashboard.py` | Generates visual dashboards (Markdown/HTML) of fabric health. |

### Diagnostic Tools
| Script | Description |
|--------|-------------|
| `ainic_debug.sh` | Rapid diagnostic tool for local AI-NIC status. |
| `check_nic_speed.sh` | fast check for link speed/status on all interfaces. |
| `rdma_client_debug.sh` / `rdma_server_debug.sh` | Pair of scripts for debugging point-to-point RDMA connectivity issues. |
| `connection_breakdown.py` | Analyzes active connection state and errors. |
| `count_connections.py` | Statistics on active RDMA/TCP connections. |
| `net_summary.py` | summarized network health view for a node. |

### Configuration & Parsers
| Script | Description |
|--------|-------------|
| `rdma-tune.sh` | Applies detailed kernel tuning for RDMA performance. |
| `scaleout_net.fact` | Ansible custom fact script for network topology detection. |
| `sonic_parser.py` | Library for parsing SONiC switch output (show commands) into JSON. |
| `switch_config.py` | Generates switch configurations based on design specs. |
| `switch_compare.py` | Compares running switch config against intended golden config. |
| `switch_port_info.py` | Extracts detailed port metrics and errors. |
| `switch_summary.py` | Aggregates switch health metrics. |
| [`topology_parser.py`](topology_parser.py) | Parser for graph-based topology definitions |

## Documentation

For detailed guides on using these tools, refer to:

- **Fabric Discovery**:
  - [`FABRIC_DISCOVERY.md`](../../docs/FABRIC_DISCOVERY.md)
  - [`FABRIC_ANALYZER.md`](../../docs/FABRIC_ANALYZER.md)
- **Host Networking**:
  - [`NET_DEBUG.md`](../../docs/NET_DEBUG.md)
  - [`AINIC_DEBUG.md`](../../docs/AINIC_DEBUG.md)
- **Switch Management**:
  - [`SWITCH_GUIDE.md`](../../docs/SWITCH_GUIDE.md)
  - [`SWITCH_DEBUG.md`](../../docs/SWITCH_DEBUG.md)
  - [`SWITCH_CONFIG.md`](../../docs/SWITCH_CONFIG.md)
  - [`SWITCH_COMPARE.md`](../../docs/SWITCH_COMPARE.md)
  - [`SONIC_COMMANDS.md`](../../docs/SONIC_COMMANDS.md)
-e 

FILE: ./scripts/README.md
---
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
-e 

FILE: ./docs/AINIC_INSTALL.md
---
# Pollara AI-NIC Software and Firmware Installation

This quick start guide describes how to set up a GPU system with AMD MI GPUs and AI-NICs to run **IB** and **RCCL** benchmark tests.
It focuses only on test enablement. For in-depth configuration and performance tuning, refer to the _AMD Pensando POLLARA Series User Guide (UG1717)_.

### Installation Steps Overview

1. [Setup Environment](#1-setup-environment)
2. [AI-NIC Setup (Software & Firmware)](#2-ai-nic-setup-software--firmware)
3. [Install ROCm](#3-install-rocm)
4. [Install UCX](#4-install-ucx)
5. [Install MPI](#5-install-mpi)
6. [Install RCCL](#6-install-rccl)
7. [Install RCCL-Tests](#7-install-rccl-tests)
8. [Install ANP Plugin](#8-install-anp-plugin)
9. [Configuration](#configuration)

**Prerequisites**
- Root or sudo access to the target machine.
- Internet access for downloading packages (or a local mirror).
- Supported OS (e.g., Ubuntu 22.04).
- **Note:** BKC (Base Kernel Configuration) is vendor dependent. Verify that your platform firmware matches your system’s supported BKC version.

---

## Install Software

---

### 1. Setup Environment

Recommendation for source and build directories to be installed at `/opt` but can be installed at different common locations such as in user directory.

```bash
export ROCM_PATH=/opt/rocm
export WORKDIR=/opt
```

### 2. AI-NIC Setup (Software & Firmware)

The **AI-NIC software package** contains:
1. Pollara software package (`ainic_fw_salina.tar`)
2. Ethernet + RDMA drivers (`ionic` and `ionic_rdma`)
3. Host tools

Repositories are available at: https://repo.radeon.com/amdainic/pensando/

#### 2.1 Install Software and Drivers
Download and unpack the bundle (contains `firmware/` and `host_sw_pkg.tar.gz`):

```bash
export AINIC_FW_PACKAGE="ainic_fw_salina.tar"
export HOST_SW_PACKAGE="host_sw_pkg.tar.gz"

tar -xvf $AINIC_FW_PACKAGE
tar -xzf $HOST_SW_PACKAGE
cd host_sw_pkg
./install.sh
```

**Verify Installation:**
```bash
nicctl show version host-software
```
Expected output should show versions for nicctl, IPC driver, ionic driver, and host tools. Such as the following:

```bash
nicctl : 1.117.1-a-3
IPC driver : 1.117.1.a.3
ionic driver : 25.06.4.001
host tools : 1.110.0-a-104
```

#### 2.2 Upgrade Firmware
Ensure compatible versions of `nicctl` and IPC driver before upgrading firmware.

```bash
# Check current versions
nicctl show version host-software
nicctl show version firmware | grep -i firmware

# Upgrade firmware (replace <card_uuid> or use -all)
# Ensure AINIC_FW_PACKAGE is set
export AINIC_FW_PACKAGE="ainic_fw_salina.tar"
nicctl update firmware -i $AINIC_FW_PACKAGE
```

**Reset Cards to Apply Firmware:**
```bash
nicctl reset card -all
# Wait for cards to re-initialize
```

---

### 3. Install ROCm

Follow the official ROCm installation procedure at https://rocm.docs.amd.com/projects/install-on-linux/en/latest/install/quick-start.html.

After installation, reboot and verify:

```bash
sudo reboot
# After reboot:
amd-smi version
rocminfo | head
```

---

### 4. Install UCX

Ensure that UCX version aligns to your ROCM installation at https://rocm.docs.amd.com/en/develop/compatibility/compatibility-matrix.html

```bash
cd $WORKDIR
export UCX_VERSION="1.19.0"
rm -rf ucx-${UCX_VERSION}
mkdir -p ucx-${UCX_VERSION}
wget -nc https://github.com/openucx/ucx/releases/download/v${UCX_VERSION}/ucx-${UCX_VERSION}.tar.gz
tar -zxf ucx-$UCX_VERSION.tar.gz -C ucx-${UCX_VERSION} --strip-components=1
cd ucx-${UCX_VERSION}
mkdir build
cd build
../configure --prefix=${WORKDIR}/ucx-${UCX_VERSION}/install --with-rocm=${ROCM_PATH}
make -j $(nproc)
make install
export UCX_INSTALL_DIR=${WORKDIR}/ucx-${UCX_VERSION}/install
[ -d "$UCX_INSTALL_DIR" ] || echo "Directory $UCX_INSTALL_DIR not found!"
```

**Verify UCX:**
```bash
${UCX_INSTALL_DIR}/bin/ucx_info -v
```

### 5. Install MPI

If UCX version changes, rebuild MPI.

```bash
cd $WORKDIR
# Choose version
# export OMPI_VERSION="4.1.6"
export OMPI_VERSION="5.0.8"

rm -rf ompi-${OMPI_VERSION}
mkdir -p ompi-${OMPI_VERSION}
wget -nc https://download.open-mpi.org/release/open-mpi/v${OMPI_VERSION%.*}/openmpi-${OMPI_VERSION}.tar.gz
tar -zxf openmpi-${OMPI_VERSION}.tar.gz -C ompi-${OMPI_VERSION} --strip-components=1
cd ompi-${OMPI_VERSION}
mkdir build
cd build
../configure --prefix=${WORKDIR}/ompi-${OMPI_VERSION}/install --with-ucx=${UCX_INSTALL_DIR} --disable-oshmem --disable-mpi-fortran
make -j $(nproc)
make install
export OMPI_INSTALL_DIR=${WORKDIR}/ompi-${OMPI_VERSION}/install
[ -d "$OMPI_INSTALL_DIR" ] || echo "Directory $OMPI_INSTALL_DIR not found!"
```

**Verify MPI:**
```bash
${OMPI_INSTALL_DIR}/bin/mpirun --version
```

---

### 6. Install RCCL

Choose RCCL branch according to ROCm version:
- ROCm 7.0.x → `drop/2025-08`
- ROCm 6.3.x / 6.4.x → `drop/2025-06-J13A-1`

```bash
cd $WORKDIR
# Choose RCCL branch according to ROCm version (e.g., drop/2025-08 for ROCm 7.0.x)
export RCCL_BRANCH="drop/2025-08"

git clone https://github.com/ROCm/rccl.git
cd rccl
git checkout $RCCL_BRANCH
./install.sh -l --prefix build/ --disable-mscclpp --disable-msccl-kernel
export RCCL_INSTALL_DIR=$(pwd)/build
```

**Verify RCCL:**
- Check for `librccl.so.*` in `build/`
- Check for `hipify/` and `include/` directories

---

### 7. Install RCCL-Tests

Rebuild when OMPI or RCCL versions change.

```bash
cd $WORKDIR
git clone https://github.com/ROCm/rccl-tests
cd rccl-tests
rm -rf build
make MPI=1 MPI_HOME=${OMPI_INSTALL_DIR} NCCL_HOME=${RCCL_INSTALL_DIR} -j $(nproc)
```

**Verify Build:**
- Check for `all_reduce_perf` and other binaries in `build/`

---

### 8. Install ANP Plugin

Rebuild when OMPI or RCCL versions change.
- ROCm 7.0.x → `tags/v1.1.0-5`
- ROCm 6.3.x/6.4.x → `tags/v1.1.0-4D`

```bash
cd $WORKDIR
export RCCL_HOME=${RCCL_INSTALL_DIR}
export MPI_LIB_PATH=${OMPI_INSTALL_DIR}/lib
export MPI_INCLUDE=${OMPI_INSTALL_DIR}/include

# Choose ANP tag (e.g., tags/v1.1.0-5 for ROCm 7.0.x)
export ANP_TAG="tags/v1.1.0-5"

git clone https://github.com/rocm/amd-anp.git
cd amd-anp
git checkout $ANP_TAG
make RCCL_HOME=$RCCL_HOME MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH

make RCCL_HOME=$RCCL_HOME ROCM_PATH=${ROCM_PATH} install
```

**Verify Build:**
- Check for `librccl-net.so` in `build/`

---

## Configuration

### 1. Disable NUMA Balancing

NUMA balancing automatically moves memory pages to the node where the CPU thread is running. For RDMA and GPU workloads, this can inadvertently move pinned memory or cause page faults during critical data transfers, leading to unpredictable latency and reduced throughput.

```bash
sysctl kernel.numa_balancing=0
cat /proc/sys/kernel/numa_balancing
```

### 2. Disable ACS (Bare Metal)

Access Control Services (ACS) isolates PCIe devices, forcing peer-to-peer (P2P) traffic between GPUs and NICs to route through the CPU Root Complex. Disabling ACS allows direct P2P communication over the PCIe switch, significantly lowering latency and increasing bandwidth for GPU-Direct RDMA.

```bash
lspci -vvv | grep -i acsctl | grep +
for BDF in `lspci -d "*:*:*" | awk '{print $1}'`; do
  setpci -v -s ${BDF} ECAP_ACS+0x6.w=0000
done
```

Refer to: https://rocm.docs.amd.com/en/docs-6.1.5/how-to/tuning-guides/mi300x/workload.html#disable-acs-for-multi-node-rccl

---

### 3. Ensure CPU Governor is set to performance

Power-saving governors (like `ondemand` or `powersave`) dynamically scale CPU frequency. This frequency switching introduces jitter and latency, which can severely degrade the performance of latency-sensitive RDMA operations and high-speed network interrupts.

```bash
sudo cpufreq-set -g performance
```

### 4. Assign Persistent Network Interface Names

Default interface naming (e.g., `ens1f0`) can change if hardware is added or removed. Assigning persistent names (e.g., `ai0`, `ai1`) ensures that MPI hostfiles, scripts, and configuration files remain valid and consistent across the cluster.

```bash
lshw -c network -businfo
```

Create `/etc/udev/rules.d/61-persistent-net.rules`:

```bash
ACTION=="add", SUBSYSTEM=="net", KERNELS=="0000:06:00.0", NAME="ai0"
ACTION=="add", SUBSYSTEM=="net", KERNELS=="0000:25:00.3", NAME="ai1"
ACTION=="add", SUBSYSTEM=="net", KERNELS=="0000:45:00.3", NAME="ai2"
...
```

Reload udev rules for effect.

---

### 5. Configure IP Connectivity

While RDMA transfers data directly, the RDMA Connection Manager (CM) uses standard TCP/IP for the initial handshake and connection setup. Configuring IPs and ensuring Jumbo Frames (MTU 9000) is essential for establishing connections and maximizing packet efficiency.

Example for **2 nodes**, 8 AI-NIC ports each, Host-A (ai0–ai7 to Host-B)

#### Host-A

```bash
sysctl net.ipv4.conf.all.rp_filter=2
for i in {0..7}; do
  ip link set ai$i mtu 9000
done
ip route add 20.0.4.0/24 via 20.0.3.1
```

#### Host-B

```bash
sysctl net.ipv4.conf.all.rp_filter=2
ip addr add 20.0.4.0/31 dev ai0
for i in {0..7}; do
  ip link set ai$i mtu 9000
done
ip route add 20.0.3.0/24 via 20.0.4.1
```

---

### 5. Congestion Management

RoCEv2 relies on a lossless network fabric. Priority Flow Control (PFC) prevents packet loss by pausing traffic when buffers fill, while Quality of Service (QoS) ensures that RDMA traffic (data and control packets) is prioritized over standard Ethernet traffic.

For **Pollara NICs** using **RoCEv2**, AMD recommends **PFC + DCQCN**.

#### Enable PFC

```bash
for i in $(sudo nicctl show port | grep Port | awk '{print $3}'); do
  sudo nicctl update port -p $i --pause-type pfc --rx-pause enable --tx-pause enable
done
```

#### Enable Auto-Neg

```bash
for i in $(sudo nicctl show port | grep Port | awk '{print $3}'); do
  sudo nicctl update port --port $i --auto-neg enable
done
```

#### Configure QoS

```bash
cts_dscp=48
cts_prio=6
data_dscp=26
data_prio=3
default_prio=0
cnp_dscp=48
cnp_prio=6
sudo nicctl update qos pfc --priority 0 --no-drop disable
sudo nicctl update qos dscp-to-purpose --dscp $cts_dscp --purpose xccl-cts
sudo nicctl update qos dscp-to-purpose $data_dscp --purpose data
sudo nicctl update qos --classification-type pcp
sudo nicctl update qos --classification-type dscp
sudo nicctl update qos dscp-to-priority --dscp 0-63 --priority 0
sudo nicctl update qos dscp-to-priority --dscp 0-23,25-45,47-63 --priority $default_prio
sudo nicctl update qos dscp-to-priority --dscp $cts_dscp --priority $cts_prio
sudo nicctl update qos dscp-to-priority --dscp $data_dscp --priority $data_prio
sudo nicctl update qos dscp-to-priority --dscp $cnp_dscp --priority $cnp_prio
sudo nicctl update qos pfc --priority $data_prio --no-drop enable
sudo nicctl update qos scheduling --priority $data_prio,$default_prio,$cts_prio --dwrr 99,1,0 --rate-limit 0,0,10
```

#### Verify QoS and PFC

```bash
nicctl show port --brief
nicctl show qos
```

---

### 6. Configure DCQCN

Data Center Quantized Congestion Notification (DCQCN) provides end-to-end congestion control for RoCE. It allows the NIC to throttle transmission rates in response to network congestion (ECN marks), preventing buffer overflows and ensuring fair bandwidth allocation across flows.

```bash
TOKEN_BUCKET_SIZE=800000
AI_RATE=160
ALPHA_UPDATE_INTERVAL=1
ALPHA_UPDATE_G=512
INITIAL_ALPHA_VALUE=64
RATE_INCREASE_BYTE_COUNT=431068
HAI_RATE=300
RATE_REDUCE_MONITOR_PERIOD=1
RATE_INCREASE_THRESHOLD=1
RATE_INCREASE_INTERVAL=1
CNP_DSCP=46

ROCE_DEVICES=$(ibv_devices | grep rdma | awk '{print $1}' | paste -sd " ")
for roce_dev in $ROCE_DEVICES; do
  sudo nicctl update dcqcn -r $roce_dev -i 1 \
    --token-bucket-size $TOKEN_BUCKET_SIZE \
    --ai-rate $AI_RATE \
    --alpha-update-interval $ALPHA_UPDATE_INTERVAL \
    --alpha-update-g $ALPHA_UPDATE_G \
    --initial-alpha-value $INITIAL_ALPHA_VALUE \
    --rate-increase-byte-count $RATE_INCREASE_BYTE_COUNT \
    --hai-rate $HAI_RATE \
    --rate-reduce-monitor-period $RATE_REDUCE_MONITOR_PERIOD \
    --rate-increase-threshold $RATE_INCREASE_THRESHOLD \
    --rate-increase-interval $RATE_INCREASE_INTERVAL \
    --cnp-dscp $CNP_DSCP
done
```

#### Verify DCQCN

```bash
sudo nicctl show dcqcn -r rdma0 -i 1
```
-e 

FILE: ./docs/FABRIC_ANALYZER.md
---
# Fabric Analyzer Documentation

**Intelligence & Validation Engine for HPC Fabric Analysis**

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Validation Checks](#validation-checks)
- [Configuration](#configuration)
- [Output Format](#output-format)
- [Usage](#usage)
- [Customization](#customization)

---

## Overview

**fabric_analyzer.py** is the intelligence and validation engine that performs deep analysis of discovered fabric topology against architectural design specifications. It loads the topology model generated by `fabric_discovery.py`, applies comprehensive validation rules from `fabric_rules.yaml`, and produces structured validation results.

### Key Features

- **Design-Driven Validation**: Compares actual topology against expected design
-  **Comprehensive Checks**: 10+ validation categories covering all fabric layers
- **Impact Assessment**: Analyzes how failures affect redundancy and bandwidth
- **Actionable Results**: Structured JSON output for downstream reporting
- **Configurable Specs**: External YAML-based validation rules
- **Zero Discovery Logic**: Pure validation - no topology discovery

---

## Architecture

### Processing Flow

```
┌─────────────────────────┐
│  fabric_topology.json   │  ← Input: Discovered topology
└────────────┬────────────┘
             │
             ▼
┌─────────────────────────┐
│   fabric_rules.yaml     │  ← Input: Validation specifications
└────────────┬────────────┘
             │
             ▼
    ╔════════════════════╗
    ║ fabric_analyzer.py ║
    ╚════════┬═══════════╝
             │
    ┌────────┴──────────┐
    │                   │
    │ 1. Load Topology  │
    │ 2. Load Rules     │
    │ 3. Run Validators │
    │ 4. Export Results │
    │                   │
    └────────┬──────────┘
             │
             ▼
┌─────────────────────────┐
│ fabric_validation.json  │  ← Output: Validation results
└─────────────────────────┘
```

### Class Structure

```python
FabricModel
├─ devices: dict          # Device inventory
├─ links: list            # All links
├─ summary: dict          # Discovery summary
└─ rail_map: dict         # Rail mappings

FabricDesignSpec
├─ global_rules: dict     # Network-wide settings
├─ node_counts: dict      # Expected device counts
├─ link_counts: dict      # Expected link counts
├─ rail_spec: dict        # Rail configurations
└─ thresholds: dict       # Error thresholds

FabricValidator
├─ model: FabricModel
├─ spec: FabricDesignSpec
├─ checks: list           # Validation results
├─ issues: list           # Detected problems
├─ rail_stats: dict       # Rail health metrics
└─ run_all_checks()      # Execute all validations
```

---

## Validation Checks

The analyzer performs validates across multiple dimensions:

### 1. Connectivity Validation

**Purpose**: Verify expected link counts between tiers

**Checks**:
- L1 Leaf → Spine link count
- L2 Leaf → Spine link count
- Spine → Superspine link count
- Host → Leaf link count

**Example Check**:
```json
{
  "id": "LS-001",
  "conn": "Rail1-L1 ↔ Spines",
  "exp": 8,
  "act": 8,
  "status": "✅ PASS",
  "details": "OK"
}
```

**Failure Modes**:
- Missing links (act < exp)
- Extra links (act > exp)

### 2. Physical Layer Validation

**Purpose**: Detect mis configurations and hardware issues

**Checks**:
- Speed mismatches (both ends should report same speed)
- FEC mismatches (RS-FEC expected for 400G)
- Symbol errors (indicates cable/transceiver issues)
- CRC errors
- Interface flaps

**Example Check**:
```json
{
  "link": "Rail1-L1:Ethernet0 ↔ Rail1-S1:Ethernet256",
  "status": "❌ FAIL",
  "issues": "Speed mismatch: 400G vs 200G, FEC mismatch: rs vs none"
}
```

### 3. Topology Consistency

**Purpose**: Validate graph structure and rail topology

**Checks**:
- Rail-Only vs Standard architecture detection
- Multi-plane consistency
- Leaf-spine connectivity patterns
- Superspine redundancy

**Architecture Detection**:
```python
# Rail-Only: Each host connects only to switches in its assigned rail
# Standard: Hosts may connect across multiple rails
```

### 4. Capacity & Oversubscription Analysis

**Purpose**: Analyze bandwidth ratios

**Checks**:
- Uplink/Downlink ratio for each switch
- Oversubscription detection
- Link aggregation validation

**Example Check**:
```json
{
  "tier": "Leaf",
  "device": "Rail1-L1",
  "uplink": "6400G",
  "downlink": "6400G",
  "ratio": "1.00:1",
  "status": "✅ PASS (1:1)"
}
```

**Status Indicators**:
- ✅ 1:1 or better - No oversubscription
- ℹ️ 2:1 to 3:1 - Acceptable oversubscription
- ⚠️ >3:1 - High oversubscription
- ❌ No uplinks - Critical

### 5. Rail Balance Analysis

**Purpose**: Validate host distribution across leaves

**Checks**:
- Hosts per leaf count
- Distribution within allowed range
- Rail landing validation

**Example Check**:
```json
{
  "leaf": "Rail1-L1",
  "exp": 4,
  "act": 4,
  "status": "✅ BALANCED"
}
```

**Allowed Range**:
Defined in `fabric_rules.yaml`:
```yaml
rails:
  balance:
    allowed_host_counts: [4, 5]  # Accept 4 or 5 hosts per leaf
```

### 6. BGP Session Validation

**Purpose**: Verify routing protocol health

**Checks**:
- Total BGP sessions
- Established vs Idle sessions
- AS number validation
- Missing BGP on physical interfaces

**Example Check**:
```json
{
  "device": "Rail1-S1",
  "status": "⚠️ WARN",
  "total": 20,
  "established": 18,
  "idle": 2,
  "details": "2 idle sessions"
}
```

**Link-BGP Mismatch Detection**:
```json
{
  "device": "Rail1-S1",
  "interfaces": ["Ethernet256", "Ethernet260"],
  "count": 2
}
```

### 7. Congestion Management Audit

**Purpose**: Validate flow control and ECN configuration

**Checks**:
- PFC (Priority Flow Control) configuration
- ECN marking thresholds
- Buffer profiles
- DCQCN parameters

**Transport Modes**:
- `roce_lossless` - PFC required
- `uec` - PFC should be disabled
- `roce_lossy` - PFC should be disabled

### 8. IP Configuration Validation

**Purpose**: Detect RDMA/IP inconsistencies

**Checks**:
- RDMA device to subnet mapping
- IP pattern compliance
- BDF address consistency across hosts

### 9. BGP Session Validation

**Purpose**: Verify routing protocol health across the fabric core

**Checks**:
- Total BGP sessions vs expected neighbors
- Session states (Established vs Idle/Active)
- AS Number validation
- Link-to-BGP mapping (Ensure every physical link has a BGP session)

**Failure Modes**:
- Idle/Active sessions (Connectivity or config issue)
- Missing BGP sessions on discovered physical links
- Incorrect AS numbers

### 10. Congestion Management Audit

**Purpose**: Validate flow control and ECN configuration for RDMA traffic

**Checks**:
- PFC (Priority Flow Control) configuration based on transport mode
- ECN marking thresholds
- DCQCN parameters
- Headroom and buffer profiles

**Transport Rules**:
- `uec`: PFC must be **Disabled**
- `roce_lossless`: PFC must be **Enabled**

### 11. Missing Links Analysis

**Purpose**: Identify and diagnose connectivity gaps

**Diagnosis Types**:
- **Physical Layer**: Admin UP, Oper DOWN → Bad cable/transceiver
- **Configuration**: Admin DOWN → Port disabled
- **Neighbor Mismatch**: LLDP neighbor doesn't match expected

**Example Issue**:
```json
{
  "device_a": "Rail1-L1",
  "device_b": "smci355-06",
  "connection_type": "Leaf ↔ Host",
  "diagnosis": "Physical Layer Issue (Bad Cable/Transceiver)",
  "a_admin": "up",
  "a_oper": "down",
  "capacity_impact": 1.2,
  "rail": "Rail1"
}
```

### 12. Cable Swap Detection (MGD)

**Purpose**: Identify precise physical cabling errors using the Minimum Graph Difference algorithm

**Algorithm (MGD)**:
1.  **Identify Gaps**: Find all "Missing" links (Expected L ↔ R where no link exists).
2.  **Identify Noise**: Find all "Unexpected" links (Actual L ↔ X where X is not the expected neighbor).
3.  **Correlate**: If Node L has a missing link to R and an unexpected link to X originating from the same physical sub-unit/port-block:
    -   Propose a **Cable Swap**: "Move cable on Node L from Port X to Port R".
4.  **Rank**: Propose the minimum set of swaps required to reach the Golden State.

**Example**:
```
Host: smci355-06, Interface: enp1s0 (ionic_4)
Current: Connected to Rail2-L1 (Unexpected)
Expected: Should connect to Rail1-L1 (Missing)
Recommendation: Swap cable from Rail2-L1 to Rail1-L1
```

---

## Configuration

### Input: `fabric_rules.yaml`

See [FABRIC_DISCOVERY.md - Configuration](FABRIC_DISCOVERY.md#configuration) for full `fabric_rules.yaml` structure.

**Key Sections Used by Analyzer**:

```yaml
validation_rules:
  global:
    transport_mode: uec          # Affects PFC validation
    speed: '400G'                # Expected link speed
    fec: 'rs'                    # Expected FEC mode

  links:
    leaf_spine_l1: 8             # Used in connectivity checks
    leaf_spine_l2: 10
    spine_superspine: 18
    hosts_per_leaf: 4

  rails:
    groups: 2                    # Expected number of rails
    balance:
      allowed_host_counts: [4, 5]  # Host per leaf tolerance

  error_thresholds:
    symbol_errors: 0             # Physical layer thresholds
    crc_errors: 0
    flaps: 5
```

### Customization

To customize validation behavior, edit `fabric_rules.yaml`:

```yaml
# Example: Relax host balance tolerance
rails:
  balance:
    allowed_host_counts: [3, 4, 5, 6]  # Allow wider range

# Example: Change transport mode
global:
  transport_mode: roce_lossless  # Require PFC

# Example: Add host exceptions
host_exceptions:
  maintenance-node-01: ignore     # Skip all checks
  flaky-node-02: warning          # Downgrade errors to warnings
```

---

## Output Format

### `fabric_validation.json` Schema

```json
{
  "timestamp": "2026-01-10T12:00:00",
  "summary": {
    "issues": 2,
    "checks_run": 45
  },
  "issues": [
    {
      "device_a": "Rail1-L1",
      "port_a": "Ethernet0",
      "device_b": "Host01",
      "diagnosis": "Physical Layer Issue",
      "severity": "critical"
    }
  ],
  "rail_stats": {
    "Rail1": { "exp": 72, "act": 72, "ls_status": true, "ss_status": true, "lh_status": true },
    "Rail2": { "exp": 72, "act": 70, "ls_status": true, "ss_status": true, "lh_status": false }
  },
  "balance_checks": [],
  "bgp_checks": [
    {
      "device": "Rail1-S1",
      "status": "✅ PASS",
      "total": 20,
      "established": 20,
      "idle": 0,
      "details": "All sessions established"
    }
  ],
  "bgp_link_mismatches": [],
  "congestion_checks": [],
  "rail_topo_checks": [
    { "check": "Architecture Type", "status": "✅ PASS", "details": "Rail-Optimized" }
  ],
  "fixation_plan": [
    {
      "node": "Rail1-L1",
      "action": "REWIRE",
      "port": "Ethernet0",
      "current": "Unknown",
      "target": "Host01",
      "desc": "Correcting cross-rail connection"
    }
  ],
  "checks": {
    "connectivity": [
      {
        "id": "LS-001",
        "conn": "Rail1-L1 ↔ Spines",
        "exp": 8,
        "act": 8,
        "status": "✅ PASS",
        "details": "OK"
      }
    ],
    "physical": [],
    "topology": [],
    "capacity": []
  }
}
```

---

## Usage

### Basic Usage

```bash
python3 scripts/networking/fabric_analyzer.py \
  --features results/fabric_discovery/fabric_topology.json \
  --output-dir results/fabric_discovery/
```

### Integration in Pipeline

The analyzer is typically called as part of the `fabric_discovery.yaml` playbook:

```yaml
- name: Execute Deep Dive Validation
  command: >
    python3 scripts/networking/fabric_analyzer.py
    --features {{ local_results_dir }}/fabric_topology.json
    --output-dir {{ local_results_dir }}
  register: analyzer_out
```

### Standalone Usage

```bash
# 1. Ensure topology exists
ls -l results/fabric_discovery/fabric_topology.json

# 2. Ensure rules exist (optional - will use defaults)
ls -l results/fabric_discovery/fabric_rules.yaml

# 3. Run analyzer
python3 scripts/networking/fabric_analyzer.py \
  --features results/fabric_discovery/fabric_topology.json \
  --output-dir results/fabric_discovery/

# 4. Check results
cat results/fabric_discovery/fabric_validation.json | jq '.summary'
```

### Programmatic Access

```python
import json

# Load validation results
with open('results/fabric_discovery/fabric_validation.json') as f:
    validation = json.load(f)

# Check for critical issues
if validation['summary']['issues'] > 0:
    print(f"Found {validation['summary']['issues']} issues:")
    for issue in validation['issues']:
        print(f"  - {issue}")

# Check rail health
for rail, stats in validation['rail_stats'].items():
    efficiency = (stats['act'] / stats['exp'] * 100)
    print(f"{rail}: {efficiency:.1f}% ({stats['act']}/{stats['exp']})")
```

---

## Customization

### Adding Custom Checks

To add a custom validation check to `FabricValidator`:

```python
class FabricValidator:
    def __init__(self, model, output_dir):
        # ... existing init ...

    def run_all_checks(self):
        """Execute all validation checks."""
        self.validate_connectivity()
        self.validate_host_balance()
        self.validate_physical_layer()
        self.validate_topology_consistency()
        self.validate_capacity()
        self.validate_bgp_sessions()
        self.audit_congestion_management()
        self.validate_custom_metric()  # Add your custom check

    def validate_custom_metric(self):
        """Custom validation logic."""
        for device_name, device in self.model.devices.items():
            # Your validation logic here
            if condition_failed:
                self.issues.append({
                    'device': device_name,
                    'issue': 'Custom check failed',
                    'severity': 'warning'
                })
```

### Custom Validation Rules

Create environment-specific rules files:

```bash
# Production fabric
cp fabric_rules.yaml fabric_rules_prod.yaml

# Test fabric
cp fabric_rules.yaml fabric_rules_test.yaml

# Edit to match each environment
vim fabric_rules_test.yaml
```

Then reference in your workflow:

```bash
# Use test rules
cp fabric_rules_test.yaml results/fabric_discovery/fabric_rules.yaml
python3 scripts/networking/fabric_analyzer.py --features topology.json --output-dir results/
```

---

## Output Consumption

### By fabric_report.py

The validation JSON is consumed by `fabric_report.py` to generate:

1. **fabric_validation.md** - Detailed validation report with:
   - Executive summary
   - Validation checks table
   - Detailed findings per category
   - Actionable recommendations
   - Prioritized action checklist

2. **issues.csv** - Structured issue list for spreadsheet analysis

3. **health_score.csv** - Metrics breakdown for monitoring

### By External Systems

```bash
# Example: Send alerts for critical issues
ISSUES=$(jq -r '.summary.issues' fabric_validation.json)
if [ "$ISSUES" -gt 0 ]; then
    # Send alert
    jq -r '.issues[]' fabric_validation.json | \
      mail -s "Fabric Issues Detected" ops@example.com
fi
```

---

## Best Practices

1. **Version Control Rules**: Keep `fabric_rules.yaml` in version control
2. **Baseline Validation**: Save initial validation JSON as baseline
3. **Regular Execution**: Run analyzer daily to catch drift
4. **Exception Management**: Use `host_exceptions` for planned maintenance
5. **Threshold Tuning**: Adjust `error_thresholds` based on your environment

---

## Troubleshooting

### Issue: "No such file: fabric_topology.json"

**Solution**: Run `fabric_discovery.py` first to generate topology

```bash
python3 scripts/networking/fabric_discovery.py \
  --input results/fabric_discovery/raw_data/hostvars_dump.json \
  --output-dir results/fabric_discovery/
```

### Issue: All checks show FAIL

**Diagnosis**: `fabric_rules.yaml` may have incorrect expectations

**Solution**:
1. Delete `fabric_rules.yaml` to regenerate
2. Run discovery again to auto-detect correct values
3. Review and customize as needed

### Issue: Missing rail_stats in output

**Diagnosis**: Old version or missing connectivity checks

**Solution**: Ensure `validate_connectivity()` runs before JSON export

---

## See Also

- [FABRIC_DISCOVERY.md](FABRIC_DISCOVERY.md) - Overall architecture and workflow
- [fabric_discovery.yaml](fabric_discovery.yaml) - Complete pipeline playbook
- [fabric_rules.yaml](results/fabric_discovery/fabric_rules.yaml) - Validation specifications
-e 

FILE: ./docs/SWITCH_GUIDE.md
---
# Switch Diagnostics & Fabric Optimization Strategy

This guide provides a comprehensive handbook for diagnosing, validating, debugging, and optimizing 5-stage CLOS Layer 3 Ethernet/RoCE fabrics (Leaf, Spine, Superspine) running SONiC OS. It moves beyond reactive troubleshooting to a systematic engineering approach for achieving production-grade, lossless RDMA fabrics.

---

## Table of Contents

1. [Fabric Design Strategy](#fabric-design-strategy)
2. [Configuration Normalization](#configuration-normalization)
3. [Role-Based Architecture](#role-based-architecture)
4. [RoCEv2 Lossless QoS Design](#rocev2-lossless-qos-design)
5. [WRED/ECN Standardization](#wredecn-standardization)
6. [ARS Adaptive Routing](#ars-adaptive-routing)
7. [Validation Workflow](#validation-workflow)
8. [Observability & Telemetry](#observability--telemetry)
9. [Automation & Lifecycle](#automation--lifecycle)
10. [Diagnostic Phases Reference](#diagnostic-phases-reference)

---

## Fabric Design Strategy

### 1. Establish Target Fabric Design

**Objective**: Document a reference 5-stage CLOS architecture as the single source of truth for configuration and validation.

#### 5-Stage CLOS Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    SUPERSPINE (Tier 5)                       │
│  Role: Global aggregation, shared ASN per layer              │
│  Ports: 400G, Full-mesh to all Spine Pods                    │
└──────────────────────────────────────────────────────────────┘
                             ▲
                             │ (ECMP paths)
                             ▼
┌──────────────────────────────────────────────────────────────┐
│                      SPINE (Tier 3/4)                        │
│  Role: Transit-only, ECMP routing, shared ASN per pod        │
│  Ports: 400G, Full-mesh to Leaves + Superspines              │
└──────────────────────────────────────────────────────────────┘
                             ▲
                             │ (ECMP paths)
                             ▼
┌──────────────────────────────────────────────────────────────┐
│                       LEAF (Tier 1/2)                        │
│  Role: Access to hosts, EVPN VTEPs, unique ASN per switch    │
│  Downlinks: 100G/200G to servers                             │
│  Uplinks: 400G to Spines                                     │
└──────────────────────────────────────────────────────────────┘
```

#### Per-Tier Design Parameters

| Tier | BGP ASN Model | Port Speeds | Oversubscription | ECMP Paths |
|------|---------------|-------------|-------------------|------------|
| **Leaf** | Unique ASN per leaf (e.g., 65001-65032) | Down: 100/200G, Up: 400G | 2:1 or non-blocking | 32-64 |
| **Spine** | Shared ASN per pod (e.g., 65100) | 400G uniform | Non-blocking | 32-64 |
| **Superspine** | Single ASN per layer (e.g., 65200) | 400G uniform | Non-blocking | 16-32 |

#### BGP/EVPN Underlay/Overlay Model

**eBGP Underlay**:
- Each leaf has a unique ASN (e.g., `65001`, `65002`, ...)
- Spines share an ASN per pod (e.g., `65100`)
- Superspines use a single ASN (e.g., `65200`)
- BFD enabled for sub-second failure detection
- Point-to-point /31 or /30 addressing on inter-switch links

**EVPN Overlay** (if applicable):
- iBGP EVPN sessions to route reflectors or eBGP EVPN over underlay
- Type-2 (MAC/IP) and Type-5 (IP Prefix) routes for Layer 2/3 VPN services
- VTEPs on leaves for tenant overlay networks

---

## Configuration Normalization

### 2. Normalize Base SONiC Configuration

**Problem**: Current configuration has accumulated via ad-hoc `vi` edits, `chmod 777`, and manual CLI sessions, leading to drift across switches.

**Solution**: Rebuild from clean, version-controlled templates stored in Git.

#### Steps

1. **Disable ZTP** (Zero Touch Provisioning):
   ```bash
   sudo config ztp disable
   ```

2. **Create Golden Template**:
   - Start with a minimal `config_db.json` containing only:
     - Management interface (`eth0`) configuration
     - Hostname convention: `{role}-{pod}-{index}` (e.g., `leaf-01-01`, `spine-02-03`)
     - Loopback addressing: `/32` from reserved management block
     - NTP/DNS/Syslog servers

3. **Deploy via Config Reload**:
   ```bash
   sudo config reload -y /path/to/config_db.json
   ```

4. **Standardize Interface Naming**:
   - Use SONiC MF-CLI (Management Framework CLI) conventions
   - Map physical ports to logical `Ethernet0`, `Ethernet4`, etc.
   - Document breakout modes in templates (e.g., `1x400G`, `4x100G`)

5. **Version Control**:
   ```bash
   # Store templates in Git
   git add config_templates/{leaf,spine,superspine}_base.json
   git commit -m "Initial golden configs per tier"
   ```

---

## Role-Based Architecture

### 3. Standard Leaf / Spine / Superspine Roles

#### Leaf Configuration Template

**Responsibilities**:
- Access-facing: VLANs, VRFs, EVPN VTEPs
- eBGP sessions to all local spines
- RoCE QoS ingress classification and PFC enablement

**Template Components**:
```json
{
  "DEVICE_METADATA": {
    "localhost": {
      "hostname": "leaf-01-01",
      "type": "ToRRouter",
      "bgp_asn": "65001"
    }
  },
  "LOOPBACK_INTERFACE": {
    "Loopback0|10.255.0.1/32": {}
  },
  "BGP_NEIGHBOR": {
    "10.1.1.0": {
      "asn": "65100",
      "name": "spine-01-01"
    }
  },
  "PFC_PRIORITY": {
    "Ethernet0": {
      "3": "on",
      "4": "on"
    }
  }
}
```

#### Spine Configuration Template

**Responsibilities**:
- Pure transit: No VLANs, no host-facing services
- ECMP routing with dedicated loopbacks
- eBGP to leaves (downlinks) and superspines (uplinks)

**Template Components**:
```json
{
  "DEVICE_METADATA": {
    "localhost": {
      "hostname": "spine-01-01",
      "type": "SpinRouter",
      "bgp_asn": "65100"
    }
  },
  "LOOPBACK_INTERFACE": {
    "Loopback0|10.255.1.1/32": {}
  },
  "BGP_NEIGHBOR": {
    "10.2.1.0": {
      "asn": "65001",
      "name": "leaf-01-01"
    }
  }
}
```

#### Superspine Configuration Template

**Responsibilities**:
- Aggregate spine pods
- Single ASN per layer
- No host traffic, pure inter-pod routing

**Generate Role-Specific Templates**:
- BGP neighbors with BFD
- Interface descriptions: `"description": "to-spine-02-01-Ethernet4"`
- Route-maps for traffic engineering (if needed)

---

## RoCEv2 Lossless QoS Design

### 4. Design RoCEv2 Lossless QoS Policy

**Problem**: Iterative CLI tuning has resulted in inconsistent QoS profiles across the fabric.

**Solution**: Define a single, fabric-wide RoCEv2 lossless profile based on published guidelines.

#### Lossless Ethernet Design Principles

1. **PFC Enablement**:
   - Enable on **Priority 3** (or 3 & 4) for RoCE traffic
   - **Do NOT** enable on all priorities (causes deadlock)

2. **PFC Watchdog**:
   - Detect PFC storms and take corrective action
   - Recommended: `action: drop`, `detect_time: 200ms`, `restore_time: 400ms`

3. **Buffer Sizing**:
   - Size based on: **RTT × Bandwidth / 8**
   - Example for 400G, 10µs RTT: `(10 × 10^-6 s) × (400 × 10^9 bps) / 8 = 500KB`
   - Add margin for bursts: 1-2MB per port

#### Config DB Implementation

```json
{
  "PFC_PRIORITY": {
    "Ethernet0-508": {
      "3": "on",
      "4": "on"
    }
  },
  "PFC_WD": {
    "Ethernet0-508": {
      "action": "drop",
      "detection_time": "200",
      "restoration_time": "400"
    }
  },
  "BUFFER_PG": {
    "Ethernet0|3-4": {
      "profile": "pg_lossless_400g"
    }
  },
  "BUFFER_PROFILE": {
    "pg_lossless_400g": {
      "pool": "ingress_lossless_pool",
      "size": "1048576",
      "dynamic_th": "0",
      "xon": "18432",
      "xoff": "184320"
    }
  },
  "QUEUE": {
    "Ethernet0|3": {
      "scheduler": "scheduler.0",
      "wred_profile": "ROCE"
    }
  }
}
```

**Apply Fabric-Wide**:
- Use Ansible templates to deploy identical QoS profiles to all leaves
- Spines/Superspines: Match lossless behavior to avoid asymmetry

---

## WRED/ECN Standardization

### 5. Standardize WRED/ECN and Queue Thresholds

**Problem**: Dozens of conflicting threshold values (e.g., `min: 1`, `max: 4096-16384`) from experimentation.

**Solution**: Derive thresholds analytically from BDP and target queueing delay.

#### WRED/ECN Threshold Derivation

**Target**: Keep queue depth ≤ 1 RTT to minimize latency inflation.

**Formula**:
- `min_threshold` = **BDP × 0.25** (start marking early)
- `max_threshold` = **BDP × 1.0** (aggressive marking)
- `drop_probability` = **10-20%** (for excess traffic)

**Example** (400G link, 10µs RTT):
- BDP = `(10 × 10^-6 s) × (400 × 10^9 bps) / 8 / 1500 bytes ≈ 333 packets`
- `min_threshold` = `256 packets` (round down)
- `max_threshold` = `1024 packets` (4× min)
- `drop_probability` = `20%`

#### Config DB Implementation

```json
{
  "WRED_PROFILE": {
    "ROCE": {
      "ecn": "ecn_green",
      "green_drop_probability": "20",
      "green_max_threshold": "1024",
      "green_min_threshold": "256",
      "wred_green_enable": "true"
    }
  }
}
```

**SONiC CLI Equivalent**:
```bash
config qos wred-policy ROCE \
  --ecn green \
  --green_min_threshold 256 \
  --green_max_threshold 1024 \
  --green_drop_probability 20
```

**Apply to Queue 3 (RoCE)**:
```bash
config queue wred Ethernet0-508 3 ROCE
```

**Validation**:
```bash
show qos wred-policy ROCE
# Verify: min=256, max=1024, drop=20%, ecn=green
```

---

## ARS Adaptive Routing

### 6. Rationalize ARS (Adaptive Routing) Configuration

**Problem**: Switching between `packet-random`, `fixed`, `packet-quality`, and `flowlet-quality` modes without systematic testing.

**Solution**: Select one mode based on vendor recommendations and validate under load.

#### ARS Mode Selection

| Mode | Use Case | Pros | Cons |
|------|----------|------|------|
| **fixed** | Static ECMP | Simple, predictable | No adaptation to congestion |
| **packet-random** | Per-packet spray | Max entropy | Reordering issues |
| **packet-quality** | Per-packet + quality | Better than random | Still reorders |
| **flowlet-quality** | Flow-aware + quality | **Recommended for RoCE** | Requires flowlet timeout tuning |

**Recommendation**: **`flowlet-quality`** for RoCE fabrics.

#### Config DB Implementation

```json
{
  "ARS": {
    "global": {
      "mode": "flowlet-quality",
      "flowlet_timeout": "512"
    }
  },
  "ARS_TABLE": {
    "Ethernet0-508": {
      "priority": "3,4",
      "mode": "flowlet-quality"
    }
  }
}
```

**SONiC CLI**:
```bash
config ars mode flowlet-quality
config ars flowlet-timeout 512
```

**Bind to RoCE Queues Only**:
- Apply ARS only on inter-switch fabrics (leaf↔spine, spine↔superspine)
- **Do NOT** apply to host-facing ports (causes reordering on single flows)

**Validation**:
```bash
show ars
# Expected: mode=flowlet-quality, flowlet_timeout=512
```

---

## Validation Workflow

### 7. Implement Repeatable Validation Workflow

**Goal**: Replace manual `show` commands with automated, SLO-driven tests.

#### Validation Phases

Use `switch_debug.yaml` with tags for phased validation:

```bash
# Phase 1: Physical link health
ansible-playbook switch_debug.yaml --tags phase1

# Phase 2: BGP underlay convergence
ansible-playbook switch_debug.yaml --tags phase2

# Phase 3: PFC and congestion
ansible-playbook switch_debug.yaml --tags phase3

# Phase 4: Signal integrity (FEC, errors)
ansible-playbook switch_debug.yaml --tags phase4

# Phase 5: Optimized settings (WRED, PFC, ARS)
ansible-playbook switch_debug.yaml --tags phase5

# All phases
ansible-playbook switch_debug.yaml
```

#### Pass/Fail SLOs

| Check | SLO | Severity |
|-------|-----|----------|
| **Link Status** | All ports UP/UP | FAIL |
| **BGP Sessions** | All neighbors Established | FAIL |
| **ECMP Paths** | ≥32 paths per destination | WARN |
| **PFC RX/TX** | 0 frames (no congestion) | FAIL |
| **Queue Drops** | 0 drops on UC3/UC4 | FAIL |
| **ECN Marks** | <1% of total packets | WARN |
| **WRED Policy** | Matches target thresholds | FAIL |
| **ARS Mode** | Configured as `flowlet-quality` | FAIL |
| **Telemetry** | Service active | WARN |

#### Synthetic Load Testing

After configuration changes, run controlled load tests:

```bash
# Generate RoCE traffic with rccl-tests or ib_write_bw
# Monitor PFC counters in real-time
watch -n1 'show pfc counters | grep -v "^Interface"'

# Clear counters before test
sonic-clear pfccounters
sonic-clear queuecounters

# Run test workload
./rccl-tests/build/all_reduce_perf -b 8M -e 1G -f 2 -g 8

# Check for PFC storms or queue drops
show pfc counters
show queue counters | grep UC3
```

---

## Observability & Telemetry

### 8. Telemetry, Logging, and Observability

**Goal**: Continuous monitoring instead of reactive `show` commands.

#### Enable SONiC Telemetry Service

```bash
# Check status
sudo systemctl status telemetry

# Enable if inactive
sudo systemctl enable telemetry
sudo systemctl start telemetry
```

#### Telemetry Exports

Configure gNMI/streaming telemetry to export:

| Metric | Path | Purpose |
|--------|------|---------|
| **Interface Counters** | `/interfaces/interface[name=*]/state/counters` | RX/TX bytes, errors, drops |
| **Queue Counters** | `/qos/queues/queue[name=*]/state` | Per-queue depth, drops |
| **PFC Counters** | `/qos/interfaces/interface[id=*]/output/priority-groups` | PFC RX/TX frames |
| **ECN Marks** | `/qos/interfaces/interface[id=*]/output/queues/queue[name=*]/state/ecn-marked-packets` | ECN marking rate |
| **BGP Sessions** | `/network-instances/network-instance[name=*]/protocols/protocol[identifier=BGP]` | Session state, prefixes |
| **CPU/Memory** | `/system/processes`, `/system/memory` | Health monitoring |

#### Dashboard by Tier

**Leaf Dashboard**:
- Host-facing port utilization
- PFC RX (backpressure from hosts)
- ECN marking rate on UC3/UC4

**Spine Dashboard**:
- Transit utilization (leaf↔superspine)
- Queue depth across all ports
- BGP session count (should be constant)

**Superspine Dashboard**:
- Inter-pod traffic patterns
- ECMP hash distribution
- Any anomalies (drops, errors)

#### Alerting Rules

```yaml
# Example Prometheus alerting rules
groups:
  - name: sonic_fabric
    rules:
      - alert: PFCStorm
        expr: rate(sonic_pfc_rx_frames[1m]) > 100
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "PFC storm detected on {{ $labels.interface }}"

      - alert: QueueDrops
        expr: increase(sonic_queue_drops[5m]) > 0
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: "Queue drops on {{ $labels.interface }} queue {{ $labels.queue }}"
```

---

## Automation & Lifecycle

### 9. Automation and Lifecycle Management

**Goal**: Zero manual CLI work. All changes via Git → CI/CD → Ansible.

#### Ansible Role Structure

```
roles/
├── sonic_base/
│   ├── tasks/
│   │   └── main.yml
│   └── templates/
│       └── config_db.j2
├── sonic_leaf/
│   ├── vars/
│   │   └── main.yml
│   └── templates/
│       ├── bgp_neighbors.j2
│       └── qos_policy.j2
├── sonic_spine/
└── sonic_superspine/
```

#### Example Playbook

```yaml
---
- name: Deploy SONiC Configuration
  hosts: leaf_switches
  roles:
    - sonic_base
    - sonic_leaf

  tasks:
    - name: Validate config syntax
      shell: |
        sonic-cfggen -j {{ config_db_path }} --print-valid
      delegate_to: localhost

    - name: Deploy config via config replace
      shell: |
        sudo config replace {{ config_db_path }}
      when: config_mode == "replace"

    - name: Deploy config via config reload
      shell: |
        sudo config reload -y -l {{ config_db_path }}
      when: config_mode == "reload"

    - name: Verify deployment
      include_role:
        name: switch_debug
```

#### Change Control Pipeline

```mermaid
graph LR
    A[Edit Template in Git] --> B[Syntax Validation]
    B --> C[Virtual SONiC Test]
    C --> D{Tests Pass?}
    D -->|No| E[Reject PR]
    D -->|Yes| F[Merge to Main]
    F --> G[Deploy via Ansible]
    G --> H[Run switch_debug.yaml]
    H --> I{SLOs Met?}
    I -->|No| J[Rollback]
    I -->|Yes| K[Success]
```

#### New Switch Onboarding

```bash
# 1. Add to inventory
vim inventory/hosts.ini

[leaf_switches]
leaf-01-05 ansible_host=10.0.0.105

# 2. Generate config from template
ansible-playbook generate_config.yaml --limit leaf-01-05

# 3. Deploy config
ansible-playbook deploy_config.yaml --limit leaf-01-05

# 4. Validate
ansible-playbook switch_debug.yaml --limit leaf-01-05
```

---

## Diagnostic Phases Reference

### Tool Matrix

| Debug Phase | Primary Playbook | Key Checks | Tags |
|-------------|------------------|------------|------|
| **Physical Link** | `switch_debug.yaml` | Interface status, speed, zombie links | `phase1`, `physical` |
| **Routing** | `switch_debug.yaml` | BGP sessions, ECMP paths | `phase2`, `routing` |
| **Congestion** | `switch_debug.yaml` | PFC counters, queue drops | `phase3`, `congestion` |
| **Signal Integrity** | `switch_debug.yaml` | FEC, transceiver DOM, errors | `phase4`, `si` |
| **Optimization** | `switch_debug.yaml` | WRED, PFC, ARS validation | `phase5`, `optimization` |
| **Host Diagnostics** | `net_debug.yaml` | PCIe, RDMA state, ECN | All |
| **Config Backup** | `switch_config.yaml` | Save running config to JSON | Default |
| **Config Restore** | `switch_config.yaml` | Load configs (merge/replace) | `--tags load` |

### Phase 1: Physical & Data Link

**Goal**: All links UP/UP at correct speed (400G).

**Checks**:
- Interface status (`show interfaces status`)
- Transceiver presence (`show interfaces transceiver presence`)
- Link flapping (`show interface counters -a | grep Down`)

**Output**: PASS/FAIL for zombie links and port speeds.

### Phase 2: Routing & ECMP

**Goal**: BGP sessions established, ECMP paths available.

**Checks**:
- BGP summary (`show ip bgp summary`)
- Route table ECMP paths (`ip route show | grep nexthop`)
- EVPN routes (if applicable)

**Output**: PASS/FAIL for BGP sessions and ECMP.

### Phase 3: Congestion & PFC

**Goal**: Zero PFC activity and queue drops under normal load.

**Checks**:
- PFC counters (`show pfc counters`)
- Queue drops (`show queue counters`)
- Interface error counters

**Output**: PASS/FAIL for PFC activity and drops.

### Phase 4: Signal Integrity

**Goal**: Zero RX/TX errors, FEC enabled.

**Checks**:
- Interface error counters (`show interface counters errors`)
- FEC mode (`show interfaces status | grep FEC`)
- Transceiver DOM (`show interfaces transceiver dom`)

**Output**: PASS/FAIL/WARN for errors and FEC.

### Phase 5: Optimization Validation

**Goal**: Verify optimized QoS, WRED, PFC, and ARS settings.

**Checks**:
- WRED ROCE policy (`show qos wred-policy ROCE`)
- PFC priorities and watchdog (`show pfc priority`)
- ARS mode (`show ars`)
- UC3 queue health (`show queue counters | grep UC3`)
- Config DB consistency
- Telemetry service status

**Output**: Detailed compliance report with PASS/FAIL/WARN per setting.

---

## Quick Reference Commands

### SONiC Switch Commands

```bash
# Physical Layer
show interfaces status
show interfaces transceiver presence
show interfaces transceiver dom

# Routing
show ip bgp summary
show ip route
vtysh -c 'show ip bgp neighbors'

# QoS & PFC
show pfc counters
show pfc priority
show queue counters
show buffer priority-group
show qos wred-policy ROCE

# ARS
show ars
show running-configuration | grep ars

# Diagnostics
show interface counters errors
show lldp neighbors
sonic-clear pfccounters
sonic-clear queuecounters

# Configuration
show running-configuration
config save -y
config reload -y
sudo cat /etc/sonic/config_db.json | jq
```

### Ansible Commands

```bash
# Run all diagnostic phases
ansible-playbook switch_debug.yaml

# Run specific phase
ansible-playbook switch_debug.yaml --tags phase5

# Target specific switches
ansible-playbook switch_debug.yaml --limit leaf-01-*

# Backup configs
ansible-playbook playbooks/networking/switch_config.yaml

# Restore configs
ansible-playbook playbooks/networking/switch_config.yaml --tags backupload
```

---

## Summary

This strategy moves from reactive troubleshooting to proactive optimization:

1. **Design First**: Document reference architecture before touching CLI
2. **Templates Over CLI**: All config via version-controlled JSON
3. **Roles Not Switches**: Think in leaf/spine/superspine roles
4. **Analytics Over Guesses**: WRED thresholds from BDP calculations
5. **One Profile, Not Many**: Single QoS/WRED/ARS config per tier
6. **Test Don't Hope**: SLO-driven validation after every change
7. **Observe Don't React**: Continuous telemetry vs. manual `show` commands
8. **Automate Don't Type**: Ansible/Git for all lifecycle operations
9. **Validate Then Deploy**: CI/CD pipeline with virtual SONiC tests

**Result**: A predictable, debuggable, optimized RoCE fabric that scales from 10 to 1000+ switches.
-e 

FILE: ./docs/AINIC_DEBUG.md
---
# AINIC_DEBUG.md

## Overview

This document provides guidance for diagnosing AMD Pollara (AINIC) RDMA network performance issues. It includes a high-level summary table for fast field triage followed by detailed sections that explain each check, issue, and fix in depth.

## Troubleshooting Summary Table

| Check Item                 | Symptom                                           | Likely Cause                                                 | Diagnostic Command                                | Typical Fix                                                            |
| :------------------------- | :------------------------------------------------ | :----------------------------------------------------------- | :------------------------------------------------ | :--------------------------------------------------------------------- |
| NUMA/PCIe Topology         | Unstable throughput, high latency                 | NUMA balancing misplacing memory; NIC and GPU not co-located | `cat /proc/sys/kernel/numa_balancing`             | Disable NUMA balancing and co-locate NIC/GPU on same NUMA node         |
| ACS                        | Intermittent RDMA performance or failures         | PCIe traffic redirected through CPU due to ACS isolation     | `sudo lspci -vvv \| grep -i acsctl`               | Disable ACS via BIOS or kernel boot args                               |
| CPU Performance Mode       | Degraded bandwidth (~30% loss)                    | CPU governor set to powersave/ondemand                       | `cpupower frequency-info \| grep performance`     | Set governor to `performance` via `cpupower`                           |
| Ulimits (File Descriptors) | Job hangs or fails with resource exhaustion       | Default `nofile` limit (1024) too low for RCCL               | `ulimit -Sn; ulimit -Hn`                          | Increase `nofile` to 1M+, `memlock` to `unlimited`                     |
| Transparent Hugepages      | Unpredictable RDMA performance                    | THP causes memory fragmentation and page faults              | `cat /sys/kernel/mm/transparent_hugepage/enabled` | Disable THP for consistent RDMA memory access                          |
| IRQ Affinity               | Unbalanced CPU load, degraded throughput          | RDMA interrupts not distributed across CPUs                  | `cat /proc/interrupts \| grep rdma`               | Configure IRQ affinity via `perf-config.sh`                            |
| Pollara Ionic Driver       | No RDMA devices found, rdma link empty            | Ionic driver not loaded or blacklisted                       | `lsmod \| grep ionic`                             | Manually load driver via `sudo modprobe ionic`                         |
| TAWK-IPC Conflict          | DKMS build failures, package install errors       | TAWK-IPC module build conflict with other DKMS modules       | `dkms status \| grep tawk-ipc`                    | Remove and cleanly reinstall TAWK-IPC module                           |
| Firmware \& Host Software  | Low link rate or missing NIC telemetry            | Firmware mismatch or outdated NIC host package               | `sudo nicctl show version host-software`          | Upgrade to validated firmware/host software pair                       |
| QoS/PFC Config             | Packet loss, degraded RDMA performance            | Switch/Host QoS mismatch or config lost on reboot            | `sudo nicctl show qos`                            | Audit and reapply QoS/PFC settings via `nicctl` (compare across nodes) |
| PCIe Relaxed Ordering      | Reduced DMA throughput, increased PCIe latency    | Relaxed ordering disabled causes strict transaction ordering | `sudo nicctl show port \| grep "pcie_relaxed"`    | Enable PCIe relaxed ordering via `nicctl` for optimal DMA performance  |
| NIC Health \& Counters     | Dropped packets, unstable link                    | Link congestion or buffer overflows                          | `sudo nicctl show port statistics \| grep PAUSE`  | Clear counters, inspect switch buffer settings                         |
| ECN/CNP                    | Throughput drops under moderate load              | ECN congestion triggers too frequently                       | `sudo nicctl show rdma queue-pair --state active` | Tune ECN and switch queue thresholds                                   |
| NIC Autonegotiation        | Degraded bandwidth, link downgrade to lower rate  | Autoneg allows NIC to negotiate down to slower speeds        | `ethtool ${IFACE} \| grep -E "Auto-negotiation"`  | Disable autoneg and force 200G speed with full duplex                  |
| MTU Configuration          | Reduced throughput, packet fragmentation          | MTU not set to 9000 (jumbo frames disabled)                  | `ip link show ${IFACE} \| grep mtu`               | Set MTU to 9000 for all RDMA interfaces to enable jumbo frames         |
| RDMA Connectivity          | Connection refused, resolution failed             | GID mismatch, subnet manager down, or firewall               | `rping -c -a ${SERVER_IP} -v`                     | Verify IP/GID mapping, check firewalls, restart SM                     |
| Single-Card RDMA           | Loopback test failure (cqe error)                 | Stale QP state or driver hang                                | `ib_write_bw -d rdma0` (loopback)                 | Clear NIC state, reload driver if needed (loopback test)               |
| RCCL Library Path          | "rq is empty" or hang before benchmark run        | Missing or mislinked RCCL shared libraries                   | `ldconfig -p \| grep librccl`                     | Set correct `LD_LIBRARY_PATH`, source `setup_env.sh`                   |
| MPI/RCCL Integration       | Job fails or hangs on launch                      | Mismatched MPI library or UCX versions                       | `ldd $(which mpirun)`                             | Use consistent MPI, rebuild OpenMPI cleanly                            |
| Resource Conflicts         | Repeated hang or degraded performance after tests | Residual queue pairs or tasks consuming RDMA resources       | `rdma res show qp; ps -as \| grep perf`           | Kill tasks and clear NIC internal state                                |
| Multi-node Slurm/MPI       | Slot allocation or host mismatch                  | Missing hosts or slot mismatch in MPI config                 | `mpirun --hostfile host.list`                     | Define explicit hostfile with correct slots                            |
| Collective Performance     | Low all_reduce bandwidth within single/multi node | GPU processes not NUMA-bound or MPI unoptimized              | `all_reduce_perf -b 1M -e 8G -f 2 -g 8 -n 50`     | Bind to NUMA, rebuild rccl-tests with MPI                              |

---

## Detailed Troubleshooting

### NUMA and PCIe Topology

**Check:**

```bash
cat /proc/sys/kernel/numa_balancing
lspci -tv | grep NIC
numactl --hardware
```

**Issue:**
NUMA balancing allows the kernel to move pages between nodes to improve general CPU locality but creates instability for DMA buffers used by RDMA. Pages may shift between memory domains, forcing the NIC to perform remote memory access across interconnect links. When NICs and GPUs are placed on different NUMA sockets, data transfers traverse inter-socket paths, adding latency and throttling PCIe throughput.

**Error**
Cross-NUMA memory access or PCIe topology not aligned.

**Fix:**
Disable NUMA balancing and co-locate GPU and NIC devices under the same NUMA node. Validate locality using `lstopo` and reboot if BIOS-level reconfiguration is required.

```bash
echo 0 | sudo tee /proc/sys/kernel/numa_balancing
# or
# Modify GRUB to include numa_balancing=disable
```

---

### ACS Configuration

**Check:**

```bash
sudo lspci -vvv | grep -i acsctl | grep +
```

**Issue:**
ACS (Access Control Services) restrict direct PCIe peer memory transactions, forcing packets to route through the CPU complex or memory controller. This increases memory latency and consumes CPU bandwidth, undermining RDMA’s direct memory semantics. Many workloads experience severe bandwidth loss or fail to enable GPU-direct RDMA paths when these features are active. For performance testing with perftest and RCCL, ACS should be disabled for optimal and consistent performance. If virtualization is not needed for this implementation, ACS can be permanently disabled in the BIOS for improved performance. In addition to disabling ACS in BIOS, it can temporarily be disabled in the system via software.

**Error**
Excessive PCIe latency or “peer memory mapping not enabled.”

**Fix:**
To temporarily disable ACS, use the script linked at: [https://github.com/ROCm/cluster-networking/blob/main/general_scripts/dis_acs.sh](dis_acs.sh) This change will only take effect on the system until it is rebooted.

Disable ACS either in BIOS or throught the following:

```bash
# Disable ACS for a specific interface
IFACE="rdma0"
BDF=$(ethtool -i ${IFACE} | grep bus-info | awk '{print $2}')
sudo setpci -v -s ${BDF} ECAP_ACS+0x6.w=0000
```

---

### CPU Performance Mode

**Check:**

```bash
cpupower frequency-info | grep "performance"
# or
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort -u
```

**Issue:**
If the CPU governor is not set to "performance," bandwidth for workloads like allreduce with 256MB message size can degrade by about 30%. This occurs because lower-performance governors allow CPU frequency scaling that reduces peak compute and memory throughput, negatively impacting RDMA efficiency.

**Error**
Reduced bandwidth or degraded performance in communication-intensive workloads such as allreduce.

**Fix:**
Set all CPUs to performance governor:

```bash
sudo cpupower frequency-set -r -g performance
# or
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
# or
echo 'governor="performance"' | sudo tee /etc/sysconfig/cpupower && sudo systemctl enable --now cpupower.service
# or
# Modify GRUB to include cpufreq.default_governor=performance
```

---

### Ulimits: Open File Descriptors and Locked Memory for RCCL Performance

**Check:**

```bash
# Check current soft and hard limits for nofile and memlock
ulimit -Sn  # Soft limit for open files
ulimit -Hn  # Hard limit for open files
ulimit -Sl  # Soft limit for locked memory
ulimit -Hl  # Hard limit for locked memory

# View existing limits.conf entries relevant to memlock and nofile
grep -E "nofile|memlock" /etc/security/limits.conf /etc/security/limits.d/*
```

**Issue:**
Default maximum open file descriptors (typically 1024) and locked memory limits are insufficient for RDMA alltoall RCCL benchmarks which open many files/sockets concurrently and pin large amounts of GPU memory. Tests may fail or degrade because processes hit the "too many open files" system limit or cannot lock sufficient memory for RDMA operations, causing IPC and RDMA resource exhaustion.

**Error**
Failures or hangs in collective communication workloads attributed to file/socket limit exhaustion or memory locking failures, with messages about failed resource allocation.

**Fix:**
Increase both soft and hard limits for `nofile` (open files) to high values (e.g., 1,048,576) and `memlock` (locked memory) to `unlimited` in `/etc/security/limits.conf` or custom files under `/etc/security/limits.d/`. This ensures RDMA and PCIe memory locking can succeed and RCCL alltoall runs without file descriptor exhaustion.

```bash
# Recommended permanent increase for RCCL alltoall tests
cat <<EOF | sudo tee /etc/security/limits.d/99-rdmalimits.conf
*               soft    memlock         unlimited
*               hard    memlock         unlimited
*               soft    nofile          1048576
*               hard    nofile          1048576
root            soft    memlock         unlimited
root            hard    memlock         unlimited
root            soft    nofile          1048576
root            hard    nofile          1048576
EOF

# After applying, re-login or reboot nodes to apply the limits
```

---

### Transparent Hugepages

**Check:**

```bash
cat /sys/kernel/mm/transparent_hugepage/enabled
# Or use rccl_diag.sh
./scripts/test/rccl_diag.sh | grep "Transparent Hugepages"
```

**Issue:**
Transparent Hugepages (THP) can cause unpredictable performance for RDMA workloads. While THP aims to improve performance by using larger memory pages, it can introduce memory fragmentation, page faults during critical operations, and unpredictable latency spikes. For RDMA and GPU workloads that require deterministic memory access patterns, THP should typically be disabled.

**Error**
Inconsistent RDMA performance, occasional high-latency spikes, or memory allocation delays.

**Fix:**
Disable THP for consistent RDMA performance:

```bash
# Temporary disable (until reboot)
echo never | sudo tee /sys/kernel/mm/transparent_hugepage/enabled
echo never | sudo tee /sys/kernel/mm/transparent_hugepage/defrag

# Permanent disable via GRUB
sudo sed -i 's/GRUB_CMDLINE_LINUX="/GRUB_CMDLINE_LINUX="transparent_hugepage=never /' /etc/default/grub
sudo update-grub
sudo reboot
```

---

### IRQ Affinity for RDMA Devices

**Check:**

```bash
# View interrupt assignments for RDMA devices
cat /proc/interrupts | grep -i rdma
cat /proc/interrupts | grep -i ionic

# Check IRQ affinity for specific interrupt
for irq in $(grep -i rdma /proc/interrupts | awk '{print $1}' | tr -d ':'); do
  echo "IRQ $irq: $(cat /proc/irq/$irq/smp_affinity_list 2>/dev/null || echo 'unavailable')"
done

# Or use rccl_diag.sh
./scripts/test/rccl_diag.sh | grep "IRQ Affinity"
```

**Issue:**
By default, IRQs (interrupts) for RDMA devices may be handled by a single CPU core or poorly distributed across cores. This creates CPU bottlenecks where one core becomes overloaded with interrupt processing while others remain idle. For high-bandwidth RDMA workloads, improper IRQ distribution leads to:

- Unbalanced CPU utilization
- Reduced aggregate throughput
- Increased interrupt latency
- CPU saturation on specific cores

**Error**
Degraded RDMA performance, high CPU usage on specific cores (visible in `top` or `htop`), or reduced aggregate bandwidth in multi-QP workloads.

**Fix:**
Distribute RDMA interrupts across CPU cores, ideally on the same NUMA node as the NIC.

```bash
# Manually set IRQ affinity
# Example: Set IRQ 45 to CPU cores 0-7 on NUMA node 0
echo 0-7 | sudo tee /proc/irq/45/smp_affinity_list

# Set for all RDMA device IRQs
for irq in $(grep -i rdma /proc/interrupts | awk '{print $1}' | tr -d ':'); do
  echo 0-7 | sudo tee /proc/irq/$irq/smp_affinity_list
done
```

**Best Practices:**

- Bind IRQs to cores on the same NUMA node as the RDMA device
- Spread IRQs across multiple cores to avoid bottlenecks
- Avoid cores used for critical application threads
- Use `numactl --hardware` to identify NUMA topology
- Consider using `irqbalance` service for automatic distribution (though manual tuning often yields better results)

---

### Pollara Ionic Driver Check

**Check:**

```bash
lsmod | grep -w ionic
modinfo ionic
sudo modprobe -v ionic
```

**Issue:**
If the Pollara ionic driver (`ionic`) is not loaded, the `rdma link` command will show no RDMA devices, leading to misleading "No RDMA devices found" errors. This often occurs if the driver module was blacklisted or failed to load at boot.

**Error**
`rdma link` returns no output or `ibv_devices` fails to find devices.

**Fix:**
Manually load the ionic driver:

```bash
sudo modprobe ionic
```

---

### Pollara and TAWK-IPC DKMS Driver Conflict

**Check:**

```bash
# Check DKMS status for tawk-ipc
dkms status | grep tawk-ipc

# If tawk-ipc build fails when adding other DKMS modules, check pending dpkg tasks
sudo dpkg --configure -a
```

**Issue:**
The Pollara NIC driver stack installed by nicctl depends on the tawk-ipc DKMS module, which has build conflicts when adding new DKMS modules such as amdgpu or vastnfs. The underlying problem is that the tawk-ipc DKMS module fails to build or install cleanly, leaving the system in a partially configured state that interferes with adding or upgrading other DKMS modules.

This conflict stems from kernel module dependencies and package management ordering. Without resolving it, attempts to install or update AMD GPU or NFS-related DKMS modules fail, potentially breaking RDMA capabilities or GPU acceleration.

**Error**
DKMS build errors typically include messages about tawk-ipc failing, and dpkg stuck with partially configured packages. Subsequent kernel or driver updates revert to older states or do not update cleanly.

**Fix:**
Removing tawk-ipc first, updating system packages and bootloader, then reinstalling tawk-ipc avoids DKMS conflicts and ensures stable kernel module deployment.

```bash
# Check version and set variable
dkms status | grep tawk-ipc
dkms status | grep pds
export AINIC_VERSION="1.117.5.a.45" # Replace with actual version from above command

# Unistall ainic bundle
sudo ./install.sh --uninstall

# Remove tawk-ipc
sudo dkms remove tawk-ipc/${AINIC_VERSION} --all
sudo dkms remove pds/${AINIC_VERSION} --all

# Reinstall grub and regenerate grub configuration
sudo dpkg --configure -a
sudo grub-install --target=x86_64-efi --efi-directory=/boot/efi --bootloader-id=ubuntu
sudo update-grub
sudo reboot

# After reboot, rebuild and install tawk-ipc module:
# Ensure AINIC_VERSION is set again after reboot
export AINIC_VERSION="1.117.5.a.45" # Replace with actual version from above command
sudo dkms build -m tawk-ipc -v ${AINIC_VERSION}
sudo dkms install -m tawk-ipc -v ${AINIC_VERSION}
sudo modprobe tawk-ipc
```

---

### NIC Firmware and Host Software

**Check:**

```bash
sudo nicctl show version host-software
sudo nicctl show port
```

**Issue:**
RDMA frameworks rely on consistent ABI and feature exposure between NIC firmware and host drivers. If firmware revisions are older than host utilities, expected attributes or queues may not exist, resulting in negotiation mismatches. This can cause degraded throughput, link negotiation instability, or RDMA queue allocation failures.

**Error**
Host and NIC software versions mismatch or missing features.

**Fix:**
Reflash or re-install the validated firmware bundle matched to the current driver version. Use `nicctl` post-update to verify compatibility.

---

### QoS and PFC Configuration Divergence Check

**Check:**

```bash
# Assumes host.list contains cluster hostnames/IPs
HOST_LIST=$(cat host.list); HOST_LIST=${HOST_LIST//$'\n'/,}; HOST_LIST=${HOST_LIST// slots=/\:}; IFS=',' read -ra hosts <<< "$HOST_LIST"

for host_entry in "${hosts[@]}"; do
  host=${host_entry%%:*}
  ssh "$host" "sudo nicctl show qos > /tmp/nicctl_qos.$host"
  rsync -az "$host:/tmp/nicctl_qos.$host" /tmp/
done

# Create baseline signature from server's own QoS output
awk '/NIC/ {bdf=$NF} /DSCP/ {print bdf,$0}' /tmp/nicctl_qos."${host[0]}" | sed -e 's/^[[:space:]]*//' > /tmp/nicctl_qos.baseline

# Generate signature and diff for each client file against baseline with trimmed leading spaces
for file in /tmp/nicctl_qos.*; do
  awk '/NIC/ {bdf=$NF} /DSCP/ {print bdf,$0}' "$file" > "${file}.sig"
  if diff -u /tmp/nicctl_qos.baseline "${file}.sig" | sed -e 's/^[[:space:]]*//' > /dev/null; then
    echo "No diff for $file"
  else
    echo "Diff found for $file"
    diff -u /tmp/nicctl_qos.baseline "${file}.sig"
  fi
done

# Clean up temporary files
rm /tmp/nicctl_qos.*
```

**Issue:**
Mismatch between leaf switch QoS / PFC settings and host NIC QoS/PFC configurations causes degraded RDMA performance and potential packet loss. Newly provisioned nodes (e.g., re-image or reboot) frequently lose modifications made by nicctl, requiring re-application for cluster stability.

**Fix:**
Regularly audit QoS/PFC settings using the above script. Reapply nicctl QoS/PFC configurations as needed and work with infrastructure teams to ensure configs persist after reboots or re-images. Persistence of QoS/PFC settings may require coordination with switch/host vendors.

---

### PCIe Relaxed Ordering

**Check:**

```bash
# Check PCIe relaxed ordering status for all NICs
sudo nicctl show port | grep -E "NIC|pcie_relaxed_ordering"

# Alternative: Check for specific NIC
sudo nicctl show port | awk '/NIC/{nic=$NF} /pcie_relaxed_ordering/{print nic, $0}'

# Verify via lspci for PCIe device capabilities
for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do
  BDF=$(ethtool -i "$iface" | grep bus-info | awk '{print $2}')
  echo "Interface: $iface (BDF: $BDF)"
  sudo lspci -vvv -s "$BDF" | grep -i "RelaxedOrd"
done
```

**Issue:**
PCIe Relaxed Ordering (RO) is a critical optimization for high-bandwidth DMA (Direct Memory Access) operations used by RDMA NICs. When relaxed ordering is **disabled**, the PCIe bus enforces strict transaction ordering, meaning each memory write must complete before the next begins. This creates significant performance bottlenecks:

- **Reduced DMA throughput**: Sequential transaction enforcement prevents pipelining of memory operations, limiting PCIe bandwidth utilization
- **Increased latency**: Each transaction waits for previous completions, adding cumulative delays that compound during burst transfers
- **Poor PCIe efficiency**: The PCIe link cannot leverage posted write buffering and out-of-order completion mechanisms
- **RDMA performance degradation**: RDMA write operations rely heavily on efficient DMA, and strict ordering can reduce effective bandwidth by 20-40%

When relaxed ordering is **enabled**, the PCIe controller can reorder transactions for optimal bus efficiency while maintaining memory consistency guarantees required by the software model. This allows:

- Maximum PCIe link utilization through transaction pipelining
- Reduced overall latency for bulk data transfers
- Better alignment with RDMA zero-copy semantics
- Improved GPU-Direct RDMA performance when NICs and GPUs exchange data

For AMD Pollara (AINIC) NICs, relaxed ordering should always be enabled to achieve optimal RDMA performance. Most modern server platforms support RO, but it may be disabled by default in firmware or require explicit driver configuration.

**Error**
PCIe relaxed ordering shown as `Disabled` in `nicctl show port` output, or RDMA bandwidth significantly below expected values despite proper network and system configuration.

**Fix:**
Enable PCIe relaxed ordering for each NIC interface:

```bash
# Enable relaxed ordering for all NIC ports
sudo nicctl set port pcie_relaxed_ordering Enabled

# Verify the setting was applied
sudo nicctl show port | grep -E "NIC|pcie_relaxed_ordering"

# Alternatively, enable for a specific NIC by BDF address
# First, identify the BDF address
iface="rdma0"
BDF=$(ethtool -i ${iface} | grep bus-info | awk '{print $2}')

# Then enable relaxed ordering for that specific NIC
sudo nicctl -pci ${BDF} set port pcie_relaxed_ordering Enabled

# Reboot may be required for changes to take full effect
# sudo reboot
```

**Persistence:**
The `nicctl` PCIe relaxed ordering setting should persist across reboots as it modifies NIC firmware configuration. However, firmware updates or NIC resets may revert this setting. To ensure persistence:

```bash
# Add to a post-boot validation script
cat <<'EOF' | sudo tee /usr/local/bin/check-pcie-relaxed-ordering.sh
#!/bin/bash
# Verify and enforce PCIe relaxed ordering for all RDMA NICs

for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do
  BDF=$(ethtool -i "$iface" | grep bus-info | awk '{print $2}')
  STATUS=$(sudo nicctl -pci "$BDF" show port | grep pcie_relaxed_ordering | awk '{print $NF}')

  if [[ "$STATUS" != "Enabled" ]]; then
    echo "Enabling PCIe relaxed ordering for $iface (BDF: $BDF)"
    sudo nicctl -pci "$BDF" set port pcie_relaxed_ordering Enabled
  else
    echo "PCIe relaxed ordering already enabled for $iface (BDF: $BDF)"
  fi
done
EOF

sudo chmod +x /usr/local/bin/check-pcie-relaxed-ordering.sh

# Optionally, create a systemd service to run on boot
sudo tee /etc/systemd/system/pcie-relaxed-ordering.service > /dev/null <<'EOF'
[Unit]
Description=Ensure PCIe Relaxed Ordering is enabled for RDMA NICs
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/check-pcie-relaxed-ordering.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable pcie-relaxed-ordering.service
sudo systemctl start pcie-relaxed-ordering.service
```

---

### NIC Link Health and Counters

**Check:**

```bash
rdma link show
sudo nicctl show port statistics | grep -E "PAUSE|ERR|DROP"
```

**Issue:**
Excessive PAUSE frames or link resets suggest network congestion, flow control imbalance, or hardware signal issues. When NIC internal buffers stall, RDMA completions delay and latency increases sharply. Long runs can further expose this through climbing PAUSE counters or link renegotiation events.

**Error**
Link not UP, high pause frames, or dropped packets.

**Fix:**
Check switch-side flow control policies, transceiver health, and cable quality. Clear counters and re-run load tests to confirm correction.

---

### ECN and CNP Behavior

**Check:**

```bash
sudo nicctl show rdma queue-pair --state active | grep -i ECN
sudo nicctl show rdma queue-pair --raw | grep -i "cnp\|ecn" | grep -v "0x0"
```

**Issue:**
Excessive ECN or CNP activity introduces premature transmission rate throttling. This can occur when traffic exceeds switch thresholds set for DCTCP queues, or when hardware interprets transient bursts as congestion. Overly sensitive ECN configuration can drop throughput by 20–60 percent in tight loops.

**Error**
Frequent ECN marks and noticeable performance dips.

**Fix:**
Adjust ECN marking thresholds on switches, use larger buffer allocations, and ensure Pollara NIC firmware uses adaptive congestion response rather than immediate throttling.

---

### NIC Autonegotiation

**Check:**

```bash
sudo nicctl show port | grep "Auto negotiation"

# or

# Check autonegotiation status for specific interface
ethtool ${IFACE} | grep -E "Auto-negotiation|Speed|Duplex"

# Example for interface rdma0
ethtool rdma0 | grep -E "Auto-negotiation|Speed|Duplex"

# Check all RDMA interfaces
for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do
  echo "Interface: $iface"
  ethtool "$iface" | grep -E "Auto-negotiation|Speed|Duplex"
done
```

**Issue:**
When autonegotiation is enabled, the NIC may downgrade its link speed from the optimal 400Gb/s to lower rates (e.g., 200Gb/s, 100Gb/s, 50Gb/s, or even 10Gb/s) depending on cable quality, switch negotiation, or environmental factors. This can occur dynamically during operation, leading to unpredictable and degraded RDMA performance. For high-performance RDMA workloads, the link speed must remain fixed at 200G with full duplex to ensure consistent throughput and avoid latency spikes caused by link renegotiation events.

Autonegotiation can also introduce instability during heavy loads, as the link may attempt to renegotiate mid-transfer, potentially causing: Temporary connection drops, Increased latency, Reduced aggregate bandwidth, RDMA timeout errors.

**Error**
Reduced link speed (below 400000 Mb/s), inconsistent bandwidth measurements, or autonegotiation shown as "on" in ethtool output.

**Fix:**
Disable autonegotiation and explicitly set the link speed to 200G with full duplex mode:

```bash
# For a specific interface (e.g., rdma0)
iface="rdma0"
sudo ethtool -s "$iface" autoneg off speed 400000 duplex full

# Verify the settings
ethtool "$iface" | grep -E "Auto-negotiation|Speed|Duplex"
```

Or for all RDMA interfaces:

```bash
# Apply to all RDMA interfaces
for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do
  echo "Configuring interface: $iface"
  sudo ethtool -s "$iface" autoneg off speed 400000 duplex full
done
```

**Persistence:**
The ethtool settings are not persistent across reboots. To make them permanent, create a systemd service or add them to network configuration:

```bash
# Create systemd service for persistent ethtool settings
sudo tee /etc/systemd/system/rdma-ethtool.service > /dev/null <<'EOF'
[Unit]
Description=Configure RDMA NIC ethtool settings
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/bash -c 'for iface in $(ls /sys/class/infiniband/*/device/net/ 2>/dev/null); do ethtool -s "$iface" autoneg off speed 400000 duplex full; done'
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

# Enable and start the service
sudo systemctl enable rdma-ethtool.service
sudo systemctl start rdma-ethtool.service
```

---

### Maximum Transmission Unit (MTU) Configuration

**Check:**

```bash
# Check MTU for all interfaces
sudo nicctl show port | grep "MTU"

# Or
# Check MTU for specific interface
ip link show ${IFACE} | grep mtu

# Example for interface rdma0
ip link show rdma0 | grep mtu

# Check all RDMA interfaces
for dir in /sys/class/infiniband/*/device/net/*; do
  iface=$(basename "$dir")
  echo "Interface: $iface"
  ip link show "$iface" | grep mtu
done
```

**Issue:**
When the Maximum Transmission Unit (MTU) is not set to 9000, the network interface cannot utilize jumbo frames, which significantly improves performance for RDMA workloads. The default MTU is typically 1500 bytes, which causes:

- **Increased packet fragmentation**: Large RDMA messages are split into many small packets, increasing CPU overhead for packet processing
- **Higher protocol overhead**: More packets mean more headers, reducing effective payload bandwidth
- **Reduced throughput**: Smaller packets increase the number of interrupts and DMA operations, limiting aggregate bandwidth
- **Increased latency**: Additional packet processing and reassembly adds latency to RDMA operations

Jumbo frames (MTU 9000) allow network packets up to 9000 bytes, reducing the number of packets needed for large RDMA transfers. This is particularly important for:

- Large message collective operations (e.g., allreduce, alltoall)
- GPU-Direct RDMA transfers between nodes
- High-bandwidth streaming workloads
- Reducing CPU utilization during network transfers

For AMD Pollara (AINIC) NICs operating at 200G or 400G speeds, MTU 9000 is essential to achieve optimal throughput. Without jumbo frames enabled, you may observe 20-40% bandwidth degradation in RDMA benchmarks.

**Error**
MTU shown as 1500 in `ip link show` output instead of 9000, or reduced bandwidth in RDMA performance tests despite proper system configuration.

**Fix:**
Set MTU to 9000 for all RDMA interfaces:

```bash
# For a specific interface (e.g., rdma0)
iface="rdma0"
sudo ip link set "$iface" mtu 9000

# Verify the setting
ip link show "$iface" | grep mtu

# Apply to all RDMA interfaces
for dir in /sys/class/infiniband/*/device/net/*; do
  iface=$(basename "$dir")
  echo "Setting MTU 9000 for interface: $iface"
  sudo ip link set "$iface" mtu 9000
done
```

**Persistence:**
The MTU settings are not persistent across reboots. To make them permanent, configure via network manager or systemd:

```bash
# Create systemd service for persistent MTU settings
sudo tee /etc/systemd/system/rdma-mtu.service > /dev/null <<'EOF'
[Unit]
Description=Configure RDMA NIC MTU to 9000
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/bash -c 'for dir in /sys/class/infiniband/*/device/net/*; do ip link set "$(basename $dir)" mtu 9000; done'
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

# Enable and start the service
sudo systemctl enable rdma-mtu.service
sudo systemctl start rdma-mtu.service
```

**Additional Notes:**

- Ensure that your network switches and all intermediate network devices also support and are configured for MTU 9000
- Mismatched MTU settings between hosts and switches can cause packet drops and connectivity issues
- Verify MTU configuration across the entire RDMA fabric for consistent performance

---

### RDMA Connectivity Check (rping)

**Check:**

```bash
# Server (Node A): sudo rping -s -a ${SERVER_IP} -v
sudo rping -s -a 10.24.16.109 -v

# Client (Node B): sudo rping -c -a ${SERVER_IP} -v
sudo rping -c -a 10.24.16.109 -v
```

**Issue:**
The `rping` utility, part of the `rdma-core` package, validates RDMA CM (Connection Manager) connectivity between two endpoints. Failure to establish or complete the connection typically reflects problems in the RDMA stack setup such as missing GID configuration, subnet manager inactivity, or improper RDMA device selection. The issue can also occur when the RDMA-capable interface (e.g., `rdma0`) is not bound to the correct IP address or if RoCE traffic is being filtered by the network.

**Error**
Typical failures include:

```
Connection error: Connection refused
rdma_create_ep failed
rdma_resolve_addr() failed: -113
rping: completion error 10
```

These errors indicate the RDMA CM cannot resolve or establish reliable connection paths between the two nodes.

**Fix:**

1. Enable RDMA support on the NIC:

```bash
sudo nicctl -pci $address nvm -setoption support_rdma -value 1 scope 0
```

2. Verify that both nodes list the expected RDMA interfaces:

```bash
rdma link show
```

3. Confirm the IP address-to-GID mapping and active state:

```bash
ibv_devinfo -v | grep -E "hca_id|state|link_layer"
```

4. Ensure that the Subnet Manager (e.g., `opensm`) is active for InfiniBand or that VLAN and PFC settings are correct for RoCE networks.

5. Reconfirm both sides run with matching permissions (root or the same RDMA group) and that `ufw`/`firewalld` is not blocking UDP/TCP ports used for RDMA CM.

6. Retry the test after clearing port statistics:

```bash
sudo nicctl clear port statistics
```

**Expected Result**
When correctly configured, both client and server report:

```
Ping data match!
Connection verified
```

This confirms the RDMA connection manager, QP setup, and CQ completions are functioning normally across the link.

---

### Single-Card Single-Host RDMA

**Check:**

```bash
PERFTEST_INSTALL_DIR=/opt/perftest/install/bin
$PERFTEST_INSTALL_DIR/ib_write_bw -d rdma0 -F & SERVER_PID=$!
sleep 1
timeout 60 $PERFTEST_INSTALL_DIR/ib_write_bw -d rdma0 --out_json -F 127.0.0.1
kill $SERVER_PID
```

**Issue:**
This test measures local loopback RDMA write bandwidth between a single Pollara NIC port and itself. The error

```
ionic_comp_msn:1277: cqe with error 10 for 0x1 (msn), qpid 2048 cqid 2049
```

occurs when the RDMA Queue Pair (QP) completion queue reports a transmission or completion error. It typically indicates a mismatch in QP state transitions between the server and client processes or stale RDMA context not fully reset between tests. This is common when queue states persist from prior failed RDMA runs or when NIC internal states are uncleared.

**Error**
`ionic_comp_msn:1277: cqe with error 10 for 0x1 (msn), qpid 2048 cqid 2049`

**Fix:**

1. Clear all NIC and pipeline states before rerunning:

```bash
sudo nicctl clear port statistics
sudo nicctl clear pipeline internal state
```

2. Verify the RDMA link and device readiness:

```bash
rdma link show
```

3. Restart the `perf` process with a delay to ensure QPs are reinitialized:

```bash
sleep 5; retry
```

If errors persist, unload and reload the RDMA kernel drivers (`modprobe -r irdma` or `modprobe -r ionic_rdma`) before initiating the test to flush hardware state.

---

### RCCL and LD_LIBRARY_PATH

**Check:**

```bash
sudo ldconfig
ldconfig -p | grep librccl
```

**Issue:**
Improper LD_LIBRARY_PATH setups or missing RCCL dependencies break shared object resolution for GPU collectives. As a result, the system falls back to non-RDMA or CPU-based data transfers, drastically lowering throughput. These mislinks typically surface during collective initialization or cause library load-time hangs.

**Error**

```txt
ionic_poll_recv:956: rq is empty 5
```

**Fix:**
Set correct paths to `LD_LIBRARY_PATH` and verify the correct librccl build package is called:

```bash
export LD_LIBRARY_PATH=/opt/ompi-5.0.8/install/lib:/opt/rccl/build/release:/opt/amd-anp/build
export NCCL_DEBUG=VERSION
```

Then confirm with `ldd` that librccl and related shared objects link correctly.

---

### MPI (OpenMPI / RCCL) Integration

**Check:**

```bash
which mpirun
ldd $(which mpirun)
```

**Issue:**
MPI compatibility with UCX and RCCL is critical; custom or misaligned builds lead to internal RDMA initialization failures. Inconsistent library symbols result in UCX errors during queue pair setup or RDMA device discovery. The effect manifests as failed job launches, crashes, or silently disabled RDMA pathways that degrade communication efficiency.

**Error**

```txt
bash: line 1: /opt/ompi/bin/orted: No such file or directory
rc_iface.c:513  UCX ERROR ibv_create_srq() failed: Operation not supported
```

**Fix:**
Align MPI versions across all nodes, and ensure consistent UCX libraries. Prefer `/usr/bin/mpirun` or rebuild OpenMPI against the ROCm environment stack.

---

### Active RDMA and System Resource Conflicts

**Check:**

```bash
rdma res show qp
ps -as | grep perf
```

**Issue:**
Residual queue pairs left from terminated benchmarks block available hardware resources and reduce queue allocation efficiency. RDMA queues are finite, so stale entries prevent new jobs from initializing or cause degraded submission latency. Unchecked background processes can consume CPU cores pinned for RDMA threads, masking performance problems as network limitations.

**Error**
Job hangs or consistently reduced bandwidth after multiple runs.

**Fix:**
Terminate orphaned benchmark tasks and clear internal NIC state:

```bash
sudo nicctl clear port statistics
sudo nicctl clear pipeline internal state
```

---

### Multi-node MPI Execution

**Check:**

```bash
mpirun --host 10.24.16.109 -np 1 hostname
```

**Issue:**
Without an explicit hostfile, MPI attempts to auto-allocate ranks based on internal defaults that often mismatch cluster configurations. Missing or inaccurate slot data prevents cross-node RDMA rank registration. This appears as “not enough slots” errors or partial multi-node launches.

**Error**

```txt
There are not enough slots available in the system to satisfy...
```

**Fix:**
Create a hostfile listing all participating nodes and slot allocations. Use `--hostfile` for multi-node runs and verify node reachability via `ssh` before launch.

```bash
cat <<EOF > host.list
10.24.16.109 slots=8
10.24.16.110 slots=8
EOF

mpirun --hostfile host.list -np 1 hostname
```

---

### Single-Node Collective Performance

**Check:**

```bash
all_reduce_perf -b 1M -e 8G -f 2 -g 8 -n 50
```

**Issue:**
Low or flatlined all_reduce throughput implies poor CPU/GPU binding or incomplete RDMA offload configuration. Often, GPU threads communicate via host memory instead of direct NIC path due to binding misalignment or non-RDMA mode fallback. As the benchmark scales, communication overhead dominates computation time.

**Error**
Below expected GB/s or 0-copy message rates.

**Fix:**
Ensure consistent process binding per NUMA node (`--bind-to numa`) and link against MPI libraries compiled with UCX RDMA support.

---

### Multi-Node Collective Performance

**Check:**

```bash
export PATH=/opt/ompi-5.0.8/install/bin:/opt/rocm/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin
export LD_LIBRARY_PATH=/opt/ompi-5.0.8/install/lib:/opt/rccl/build/release:/opt/amd-anp/build
export LD_PRELOAD=/opt/amd-anp/build/librccl-net.so:/opt/rccl/build/release/librccl.so.1.0

cat <<EOF > host.list
10.24.16.109 slots=8
10.24.16.110 slots=8
10.24.16.111 slots=8
10.24.16.112 slots=8
10.24.16.113 slots=8
10.24.16.114 slots=8
10.24.16.115 slots=8
10.24.16.116 slots=8
EOF

HOST_LIST=$(<host.list); HOST_LIST=${HOST_LIST//$'\n'/,}; HOST_LIST=${HOST_LIST// slots=/\:}; echo "HOST_LIST=\"$HOST_LIST\""

mpirun -np 64 --allow-run-as-root \
--hostfile host.list \
--bind-to numa \
-x NCCL_IB_GID_INDEX=1 \
-x NCCL_GDR_FLUSH_DISABLE=1 \
-x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 \
-x NCCL_GDRCOPY_ENABLE=0 \
-x PATH=${PATH} \
-x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
-x NCCL_IB_HCA=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1 \
--mca btl ^vader,openib \
--mca btl_tcp_if_include eno0 \
-x NCCL_IB_QPS_PER_CONNECTION=1 \
-x NCCL_TOPO_DUMP_FILE=/tmp/system_run2.txt \
-x HSA_NO_SCRATCH_RECLAIM=1 \
-x NCCL_IB_TC=104 \
-x NCCL_IB_FIFO_TC=192 \
-x NCCL_IGNORE_CPU_AFFINITY=1 \
-x NCCL_DEBUG=VERSION \
-x NET_OPTIONAL_RECV_COMPLETION=1 \
-x NCCL_IB_USE_INLINE=1 \
-x NCCL_SOCKET_IFNAME=eno0 \
-x IONIC_LOCKFREE=all \
-x NCCL_PXN_DISABLE=0 \
-x RCCL_LL128_FORCE_ENABLE=1 \
${PER_NET_PEER_ARG_OPT_STR} \
${EXT_STR} \
-x LD_PRELOAD="${LD_PRELOAD}" \
/opt/rccl-tests/build/all_reduce_perf -b 1K -e 8G -f 2 -g 1 -n 50
```

**Issue:**
This test validates multi-host, 8-node, 8-GPU-per-node collective performance across the RDMA fabric. Suboptimal all_reduce throughput or high variation across ranks often indicates congestion, thread affinity misalignment, or incomplete RDMA offload usage by RCCL. The issue may stem from improper NIC binding (different NUMA domains per process), missed `LD_PRELOAD` injection, or incorrect NCCL/RCCL runtime parameters. Using the wrong OpenMPI build or missing UCX optimization flags can also limit transport efficiency.

**Error**
Low aggregate bandwidth (below expected ~394 GB/s per node aggregate) or inconsistent completion times across ranks during `all_reduce_perf`. In severe cases, hangs or premature termination can also occur if collective synchronization fails between GPUs or hosts.

**Fix:**

1. Verify environment propagation across nodes and ensure all nodes see identical library paths and binaries:

```bash
mpirun --host ${HOST_LIST} -np 8 hostname; env | grep -E "PATH|LD_LIBRARY_PATH|LD_PRELOAD"
```

2. Confirm NIC and GPU NUMA binding alignment using:

```bash
numactl --hardware
```

Processes should be pinned near NIC-local GPUs. 3. Cleanly rebuild RCCL and rccl-tests with the correct MPI version (e.g., OpenMPI 5.0.x compiled against ROCm’s UCX). 4. Re-run the test after clearing NIC pipelines and verifying no residual QPs:

```bash
sudo nicctl clear pipeline internal state
rdma res show qp
```

---
-e 

FILE: ./docs/NET_DEBUG.md
---
# Host Network Diagnostics & Fabric Discovery Handbook (NET_DEBUG)

## Overview

This toolset provides a comprehensive solution for discovering, diagnosing, and validating large-scale Ethernet/RoCE fabrics. Unlike traditional centralized Subnet Managers, this solution uses a **Distributed Discovery** model:

1.  **Distributed Collection**: Ansible playbooks run in parallel across all nodes (Switches and Servers) to collect local state (neighbors, counters, config).
2.  **Centralized Aggregation**: A post-processing script (`fabric_check.py`) aggregates these local logs to build a global view of the fabric, checking for consistency, duplicates, and topology changes.

### Components

- **`switch_info.yaml`**: Data collection for SONiC Switches (Neighbors, BGP, detailed tables).
- **`switch_debug.yaml`**: Root cause tool for Switches. Phased PASS/FAIL check (Physical -> Routing -> Congestion -> QoS Optimization).
- **`net_debug.yaml`**: Root cause tool for Servers. Phased PASS/FAIL check (Software Stack -> PCIe -> RDMA/NIC -> Signal Integrity -> Resource Health).
- **`net_info.yaml`**: Server Network Fingerprinting for fabric topology validation.
- **`sys_info.yaml`**: Server System Diagnostics (Kernel, NUMA, CPU, Environment).
- **`gpu_info.yaml`**: Server GPU Diagnostics (AMD-SMI, ROCm, P2P Topology).
- **`scripts/networking/fabric_check.py`**: Global Analysis Tool to find duplicates and verify topology consistency.

---

## ⚠️ CRITICAL: Fundamental Prerequisites for Network Health

**Before proceeding with any advanced diagnostics, configuration, or performance tuning, you MUST establish three fundamental requirements:**

### 🔴 Requirement 1: All Links UP

**Status**: All network ports must show **LinkUp** / **Active** state.

```bash
# Verify all NIC ports are UP
nicctl show port | grep "Link status"
# Expected: All ports show "UP"

# Verify all RDMA devices are Active
ibstat | grep State
# Expected: All show "State: Active"
```

**Why This Matters**:
- No network traffic is possible without physical link establishment
- Down links indicate cabling, transceiver, or port hardware issues
- Must be resolved before any software/configuration troubleshooting

**If Any Links Are Down**: See [Phase 3: NIC Port Links](#phase-3-rdma--nic-configuration) for detailed diagnostics.

---

### 🔴 Requirement 2: Transceiver Temperature < 65°C

**Status**: All optical module temperatures **MUST be below 65°C** (target: < 60°C for optimal reliability).

```bash
# Check transceiver temperatures (MUST show all < 65°C)
nicctl show port | grep -i temperature

# Expected output for healthy transceivers:
# Port 0 Temperature: 52°C
# Port 1 Temperature: 54°C
# Port 2 Temperature: 53°C
# ...
```

**Why This Matters**:
- **High Temperature = Increased Bit Errors**: Thermal stress causes optical signal degradation
- **Reduced Lifespan**: Operating > 65°C significantly shortens transceiver life
- **Thermal Runaway Risk**: Heat accelerates further degradation in a feedback loop
- **Performance Degradation**: Hot transceivers have higher error rates requiring FEC correction

**Temperature Thresholds**:
| Temperature | Status | Action |
|-------------|--------|--------|
| **< 60°C** | ✅ Optimal - Full reliability | Continue normally |
| **60-64°C** | ⚠️ Warning - Monitor closely | Consider increasing fan speed |
| **≥ 65°C** | 🔴 Failure - Immediate action | **STOP** - Increase fan speed immediately |

**If Any Port Shows ≥ 65°C**:
- **Increase chassis fan speed immediately** (see [Transceiver Temperature](#detailed-diagnostic-example-transceiver-temperature))
- Check data center inlet air temperature (should be ≤ 25°C)
- Verify adequate airflow (no blocked vents)
- Monitor during GPU workloads (transceivers heat up when GPUs run hot)
- **Note**: 65°C limit provides 10°C margin for inlet temperature changes and heavy GPU compute loads

**Quick Fix**:
```bash
# Increase fan speed to maximum using Redfish API or through webgui
curl -X PATCH \
  -k \
  -u "<BMC_USERNAME>:<BMC_PASSWORD>" \
  -H "Content-Type: application/json" \
  -d '{"Mode": "FullSpeed"}' \
  "https://<BMC_IP>/redfish/v1/Managers/1/Oem/Supermicro/FanMode"

# Alternative: Using ipmitool (if Redfish API not available)
ipmitool raw 0x30 0x30 0x02 0xff 0x64  # Set fans to 100%

# Monitor temperature drop (should see 5-10°C reduction within 2-3 minutes)
watch 'nicctl show port | grep -i temperature'
```

**References**:
- **Redfish API**: [DMTF Redfish Specification](https://www.dmtf.org/standards/redfish) | [Supermicro Redfish API Guide](https://www.supermicro.com/en/solutions/management-software/redfish)
- **IPMI Commands**: [IPMI v2.0 Specification](https://www.intel.com/content/www/us/en/servers/ipmi/ipmi-v2-0-spec-update.html) | [Supermicro IPMI User Guide](https://www.supermicro.com/manuals/other/IPMI_Users_Guide.pdf)

---

### 🔴 Requirement 3: Zero Uncorrectable FEC Errors

**Status**: `RSFEC_UNCORRECTABLE_WORD` counter **MUST be exactly zero** on all ports.

```bash
# Check for uncorrectable FEC errors (MUST show all zeros)
nicctl show port statistics | grep RSFEC_UNCORRECTABLE_WORD

# Expected output for healthy links:
# Port 0: RSFEC_UNCORRECTABLE_WORD: 0
# Port 1: RSFEC_UNCORRECTABLE_WORD: 0
# ...
```

**Why This Matters**:
- **Non-zero = Data Corruption**: Each uncorrectable error represents lost or corrupted data
- **RDMA Cannot Function**: RDMA assumes perfect data integrity; any corruption causes failures
- **Performance Cascade**: One bad link degrades the entire fabric through retransmissions
- **Silent Data Corruption**: Application may receive corrupted data without detection

**Impact if Non-Zero**:
| Count | Impact | Action |
|-------|--------|--------|
| **0** | ✅ Healthy link, proceed normally | Continue with diagnostics |
| **1-10** | ⚠️ Intermittent data loss | **STOP** - Must fix before proceeding |
| **>10** | 🔴 Severe link degradation | **STOP** - Replace cable/optics immediately |

**If Any Port Shows Non-Zero**:
- **STOP all other activities**
- See [Why RSFEC_UNCORRECTABLE_WORD Must Be Zero](#why-rsfec_uncorrectable_word-must-be-zero) for comprehensive troubleshooting
- Common fixes: Clean fiber connectors, replace cable, check bend radius, replace optical module

---

### ✅ Verification Checklist

**Complete this checklist BEFORE proceeding with the rest of this handbook:**

- [ ] **All NIC ports show "Link UP"** (`nicctl show port`)
- [ ] **All RDMA devices show "State: Active"** (`ibstat`)
- [ ] **All transceiver temperatures < 65°C** (target: < 60°C) (`nicctl show port | grep -i temperature`)
- [ ] **All ports show RSFEC_UNCORRECTABLE_WORD = 0** (`nicctl show port statistics`)
- [ ] **Optical power levels within specification** (`ethtool -m <interface>`)
- [ ] **No physical cable damage or tight bends**
- [ ] **Clean fiber connectors (if using fiber optics)**

**Only when ALL items above are checked can you proceed to:**
- Software stack configuration (Phase 1)
- Host system tuning (Phase 2)
- Advanced NIC configuration (Phase 3)
- Performance optimization (Phase 4)
- Application deployment

**Remember**:
> **"No amount of software tuning can fix a broken physical layer."**
>
> Establishing clean, error-free links with proper thermal management is not optional—it is the foundation upon which all high-performance RDMA networking is built.

---

## NIC Operating Mode: UEC vs RoCEv2 (ROCE + DCQCN)

The 400G Pollara NICs support two distinct operating modes that fundamentally change how the network stack handles congestion and reliability:

### Mode Selection

**RoCEv2 Mode (ROCE + DCQCN):**
- **Profile**: `rdma` (default for lossless Ethernet)
- **Transport**: Lossless with Priority Flow Control (PFC)
- **Congestion Control**: DCQCN (Data Center Quantized Congestion Notification) with ECN
- **Use Case**: Traditional RoCEv2 deployments requiring zero packet loss
- **QoS**: Strict lossless queues (UC3), deep buffers, ECN marking at 256/1024 cells

**UEC Mode (Ultra Ethernet Consortium):**
- **Profile**: `uec` (next-gen lossy transport)
- **Transport**: Lossy with packet spraying and adaptive routing
- **Congestion Control**: Swift congestion response with shallow queues and ECN
- **Use Case**: Modern AI/ML fabrics with adaptive load balancing
- **QoS**: Shallow buffers (64/256 cells), packet spray via DLB, tolerable drops

### Verifying NIC Profile Configuration

The NIC profile **must match** the switch configuration mode. Mismatched profiles will cause severe performance degradation or complete traffic loss.

```bash
# Check current NIC profile (should show either 'rdma' or 'uec')
sudo nicctl show card profile | grep rdma
sudo nicctl show card profile | grep uec

# Verify all NICs are using consistent profile
for nic in /sys/class/infiniband/ionic_*; do
    echo "Checking $(basename $nic)..."
    sudo nicctl show card profile -d $(basename $nic) | grep -E "(rdma|uec)"
done
```

### Expected Output Examples

**RoCEv2 Mode (rdma profile):**
```
Profile: rdma
RDMA Enabled: Yes
PFC Enabled: Yes (Priority 3, 4)
DCQCN: Enabled
ECN: Enabled
```

**UEC Mode (uec profile):**
```
Profile: uec
RDMA Enabled: Yes
PFC Enabled: No
Packet Spray: Enabled
ECN: Enabled
```

### Configuration Mismatch Impact

| NIC Profile | Switch Mode | Result | Impact |
|-------------|-------------|--------|--------|
| `rdma` | RoCEv2 (`uec: false`) | ✅ **CORRECT** | Optimal performance |
| `uec` | UEC (`uec: true`) | ✅ **CORRECT** | Optimal performance |
| `rdma` | UEC (`uec: true`) | ❌ **MISMATCH** | NIC expects PFC, switch sprays packets → severe packet loss |
| `uec` | RoCEv2 (`uec: false`) | ❌ **MISMATCH** | Switch expects lossless, NIC drops packets → PFC storms |

### Validation Steps

1. **Check Switch Mode:**
   ```bash
   # On SONiC switches
   show ars  # Should show 'flowlet-quality' (RoCE) or 'packet-spray' (UEC)
   show pfc priority  # Should show [3,4] (RoCE) or empty (UEC)
   ```

2. **Check NIC Profile:**
   ```bash
   # On GPU nodes
   sudo nicctl show card profile | grep -E "(rdma|uec)"
   ```

3. **Verify Consistency:**
   - All NICs on same node: **Same profile**
   - All nodes in cluster: **Same profile**
   - All switches: **Same mode** (controlled by `ansible-playbook switch_debug.yaml -e "uec=true|false"`)

### Changing NIC Profile

⚠️ **WARNING**: Changing NIC profile requires coordination with switch configuration changes. Do NOT change profiles independently.

```bash
# Set NIC to RoCEv2 mode (rdma profile)
sudo nicctl set card profile rdma

# Set NIC to UEC mode (uec profile)
sudo nicctl set card profile uec

# Verify change
sudo nicctl show card profile

# Restart RDMA services
sudo systemctl restart rdma
```

### Profile Detection in net_debug.yaml

The `net_debug.yaml` playbook automatically detects and validates NIC profile consistency:

```yaml
- name: Check NIC Profile Consistency
  shell: nicctl show card profile | grep -oE "(rdma|uec)"
  register: nic_profile
  failed_when: false

- name: Validate Profile Matches Expected Mode
  assert:
    that:
      - "(uec_mode and nic_profile.stdout == 'uec') or (not uec_mode and nic_profile.stdout == 'rdma')"
    fail_msg: "NIC profile mismatch: Found {{ nic_profile.stdout }}, expected {{ 'uec' if uec_mode else 'rdma' }}"
```

### Profile Detection in net_debug.yaml

The `net_debug.yaml` playbook automatically detects and validates NIC profile consistency:

**Detection Method:**
```bash
# Executed in Phase 1
nicctl show card profile | grep -oE "(rdma|uec)"
```

**Mode-Specific Validation:**

The playbook sets the `uec_mode` fact and applies mode-specific validation throughout:

| Phase | Check | UEC Mode Behavior | RDMA Mode Behavior |
|-------|-------|-------------------|-------------------|
| **Phase 1** | Profile Detection | Detect "uec" in nicctl output | Detect "rdma" in nicctl output (default) |
| **Phase 4** | PFC Activity | **FAIL** if any PFC frames detected | **INFO** if PFC detected (normal under load) |
| **Phase 4** | Packet Drops | **INFO** if drops detected (tolerable) | **FAIL** if any drops detected (lossless violation) |
| **Phase 4** | Port Errors | **FAIL** (both modes) | **FAIL** (both modes) |

**Example Summary Output:**

```
Phase 1: NIC Profile Mode: UEC
Phase 4: Port Errors/Drops/PFC (UEC): INFO - drops tolerated in UEC
```

or

```
Phase 1: NIC Profile Mode: RDMA
Phase 4: Port Errors/Drops/PFC (RDMA): INFO - PFC activity normal in RDMA
```

**Diagnostic Details:**

For each mode-specific condition, detailed diagnostics explain the expected behavior:

- **UEC PFC Failure**: "UEC mode uses lossy transport, PFC should be disabled"
- **UEC Drops Info**: "UEC uses lossy transport, drops are tolerable"
- **RDMA Drops Failure**: "Lossless guarantee violated"
- **RDMA PFC Info**: "Modest PFC activity normal under load"

**See Also:**
- Switch-side configuration: [SWITCH_DEBUG.md - Phase 5: Mode Selection](SWITCH_DEBUG.md#mode-selection)
- Switch validation: `ansible-playbook switch_debug.yaml --tags phase5`

## Usage

### 1. Collect Data (Distributed Phase)
Run the playbooks against your inventory.

```bash
# 1. Root Cause Switches (Summary Output + Detailed Diagnostics)
ansible-playbook switch_debug.yaml

# 2. Root Cause Servers (Summary Output + Detailed Diagnostics)
ansible-playbook net_debug.yaml

# 3. Collect Detailed Fabric State (for fabric_check.py)
ansible-playbook playbooks/networking/switch_info.yaml --tags detailed
ansible-playbook playbooks/networking/net_info.yaml --tags detailed

# 4. Clear Port Statistics (for fresh baseline)
ansible-playbook playbooks/networking/net_debug.yaml --tags phase4ar
```

### 2. Analyze Fabric (Global Phase)
Run the aggregation script to check for global issues.

```bash
# Standard Check (Duplicates + Topology)
python3 scripts/networking/fabric_check.py --results ./results

# Fast Check (Compare against cached topology)
python3 scripts/networking/fabric_check.py --results ./results --fast
```

### 3. Output Files

Each playbook generates two types of output:

**Summary (Console Output):**
- Concise PASS/FAIL/WARN status for each check
- Quick assessment of system health
- Location of detailed diagnostic logs

**Detailed Diagnostics (`results/net_debug/<hostname>/net_debug_details.<timestamp>.log`):**
- Comprehensive diagnostic information for every FAIL/WARN condition
- Expected vs. Found states
- Problem descriptions and impact analysis
- Specific troubleshooting actions with exact commands

---

## Phase 1: Software Stack & Environment

**Goal**: Ensure the OS, kernel, and software stack are correctly configured for RDMA.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **RCCL/UCX Libraries** | Libraries present at `/opt/rocm/lib/librccl.so` | RCCL collectives unusable |
| **Ionic Driver** | `ionic` module loaded | NICs not accessible |
| **TAWK-IPC DKMS** | `tawk-ipc` module installed | GPU-NIC communication degraded |
| **System Ulimits** | `memlock=unlimited`, `nofile≥1048576` | RDMA registration failures |

### Example Summary Output
```
Phase 1: Software Stack (RCCL/UCX): PASS
Phase 1: Ionic Driver Loaded: PASS
Phase 1: TAWK-IPC DKMS Installed: PASS
Phase 1: System Ulimits (memlock/nofile): FAIL - ulimits too low, update limits.conf
```

### Manual Verification
```bash
# Check ulimits (should be > 1048576)
ulimit -n

# Check kernel modules
lsmod | grep ionic
dkms status | grep tawk

# Verify RCCL installation
ls -l /opt/rocm/lib/librccl.so
```

### Detailed Diagnostic Example (Ulimits Failure)
```
=== FAIL DIAGNOSTIC: System Ulimits Incorrect ===
Expected Configuration:
  - Soft/Hard Open Files (nofile): 1048576
  - Soft/Hard Memlock: unlimited
Current Configuration:
  - Soft Open Files: 1024
  - Hard Open Files: 4096
  - Soft Memlock: 65536
  - Hard Memlock: 65536
Problem: System limits too restrictive for RDMA operations
Impact: RDMA registration failures, connection errors
Recommended Actions:
  1. Edit /etc/security/limits.conf:
     * soft memlock unlimited
     * hard memlock unlimited
     * soft nofile 1048576
     * hard nofile 1048576
  2. Reboot or re-login to apply changes
  3. Verify: ulimit -a
```

---

## Phase 2: Host System & PCIe Health

**Goal**: Verify the physical connection and host system tuning.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **PCIe Link** | Gen4 (16GT/s) x16 | Reduced bandwidth (~50 Gb/s instead of 200 Gb/s) |
| **NUMA Balancing** | Disabled (0) | Performance degradation, latency jitter |
| **PCIe ACS** | Disabled | GPU Direct RDMA (GDR) not working |
| **CPU Governor** | Performance mode | Inconsistent latency, reduced throughput |
| **THP** | Disabled `[never]` | Unpredictable performance, jitter (WARN) |
| **PCIe Advanced (RO)** | Relaxed Ordering Enabled | Lower throughput, higher CPU usage |
| **PCIe Advanced (MPS/MRRS)** | MPS≥256, MRRS≥512 | Reduced PCIe efficiency (WARN) |
| **PCIe ASPM** | Disabled | Increased latency |
| **CPU SMT** | Disabled for HPC | Slightly reduced per-core performance (WARN) |

### Example Summary Output
```
Phase 2: PCIe Link (Gen4 x16): PASS
Phase 2: NUMA Balancing (Disabled): FAIL - enabled, disable in sysctl
Phase 2: PCIe ACS (Disabled): PASS
Phase 2: CPU Governor (Performance): PASS
Phase 2: Transparent Huge Pages (Disabled): WARN - THP enabled, recommend disabling for RDMA
Phase 2: PCIe Advanced (RO/MPS/MRRS): PASS
Phase 2: PCIe ASPM (Disabled): PASS
Phase 2: CPU SMT (Disabled): PASS
```

### Manual Verification
```bash
# Validate PCIe Gen4 x16 Speed
lspci -d 1dd8: -vvv | grep -E "LnkSta|LnkCap"

# Check ASPM (Should be Disabled)
lspci -vvv | grep ASPM

# Check Hugepages (Should be [never])
cat /sys/kernel/mm/transparent_hugepage/enabled

# Check PCIe Advanced (RO, MPS, MRRS)
lspci -vvv -d 1dd8: | grep -E "RlxdOrd|MaxPayload|MaxReadReq"

# Check NUMA Balancing
cat /proc/sys/kernel/numa_balancing

# Check CPU Governor
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c
```

### Detailed Diagnostic Example (NUMA Balancing Failure)
```
=== FAIL DIAGNOSTIC: NUMA Balancing Enabled ===
Expected: NUMA balancing disabled (0)
Found: NUMA balancing enabled (1)
Problem: Kernel automatically migrating pages across NUMA nodes
Impact: Performance degradation, increased latency jitter
Recommended Actions:
  1. Disable immediately: echo 0 | sudo tee /proc/sys/kernel/numa_balancing
  2. Persistent fix - add to /etc/sysctl.conf:
     kernel.numa_balancing=0
  3. Or add to kernel command line: numa_balancing=disable
  4. Reboot or: sudo sysctl -p
```

---

## Phase 3: RDMA & NIC Configuration

**Goal**: Verify network interface parameters and firmware.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **NIC Port Links** | All ports UP | NICs unusable for RDMA traffic |
| **NIC Port Speed** | 400G | Reduced bandwidth |
| **Ethernet MTU** | ≥9000 (Jumbo Frames) | Packet fragmentation, reduced performance |
| **RDMA Active MTU** | ≥4096 (MTU size 5) | Smaller packets, lower efficiency |
| **Auto-Negotiation** | Disabled | Potential link flaps (WARN) |
| **RDMA Device State** | Active | RDMA operations will fail |
| **Firmware Consistency** | Same version on all NICs | Unpredictable behavior, compatibility issues |
| **Transceiver Temperature** | < 60°C (WARN: 60-64°C, FAIL: ≥65°C) | Reduced lifespan, increased bit errors, potential failure |

### Example Summary Output
```
Phase 3: NIC Port Links (UP): PASS
Phase 3: NIC Port Speed (400G): PASS
Phase 3: Ethernet MTU (>= 9000): PASS
Phase 3: RDMA Active MTU (>= 4096): FAIL - active_mtu < 4096, check RDMA config
Phase 3: Auto-Negotiation (Disabled): PASS
Phase 3: RDMA Device State (Active): PASS
Phase 3: Firmware Consistency: FAIL - firmware mismatch, upgrade all NICs
Phase 3: Transceiver Temperature: PASS
```

### Manual Verification
```bash
# Check RDMA Device State (Active/LinkUp)
ibstat

# Verify Ethernet MTU (Should be >= 9000)
cat /sys/class/net/<interface>/mtu

# Verify RDMA MTU (Should be >= 4096)
ibv_devinfo | grep mtu

# Check NIC Port Status
nicctl show port

# Check Transceiver Temperature
nicctl show port | grep -i temperature

# Verify Firmware Versions
nicctl show version firmware

# Check Auto-Negotiation (Should be off)
ethtool <interface> | grep "Auto-negotiation"
```

### Detailed Diagnostic Example (Transceiver Temperature)

```
=== FAIL DIAGNOSTIC: Transceiver Temperature Too High ===
Expected: Temperature < 65°C
Found: One or more transceivers at or above 65°C
Problem: Excessive optical module temperature
Impact: Increased bit errors, reduced transceiver lifespan, potential failure
Port Temperatures:
  Port 0 Temperature: 67°C
  Port 1 Temperature: 64°C
  Port 2 Temperature: 66°C
  Port 3 Temperature: 68°C
Recommended Actions:
  1. Increase chassis fan speed immediately
  2. Check data center cooling and inlet air temperature
  3. Verify proper airflow (no blocked vents)
  4. Check if GPU workload is generating excessive heat
  5. Monitor temperature: watch nicctl show port | grep -i temperature
  6. Target: < 60°C for optimal reliability
  7. Note: 65°C limit provides 10°C margin for inlet temp changes and GPU load
```

**Understanding Transceiver Temperature Thresholds:**

- **< 60°C (Optimal)**: Full reliability, maximum lifespan
- **60-64°C (Warning)**: Acceptable under load, but monitor trends
- **≥ 65°C (Failure)**: Too hot - immediate action required

**Why 65°C is the Limit:**

The 65°C threshold provides a **10°C safety margin** above typical operating temperatures to account for:

1. **Inlet Air Temperature Fluctuations**: Data center cooling can vary by ±5°C during peak loads or HVAC adjustments
2. **GPU Compute Workloads**: When GPUs run at full utilization, chassis internal temperature rises significantly
3. **Thermal Coupling**: Heat from adjacent components (GPUs, CPUs) radiates to nearby transceivers
4. **Aging & Degradation**: Over time, cooling efficiency decreases due to dust accumulation and fan wear

**Thermal Management:**

Optical module temperature can be effectively controlled by **increasing chassis fan speed**:

```bash
# Method 1: Redfish API (preferred for Supermicro servers)
curl -X PATCH \
  -k \
  -u "<BMC_USERNAME>:<BMC_PASSWORD>" \
  -H "Content-Type: application/json" \
  -d '{"Mode": "FullSpeed"}' \
  "https://<BMC_IP>/redfish/v1/Managers/1/Oem/Supermicro/FanMode"

# Method 2: ipmitool (alternative)
ipmitool sensor | grep -i fan  # Check current fan speed
ipmitool raw 0x30 0x30 0x02 0xff 0x64  # Set fans to 100%

# Monitor temperature reduction
watch 'nicctl show port | grep -i temperature'
```

**References**:
- **Redfish API**: [DMTF Redfish Specification](https://www.dmtf.org/standards/redfish) | [Supermicro Redfish API Guide](https://www.supermicro.com/en/solutions/management-software/redfish)
- **IPMI Commands**: [Supermicro IPMI User Guide](https://www.supermicro.com/manuals/other/IPMI_Users_Guide.pdf) | [IPMI v2.0 Specification](https://www.intel.com/content/www/us/en/servers/ipmi/ipmi-v2-0-spec-update.html) (vendor-neutral standard)

**Expected Results After Fan Speed Increase:**
- Temperature should drop by 5-10°C within 2-3 minutes
- Sustained operation below 60°C indicates adequate cooling
- If temperature remains > 60°C even at max fan speed, check:
  - Data center ambient temperature (should be ≤ 25°C)
  - Airflow obstructions (cables blocking vents)
  - Failed fans or clogged filters

### Detailed Diagnostic Example (Firmware Mismatch)
```
=== FAIL DIAGNOSTIC: Firmware Version Mismatch ===
Expected: All NICs running same firmware version
Found: 3 different firmware versions detected
Problem: Inconsistent firmware across NICs
Impact: Unpredictable behavior, potential compatibility issues
Firmware Versions:
  NIC 0: v1.2.3
  NIC 1: v1.2.3
  NIC 2: v1.2.5
  NIC 3: v1.2.4
  ...
Recommended Actions:
  1. Identify target firmware version
  2. Update all NICs to same version
  3. Use nicctl to update firmware
  4. Reboot after firmware update
  5. Verify: nicctl show version firmware
```

---

## Phase 4: Performance & Signal Integrity

**Goal**: Detect physical layer or signal quality issues with mode-aware validation.

### Checks Performed

| Check | UEC Mode Expected | RDMA Mode Expected | Impact if Failed |
|-------|-------------------|-------------------|------------------|
| **PFC Activity (PAUSE)** | Zero PFC frames (WARN if detected) | Zero PFC frames (WARN if detected) | Warning in both modes - indicates flow control activity |
| **Packet Drops** | Tolerated (lossy transport) | Zero drops required | UEC: Info only / RDMA: Lossless violation |
| **Bad/Truncated Frames** | Zero (both modes) | Zero (both modes) | Physical layer errors, frame corruption |
| **Signal Integrity (FEC)** | Zero uncorrectable errors | Zero uncorrectable errors | Data corruption, packet loss |
| **PCIe Uncorrectable Errors** | No errors in dmesg | No errors in dmesg | Potential data corruption (WARN) |
| **ECN Activity** | Expected (congestion signal) | Minimal ECN marks | Performance degraded by congestion (WARN) |

### Example Summary Output

**UEC Mode:**
```
Phase 1: NIC Profile Mode: UEC
Phase 4: Port Errors/Drops/PFC (UEC): WARN - PFC activity in UEC mode
Phase 4: Bad/Truncated Frames (BAD/TRUNCATED): PASS
Phase 4: Signal Integrity (FEC): PASS
Phase 4: PCIe Uncorrectable Errors (dmesg): PASS
Phase 4: ECN Activity (Active QPs): WARN - ECN marks detected, normal in UEC
```

**RDMA Mode:**
```
Phase 1: NIC Profile Mode: RDMA
Phase 4: Port Errors/Drops/PFC (RDMA): WARN - PFC activity in RDMA mode
Phase 4: Bad/Truncated Frames (BAD/TRUNCATED): PASS
Phase 4: Signal Integrity (FEC): PASS
Phase 4: PCIe Uncorrectable Errors (dmesg): PASS
Phase 4: ECN Activity (Active QPs): WARN - ECN marks detected, check congestion
```

### Manual Verification
```bash
# Check Port Counters for PAUSE/Drops/Bad Frames
nicctl show port statistics | grep -E "PAUSE|DROP|BAD|TRUNCATED"

# Check Signal Integrity (FEC)
nicctl show port statistics | grep -E "RSFEC_CH_SYMBOL_ERR_CNT|RSFEC_UNCORRECTABLE_WORD"

# Check PCIe Errors
dmesg | grep "Uncorrectable"

# Check ECN Activity
nicctl show rdma queue-pair --state active | grep -i ecn
```

### Detailed Diagnostic Example (PFC Warning - Both Modes)
```
=== WARN DIAGNOSTIC: PFC Activity in UEC Mode ===
Recommended: Zero PFC frames (RX=0, TX=0) in UEC mode
Found: PFC frames detected
Warning: UEC mode uses lossy transport, PFC should be disabled
Impact: Configuration mismatch, unexpected backpressure
RX_PAUSE: 1234
TX_PAUSE: 567
Recommended Actions:
  1. Verify NIC profile: nicctl show card profile (should show 'uec')
  2. Check switch mode: ansible-playbook switch_debug.yaml --tags phase5
  3. Verify QoS config: nicctl show qos
  4. Ensure PFC disabled on switch side
  5. Check for profile mismatch with switch
```

### Detailed Diagnostic Example (RDMA Mode - Drops Failure)
```
=== FAIL DIAGNOSTIC: Packet Drops in RDMA Mode ===
Expected: Zero drops in lossless RDMA mode
Found: Packet drops detected
Problem: Lossless guarantee violated
Impact: RDMA operation failures, retransmissions
DROP Counters:
  RX_DROP: 56
  TX_DROP: 12
Recommended Actions:
  1. Check PFC is functioning: nicctl show port statistics | grep PAUSE
  2. Verify buffer configuration on switch
  3. Check for buffer overruns: nicctl show port statistics | grep OVR
  4. Review QoS policy: nicctl show qos
  5. Verify profile is RDMA: nicctl show card profile
```

### Detailed Diagnostic Example (Bad/Truncated Frames - Both Modes)

```
=== FAIL DIAGNOSTIC: Bad/Truncated Frame Counters Detected ===
Expected: Zero RX_BAD, TX_BAD, RX_TRUNCATED, TX_TRUNCATED counters
Found: Non-zero bad or truncated frame counters
Problem: Physical layer errors or link quality issues
Impact: Frame corruption, potential data loss
Summary: RX_BAD=12 TX_BAD=5 RX_TRUNCATED=3 TX_TRUNCATED=0
Bad/Truncated Frame Counters:
  RX_BAD: 12
  TX_BAD: 5
  RX_TRUNCATED: 3
  TX_TRUNCATED: 0
Recommended Actions:
  1. Check cable quality and connections
  2. Verify transceiver compatibility
  3. Clean fiber optic connectors
  4. Check for electromagnetic interference
  5. Verify FEC is enabled and working
  6. Test with known-good cable/transceiver
  7. Check switch port for errors
```

### Detailed Diagnostic Example (FEC Failures - Both Modes)

```
=== FAIL DIAGNOSTIC: FEC Uncorrectable Errors ===
Expected: Zero uncorrectable FEC words
Found: Non-zero RSFEC_UNCORRECTABLE_WORD count
Problem: Severe signal integrity issues
Impact: Data corruption, packet loss
FEC Status:
  RSFEC_CH_SYMBOL_ERR_CNT: 789 (info only, not an error)
  RSFEC_UNCORRECTABLE_WORD: 56
Recommended Actions:
  1. Check cable quality and seating
  2. Clean fiber optic connectors
  3. Verify transceiver is compatible
  4. Test with known-good cable
  5. Check switch port for errors
  6. Replace cable/transceiver if persistent
```

### Understanding FEC Symbol Errors (RSFEC_CH_SYMBOL_ERR_CNT)

**Why Symbol Errors Are Normal and Expected:**

Optical transceivers inherently have a non-zero Bit Error Rate (BER) due to the physics of optical transmission. This is **expected and normal** behavior, not a sign of failure.

**Typical Optical Module BER:**
- **Industry Standard**: ~10⁻¹² (1 error per trillion bits)
- **400G Link**: Transmits ~400 Gbps = 400 billion bits/second
- **Expected Errors**: ~0.4 errors per second under perfect conditions
- **Real-World**: Environmental factors (temperature, vibration, aging) increase this rate

**How RS-FEC (Reed-Solomon Forward Error Correction) Works:**

1. **Symbol Errors (RSFEC_CH_SYMBOL_ERR_CNT)**:
   - Counts errors **detected and corrected** by FEC
   - These are **normal** and demonstrate FEC is working as designed
   - Non-zero values are **expected** in any high-speed optical link
   - FEC can correct up to a certain threshold of errors

2. **Uncorrectable Errors (RSFEC_UNCORRECTABLE_WORD)**:
   - Counts errors **FEC could not correct** (too many errors in a codeword)
   - These indicate **severe signal integrity problems**
   - Should always be **zero** in a healthy link
   - Any non-zero value requires immediate investigation

**Analogy**: Think of FEC like spell-check:
- **Symbol Errors**: Typos that spell-check finds and fixes (expected, normal)
- **Uncorrectable Errors**: Gibberish that can't be corrected (problem, data lost)

**Example Healthy Link:**
```
RSFEC_CH_SYMBOL_ERR_CNT:     1,234,567  ← Normal, FEC correcting expected errors
RSFEC_UNCORRECTABLE_WORD:    0          ← Good! No data loss
```

**Example Degraded Link:**
```
RSFEC_CH_SYMBOL_ERR_CNT:     98,765,432 ← High but still being corrected
RSFEC_UNCORRECTABLE_WORD:    56         ← BAD! FEC overwhelmed, data loss occurring
```

**When to Worry:**
- ✅ **Symbol errors**: Normal operation, shows FEC is working
- ⚠️ **Very high symbol errors** (millions per second): Link degradation, monitor closely
- ❌ **Any uncorrectable errors**: Link failure, immediate action required

**Bottom Line**: The playbook correctly treats only `RSFEC_UNCORRECTABLE_WORD` as an error. Symbol error counts are informational to help assess link quality trends over time.

### Why RSFEC_UNCORRECTABLE_WORD Must Be Zero

**Critical Requirement**: Any non-zero value in `RSFEC_UNCORRECTABLE_WORD` indicates **data loss** and **must be resolved** immediately.

**Why Zero Is Required:**

1. **Data Integrity**: Uncorrectable errors mean corrupted data reached the application layer
2. **RDMA Reliability**: RDMA operations assume perfect data integrity; corruption causes silent data corruption or connection failures
3. **Performance Impact**: Even rare uncorrectable errors trigger retransmissions and slow down the entire fabric
4. **Cascade Effect**: One bad link can degrade performance across the entire cluster due to congestion and retries

**What Causes Uncorrectable FEC Errors:**

Uncorrectable errors occur when the **number of bit errors exceeds FEC's correction capacity**. This happens when:

- **Dirty/Damaged Fiber Connectors**: Dust, oil, scratches on fiber end-faces
- **Poor Quality Cables**: Damaged fiber, manufacturing defects, wrong cable type
- **Optical Module Issues**: Failing transceiver, incorrect wavelength, power levels out of spec
- **Physical Stress**: Tight bends (< minimum bend radius), pinched cables, excessive tension
- **Environmental**: High temperature, vibration, EMI near cable runs
- **Incompatibility**: Mismatched transceivers, wrong cable length, incorrect fiber type (SMF vs MMF)

**Troubleshooting Process to Achieve Zero Count:**

When you see non-zero `RSFEC_UNCORRECTABLE_WORD`, follow this systematic approach:

**Step 1: Identify the Failing Port**
```bash
# Show which port(s) have uncorrectable errors
nicctl show port statistics | grep -A 1 RSFEC_UNCORRECTABLE_WORD | grep -v "0x0\|^0$"

# Check both ends of the link (run on both server and switch)
```

**Step 2: Inspect Fiber Connectors**
```bash
# Check transceiver optical power levels
ethtool -m <interface>  # Look for Rx Power and Tx Power

# Expected values (example for 400G QSFP-DD):
#   Tx Power: -2 to +3 dBm
#   Rx Power: -10 to 0 dBm
# Values outside this range indicate problems
```

**Physical Inspection**:
- Remove both ends of the fiber cable
- Inspect fiber end-faces with a fiber scope (if available)
- Look for: dust, scratches, cracks, oil contamination
- **Clean with proper fiber cleaning supplies** (lint-free wipes, fiber cleaning pen)
- Re-inspect to confirm cleanliness

**Step 3: Check Cable Physical Condition**
- **Bend Radius**: Ensure no bends tighter than manufacturer spec (typically ≥30mm for standard fiber)
- **Kinks/Pinches**: Look for crushed sections, especially where cable passes through cable management
- **Routing**: Avoid running fiber parallel to power cables (EMI risk)
- **Stress Relief**: Ensure no excessive pulling or tension on connectors

**Step 4: Verify Cable Specifications**
```bash
# Check cable EEPROM for length and type
ethtool -m <interface> | grep -E "length|type|vendor"

# Verify:
#   - Correct cable type (e.g., AOC, DAC, fiber)
#   - Length matches installation (1m, 3m, 10m, etc.)
#   - Vendor is reputable
```

**Step 5: Test with Known-Good Components**

If cleaning doesn't resolve the issue:

1. **Swap Cable**: Replace with a known-good cable of the same type and length
2. **Swap Port**: Move cable to a different port on the same NIC
3. **Swap Transceiver** (if using separate optics): Replace optical module
4. **Cross-Test**: Test suspected bad cable on a different link to confirm

**Step 6: Clear Counters and Verify**
```bash
# Clear all port statistics to get a fresh baseline
nicctl clear port statistics

# Wait 60 seconds for traffic
sleep 60

# Check again - should be ZERO
nicctl show port statistics | grep RSFEC_UNCORRECTABLE_WORD

# If still non-zero, component replacement required
```

**Step 7: Replace Failing Components**

If uncorrectable errors persist after cleaning and reseating:

| Component | Action | Priority |
|-----------|--------|----------|
| **Fiber Cable** | Replace with new cable, same spec | **HIGH** - Most common cause |
| **Optical Module** | Replace transceiver (both ends if needed) | **MEDIUM** - If cable replacement didn't help |
| **Switch Port** | Move to different switch port | **LOW** - Rare, but possible |
| **NIC Port** | Move to different NIC port | **LOW** - Very rare |

**Step 8: Document and Monitor**

After achieving zero uncorrectable errors:

```bash
# Record baseline for trending
nicctl show port statistics | grep -E "RSFEC" > baseline_fec_stats.txt

# Monitor periodically (weekly)
watch -n 300 'nicctl show port statistics | grep RSFEC_UNCORRECTABLE_WORD'
```

**Success Criteria:**
- ✅ `RSFEC_UNCORRECTABLE_WORD` = **0** across all ports
- ✅ `RSFEC_CH_SYMBOL_ERR_CNT` = Low, stable values (correctable errors are OK)
- ✅ Optical power levels within spec
- ✅ No increase over 24-48 hours of monitoring

**Never Accept Non-Zero Uncorrectable Errors**: Even a low rate (1-2 per hour) will cause problems in production. The goal is **zero**, and it is achievable with proper cabling and maintenance.

---

## Phase 5: Resource Health & Cleanup

**Goal**: Ensure the system is clean for new jobs.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **Queue Pairs** | <100 active QPs, no orphaned processes | Resource exhaustion, memory leaks |

### Example Summary Output
```
Phase 5: Resource Health (QP/Orphans): PASS
Phase 5: Resource Health (QP/Orphans): FAIL - high QPs or orphaned procs, clean up
```

### Manual Verification
```bash
# Check for stuck Queue Pairs
rdma res show qp -d

# Check for orphaned processes
ps aux | grep -E 'ib_write_bw|rccl_perf|all_reduce'

# Kill orphaned processes
pkill -9 ib_write_bw
```

### Detailed Diagnostic Example (High QP Count)
```
=== FAIL DIAGNOSTIC: Resource Health Issues ===
Expected: Low QP count (<100 active), no orphaned processes
Found: Total QPs=250, Active=180, Reset=70
Problem: High number of active queue pairs detected
Impact: Resource exhaustion, potential memory leaks
Orphaned Processes:
  user  12345  ... ib_write_bw -d ionic_0 ...
  user  12346  ... rccl_perf --nthreads 8 ...
Recommended Actions:
  1. Kill orphaned processes: pkill -9 ib_write_bw
  2. Check for stuck RDMA connections
  3. Review: rdma res show qp -d
  4. Consider restarting RDMA services if excessive QPs
  5. Investigate application cleanup logic
```

---

## Diagnostic Logging Format

All FAIL and WARN conditions generate detailed diagnostics in the `detail_log` file with this consistent structure:

```
=== [FAIL|WARN] DIAGNOSTIC: <Problem Title> ===
Expected: <what should be>
Found: <what was actually found>
Problem: <why this is an issue>
Impact: <consequences>
<Optional: Detailed Data>
Recommended Actions:
  1. <specific action with command>
  2. <next action>
  3. <verification step>
  ...
```

This format ensures:
- ✅ **Quick Understanding** - What's wrong
- ✅ **Context** - Why it matters
- ✅ **Actionable Steps** - How to fix it
- ✅ **Verification** - How to confirm the fix

---

## Automated Performance Testing

### 1. "Rail-Optimized" Benchmarking Script
To automate the verification of all GPU links, use this script. It tests all NIC #1s, then all NIC #2s, etc., to identify underperforming switches.

```bash
#!/bin/bash
# Define your 9 GPU Nodes
NODES=("node-01" "node-02" "node-03" "node-04" "node-05" "node-06" "node-07" "node-08" "node-09")
# Define the 8 RDMA devices per node (ionic_0 through ionic_7)
DEVICES=("ionic_0" "ionic_1" "ionic_2" "ionic_3" "ionic_4" "ionic_5" "ionic_6" "ionic to_7")

echo "Starting Fabric-wide BW Verification..."

for dev in "${DEVICES[@]}"; do
    echo "--- Testing Rail: $dev ---"
    for i in $(seq 0 2 7); do
        SERVER=${NODES[$i]}
        CLIENT=${NODES[$((i+1))]}
        echo "Testing $CLIENT -> $SERVER on $dev"

        # Start server in background
        ssh $SERVER "ib_write_bw -d $dev -a -q 1 --report_gbits" > /dev/null &
        sleep 2

        # Run client and capture output
        ssh $CLIENT "ib_write_bw -d $dev $SERVER -a -q 1 --report_gbits --run_infinitely 2" | grep -A 2 "BW peak"

        # Cleanup
        ssh $SERVER "pkill ib_write_bw"
    done
done
```

### 2. Summary of Host Debug Tools

| Tool | Focus Area | When to Use |
|---|---|---|
| `nicctl` | Hardware/QoS | Checking for BDF, port stats, and Pollara-specific settings. |
| `ibstat` | RDMA Layer | Verifying `ionic_` state is ACTIVE and rate is 400G. |
| `ib_write_bw` | Throughput | Measuring actual point-to-point Gbps performance. |
| `ethtool -m` | Cables/EEPROM | Checking transceiver temperature, vendor, and serials. |
| `perfquery` | Signal Integrity | Generic InfiniBand counter check (symbol errors). |
| `rdma res show qp` | Resource Health | Checking for stuck queue pairs and connections. |

---

## Feature Matrix: Functionality & Implementation

The following table maps requested fabric diagnostics features to their implemented equivalents in this toolset.

| Functionality | Description | Status | Implementation Method |
| :--- | :--- | :--- | :--- |
| **Fabric Discovery** | Sweeps the fabric and collects info from Switches, NICs, and Routers. | **Implemented** | Distributed LLDP + Global Aggregation (`switch_info` + `fabric_check.py`) |
| **Duplicated GUIDs** | Checks and reports duplicated Node and Port GUIDs/MACs in the fabric. | **Implemented** | Global Check of MACs/GUIDs in `fabric_check.py` |
| **Duplicate Node Desc** | Checks and warns regarding duplicated node descriptions (Hostnames/Serials). | **Implemented** | Fingerprinting (Duplicate Serial/Hostname) in `fabric_check.py` |
| **LIDs Check** | Performs correct LID assignment and duplicated LID check (Ethernet: IP/MAC). | **Implemented** | IP/MAC Uniqueness Check in `fabric_check.py` |
| **Links in INIT State** | Reports links in INIT logical state and unresponsive devices. | **Implemented** | "Zombie Link" detection (Phys UP / Proto DOWN) in `switch_info.yaml` |
| **Split Cables Support** | Reports split cables (Breakouts) in dumps and logs. | **Implemented** | `ethtool -m` and `nicctl` breakout detection. |
| **Counters Fetch** | Fetches standard, extended, and diagnostic port counters. | **Implemented** | `nicctl` + `ethtool` + `show interface counters`. |
| **Error Counters Check** | Checks error counters crossing thresholds between counter snapshots. | **Implemented** | `net_debug.yaml` (symbol errors, PFC frames tracking). |
| **Link Width/Speed** | Checks that fabric links are operating at maximum supported speed and width. | **Implemented** | PCIe Gen4x16 & 400G link rate verification in `net_debug.yaml`. |
| **Virtualization Info** | Dumps virtualization information (SR-IOV VFs) from channel adaptors. | **Implemented** | SR-IOV VF Configuration Scan in `net_debug.yaml`. |
| **Topology Matching** | Performs matching of fabric topology with previously stored snapshots. | **Implemented** | Fingerprinting & Caching in `fabric_check.py`. |
| **Fast Discovery** | Avoids rediscovering the fabric by using previously cached fabric data. | **Implemented** | `--fast` flag usage in `fabric_check.py`. |
| **BER Test** | Reports links with high Bit Error Rate (BER). | **Implemented** | Symbol Error Rate monitoring in `net_debug.yaml`. |
| **Dump PCI Data** | Dumps PCIe speed, width, and device information from servers. | **Implemented** | `lspci` validation in `net_debug.yaml`. |
| **Dump Cable Info** | Dumps Transceiver EEPROM data (Vendor, Serial, Temp). | **Implemented** | `ethtool -m` dump in `net_debug.yaml`. |
| **Dump PHY Info** | Dumps physical layer information and signal integrity stats. | **Implemented** | `nicctl` and `show interface counters` integration. |
| **Routing Fetch/Checks** | Performs correctness check of routing tables and credit-loop free routing. | **Partial** | Tables dumped via `switch_info`. Loop analysis is currently manual. |
| **Partition Checks** | Dumps and validates HCA and switch partition tables (VLANs/PKeys). | **Partial** | VLAN/VXLAN config dumped via `switch_info.yaml`. |
| **SHARP Trees/Counters** | Dumps In-Network Computing (SHARP) trees and counters. | **Not Implemented** | Proprietary to NVIDIA InfiniBand hardware. |
| **SHIELD Config** | Dumps Self-Healing (SHIELD) configuration and counters. | **Not Implemented** | Proprietary to NVIDIA InfiniBand hardware. |
| **Alias GUIDs Check** | Performs alias GUID checks (Relevant for legacy IB devices). | **N/A** | Not relevant for Ethernet/Pollara architectures. |

---

## Fabric-Wide Verification Workflow

To verify a single "Rail" (e.g., NIC #1 on all 9 nodes), follow this flow using both Host and Switch tools:

| Step | Level | Tool | Goal |
|---|---|---|---|
| **1. Physical** | Host | `ibstat` | Confirm all 72 NICs are `LinkUp`. |
| **2. Physical** | Switch | `show interface status` | Verify speeds (400G) and cable presence. |
| **3. Logical** | Switch | `show bgp summary` | Ensure fabric routing is established. |
| **4. Bandwidth** | Host | `ib_write_bw` | Run the rail-optimized script (see above). |
| **5. Congestion** | Switch | `show priority-flow-control watch` | Check for PFC storms during the bandwidth test. |
| **6. Errors** | Host | `ethtool -S` | Check for `rx_discards_phy` or symbol errors. |

> **Pro-Tip: Automated Cloud Verification**
> For 72 GPUs, manual testing is tedious. Use a simple bash loop to run `ib_write_bw` across your nodes, or use an open-source tool like NVIDIA's ClusterKit or NCCL-tests (`all_reduce_perf`) to saturate all 72 links simultaneously. This is the only way to find "hidden" congestion in your Spine/Superspine layer.

---

## 26 Comprehensive Health Checks (Mode-Aware)

The `net_debug.yaml` playbook performs **26 comprehensive checks** across 5 phases, with automatic mode detection and validation:

### ✅ Phase 1: Software Stack & Environment (5 checks)
1. Software Stack (RCCL/UCX) - Both modes
2. Ionic Driver Loaded - Both modes
3. TAWK-IPC DKMS Installed - Both modes
4. System Ulimits - Both modes
5. **NIC Profile Detection (UEC vs RDMA)** - (NEW) Both modes

### ✅ Phase 2: Host System & PCIe Health (9 checks)
6. PCIe Link (Gen4 x16) - Both modes
7. NUMA Balancing - Both modes
8. PCIe ACS - Both modes
9. CPU Governor - Both modes
10. Transparent Huge Pages - Both modes
11. PCIe Advanced (Relaxed Ordering) - Both modes
12. PCIe Advanced (MPS/MRRS) - Both modes
13. PCIe ASPM - Both modes
14. CPU SMT - Both modes

### ✅ Phase 3: RDMA & NIC Configuration (8 checks)
15. NIC Port Links - Both modes
16. NIC Port Speed - Both modes
17. Ethernet MTU - Both modes
18. RDMA Active MTU - Both modes
19. Auto-Negotiation - Both modes
20. RDMA Device State - Both modes
21. Firmware Consistency - Both modes
22. **Transceiver Temperature** - (NEW) Both modes

### ✅ Phase 4: Performance & Signal Integrity (5 checks - Mode-Aware)
23. **Port Errors/Drops/PFC** - (UPDATED) Mode-aware validation
    - PAUSE: Always warning in both modes
    - Drops: UEC=tolerated (info), RDMA=failure
24. **Bad/Truncated Frames** - (NEW) Both modes - Always error
    - Checks: RX_BAD, TX_BAD, RX_TRUNCATED, TX_TRUNCATED
25. Signal Integrity (FEC) - Both modes
26. PCIe Uncorrectable Errors - Both modes
27. ECN Activity - Both modes

### ✅ Phase 5: Resource Health (1 check)
28. Resource Health (QP/Orphans) - Both modes

## Comprehensive Health Check Matrix

This table documents all health checks performed by `net_debug.yaml`, showing mode applicability, commands, validation logic, and pass/warn/fail criteria.

| Mode | Phase | Check | Command | Logic | Pass/Warn/Fail Criteria |
|------|-------|-------|---------|-------|------------------------|
| Both | 1 | Software Stack | `strings /opt/rocm/lib/librccl.so \| grep RCCL` | Verify RCCL present | PASS: Library found<br>FAIL: Library missing |
| Both | 1 | Ionic Driver | `lsmod \| grep ionic` | Verify driver loaded | PASS: Module loaded<br>FAIL: Not loaded |
| Both | 1 | TAWK-IPC DKMS | `dkms status \| grep tawk-ipc` | Verify module installed | PASS: Installed<br>FAIL: Not installed |
| Both | 1 | System Ulimits | `ulimit -Sn/-Hn/-Sl/-Hl` | Check nofile=1048576, memlock=unlimited | PASS: All correct<br>FAIL: Any incorrect |
| Both | 1 | **NIC Profile** | `nicctl show card profile` | Detect UEC or RDMA mode | PASS: Detected<br>INFO: Mode reported |
| Both | 2 | PCIe Link | `lspci -d 1dd8: -vvv` | Verify Gen4 (16GT/s) x16 | PASS: All Gen4 x16<br>FAIL: Not Gen4 x16 |
| Both | 2 | NUMA Balancing | `cat /proc/sys/kernel/numa_balancing` | Check disabled (0) | PASS: Disabled<br>FAIL: Enabled |
| Both | 2 | PCIe ACS | `lspci -vvv -d 1dd8: \| grep ACSctl` | Check ACS disabled | PASS: No '+' flags<br>FAIL: ACS enabled |
| Both | 2 | CPU Governor | `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor` | Verify 'performance' | PASS: All performance<br>FAIL: Not performance |
| Both | 2 | THP | `cat /sys/kernel/mm/transparent_hugepage/enabled` | Check [never] | PASS: Never<br>WARN: Enabled |
| Both | 2 | PCIe RO/MPS/MRRS | `lspci -vvv -d 1dd8: \| grep -E "RlxdOrd\|MaxPayload"` | Check RO+, MPS≥256, MRRS≥512 | PASS: All optimal<br>WARN: Suboptimal |
| Both | 2 | PCIe ASPM | `lspci -vvv \| grep ASPM` | Check disabled | PASS: Disabled<br>FAIL: Enabled |
| Both | 2 | CPU SMT | `cat /sys/devices/system/cpu/smt/control` | Check off (HPC) | PASS: Off<br>WARN: On |
| Both | 3 | NIC Port Links | `nicctl show port \| grep "Link status"` | Verify UP | PASS: All UP<br>FAIL: Any DOWN |
| Both | 3 | NIC Port Speed | `nicctl show port \| grep Speed` | Verify 400G | PASS: All 400G<br>FAIL: Mismatch |
| Both | 3 | Ethernet MTU | `cat /sys/class/net/*/mtu` | Check ≥9000 | PASS: All ≥9000<br>FAIL: <9000 |
| Both | 3 | RDMA Active MTU | `ibv_devinfo \| grep active_mtu` | Check ≥4096 | PASS: All ≥4096<br>FAIL: <4096 |
| Both | 3 | Auto-Negotiation | `ethtool <iface> \| grep Auto-negotiation` | Check off | PASS: Off<br>WARN: On |
| Both | 3 | RDMA Device State | `ibstat \| grep State` | Verify Active | PASS: All Active<br>FAIL: Not Active |
| Both | 3 | Firmware Consistency | `nicctl show version firmware` | Check same version | PASS: 1 version<br>FAIL: Multiple versions |
| Both | 3 | **Transceiver Temperature** | `nicctl show port \| grep -i temperature` | Check temperature < 60°C (WARN: 60-64°C, FAIL: ≥65°C) | PASS: < 60°C<br>WARN: 60-64°C<br>FAIL: ≥ 65°C |
| **Both** | 4 | **PFC Activity (PAUSE)** | `nicctl show port statistics \| grep PAUSE` | **PAUSE always warning in both modes** | **PASS: RX=0, TX=0<br>WARN: Any PFC detected** |
| **UEC** | 4 | **Packet Drops** | `nicctl show port statistics \| grep DROP` | **Drops tolerable (lossy)** | **PASS/INFO: Drops OK<br>WARN: Excessive** |
| **RDMA** | 4 | **Packet Drops** | `nicctl show port statistics \| grep DROP` | **Zero drops required** | **PASS: Zero drops<br>FAIL: Any drops** |
| Both | 4 | **Bad/Truncated Frames** | `nicctl show port statistics \| grep -E "BAD\|TRUNCATED"` | Zero RX_BAD, TX_BAD, RX_TRUNCATED, TX_TRUNCATED | PASS: All zero<br>FAIL: Any detected |
| Both | 4 | Signal Integrity (FEC) | `nicctl show port statistics \| grep RSFEC_UNCORRECTABLE_WORD` | Zero uncorrectable FEC errors (RSFEC_CH_SYMBOL_ERR_CNT is info only) | PASS: Zero<br>FAIL: Errors detected |
| Both | 4 | PCIe Uncorrectable | `dmesg \| grep -i uncorrectable` | No PCIe errors | PASS: None<br>WARN: Errors |
| Both | 4 | ECN Activity | `nicctl show rdma queue-pair --state active` | ECN marks check | PASS: Minimal<br>WARN: Heavy (UEC: expected) |
| Both | 5 | Resource Health | `rdma res show qp -d` | Check QP count <100 | PASS: Low QP count<br>FAIL: High/orphaned |

**Mode Legend:**
- **Both**: Applies to both UEC and RDMA modes
- **UEC**: UEC mode only (uec: true) - Lossy with packet spray
- **RDMA**: RoCEv2 mode only (uec: false) - Lossless with PFC/DCQCN

**Total Checks:** 28 (21 core + 7 mode-specific/enhanced validations)

**(NEW)** indicates checks added for UEC mode support and enhanced validation.

**Every check provides:**
- Concise PASS/FAIL/WARN/INFO summary
- Detailed diagnostic information for failures
- Specific remediation steps with exact commands

---

## Future Enhancements (Missing Features)

The following features require a centralized controller or specific hardware support not currently present:

- [ ] **Routing Correctness / Credit-Loops**: Requires a global routing solver/verifier to analyze switch tables.
- [ ] **SHARP / SHIELD Trees**: Specific to propriety In-Network Computing features; not currently accessible via standard shells.
- [ ] **IB Partition Checks**: P_Key table validation is specific to InfiniBand; equivalent VLAN/VXLAN validation is not yet implemented.
- [ ] **Real-time Event Monitoring**: The current toolset is snapshot-based. A daemonized collector would be needed for real-time traps.
-e 

FILE: ./docs/SWITCH_COMPARE.md
---
# Switch Configuration Comparison Tool

## Overview

`switch_compare.py` is a comprehensive Python tool for comparing SONiC CONFIG_DB JSON files between switch clusters. It identifies configuration differences in critical areas: WRED, PFC, ARS, BGP, buffers, and interface settings.

## Features

- ✅ **Multi-format Output**: Text, Markdown, HTML, JSON
- ✅ **15+ Critical Sections**: Compares WRED, PFC, BGP, buffers, ports, QoS maps
- ✅ **Detailed Diff Analysis**: Shows value differences, additions, and removals
- ✅ **HTML Reports**: Beautiful, interactive comparison reports
- ✅ **Exit Codes**: Non-zero exit if differences found (CI/CD friendly)
- ✅ **Section Filtering**: Focus on specific configuration areas

## Installation

No installation required - uses Python 3 standard library only.

```bash
chmod +x scripts/networking/switch_compare.py
```

## Usage

### Basic Comparison (Two Config Files)

```bash
# Compare two switches from different clusters
python3 scripts/networking/switch_compare.py \
  --cluster-a results/switch_config/cluster_a/Rail1-L1/config_db.latest.json \
  --cluster-b results/switch_config/cluster_b/Rail1-L1/config_db.latest.json
```

### Generate HTML Report

```bash
# Create beautiful HTML report for viewing in browser
python3 scripts/networking/switch_compare.py \
  -a results/switch_config/Rail1-L1/config_db.latest.json \
  -b results/switch_config/Rail1-L2/config_db.latest.json \
  --format html \
  --output comparison_report.html

# View report
firefox comparison_report.html
```

### Compare Specific Sections Only

```bash
# Focus on UEC/RoCE critical settings
python3 scripts/networking/switch_compare.py \
  -a cluster_a/Rail1-L1/config_db.latest.json \
  -b cluster_b/Rail1-L1/config_db.latest.json \
  --sections WRED_PROFILE,PFC_WD_TABLE,BUFFER_QUEUE,PORT \
  --format markdown \
  --output wred_pfc_comparison.md
```

### List Available Sections

```bash
# See all CONFIG_DB sections in both files
python3 scripts/networking/switch_compare.py \
  -a config_a.json \
  -b config_b.json \
  --list-sections
```

## Output Formats

### 1. Text (Default)
```
Configuration Comparison Summary
==================================================
Cluster A: config_db.latest.json
Cluster B: config_db.latest.json

Sections Compared:  15
Identical Sections: 12
Different Sections: 3
Total Differences:  8
```

### 2. Markdown
Perfect for GitHub/GitLab, includes tables and code blocks:
```markdown
# Switch Configuration Comparison Report

## Summary
| Metric | Count |
|--------|-------|
| Sections Compared | 15 |
| Different Sections | 3 |
```

### 3. HTML
Beautiful interactive report with color coding and badges.

### 4. JSON
Machine-readable output for automation:
```json
{
  "summary": {
    "sections_compared": 15,
    "total_differences": 8
  },
  "differences": { ... }
}
```

## Critical Sections Compared

The tool automatically compares these critical CONFIG_DB sections:

### QoS & Performance
- **WRED_PROFILE**: Drop thresholds, ECN settings (UEC vs RoCE)
- **PFC_WD_TABLE**: Watchdog timers, action (RoCE specific)
- **BUFFER_QUEUE**: Queue profiles and priorities
- **BUFFER_PG**: Priority group configurations
- **BUFFER_PROFILE**: Buffer pool sizes
- **SCHEDULER**: Queue scheduling algorithms
- **QOS_MAP**: DSCP/TC/PG mappings
- **TC_TO_PRIORITY_GROUP_MAP**: Traffic class mappings
- **DSCP_TO_TC_MAP**: DSCP markings

### Networking
- **BGP_NEIGHBOR**: BGP peer configurations and ASNs
- **DEVICE_NEIGHBOR**: LLDP neighbor information
- **PORT**: Interface speeds, MTU, FEC modes
- **PORTCHANNEL**: LAG configurations
- **VLAN**: VLAN definitions

### Security & ACLs
- **ACL_TABLE**: Access control list tables
- **ACL_RULE**: ACL rule definitions

## Workflow Examples

### 1. Compare Clusters Before Migration

```bash
# Export configs from both clusters
ansible-playbook switch_config.yaml -i prod_inventory
ansible-playbook switch_config.yaml -i staging_inventory

# Compare reference configs to current configs
for switch in Rail1-L1 Rail1-L2 Rail1-S1 Rail1-S2 SSP1 SSP2; do
  python3 scripts/networking/switch_compare.py \
    -a results/switch_config/reference/$switch/config_db.latest.json \
    -b results/switch_config/$switch/config_db.latest.json \
    --format html \
    --output diffs/$switch-comparison.html
done
```

### 2. Validate UEC vs RoCE Settings

```bash
# Compare UEC cluster to RoCE cluster
python3 scripts/networking/switch_compare.py \
  -a results/switch_config/uec_cluster/Rail1-L1/config_db.latest.json \
  -b results/switch_config/roce_cluster/Rail1-L1/config_db.latest.json \
  --sections WRED_PROFILE,PFC_WD_TABLE,BUFFER_QUEUE \
  --format markdown > uec_vs_roce.md
```

Expected differences:
- WRED: Lower min/max thresholds for UEC (64/256 vs 256/1024)
- PFC_WD_TABLE: Should be empty/disabled for UEC
- BUFFER_QUEUE: Different profiles for UEC vs RoCE

### 3. CI/CD Integration

```bash
#!/bin/bash
# validate_config_drift.sh

set -e

# Export current config
ansible-playbook switch_config.yaml --limit Rail1-L1

# Compare to baseline
python3 scripts/networking/switch_compare.py \
  -a baseline/Rail1-L1/config_db.baseline.json \
  -b results/switch_config/Rail1-L1/config_db.latest.json \
  --format json > drift_report.json

# Exit with error if differences found
if [ $? -ne 0 ]; then
  echo "❌ Configuration drift detected!"
  python3 scripts/networking/switch_compare.py \
    -a baseline/Rail1-L1/config_db.baseline.json \
    -b results/switch_config/Rail1-L1/config_db.latest.json \
    --format text
  exit 1
fi

echo "✅ Configuration matches baseline"
```

### 4. Audit Trail for Changes

```bash
# Compare before and after a config change
ansible-playbook switch_config.yaml --limit Rail1-L1  # Before
# ... make config changes ...
ansible-playbook switch_config.yaml --limit Rail1-L1  # After

# Find the two timestamped configs
python3 scripts/networking/switch_compare.py \
  -a results/switch_config/Rail1-L1/config_db.20251229_120000.json \
  -b results/switch_config/Rail1-L1/config_db.20251229_140000.json \
  --format html \
  --output audit/change_$(date +%Y%m%d).html
```

## Interpreting Results

### Identical Sections
```
Sections Compared:  15
Identical Sections: 12
```
✅ **Good**: 12 sections match exactly - configurations are aligned

### Value Differences
```
### WRED_PROFILE ###

  Value Differences (2 items):

    AZURE_LOSSLESS:
      Cluster A: {'green_min_threshold': '256000', 'green_max_threshold': '1024000', ...}
      Cluster B: {'green_min_threshold': '64000', 'green_max_threshold': '256000', ...}
```
⚠️ **Critical**: WRED thresholds differ - UEC vs RoCE mode mismatch

### Only in One Cluster
```
  Only in Cluster A (3 items):
    - PFC_WD_TABLE|Ethernet256
    - PFC_WD_TABLE|Ethernet260
```
⚠️ **Config Drift**: Cluster A has PFC watchdog configured, Cluster B doesn't

## Exit Codes

- **0**: No differences found (configs identical)
- **1**: Differences detected

Perfect for CI/CD pipelines to detect configuration drift.

## Common Use Cases

### ✅ Pre-Production Validation
Ensure staging matches production before promoting changes

### ✅ UEC vs RoCE Verification
Confirm UEC clusters have correct lossy settings

### ✅ Multi-Cluster Consistency
Verify all leaf/spine switches have consistent QoS policies

### ✅ Configuration Auditing
Track what changed after maintenance windows

### ✅ Troubleshooting Performance
Identify misconfigurations causing packet drops

## Advanced Examples

### Compare All Switches in Two Clusters

```bash
#!/bin/bash
# compare_all_switches.sh

CLUSTER_A="results/switch_config/cluster_a"
CLUSTER_B="results/switch_config/cluster_b"
OUTPUT_DIR="cluster_comparison_$(date +%Y%m%d)"

mkdir -p $OUTPUT_DIR

for switch_dir in $CLUSTER_A/*/; do
  switch=$(basename $switch_dir)

  if [ -f "$CLUSTER_B/$switch/config_db.latest.json" ]; then
    echo "Comparing $switch..."
    python3 scripts/networking/switch_compare.py \
      -a "$CLUSTER_A/$switch/config_db.latest.json" \
      -b "$CLUSTER_B/$switch/config_db.latest.json" \
      --format html \
      --output "$OUTPUT_DIR/${switch}-comparison.html"
  else
    echo "⚠️  $switch not found in Cluster B"
  fi
done

echo "Reports generated in $OUTPUT_DIR/"
```

### Generate Summary Dashboard

```bash
# Create index of all comparisons
cat > cluster_comparison_$(date +%Y%m%d)/index.html << 'EOF'
<html>
<head><title>Cluster Comparison Dashboard</title></head>
<body>
<h1>Switch Cluster Comparison</h1>
<ul>
EOF

for report in cluster_comparison_*/Rail*.html SSP*.html; do
  switch=$(basename $report .html | cut -d'-' -f1)
  echo "<li><a href='$(basename $report)'>$switch Comparison</a></li>" >> cluster_comparison_$(date +%Y%m%d)/index.html
done

echo "</ul></body></html>" >> cluster_comparison_$(date +%Y%m%d)/index.html
```

## Troubleshooting

### Error: Config file not found
```
ERROR: Config file not found: results/switch_config/Rail1-L1/config_db.latest.json
```
**Solution**: Run `ansible-playbook switch_config.yaml` first to export configs

### Error: Invalid JSON
```
ERROR: Invalid JSON in config.json: Expecting ',' delimiter: line 123
```
**Solution**: CONFIG_DB may be corrupted - re-export with `config save -y`

### Empty Differences
If sections show as identical but you expect differences:
1. Check you're comparing the right files (`--list-sections`)
2. Verify timestamps match your expected config state
3. Use `--sections` to focus on specific areas

## Performance

- **Single comparison**: <1 second
- **10-switch cluster**: ~5 seconds
- **HTML generation**: Adds ~0.5s per report
- **Memory**: ~50MB for typical CONFIG_DB files

## See Also

- **switch_debug.yaml**: Health validation (48 checks)
- **switch_config.yaml**: Configuration backup/restore
- **SWITCH_DEBUG.md**: Switch diagnostics documentation

---

**Created**: 2025-12-29
**Version**: 1.0
**Compatibility**: SONiC CONFIG_DB (all versions)
-e 

FILE: ./docs/SWITCH_CONFIG.md
---
# SONiC Switch Configuration Management

Complete guide for managing SONiC switch configurations on Tomahawk 5 platforms using Ansible automation.

---

## Table of Contents

- [Overview](#overview)
- [Configuration Concepts](#configuration-concepts)
- [Manual SONiC Configuration Commands](#manual-sonic-configuration-commands)
- [Manual Backup & Restore Operations](#manual-backup--restore-operations)
- [Quick Start (Automation)](#quick-start-automation)
- [Playbook Design](#playbook-design)
- [Usage Guide](#usage-guide)
- [Common Workflows](#common-workflows)
- [Fast Configuration Cloning (JSON Import)](#fast-configuration-cloning-json-import)
- [Performance Optimization & Traffic Tuning](#performance-optimization--traffic-tuning)
  - [Advanced RoCEv2 Optimization (Lossless Fabric)](#advanced-rocev2-optimization-lossless-fabric)
  - [UEC LossySpray Optimization (Packet-Based)](#uec-lossyspray-optimization-packet-based)
  - [Optimization Validation Suite](#optimization-validation-suite)
  - [Enhanced Role Matrix](#enhanced-role-matrix)
- [Verification](#verification)
- [File Locations](#file-locations)
- [Best Practices](#best-practices)
- [Troubleshooting](#troubleshooting)
- [References](#references)

---

## Overview

SONiC stores its **running configuration** in Redis ConfigDB and the **startup configuration** in `/etc/sonic/config_db.json`. This guide covers both manual configuration methods and automated management using Ansible.

### Key Features of the Automation Suite

- ✅ **Automated backups** with timestamps
- ✅ **Automatic pre-load backup** - saves current config before any load operation
- ✅ **Safe by design** - export is default, load requires explicit tag
- ✅ **Two restore modes** - merge (safe) and replace (full reload)
- ✅ **Pre/post verification** - captures system state before and after loads
- ✅ **Version control ready** - JSON configs perfect for Git
- ✅ **Fleet-wide operations** - manage all switches or target specific hosts

---

## Configuration Concepts

### Configuration Modes

#### Merge Mode (Safe - Default)

**Command:** `config load -y <file>`

**Behavior:**
- ✅ Adds new configuration entries
- ✅ Modifies existing entries if they differ
- ✅ **Does NOT remove** existing configuration
- ✅ Safe for incremental changes
- ✅ Won't disrupt running services unless modified

**Use Cases:**
- Adding new interfaces, VLANs, or routes
- Modifying specific configuration sections
- Applying incremental changes
- Day-to-day configuration updates

**Risk Level:** 🟢 Low

#### Replace Mode (Caution)

**Command:** `config reload -y <file>`

**Behavior:**
- ⚠️ **Clears entire ConfigDB**
- ⚠️ Loads only what is in the JSON file
- ⚠️ **Can flap interfaces and protocols**
- ⚠️ Services restart/reload
- ⚠️ Complete configuration replacement

**Use Cases:**
- Disaster recovery
- Factory reset to known-good config
- Major configuration changes
- Reverting to golden config
- **Maintenance windows only**

**Risk Level:** 🔴 High

**⚠️ WARNING:** Replace mode can cause interface flapping, BGP session resets, and temporary loss of connectivity. **Always use replace mode during scheduled maintenance windows!**

---

## Manual SONiC Configuration Commands

> **Note:** Always validate these commands in a lab environment before executing on production switches.

This section breaks down the configuration into logical steps, explaining **why** each command is used. This is useful for understanding the underlying CLI commands that the automation abstracts away.

### 1. System Configuration
**Goal:** Define the identity of the switch and its management connectivity.

```bash
# Set switch hostname
# Why: Essential for identifying the device in logs and LLDP topology.
config system hostname Rail1-S1

# Set the Management IP (Optional)
# Why: If not using DHCP, static IP ensures reliable management access.
# config interface ip add eth0 <mgmt-ip>/<mask-len> <gateway>
```

### 2. Port Configuration
**Goal:** Configure the high-speed data plane interfaces.
**Context:** This configuration assumes 400G interfaces which require specific FEC settings.

```bash
# Configure standard data port (Ethernet0)

# 1. Set Speed
# Why: Defines the link bandwidth. 400000 = 400 Gbps.
config interface speed Ethernet0 400000

# 2. Set FEC (Forward Error Correction)
# Why: 400G links usually require Reed-Solomon (RS) FEC to maintain signal integrity.
# 'rs' = RS-FEC (544,514)
config interface fec Ethernet0 rs

# 3. Set MTU (Maximum Transmission Unit)
# Why: Set to 9100 (Jumbo Frames) to support RoCEv2 and storage traffic without fragmentation.
config interface mtu Ethernet0 9100

# 4. Enable Interface
# Why: Interfaces are often admin down by default.
config interface startup Ethernet0
```

### 3. Interface & L3 Configuration
**Goal:** Configure IP routing capabilities on the interfaces.
**Context:** We use **BGP Unnumbered**, which relies on IPv6 Link-Local addresses instead of assigning static IPv4 addresses to every link.

```bash
# Enable IPv6 Link-Local
# Why: BGP Unnumbered uses the automatic IPv6 link-local address (fe80::...)
# to establish peering, avoiding complex IP address management (IPAM).
config interface ipv6 enable link-local Ethernet0
```

### 4. BGP Configuration
**Goal:** Establish dynamic routing to exchange reachability information.
**Context:** Switch acts as a BGP speaker (ASN 65001) properly peering with neighbors.

```bash
# 1. Configure Global BGP ASN
# Why: Defines the Autonomous System Number. 65001 is a private ASN provided in the design.
config bgp add 65001

# 2. Define the Peer Group 'leaf'
# Why: Groups common settings (remote-as, capabilities) to apply to multiple neighbors efficiently.
vtysh -c "configure terminal
 router bgp 65001
  neighbor leaf peer-group
  neighbor leaf remote-as external
  neighbor leaf capability extended-nexthop
 exit"

# 3. Add Interface-based Neighbors (BGP Unnumbered)
# Why: Binds the BGP session to the interface hardware. The switch will automatically
# discover the neighbor on 'Ethernet0' using IPv6 RA/Link-Local.
vtysh -c "configure terminal
 router bgp 65001
  neighbor Ethernet0 interface peer-group leaf
 exit"
```

### 5. Buffer Configuration (RoCE/Lossless)
**Goal:** Configure traffic classes to prevent packet loss for RDMA.
**Context:** RoCEv2 requires a "lossless" network class which pauses traffic (PFC) instead of dropping it during congestion.

```bash
# Create Buffer Pools (Ingress/Egress)
# Why: Reserves switch memory for packet buffering.
# 'lossless' pools are critical for absorbing bursts without drops.
# config buffer pool add ingress_lossless_pool --type ingress --mode dynamic
```
*Note: Buffer commands are highly hardware-specific and complex. Using the `config_db.json` import method is recommended for this section.*

### 6. Step-by-Step Troubleshooting (Manual Config)
If a step fails, verify the following:

| Step | Common Failure | Debug Command |
|------|----------------|---------------|
| **Port** | Link stays down | `show interfaces transceiver presence` (Check optics) <br> `show interface status` (Check speed/fec match) |
| **BGP** | Neighbor Idle | `show ip bgp summary` (Check state) <br> `ping6 <neighbor-link-local-ip>%Ethernet0` (Verify L3 connectivity) |
| **RoCE** | PFC Drops | `show interface counters errors` (Check for overflows/drops) |

---

## Manual Backup & Restore Operations

If you need to perform operations directly on a switch via SSH, bypassing the automation.

### Manual Export

```bash
ssh admin@<switch-ip>

# Save running config to startup
sudo config save -y

# Copy to backup location
sudo cp /etc/sonic/config_db.json /home/admin/my-backup.json

# Copy off-switch (from your workstation)
scp admin@<switch-ip>:/home/admin/my-backup.json .
```

### Manual Load (Merge)

```bash
# Copy config to switch if needed (from your workstation)
scp my-backup.json admin@<switch-ip>:/home/admin/

# SSH to switch
ssh admin@<switch-ip>

# Merge into running config (safe)
sudo config load -y /home/admin/my-backup.json
```

### Manual Load (Replace)

```bash
# Copy config to switch if needed (from your workstation)
scp my-backup.json admin@<switch-ip>:/home/admin/

# SSH to switch
ssh admin@<switch-ip>

# Replace running config entirely (CAUTION)
sudo config reload -y /home/admin/my-backup.json
```

---

## Quick Start (Automation)

This section covers how to use the `switch_config.yaml` Ansible playbook for scalable management.

### Export (Backup) Configurations - DEFAULT

```bash
# Export all switches (runs by default, no tags needed)
ansible-playbook switch_config.yaml

# Export specific switch
ansible-playbook switch_config.yaml --limit Rail1-L1

# Export multiple switches
ansible-playbook switch_config.yaml --limit 'Rail1-*'
```

**Output:**
- JSON Backup: `./results/switch_config/<hostname>/config_db.<timestamp>.json`
- **Reproduction Script:** `./results/switch_config/<hostname>/switch_config.sh` (Shell script to apply config via CLI)

### Load (Restore) Configurations - Requires `--tags load`

```bash
# Load latest config (safe merge mode)
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1

# Load latest config (full replace - CAUTION)
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 -e config_action=replace

# Load specific timestamped config
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_file=config_db.20251226_101500.json
```

**Output:** `./results/switch_config_loads/<hostname>/load_verification.<timestamp>.txt`

---

## Playbook Design

### Consolidated Approach

The `switch_config.yaml` playbook combines both export and load functionality in a single file:

| Operation | Tags Required | Behavior | Safety |
|-----------|---------------|----------|--------|
| **Export** | None (default) | Backup ConfigDB to JSON | ✅ Always safe |
| **Load** | `--tags load` | Restore from JSON backup | ⚠️ Requires explicit tag |

### Design Rationale

**Why export as default?**
- Backups are safe to run anytime
- Encourages frequent backups
- No risk of accidentally changing switch config
- Simpler command for most common operation

**Why load requires explicit tag?**
- Prevents accidental configuration changes
- Makes intention explicit
- Safer by design

### Tags

| Tag | Behavior | Description |
|-----|----------|-------------|
| (none) | **Export (default)** | Exports running ConfigDB to timestamped JSON backups |
| `load` | **Load/Restore** | Loads configuration from backup files |

### Variables (for load operations)

| Variable | Default | Options | Description |
|----------|---------|---------|-------------|
| `config_action` | `merge` | `merge`, `replace` | Load mode: merge (safe) or replace (full reload) |
| `config_file` | `config_db.latest.json` | Any exported config | Specific config to load |

---

## Usage Guide

### Export Operations

#### Export All Switches
```bash
ansible-playbook switch_config.yaml
```

#### Export Specific Switch
```bash
ansible-playbook switch_config.yaml --limit Rail1-L1
```

#### What Export Does
1. Saves current running ConfigDB to `/etc/sonic/config_db.json` on switch
2. Creates timestamped backup copy in `/home/admin/config_backups/`
3. Fetches backup to control node: `./results/switch_config/<hostname>/config_db.<timestamp>.json`
4. Creates symlink to latest config: `./results/switch_config/<hostname>/config_db.latest.json`
5. Generates metadata file with restore instructions

### Load Operations

#### Load Latest Config (Merge - Safe)
```bash
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1
```

#### What Load Does

**🔒 AUTOMATIC PRE-LOAD BACKUP (Both Modes)**

Before any load operation (merge or replace), the playbook automatically:
1. Saves current running config to `/etc/sonic/config_db.json`
2. Creates timestamped safety backup: `config_db.pre_load_backup.<timestamp>.json`
3. Fetches it to control node for rollback if needed
4. **This happens automatically - no extra steps required!**

##### Merge Mode (`config_action=merge`)
1. **Creates automatic pre-load backup** (safety net)
2. Uploads config file to switch
3. Runs `config load -y <file>` - adds/modifies entries
4. Captures pre/post state for verification
5. Generates verification report

##### Replace Mode (`config_action=replace`)
1. **Creates automatic pre-load backup** (safety net)
2. Uploads config file to switch
3. Shows warning and 5-second pause
4. Runs `config reload -y <file>` - clears ConfigDB and loads only specified config
5. Waits for system stabilization (10 seconds)
6. Captures pre/post state for verification
7. Generates verification report with rollback instructions

#### Load Verification Report
Generated at: `./results/switch_config_loads/<hostname>/load_verification.<timestamp>.txt`

---

## Common Workflows

### Daily Backup
Schedule daily configuration exports:
```bash
# Cron entry example: Daily at 2 AM
0 2 * * * cd /path/to/scaleout-utils && ansible-playbook switch_config.yaml
```

### Pre-Change Backup
Before making configuration changes:
```bash
# 1. Export current config as backup
ansible-playbook switch_config.yaml --limit Rail1-L1

# 2. Make your changes manually or via other playbooks
# ...

# 3. If needed, rollback to previous config
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_file=config_db.20251226_101500.json \
  -e config_action=replace
```

### Disaster Recovery
Restore switch to last known-good configuration:
```bash
# 1. Check available backups
ls -lt ./results/switch_config/Rail1-L1/

# 2. Restore specific backup (replace mode)
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1 \
  -e config_file=config_db.20251226_101500.json \
  -e config_action=replace
```

### Golden Configuration Deployment
Deploy standardized configuration to new switches:
```bash
# 1. Export golden config from reference switch
ansible-playbook switch_config.yaml --limit Rail1-L1

# 2. Copy golden config to target switch directory
cp ./results/switch_config/Rail1-L1/config_db.latest.json \
   ./results/switch_config/Rail2-L1/config_db.golden.json

# 3. Deploy to target switch
ansible-playbook switch_config.yaml --tags load --limit Rail2-L1 \
  -e config_file=config_db.golden.json \
  -e config_action=replace
```

### Configuration Version Control
Integrate with Git for version control:
```bash
# 1. Export all switch configs
ansible-playbook switch_config.yaml

# 2. Add to version control
cd results/switch_config
git add .
git commit -m "Switch config backup $(date +%Y-%m-%d)"
git push

# 3. Later, restore from Git history
git checkout <commit-hash> -- Rail1-L1/config_db.latest.json
ansible-playbook switch_config.yaml --tags load --limit Rail1-L1
```

---

## Script-Based Configuration Reproduction

For scenarios where you need to apply configurations manually (e.g., initial provisioning without Ansible, or for auditing purposes), you can generate a standalone shell script that reproduces the configuration using standard SONiC CLI commands.

### Generating the Scripts

A helper script is provided to convert the exported JSON configurations into executable shell scripts:

```bash
python3 scripts/networking/switch_config.py --spec switch_config_spec.yaml
```

This will create `config_db.json` and `switch_config.sh` files in each switch's output directory.

### Usage

1.  **Transfer** the script to the switch:
    ```bash
    scp results/switch_config/Rail1-L1/switch_config.sh admin@<switch-ip>:~
    ```
2.  **Execute** on the switch:
    ```bash
    ssh admin@<switch-ip>
    chmod +x switch_config.sh
    ./switch_config.sh
    ```

### Script Contents

The generated script uses **optimized Bash loops** to maximize compactness and readability. It covers:
*   **Port Configuration**: Groups ports by speed/MTU/FEC profiles.
*   **IP Addresses**: Uses arrays for efficient interface IP assignment.
*   **BGP**: Generates `vtysh` commands via a temporary file for fast execution.
*   **Load Balancing**: Automatically sets `hashing-mode packet` (Quality/Spraying) if Adaptive Routing is detected.

#### Example Output (`switch_config.sh`)

```bash
# Hostname
sudo config hostname Rail1-L1

# Port Configuration (Optimized with Loops)
PORT_GROUP_1=(Ethernet0 Ethernet4 Ethernet8 ...)
for port in "${PORT_GROUP_1[@]}"; do
    sudo config interface startup $port
    sudo config interface speed $port 400000
    # ...
done

# Interface IP Configuration (Loop optimized)
IP_CONFIGS=(
    "Ethernet0|172.33.1.1/31"
    "Ethernet4|172.33.1.3/31"
)
for entry in "${IP_CONFIGS[@]}"; do
    intf=${entry%|*}
    ip=${entry#*|}
    sudo config interface ip add $intf $ip
done

# BGP Configuration (vtysh via temp file)
BGP_CFG=/tmp/bgp_config.cmd
cat <<EOF > $BGP_CFG
configure terminal
router bgp 65001
EOF
# Loop neighbors by peer-group
for nbr in "${BGP_NEIGHBORS_SPINE[@]}"; do
   echo " neighbor interface $nbr" >> $BGP_CFG
   echo "  peer-group spine" >> $BGP_CFG
done
sudo vtysh -f $BGP_CFG

# Load Balance / ARS Configuration
# Automatically enables Packet Spraying for optimal performance
sudo config loadbalance hashing-mode packet
```

This ensures complete visibility into exactly *what* commands are defining the switch state, bridging the gap between obscured JSON databases and human-readable CLI operations.

---

## Fast Configuration Cloning (JSON Import)

This workflow allows you to quickly clone a "Golden Configuration" from one switch to another using JSON files.

### 1. Export Golden Config
First, grab the configuration from your source switch (e.g., `Rail1-S1`).
```bash
ansible-playbook switch_config.yaml --limit Rail1-S1
# Result: ./results/switch_config/Rail1-S1/config_db.latest.json
```

### 2. Prepare for Target Switch
Copy the file to the target switch's directory (e.g., `Rail2-S1`).
```bash
# Create directory if missing
mkdir -p ./results/switch_config/Rail2-S1/

# Copy and rename
cp ./results/switch_config/Rail1-S1/config_db.latest.json \
   ./results/switch_config/Rail2-S1/config_db.cloned.json
```

### 3. Modify Unique Identifiers (Important!)
You **must** edit the JSON file to change unique values before loading. Open `config_db.cloned.json` and change:
*   `DEVICE_METADATA`: `hostname`, `mac` (if present, safe to remove `mac` to let HW detect it)
*   `INTERFACE`: IP addresses
*   `BGP_NEIGHBOR`: Neighbor IPs

### 4. Load to Target Switch
Use the playbook to push the new config.
```bash
ansible-playbook switch_config.yaml --tags load --limit Rail2-S1 \
  -e config_file=config_db.cloned.json \
  -e config_action=replace
```
*Tip: Use `replace` mode for a clean clone. The playbook will automatically backup the previous state for safety.*

---

## Performance Optimization & Traffic Tuning

There are two distinct profiles for high-performance networks: **RoCEv2** (Lossless) and **UEC** (Lossy/Sprayed). Choose the one matching your architecture.

### Advanced RoCEv2 Optimization (Lossless Fabric)

**Tomahawk 5 Specific Tuning**

This profile guarantees zero packet loss for traditional RoCEv2 workloads using precise buffer sizing.

#### Buffer Profiles with Exact Sizing
```bash
config buffer profile add roce_lossless \
  --pool egress_lossless_pool \
  --size 1383500 \
  --xoff 66272
```
**Why these values**:
*   **1.38MB static headroom**: Calculated to absorb 400G microbursts without dropping packets.
*   **XOFF 66KB**: Triggers PFC early enough to account for round-trip time and processing latency [Ref: file:18].

#### ECN Aggressive Marking
```bash
config qosmap pfc priority 3 ecn 3
config buffer ecn --green-threshold-kb 20 --yellow-threshold-kb 200
```
**Tuning Strategy**:
*   **Green=20KB**: Start marking immediately to signal minor congestion.
*   **Yellow=200KB**: Stronger signaling before PFC is triggered.

#### PFC Watchdog (Critical)
```bash
config pfc watchdog Ethernet0 3 30 # 30s timeout, pri 3
```
**Purpose**: Prevents "deadlock storms" where a stuck NIC pauses the entire fabric.
**Verification**:
```bash
show pfcdynamiccounters # PFC frames <100/sec healthy
show queuing qoccupancy # No spills on lossless pool
```

---

### UEC LossySpray Optimization (Packet-Based)

**Tomahawk 5 DLB Tuning**

This profile optimizes for Ultra Ethernet Transport (UEC), prioritizing link utilization over zero-loss.

#### Disable PFC Completely
```bash
config interface pfc Ethernet0 off  # No pauses
config pfc watchdog Ethernet0 off
```

#### Enable Packet Spraying (DLB)
```bash
config loadbalance hashing-mode packet  # Per-packet ECMP
config dynamicloadbalance enable        # DLB groups
```
**Impact**: Utilization typically jumps **3x** compared to flow-hashing. Receiving NICs must handle out-of-order packets.

#### Dynamic Buffers (No Headroom)
```bash
config buffer pool add ingress_lossy --type ingress --mode dynamic_shared
config buffer profile add uec_lossy --pool ingress_lossy --size 0
```

**Verification**:
```bash
show loadbalance hash  # Packet mode active
show queuing drops     # <0.01% drops healthy for UEC
```

---

### Optimization Validation Suite

#### One-liner Health Check
```bash
sonic-cli "show pfcdynamiccounters; show queuing qoccupancy; show loadbalance hash; show interface errors"
```

#### Expected Metrics Matrix

| Metric | RoCEv2 (Lossless) | UEC (LossySpray) |
| :--- | :--- | :--- |
| **PFC TX** | < 100/sec | 0 (Disabled) |
| **Buffer Usage** | < 5% XOFF | N/A |
| **ECN Marking** | Low (<1%) | > 10% (Path selection) |
| **Drops** | **0** (Critical) | < 9216 pkts/sec |
| **Load Bal** | Static Hash | Dynamic Spray |

---

### Enhanced Role Matrix

Use this table to align settings across your topology.

| Feature → Role ↓ | Leaf (RoCE/UEC) | Spine (RoCE) | Spine (UEC) | Superspine |
| :--- | :--- | :--- | :--- | :--- |
| **PFC** | Pri3 ON (RoCE) / OFF (UEC) | Pri3 ON | OFF | OFF |
| **ECN Threshold** | 20KB / 200KB | 50KB / 500KB | N/A | N/A |
| **Buffer Headroom** | 1.38MB static | 512KB static | Dynamic | Dynamic |
| **Load Balance** | Flow ECMP (RoCE) / Packet DLB (UEC) | Flow ECMP | Packet DLB | Packet DLB |
| **MTU** | 9100 | 9216 | 9216 | 9216 |
| **PFC Watchdog** | 30s (RoCE only) | 60s | OFF | OFF |

---

## Verification

### Automated Verification

The playbook automatically generates a verification report with pre/post snapshots at:
```
./results/switch_config_loads/<hostname>/load_verification.<timestamp>.txt
```

### Manual Post-Load Verification

After loading a configuration (especially in replace mode), verify:

#### 1. Interface Status
```bash
ssh admin@<switch-ip>
show interface status
show interface counters errors
```

#### 2. BGP Status
```bash
vtysh -c 'show ip bgp summary'
vtysh -c 'show ip bgp neighbors'
```

#### 3. Routes
```bash
show ip route
ip route show
```

#### 4. LLDP Topology
```bash
show lldp neighbors
show lldp table
```

#### 5. Check for Errors
```bash
dmesg | tail -50
show logging | tail -50
```

---

## File Locations

### On Control Node (Ansible Controller)

| Location | Description |
|----------|-------------|
| `./results/switch_config/<hostname>/` | Exported configuration backups |
| `./results/switch_config/<hostname>/config_db.latest.json` | Symlink to most recent backup |
| `./results/switch_config/<hostname>/config_db.pre_load_backup.<timestamp>.json` | **Automatic pre-load safety backup** |
| `./results/switch_config_loads/<hostname>/` | Load verification reports |

### On Switch

| Location | Description |
|----------|-------------|
| `/etc/sonic/config_db.json` | Running configuration (in Redis ConfigDB) |
| `/home/admin/config_backups/` | Export backup staging area (includes pre-load backups) |
| `/home/admin/config_restore/` | Restore file staging area |

---

## Best Practices

1. **Always export before major changes**
   - Create a backup before making significant configuration modifications
   - Use: `ansible-playbook switch_config.yaml --limit <switch>`

2. **Use merge mode by default**
   - Safer and doesn't disrupt services
   - Reserve replace mode for disaster recovery

3. **Schedule regular backups**
   - Daily automated exports for disaster recovery
   - Use cron: `0 2 * * * cd /path/to/scaleout-utils && ansible-playbook switch_config.yaml`

4. **Version control your configs**
   - Store exported configs in Git for change tracking
   - Commit after each export: `git add . && git commit -m "Config backup $(date)"`

5. **Test in dev first**
   - Try config load operations on non-production switches first
   - Validate changes before production deployment

6. **Use replace mode sparingly**
   - Reserve for maintenance windows and disaster recovery
   - Always notify team before using replace mode

7. **Verify after load**
   - Always check interface status, BGP, and connectivity
   - Review the auto-generated verification report

8. **Document golden configs**
   - Maintain well-documented reference configurations
   - Label and version your golden configs

9. **Label backups descriptively**
   - Timestamps are automatic, but add context in Git commits
   - Example: `git commit -m "Pre-upgrade backup - v3.2.0 to v3.3.0"`

10. **Export frequently**
    - No penalty for frequent backups
    - Simple command: `ansible-playbook switch_config.yaml`

---

## Troubleshooting

### Common Performance Issues (Log Analysis)

Use `switch_debug.yaml` to generate the summary log. Match the warnings below to solutions.

| Error / Warning (Log) | Probable Cause | Solution |
| :--- | :--- | :--- |
| **PFC Watchdog Drops** | Congestion Spreading (RoCE) | 1. Verify PFC is **ENABLED** on Priority 3/4.<br>2. Check for "parking lot" victims (slow receivers).<br>3. Tune ECN thresholds lower (e.g., 20KB/200KB). |
| **UEC Queue Health (High Drops)** | Transport Retransmits (UEC) | 1. **Normal behavior** for Lossy networks (if app performance is OK).<br>2. If performance is low, check **Packet Spraying** (DLB) configuration.<br>3. Verify NICs are handling out-of-order packets correctly. |
| **Buffer ... "sizing mismatch"** | Wrong Buffer Profile | 1. **Critical**: Ensure `ingress_lossless_pool` (RoCE) or `ingress_lossy_pool` (UEC) matches your workload.<br>2. RoCE needs **Headroom** defined; UEC does not. |
| **DLB Spray Health: "No DLB groups"** | Load Balancing Failure | 1. Enable DLB (Dynamic Load Balancing) for UEC.<br>2. Verify ECMP is set to packet-based, not flow-based hashing. |
| **Link Flapping / CRC Errors** | Physical Layer Issue | 1. Clean/Replace fiber cables.<br>2. Check for "Firecode" FEC (switch to **RS-FEC**).<br>3. Check Transceiver power levels (`show interfaces transceiver eeprom`). |

### General Troubleshooting Steps

### Config file not found
**Error:** `Configuration file not found ...`
**Solution:** Run export first: `ansible-playbook switch_config.yaml --limit <hostname>`

### Replace mode stuck/slow
**Issue:** `config reload` takes > 5 mins.
**Solution:** Common with large ACL/Route tables. Increase ansible `async` timeout or run manually via `screen`/`tmux`.

### Interfaces still down after reload
**Issue:** PHY link down.
**Solution:**
1. Check `show interface status` for "Admin Down".
2. Verify `config interface startup <intf>`.
3. Check compatible FEC settings (RS vs Firecode).

### BGP neighbors not establishing
**Issue:** State = Active/Connect (not Established).
**Solution:**
1. Check connectivity: `ping6 <neighbor-link-local-ip>%<interface>`.
2. Verify ASN match: `show ip bgp summary`.
3. Check mismatched capabilities (Extended Next Hop).

---

## References

### SONiC Documentation

- [Cisco SONiC Configuration Management](https://developer.cisco.com/docs/sonic/configuration-management/)
- [SONiC Configuration Wiki](https://github.com/sonic-net/SONiC/wiki/Configuration)
- [Enterprise SONiC Backup/Restore](https://support.edge-core.com/hc/en-us/articles/360035050754--Enterprise-SONiC-Backup-Restore-configure)
- [SONiC ConfigDB Guide](https://hardwarenation.com/wp-content/uploads/2024/04/Guide-for-Config_DB-in-SONiC-April-16.pdf)

### SONiC Commands

- `config save` - Save running config to `/etc/sonic/config_db.json`
- `config load <file>` - Merge config from file into running config
- `config reload <file>` - Replace entire running config with file
- `show runningconfiguration all` - Display current running configuration
-e 

FILE: ./docs/TEST.md
---
# Scaleout Utils: Test & Verification Handbook

## Overview
This guide covers how to validate the system health, verify the installation, and benchmark the performance of the Scaleout Utils environment. It serves as a handbook for ensuring your cluster is operating at peak efficiency.

## Usage

### Standard Health Checks
To run the standard suite of health checks:

```bash
./test.sh
```

### Detailed Diagnostics
To run detailed debugging diagnostics:

```bash
./debug.sh
```

---

## Testing & Health Checks (`test.sh`)
The `test.sh` script is your primary tool for validating system readiness. It executes a series of Ansible playbooks designated for health checks.

### 1. Component Health Checks
These checks verify that hardware and software components are present and functional.
- **CPU Check** (`healthcheck_cpu.yaml`): Verifies CPU availability, frequencies, and governance.
- **GPU Check** (`healthcheck_gpu.yaml`): Checks AMD GPU recognition, driver status, and simplified VRAM tests.
- **Network Check** (`healthcheck_net.yaml`): Verifies network interface status, IP configuration, and basic connectivity.
- **AGFHC** (`agfhc_test.yaml`): Automated GPU Fault Health Check.

### 2. Benchmarks (Optional)
The `test.sh` script contains commented-out lines for running heavier benchmarks. Uncomment these to run:
- **InfiniBand/RDMA** (`benchmark_ib.yaml`): Raw network bandwidth/latency tests using `ib_write_bw`.
- **RCCL** (`benchmark_rccl.yaml`): Collective communication tests (all_reduce, etc.) to verify scale-out performance.
- **Primus & Grok**: Application-specific benchmarks.

---

## Debugging & Diagnostics (`debug.sh`)
When health checks fail or performance is suboptimal, use `debug.sh`. It runs a phased discovery and debugging process.

### Phases
1.  **Discovery**:
    - Collects GPU info (`playbooks/test/gpu_info.yaml`).
    - Collects Network info (`playbooks/test/net_info.yaml`).
    - Discovers Fabric Topology (`fabric_discovery.yaml`).
2.  **Metrics**:
    - Captures switch and interface metrics (`switch_metrics.yaml`).
3.  **Detailed Debugging**:
    - **`net_debug.yaml`**: Deep dive into NIC configurations, PCIe errors, link flaps, and RDMA settings.
    - **`switch_debug.yaml`**: Detailed diagnostics from the switch perspective.

---

## manual Benchmarking
For manual execution of tests (looping, specific parameters), refer to the scripts in `scripts/test/`.

### Key Scripts
- **`setup_env.sh`**: **CRITICAL**. Source this before running manual tests to set up `MPI_HOME`, `RCCL_HOME`, and `LD_LIBRARY_PATH`.
  ```bash
  source scripts/test/setup_env.sh
  ```
- **`run-rccl.sh`**: Wrapper to run RCCL benchmarks.
- **`run-ib.sh`**: Wrapper for `ib_write_bw` and other Perftest tools.
- **`rccl_diag.sh`**: Collects deep system diagnostics relevant to RCCL performance (NUMA, PCIe).


## AMD System Validation Standards
For production system acceptance, AMD recommends a standardized validation protocol using specific tools.
Reference: [AMD Instinct Customer Acceptance Guide - System Validation](https://instinct.docs.amd.com/projects/system-acceptance/en/latest/common/system-validation.html)

### 1. ROCm Validation Suite (RVS)
RVS is a collection of tests targeting specific subsystems (Compute, Memory, PCIe).

**Installation:**
```bash
sudo apt install rocm-validation-suite
export PATH=$PATH:/opt/rocm/bin
```

**Key Modules & Tests:**
- **GPU Properties (GPUP)**:
  - Config: `${RVS_CONF}/gpup_single.conf`
  - Command: `rvs -c ${RVS_CONF}/gpup_single.conf`
  - Goal: Verify static characteristics (CU count, clock speeds) match expected values.

- **GPU Stress Test (GST)**:
  - Config: `${RVS_CONF}/gst_single.conf` (General) or `${RVS_CONF}/MI300X/gst_ext.conf` (MI300X specific).
  - Command: `rvs -c ${RVS_CONF}/MI300X/gst_single.conf`
  - **Pass Criteria**: Look for `met: TRUE` in the output, indicating target GFLOPs were met.

### 2. AGFHC (AMD GPU Field Health Check)
AGFHC runs "recipes" of automated hardware tests for PCIe, HBM, and compute engines.

**Commands:**
- List recipes: `/opt/amd/agfhc/agfhc --list`
- Run recipe: `/opt/amd/agfhc/agfhc -r <recipe-name>`

**Recommended Recipes (Minimum):**
| Recipe | Scope | Est. Duration |
|--------|-------|---------------|
| `all_lvl5` | Comprehensive | ~2 Hours |
| `hbm_lvl5` | HBM Stress | ~2 Hours/iter (4 iters rec.) |
| `minihpl` | HPL-like Load | ~4 Hours |
| `xgmi_lvl1` | Infinity Fabric | ~5 Minutes |
| `pcie_lvl2` | PCIe Integrity | ~10 Minutes |

### 3. Performance Benchmarking
Standardized benchmarks to validate performance meets theoretical peaks.

- **TransferBench**:
  - Intra-node copy performance (GPU<->GPU, CPU<->GPU).
  - **Tests**: `TransferBench a2a` (All-to-All), `TransferBench p2p` (Peer-to-Peer).
  - **Reference Thresholds**:
    - A2A Avg BW: ≥ 32.9 GB/s
    - P2P Uni/Bi BW: ≥ 33.9 / 43.9 GB/s

- **RCCL AllReduce**:
  - Validates collective bus bandwidth.
  - **Command**: `build/all_reduce_perf -b 8 -e 8G -f 2 -g 8`
  - **Pass Criteria**: Bandwidth ≥ 304 GB/s (8-GPU, 8GB message).

- **rocBLAS GEMM**:
  - Raw compute throughput (TFLOPS).
  - **Tool**: `rocblas-bench`
  - **Pass Criteria**:
    - FP32: ≥ 94,100 TFLOPS
    - BF16: ≥ 130,600 TFLOPS
    - INT8: ≥ 162,700 TFLOPS

---

- **`playbooks/test/`**: Ansible playbooks for health checks and benchmarks.
- **`playbooks/networking/`**: Playbooks for network debugging and discovery.
- **`scripts/test/`**: Shell scripts for executing binaries and tests directly on nodes.
- **`results/`**: Output directory for logs, reports, and benchmark results.

## Interpreting Results
- **Pass/Fail**: Health checks will report standard Ansible `ok` or `failed` states.
- **Performance**:
    - **RDMA**: Look for line-rate bandwidth (e.g., ~400Gbps for modern NICs).
    - **RCCL**: `all_reduce` algo bandwidth (algobw) is a key metric. Compare against theoretical peak.
- **Debug Logs**: `debug.sh` generates detailed logs in `results/`. Look for "FAIL" or "WARN" tags in the text logs for root cause analysis.
-e 

FILE: ./docs/DEBUG.md
---
# Scaleout Utils: Debugging Guide & Handbook

## Overview
This handbook details the procedures using `debug.sh` for debugging the Scaleout Utils environment. It provides a structured approach to identifying and resolving issues across the compute, network, and storage subsystems.

## Usage

To initiate the standard debugging workflow:

```bash
./debug.sh
```

This script orchestrates a multi-phase discovery and analysis process, generating detailed logs in the `results/` directory.

---

## Detailed Debugging Workflow (`debug.sh`)
The `debug.sh` script automates the collection and initial analysis of system state. It executes the following phased playbooks:

### Phase 1: Discovery & Information
Collects baseline configuration and status to ensure all components are visible and reporting correctly.
- **`playbooks/test/gpu_info.yaml`**:
    - **Purpose**: Validates AMD GPU presence, driver status, and VRAM health.
    - **Key Checks**: `amd-smi` output, ROCm version, GPU count.
- **`playbooks/test/net_info.yaml`**:
    - **Purpose**: Gathers host networking details.
    - **Key Checks**: interface status (`ip link`), IP addresses, RDMA device presence (`ibv_devinfo`).
- **`playbooks/test/switch_info.yaml`**:
    - **Purpose**: Collects switch-side status (SONiC/Linux).
    - **Key Checks**: Port status, transceiver info, LLDP neighbors.
- **`fabric_discovery.yaml`**:
    - **Purpose**: Maps the physical topology.
    - **Key Checks**: Verifies cabling consistency against expectations.

### Phase 2: Metrics & Monitoring
Captures real-time performance indicators to identify degradation or errors.
- **`switch_metrics.yaml`**:
    - **Purpose**: Snapshots switch counters and utilization.
    - **Key Checks**: Error counters (CRC, drops), buffer usage, link utilization.

### Phase 3: Detailed Debugging
Performs deep-dive diagnostics when issues are identified in the discovery or metrics phases.
- **`net_debug.yaml`**:
    - **Reference**: See [`NET_DEBUG.md`](NET_DEBUG.md) for an in-depth guide.
    - **Purpose**: Comprehensive host networking debug.
    - **Key Checks**: PCIe link errors, NUMA affinity, RDMA transport errors, PFC/ECN configuration mismatches.
- **`switch_debug.yaml`**:
    - **Reference**: See [`SWITCH_DEBUG.md`](SWITCH_DEBUG.md) for an in-depth guide.
    - **Purpose**: Comprehensive switch networking debug.
    - **Key Checks**: ASIC-level counters, queue depth, congestion events, route table verification.

---

## Specialized Debug Guides
For specific subsystems, refer to these dedicated handbooks:

### AI-NIC Debugging
**Guide**: [`AINIC_DEBUG.md`](AINIC_DEBUG.md)
*   **Focus**: AMD AI-NIC specific issues.
*   **Topics**: Firmware version validation, driver loading issues (`ionic`, `tawk-ipc`), and RDMA connection troubleshooting.

### Network Debugging
**Guide**: [`NET_DEBUG.md`](NET_DEBUG.md)
*   **Focus**: Host-side network stack.
*   **Topics**: Interpreting `net_debug.yaml` output, identifying "soft" failures (performance degradation), and common RDMA misconfigurations (MTU, Queue Pairs).

### Switch Debugging
**Guide**: [`SWITCH_DEBUG.md`](SWITCH_DEBUG.md)
*   **Focus**: Switch OS and hardware.
*   **Topics**: SONiC command reference, identifying link flaps, packet loss analysis, and buffer tuning.

---

## Troubleshooting References
- **Fabric Issues**: See [`FABRIC_DISCOVERY.md`](FABRIC_DISCOVERY.md) and [`FABRIC_ANALYZER.md`](FABRIC_ANALYZER.md) for help interpreting topology maps and identifying cabling errors.
- **SONiC CLI**: Refer to [`SONIC_COMMANDS.md`](SONIC_COMMANDS.md) for manual verification commands on switches.

## Interpreting Debug Results
- **Log Location**: Checks `results/<hostname>/` for detailed logs from each run.
- **Consolidated Summary**: `debug.sh` outputs a summary table at the end of execution. Look for `FAIL` or `WARN` indicators.
- **Common Failures**:
    - **PCIe Link Degradation**: Check `net_debug.yaml` logs for link width/speed downgrades (e.g., x8 instead of x16).
    - **RDMA Connection Issues**: Check `ainic_debug.yaml` output for `GID` table errors or QP state issues.
    - **Packet Loss**: Correlate `switch_metrics.yaml` drop counters with application performance drops.
-e 

FILE: ./docs/ANSIBLE.md
---
# Ansible Handbook: Scaleout Utilities

This handbook acts as a comprehensive guide for using Ansible within the Scaleout Utilities project. It covers core concepts, setup, common workflows, and troubleshooting.

## 1. Introduction
This repository relies heavily on Ansible for infrastructure-as-code automation. We use it for:
- **System Provisioning**: Installing OS dependencies, users, and drivers.
- **Configuration Management**: Managing network configs, hardware tuning, and monitoring stacks.
- **Orchestration**: Running complex benchmarks and test suites across multiple nodes.

## 2. Core Concepts

### Inventory
The inventory defines *where* Ansible runs.
- **Source**: `config/inventory.ini` (symlinked from `local-inventory.ini`).
- **Main Group**: `[node_servers]` targets your compute/AI nodes.
- **Helper Groups**: `[switch_servers]` for network switches, `[amd_servers]` as an alias for GPU tasks.

### Playbooks
Playbooks define *what* Ansible does.
- **Location**: `playbooks/`
- **Structure**:
    - `playbooks/install/`: Setup & deployments (e.g., `rocm_install.yaml`).
    - `playbooks/networking/`: Network configs & discovery (e.g., `fabric_discovery.yaml`).
    - `playbooks/test/`: Validation & benchmarks (e.g., `benchmark_rccl.yaml`).

### Variables
- **Defaults**: Defined in playbook `vars` sections.
- **Overrides**: Can be passed via command line (`-e "variable=value"`) or inventory vars.

## 3. Setup & Configuration

### Initialization
Always start by ensuring your environment is set up:
```bash
./setup.sh
source .scaleout-utils-venv/bin/activate
```
This installs Ansible and dependencies into a local virtual environment.

### Configuration (`ansible.cfg`)
The project includes a tuned `ansible.cfg` that sets:
- Default inventory path (`config/inventory.ini`).
- Performance tuning (`forks = 20`).
- Key checking disabled for easier internal lab usage.

## 4. Running Playbooks (The "How-To")

### Basic Execution
Run a playbook against all hosts defined in it:
```bash
ansible-playbook playbooks/install/packages_install.yaml
```

### Limiting Scope with Tags (`--tags`)
Most playbooks in this repo are "tagged". Use tags to run only specific parts of a playbook.
*Why?* To save time or re-run just a failed step.

```bash
# Example: Only update the grub config, don't re-install packages
ansible-playbook playbooks/install/grub_update.yaml --tags config
```

### Limiting Targets (`--limit`)
Run on specific servers only.
*Why?* To fix a single node that failed during a larger run.

```bash
# Run only on server1
ansible-playbook playbooks/networking/networking_install.yaml --limit server1

# Run on a specific list
ansible-playbook playbooks/networking/networking_install.yaml --limit "server1,server2"
```

### Overriding Variables (`-e`)
Inject variables at runtime.
*Why?* To change versions or paths without editing code.

```bash
# Example: Install a specific user
ansible-playbook playbooks/install/create_user.yaml -e "user=my_new_user"
```

### Dry Run (`--check`)
Simulate changes without applying them.
*Note*: Not all modules support this, but it's useful for config files.

```bash
ansible-playbook playbooks/install/base_config.yaml --check
```

### Verbose Mode (`-v`, `-vvv`)
Increase output detail for debugging.
- `-v`: Show result of tasks.
- `-vvv`: Show connection details and full module inputs (very noisy).

```bash
ansible-playbook playbooks/test/healthcheck_gpu.yaml -v
```

## 5. Common Workflows

### System Update & Driver Install
Use the `install.sh` wrapper or run components manually:
1. Update OS: `ansible-playbook playbooks/install/update_upgrade.yaml`
2. Install ROCm: `ansible-playbook playbooks/install/rocm_install.yaml`

### Networking & Fabric Discovery
1. Discover Topology: `ansible-playbook playbooks/networking/fabric_discovery.yaml`
2. Check Health: `ansible-playbook playbooks/test/healthcheck_net.yaml`

### Running Benchmarks
Benchmarks are in `playbooks/test/`. They often fetch results back to the controller.
```bash
# Run RCCL benchmark
ansible-playbook playbooks/test/benchmark_rccl.yaml

# Results location:
ls results/test/benchmark_rccl/
```

## 6. Handling Proxies & Jump Hosts
If your cluster is behind a jump host, configure your inventory variables in `config/inventory.ini`:

```ini
[node_servers:vars]
# Configure ProxyJump
ansible_ssh_common_args='-o ProxyCommand="ssh -W %h:%p -q user@jumpbox-ip"'

# Configure Rsync through Proxy (Critical for 'synchronize' module)
ansible_rsync_opts="--rsh='ssh -o ProxyCommand=\"ssh -W %h:%p user@jumpbox-ip\"'"
```

**Troubleshooting Synchronize Module**:
When using the `synchronize` module (rsync) with proxies, standard Ansible SSH args aren't always inherited. You explicitly need `ansible_rsync_opts` as shown above.

## 7. Best Practices in This Repo

1.  **Use the "Runners"**: Prefer using `install.sh`, `networking.sh`, and `test.sh` for standard workflows. They ensure logical ordering.
2.  **Check Results**: Look in the `results/` directory. We standardized output paths so you don't have to hunt for logs.
3.  **Idempotency**: Playbooks are designed to be run multiple times safely. If a playbook fails, fix the issue and re-run it; it should skip already-completed tasks.
4.  **Absolute Paths**: When adding new playbooks, always use `{{ playbook_dir }}/../../results` for local output paths to maintain portability.

## 8. Troubleshooting

**"Permission denied" (SSH)**
- Check your SSH key: `ssh -i ~/.ssh/id_rsa user@host`
- verify `ansible_user` in `config/inventory.ini`.

**"Module not found"**
- Ensure you activated the venv: `source .scaleout-utils-venv/bin/activate`

**"Undefined variable"**
- Check if the playbook expects an extra var (like `user` in `create_user.yaml`).

**"Rsync failed"**
- Check if `rsync` is installed on **both** controller and remote nodes.
- If using a proxy, verify `ansible_rsync_opts`.
- Do not use `$HOME` in synchronization paths; use absolute paths or `~/`.
-e 

FILE: ./docs/INSTALL.md
---
# Scaleout Utils: Installation Guide & Handbook

## Overview
This comprehensive guide details the installation process for the Scaleout Utils suite. It is designed to take a fresh system from zero to a fully configured environment ready for AI/HPC workloads with AMD GPUs and high-performance networking.

## Prerequisites
Before starting, ensure you have:
- **OS**: Supported Linux distribution (e.g., Ubuntu 20.04/22.04).
- **Access**: User with `sudo` privileges.
- **Hardware**: AMD GPU nodes with supported networking hardware (AI-NICs).
- **Network**: Internet access for downloading packages and repositories.

## Usage

To perform a standard installation:

```bash
# 1. Initialize Environment
./setup.sh

# 2. Run Main Installer
./install.sh

# 3. Reboot to apply kernel/driver changes
sudo reboot
```

---

## Detailed Installation Process

### 1. Environment Setup (`setup.sh`)
The `setup.sh` script is the entry point. It prepares your local control environment where Ansible will run.

**What it does:**
- Installs base system dependencies (`sshpass`, `ipmitool`, `python3-venv`).
- Creates a Python virtual environment (`.scaleout-utils-venv`).
- Installs Python requirements from `requirements.txt`.
- Generates a default `.env` file for project variables (`RESULTS_DIR`, `CONFIG_DIR`).
- Generates a local Ansible inventory at `config/inventory.ini`.

**Usage:**
```bash
./setup.sh
```
*Note: This script is idempotent and safe to re-run.*

### 2. Main Installation (`install.sh`)
The `install.sh` script orchestrates the deployment of the entire software stack across your cluster (or local node) using Ansible playbooks. It follows a phased approach:

#### Phase 1: System Updates & Prerequisites
- **Playbooks**: `update_upgrade.yaml`, `packages_install.yaml`
- **Actions**: Updates `apt` repositories, upgrades packages, and installs essential utilities (compilers, tools).

#### Phase 2: Server Configuration
- **Playbooks**: `server_setup.yaml`
- **Actions**: Configures user limits, standard system settings, and basic storage/docker setups.
- *Note: User creation is handled optionally via `create_user.yaml`.*

#### Phase 3: Hardware Stack (ROCm & AI-NIC)
- **Playbooks**: `rocm_install.yaml`, `ainic_upgrade.yaml`
- **Actions**:
    - Installs the AMD ROCm platform (runtime, libraries, compilers).
    - Installs/Upgrades AMD AI-NIC drivers and firmware.

#### Phase 4: Networking Stack
- **Playbooks**: `networking_install.yaml`
- **Actions**: Builds and installs the high-performance networking stack, including:
    - **UCX**: Unified Communication X framework.
    - **OMPI**: OpenMPI.
    - **RCCL**: ROCm Communication Collectives Library (AMD's NCCL equivalent).


#### Phase 5: Configuration & Tuning
- **Playbooks**: `grub_update.yaml`, `perf_config.yaml`, `metrics_install.yaml`
- **Actions**:
    - Updates GRUB boot parameters for performance (system isolation, IOMMU settings).
    - Applies system tuning for HPC workloads.
    - Installs Prometheus exporters for observability.

### 3. Multi-Node Configuration Details
For multi-node clusters, specific optimizations are required to ensure low-latency, high-bandwidth communication between nodes.
Reference: [AMD Instinct Multi-Node Configuration Guide](https://instinct.docs.amd.com/projects/gpu-cluster-networking/en/develop/how-to/multi-node-config.html)

#### BIOS & PCIe Tuning
- **Large BAR Addressing**: Must be **Enabled** in BIOS to support Peer-to-Peer (P2P) GPU memory access.
- **ACS (Access Control Services)**: Must be **Disabled** to allow P2P transactions to bypass the PCIe root complex.
    - *Note*: If BIOS settings are insufficient, run the [disable ACS script](https://github.com/ROCm/cluster-networking/blob/main/general_scripts/dis_acs.sh) (included in `script/networking/rap/disable_acs.sh`).
- **SR-IOV**: Enable if using virtual functions, otherwise typically disabled for bare metal performance.

#### Switch Configuration
Ensure your leaf/spine switches are configured for RDMA/RoCE workloads:
1.  **Ports**: Verify all host ports are active and auto-negotiated to the correct speed (e.g., 400G).
2.  **InfiniBand**: Ensure a Subnet Manager (OpenSM) is running on the switch or a host.
3.  **Ethernet (RoCEv2)**:
    -   Configure **MTU** (Jumbo Frames, e.g., 9000+).
    -   Enable **PFC** (Priority Flow Control) and **ECN** (Explicit Congestion Notification).
4.  **Counters**: Clear port counters (`nicctl clear ...` or switch CLI) before performance testing.

#### RCCL Setup
RCCL (ROCm Communication Collectives Library) is the backbone of multi-node scaling.
- **Installation**: Included in the ROCm stack. For custom builds, use `scripts/install/rccl_install.sh`.
- **Validation**: Use `rccl-tests` to verify functional correctness and performance (`scripts/test/run_rccl_test.sh`).

#### Phase 6: Post-Installation
- **Recommended**: Reboot all nodes to load new kernels, drivers, and GRUB settings.

---

## Directory Structure Reference
- **`playbooks/install/`**: Contains the Ansible YAML files for each installation step.
- **`scripts/install/`**: Contains shell scripts and utilities called by the playbooks (e.g., `ainic_install.sh`, `rccl_install.sh`).
- **`config/`**: Contains `inventory.ini` and individual node configs.

## Troubleshooting
- **Logs**: Ansible logs are output to stdout. Detailed command logs from scripts are often saved to `results/`.
- **Failures**: If a step fails, you can run specific playbooks individually (e.g., `ansible-playbook playbooks/install/rocm_install.yaml`) after fixing the issue.
- **Verification**: Use the Testing Guide (`docs/TEST.md`) to verify the installation.
-e 

FILE: ./docs/AINIC_UPGRADE.md
---
# Pollara AI-NIC Host and Firmware Upgrade

This document describes the process to upgrade AI NIC host and firmware images using provided bundles.
The steps below assume access to the jump host and all relevant image tarballs in `/opt/amd/`.

## Version Configuration

Set these variables at the beginning of your upgrade session to match your specific versions:

```bash
# Version variables - update these for your specific upgrade
OLD_VERSION="1.117.1-a-63"
NEW_VERSION="1.117.5-a-38"
PI_IMAGE="naples_salina_a35_ainic.tar"
BASE_DIR="/opt/amd"
```

## Prerequisites

Ensure these are present on the **jump host**:

- `ainic_bundle_${OLD_VERSION}.tar.gz`
- `ainic_bundle_${NEW_VERSION}.tar.gz`
- `${PI_IMAGE}`

Verify each **host** has space in `${BASE_DIR}/` for images and extracts.

---

### 1. Verify NIC Firmware Version

Check that NICs are running the old version before upgrade. Run:

```bash
# Set version variables first
OLD_VERSION="1.117.1-a-63"
NEW_VERSION="1.117.5-a-38"

sudo lspci -d 1dd8:1002 -vvv | grep -i fwv
```

If output does not match `${OLD_VERSION}`, halt upgrade and request a matching bundle.

---

### 2. Distribute Image Bundles

Copy all required images to each host's `${BASE_DIR}/`:

```bash
# Set variables
OLD_VERSION="1.117.1-a-63"
NEW_VERSION="1.117.5-a-38"
PI_IMAGE="naples_salina_a35_ainic.tar"
BASE_DIR="/opt/amd"

# Copy bundles to target host
scp ${BASE_DIR}/ainic_bundle_${OLD_VERSION}.tar.gz ${TARGET_HOST}:${BASE_DIR}/
scp ${BASE_DIR}/ainic_bundle_${NEW_VERSION}.tar.gz ${TARGET_HOST}:${BASE_DIR}/
scp ${BASE_DIR}/${PI_IMAGE} ${TARGET_HOST}:${BASE_DIR}/
```

---

### 3. Extract Bundles and Host Packages

On each host:

```bash
# Set variables
OLD_VERSION="1.117.1-a-63"
NEW_VERSION="1.117.5-a-38"
BASE_DIR="/opt/amd"

# Extract old version bundle
tar -zxvf ${BASE_DIR}/ainic_bundle_${OLD_VERSION}.tar.gz -C ${BASE_DIR}/

# Extract old version host packages
tar -zxvf ${BASE_DIR}/ainic_bundle_${OLD_VERSION}/host_sw_pkg.tar.gz -C ${BASE_DIR}/ainic_bundle_${OLD_VERSION}/

# Extract new version bundle
tar -zxvf ${BASE_DIR}/ainic_bundle_${NEW_VERSION}.tar.gz -C ${BASE_DIR}/

# Extract new version host packages
tar -zxvf ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/host_sw_pkg.tar.gz -C ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/
```

---

### 4. Install Old Version Host Tools

Navigate to the installer directory:

```bash
# Set variables
OLD_VERSION="1.117.1-a-63"
BASE_DIR="/opt/amd"

cd ${BASE_DIR}/ainic_bundle_${OLD_VERSION}/host_sw_pkg/
```

Perform dry run:

```bash
sudo ./install.sh --dryrun
```

If dry run completes or after resolving any prerequisites, proceed with installation:

```bash
sudo ./install.sh -y
```

---

### 5. Validation After Install

Check the host tools and firmware versions:

```bash
# Set variables
OLD_VERSION="1.117.1-a-63"

sudo nicctl -v
sudo nicctl show version host-software
sudo nicctl show version firmware
```

Confirm all match `${OLD_VERSION}`.

---

### 6. Update Firmware to New Version

```bash
# Set variables
NEW_VERSION="1.117.5-a-38"
BASE_DIR="/opt/amd"

cd ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/
sudo nicctl update firmware -i firmware/ainic_fw_salina.tar -l fw_update_to_${NEW_VERSION}.log
sudo nicctl reset card --all
```

*Note: Errors from `nicctl reset card` or `nicctl show card/lif/port` are expected post-reset due to host profile changes. Ignore them until after cold boot.*

---

### 7. Install New Version Host Tools

Navigate to the new installer:

```bash
# Set variables
NEW_VERSION="1.117.5-a-38"
BASE_DIR="/opt/amd"

cd ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/host_sw_pkg/
```

Perform dry run, then install:

```bash
sudo ./install.sh --dryrun
sudo ./install.sh -y
```

---

### 8. Power Cycle the Server

**⚠️ IMPORTANT: A POWER CYCLE (cold boot) is REQUIRED - DO NOT use `sudo reboot`**

A warm reboot (`sudo reboot` or `reboot`) will NOT properly initialize the new AI-NIC firmware and profile settings. You MUST perform a complete power cycle.

**Why Power Cycle is Required:**

1. **Firmware Initialization**: The AI-NIC firmware must be loaded from scratch during POST (Power-On Self-Test)
2. **PCIe Re-enumeration**: A cold boot forces complete PCIe bus re-enumeration, ensuring the host sees the updated device capabilities
3. **Profile Application**: Card profile changes (e.g., UEC vs RDMA mode) require a full power cycle to take effect
4. **Register Reset**: Warm reboots may leave NIC registers in inconsistent states that only a power cycle can clear
5. **DKMS Module Load**: While DKMS modules reload on warm reboot, the NIC hardware state may not match, causing initialization failures

**Recommended Power Cycle Methods:**

```bash
# Method 1: IPMI (preferred for remote management)
sudo ipmitool chassis power cycle

# Method 2: Redfish API (modern BMCs)
curl -X POST \
  -k \
  -u "<BMC_USERNAME>:<BMC_PASSWORD>" \
  -H "Content-Type: application/json" \
  "https://<BMC_IP>/redfish/v1/Systems/1/Actions/ComputerSystem.Reset" \
  -d '{"ResetType": "ForceOff"}'

# Wait 5 minutes allowing the system capacitors to discharge, then power on
sleep 300

curl -X POST \
  -k \
  -u "<BMC_USERNAME>:<BMC_PASSWORD>" \
  -H "Content-Type: application/json" \
  "https://<BMC_IP>/redfish/v1/Systems/1/Actions/ComputerSystem.Reset" \
  -d '{"ResetType": "On"}'

# Method 3: Physical power button (if local access available)
# Press and hold power button for full shutdown, wait 10 seconds, then power on
```

**Wait Time**: Allow 2-3 minutes after power-on for the system to fully boot and initialize all hardware.

---

### 9. Post-Power-Cycle Verification

After the server completes the power cycle and boots successfully, you MUST manually verify that the upgrade was successful. Automated checks may not catch all issues.

**Why Manual Verification is Required:**

1. **Firmware Activation**: The new firmware is only activated after a cold boot - verification before power cycle shows the old firmware still running
2. **Profile Persistence**: Card profile changes may not persist correctly if not verified after power cycle
3. **Version Mismatch Detection**: Host software and firmware versions must match; mismatches indicate incomplete upgrade
4. **Hardware State Validation**: Ensures the NICs are properly recognized and initialized by the OS
5. **Catch Silent Failures**: Some upgrade failures are only visible after boot when the NICs fail to enumerate or show wrong versions

**Verification Steps:**

```bash
# Set your version variable
NEW_VERSION="1.117.5-a-38"

echo "========================================="
echo "AI-NIC Post-Upgrade Verification"
echo "Expected Version: ${NEW_VERSION}"
echo "========================================="

# Step 1: Verify Firmware Version
echo ""
echo "Step 1: Checking Firmware Version..."
sudo nicctl show version firmware

# Expected: All NICs show Firmware-A or Firmware-B with version ${NEW_VERSION}
# FAIL if: Any NIC shows old version or "Unknown"

# Step 2: Verify Host Software Version
echo ""
echo "Step 2: Checking Host Software Version..."
sudo nicctl show version host-software

# Expected: nicctl and IPC driver both show ${NEW_VERSION}
# FAIL if: Versions don't match NEW_VERSION

# Step 3: Verify Card Profile (if UEC mode was set)
echo ""
echo "Step 3: Checking Card Profile..."
sudo nicctl show card profile

# Expected: Shows "pf1_puec" if UEC mode was configured
#           Shows "rdma" if RDMA mode (default)
# FAIL if: Shows unexpected profile or "Unknown"

# Step 4: Verify PCIe Devices Detected
echo ""
echo "Step 4: Checking PCIe Device Detection..."
lspci -d 1dd8:1002 | wc -l

# Expected: Number matches your NIC count (typically 8 for 8-NIC system)
# FAIL if: Fewer NICs detected than expected

# Step 5: Verify RDMA Devices Active
echo ""
echo "Step 5: Checking RDMA Device Status..."
ibstat | grep -E "(CA type|State|Rate)"

# Expected: All devices show "State: Active" and "Rate: 400"
# FAIL if: Any device shows "State: Down" or wrong rate

# Step 6: Verify Port Link Status
echo ""
echo "Step 6: Checking NIC Port Status..."
sudo nicctl show port | grep -E "(NIC|Link status)"

# Expected: All ports show "Link status: UP"
# FAIL if: Any port shows "DOWN"

echo ""
echo "========================================="
echo "Verification Complete"
echo "========================================="
```

**What to Check:**

| Check | Expected Result | Action if Failed |
|-------|-----------------|------------------|
| **Firmware Version** | All NICs: `${NEW_VERSION}` | Re-run firmware update, power cycle again |
| **Host Software** | nicctl & IPC driver: `${NEW_VERSION}` | Re-run host software install |
| **Card Profile** | `pf1_puec` (UEC) or `rdma` (RDMA) | Re-apply profile, power cycle again |
| **PCIe Enumeration** | All NICs detected | Check PCIe errors in `dmesg`, reseat cards |
| **RDMA State** | All devices `Active`, Rate `400` | Check cables, run `net_debug.yaml` |
| **Port Link Status** | All ports `UP` | Check transceivers, cables, switch config |

**Common Issues After Power Cycle:**

1. **Firmware shows old version**: Firmware update didn't complete - check logs and re-run update
2. **Some NICs missing**: PCIe enumeration issue - check `dmesg` for errors, may need full power-off (not just cycle)
3. **Profile not applied**: Profile update requires firmware in place first - re-apply profile and power cycle
4. **Links don't come UP**: Check switch configuration, transceiver seating, cable connections
5. **Version mismatch between FW and host**: Re-run the installer for host software

**If All Checks Pass**: Proceed to PI image upgrade (if needed) or deployment

---

### 10. Upgrade to PI Image (Optional)


Apply PI image upgrade:

```bash
# Set variables
PI_IMAGE="naples_salina_a35_ainic.tar"
NEW_VERSION="1.117.5-a-38"
BASE_DIR="/opt/amd"

cd ${BASE_DIR}/
sudo nicctl update firmware -i ${PI_IMAGE} -l fw_update_to_${NEW_VERSION}_based_pi.log
sudo nicctl reset card --all
```

---

## Notes

- If errors persist after card reset, complete the cold boot before troubleshooting further.
- Always ensure bundle versions match between host tools and card firmware for synchronized operation.
- Update the version variables at the beginning of each section to match your specific upgrade path.

---

This document ensures compliance and minimizes upgrade mishaps across multi-host deployments.
-e 

FILE: ./docs/GPU_DEBUG.md
---
# AMD Instinct GPU Debugging Guide

This guide details the diagnostic checks used in `gpu_debug.yaml` for debugging AMD Instinct GPUs (MI300X, MI250) in a ROCm Linux environment.

## AMD Instinct GPU Diagnostic Checks

| #  | Title | Category | Command | Expected Outcome/Measure |
|---|---|---|---|---|
|1|GPU Enumeration|Hardware Detection|`lspci \| grep -i vga`; `rocminfo`; `amd-smi list`|All GPUs listed with PCI IDs (e.g., 0x02ac MI300X) [1]|
|2|ROCm Stack Init|Software Stack|`rocminfo --all`|Complete agent tree, no "unavailable" flags [2]|
|3|Driver/Firmware Match|Driver Validation|`amd-smi static --driver`; `amd-smi firmware`; `dmesg \| grep amdgpu`|Kernel 6.1+ matches ROCm 6.x; zero load failures [3]|
|4|Idle Temperature|Thermal Health|`amd-smi metric --temperature`|<50°C across hotspots/junction [1]|
|5|Clock/Power Baseline|Power Management|`amd-smi metric --clock --power`|Stable idle clocks, <50W power [1]|
|6|HBM Memory Health|Memory Subsystem|`amd-smi metric --mem-usage`; `amd-smi bad-pages --pending`|Full HBM3 capacity, zero bad pages [1]|
|7|PCIe Link Status|PCIe Connectivity|`amd-smi metric --pcie`; `lspci -vv -s <GPU_PCI>`|Gen5 x16 @32GB/s bidirectional, 0% errors [1]|
|8|Kernel Ring Logs|Kernel Diagnostics|`dmesg -T \| grep -i 'amdgpu.*error\|RAS\|SMU'`|Clean output, no critical faults [1]|
|9|ECC Counters|Memory Reliability|`amd-smi metric --ecc`; `amd-smi bad-pages --retired`|ECC enabled, correctables <1000, zero retired pages [1]|
|10|Firmware Versions|Firmware Validation|`amd-smi firmware`; debugfs firmware check|Matches latest AMD PSP/SMU releases [1]|
|11|XGMI Fabric Manager|Fabric Management|`systemctl status amd-xgmi-fabric`; `amd-smi xgmi --link-status`|XGMI fabric manager active, all links up [1]|
|12|Power Features/Limits|Driver Tuning|`amd-smi static --limit`; `cat /sys/module/amdgpu/parameters/ppfeaturemask`|0xffffffff; power limits visible [1]|
|13|CPU C-States|System Latency|`cpupower idle-info \| grep C1`; `cpupower idle-set -d 2`|Only C-states ≤C1 enabled [4]|
|14|NUMA Balancing|Memory Affinity|`cat /proc/sys/kernel/numa_balancing`; `numactl --hardware`|Value=0 (disabled); correct NUMA topology [4]|
|15|IOMMU Passthrough|Virtualization|`dmesg \| grep IOMMU`; `cat /proc/cmdline \| grep iommu=pt`|Passthrough mode active [4]|
|16|IRQ Affinity|Interrupt Handling|`cat /proc/interrupts \| grep amdgpu`|IRQs balanced across NUMA nodes [4]|
|17|RVS Mem Stress|Memory Stress|`rvs --test gpu_memstress -j 192 -l 10m`|Zero uncorrectable errors [1]|
|18|RVS Compute Stress|Compute Validation|`rvs --test gpu_stress_test -d 300`|>60% peak FP16/FP8 GFLOPS [1]|
|19|PCIe BW Test|PCIe Performance|`rvs --test pcie_bandwidth -i 10`|>25GB/s read/write sustained [4]|
|20|XGMI/NVLink Health|Interconnect Fabric|`amd-smi topology --hops --link-type`; `amd-smi xgmi --metric` (NEW)|All XGMI links max BW, <0.1% errors [1]|
|21|RCCL Scaling|Multi-GPU Scaling|`rccl-tests -b 8 -e AllReduce -f 2`|>85% scaling efficiency [1]|
|22|Roofline Profile|Performance Analysis|`rocprof --stats ./hip_app --csv`|>70% Speed-of-Light, intensity >10 [1]|
|23|Memcpy Latency|Data Transfer|Compile/run HIP bandwidth test|H2D/D2H <10μs small transfers [1]|
|24|Pulse Power Test|Power Delivery (NEW)|`rvs --test gpu_power_stress -d 1800`; `amd-smi monitor --power-usage`|Stable 1000W+ pulses, no VRM faults [1]|
|25|GPU Reset Test|Recovery Validation|`echo 1 > /sys/class/drm/card0/device/reset`|Recovery <5 seconds [1]|
|26|Perf Level Lock|Clock Control|`sudo amd-smi set --perf-level HIGH`|Clocks pinned at maximum [1]|
|27|DF Temp Spreads|Thermal Distribution|`amd-smi metric --temperature`|<10°C gradients across memory dies [1]|
|28|Fan Control|Cooling Validation|`sudo amd-smi set --fan 100`; `amd-smi metric --fan`|100% fan speed under load [1]|
|29|RAS/XID Analysis|Error Reporting (NEW)|`sudo amd-smi ras --cper --severity all`; `dmesg \| grep -i 'RAS\|XID'`|Zero critical RAS/XID errors [1]|
|30|Live Monitoring|Real-time Health|`amd-smi monitor --watch 1 --power-usage --temperature --gfx --mem`|24hr stability under load [1]|
|31|DCGM Policy Equiv|Policy Validation (NEW)|Custom script: `watch -n60 'rvs --health; amd-smi metric'`|Zero config drift across fleet [5]|
|32|SMU Metrics|Power Management|`amd-smi static --smu`; sysfs OD tables|Valid overdrive tables populated [1]|
|33|Infinity Fabric|Fabric Latency|`amd-smi topology --hops` (multi-node)|All hops <5ns latency [1]|
|34|DF CXL Check|CXL Protocol|`ras-mc-ctrl --verify` (CXL systems)|Zero DF protocol errors [4]|
|35|Scheduler Latency|CPU-GPU Latency|`perf sched latency`|<50μs average latency [4]|
|36|Page Migration|NUMA Stability|`cat /proc/vmstat \| grep pgmigrate`|Low migration counts under GPU load [4]|
|37|Throttle Events|Power/Thermal|`amd-smi metric --violation`|Zero thermal or power throttling [1]|
|38|XGMI Detailed|GPU-GPU Links|`amd-smi xgmi --link-status --metric`|All XGMI links full rate/error-free [1]|
|39|Firmware Auth|Security|`amd-smi static --ras`|Secure boot/PSP integrity confirmed [1]|
|40|Full RVS Suite|Complete Validation|`rvs --fulltest -d 7200`|All test modules pass [4]|
|41|VRAM Bandwidth|Memory Bandwidth|`amd-smi monitor --vram-usage --pcie`|HBM3 >3TB/s peak utilization [1]|
|42|Compute Unit Util|CU Employment|`amd-smi metric --usage`|>95% CUs active during kernels [1]|
|43|PCIe AER Logs|PCIe Errors|`dmesg \| grep AER`|Zero Advanced Error Reports [4]|
|44|DF Link Status|Die Fabric|`amd-smi static --asic`|All compute/memory dies enumerated [1]|
|45|Power Rail Check|Voltage Stability|`amd-smi metric --voltage`|Stable voltages, no droops [1]|
|46|Module Parameters|Driver Config|`cat /sys/module/amdgpu/parameters/* \| grep -E 'ppfeature\|power_profile'`|Optimal tuning values set [1]|
|47|GPU Topology|Peer-to-Peer|`amd-smi topology --access --weight`|Correct P2P affinities established [1]|
|48|Interrupt Coalescing|Latency Tuning|`cat /sys/class/drm/card0/device/pp_od_clk_voltage`|Low latency interrupt mode active [1]|
|49|Thermal Policy|Thermal Management|`amd-smi static --limit`|Manual/high performance policy active [1]|
|50|Production Burn|Workload Validation|Custom 24hr mixed workload (HIP/RCCL); `amd-smi monitor --watch 1`|Zero faults across full production simulation [1]|

### References

[1] [ROCm Documentation](https://rocm.docs.amd.com/)
[2] [ROCm GitHub](https://github.com/ROCm/ROCm)
[3] [ROCm-SMI Documentation](https://cgmb-rocm-docs.readthedocs.io/en/latest/)
[4] [AMD Instinct System Acceptance Guide](https://instinct.docs.amd.com/projects/system-acceptance/en/latest/)
-e 

FILE: ./docs/TELEMETRY_PRD.md
---
# TELEMETRY PRD

A product requirements document (PRD) for this agent-based Grafana networking dashboard can be structured around a summary view that highlights cluster health, with drill-down by cluster → role → node → NIC → port. The agent should orchestrate dashboard creation and updates using Prometheus metrics from amdgpu-exporter, amdnic-exporter, node-exporter, and sonic-exporter.

***

## 1. Goal and Scope

- Provide a **single** Grafana dashboard (plus sub-dashboards) that summarizes network health for AI clusters, then allows drill-down to per-port detail.
- Cover both:
    - Host-side NICs (from amdnic-exporter, node-exporter, amdgpu-exporter).
    - Fabric-side ports and links (from sonic-exporter).
- Support current scale:
    - 72 NICs, 9 nodes, 10 switches.
- Design for future scale:
    - Up to ~25,000 GPUs or ~3,125 nodes (e.g., 8 GPUs/node), with many switches.
- The agent generates and maintains:
    - Grafana dashboards (via JSON model).
    - Templating and variables (cluster, role, node, switch, interface).
    - Panel queries and layout optimized for high cardinality.

***

## 2. Data Sources and Metrics

### 2.1 Exporters \& Prometheus Jobs

- amdgpu-exporter (GPU metrics per GPU and per node).
- amdnic-exporter (per-NIC and per-port statistics).
- node-exporter (CPU, memory, load, node-level net/FS).
- sonic-exporter (switch/port/link metrics).

The agent must assume Prometheus label conventions are configurable and accept a mapping for label names (e.g., `instance`, `job`, `node`, `hostname`, `ifname`, `asic_id`, `switch`, `role`, `cluster`).

### 2.2 Required Metrics

The agent must support, at minimum:

- Port/link state:
    - `up/down` status.
    - Administrative vs operational state.
- Link characteristics:
    - Link speed (e.g., 100G, 200G, 400G).
    - Duplex, auto-negotiation if available.
- Port statistics (per direction):
    - Bytes, packets, errors, drops, discards.
    - FEC error counters if exposed (corrected/uncorrected).
    - Pause/ECN metrics if available (PFC counters, WRED drops, ECN marks).
- Transceiver/optic telemetry:
    - Temperature.
    - Tx/Rx power if available.
    - Voltage and bias current if available.
- Node-level:
    - Node uptime, CPU load, memory usage.
    - Aggregate node network throughput.
- GPU context:
    - GPUs per node, GPU utilization and temperature per node for correlation.

If some metrics are not present, the agent should conditionally omit the related panels but keep the layout stable.

***

## 3. Dashboard Information Architecture

### 3.1 Top-Level Overview (Cluster Summary)

This page should answer “Is my AI fabric healthy right now?” in one glance:

- Time range default: last 15 minutes.
- Variables:
    - `cluster` (string; default = all).
    - `role` (e.g., `compute`, `storage`, `login`, `switch-role`).
    - `node` (filtered by cluster/role).
    - `switch` (filtered by cluster/role).
- Key summary elements:
    - Single-value panels (stat tiles):
        - Total ports.
        - Ports down (operational down, admin up).
        - Ports with error rate above threshold.
        - Ports with high FEC errors.
        - Ports with high transceiver temperature.
    - Heatmaps / tables:
        - Top N nodes by aggregate RX/TX throughput.
        - Top N switches by aggregate RX/TX throughput.
        - Top N ports by errors/drops.
    - Status map:
        - Matrix view (e.g., node vs NIC count, switch vs port health) for quick anomaly spotting.

The agent must allow thresholds to be parameterized (e.g., “high temp” = >75°C, “high error rate” = >1e-9 over last 5 minutes).

### 3.2 Node-Level Drill-Down

Dashboard: “Node Network Detail”.

- Variables:
    - `cluster`, `node`, `nic`, `ifname`.
- Panels:
    - Node basics:
        - CPU load, memory usage, uptime (from node-exporter).
        - GPU utilization summary (from amdgpu-exporter).
    - NIC overview:
        - For each NIC: link up/down, speed, errors, drops over time.
        - Table of NICs with per-port health indicators.
    - Per-port timeseries:
        - RX/TX bytes (rate).
        - RX/TX packets (rate).
        - Error/drops rate.
        - Link flaps (count of state transitions).
    - Transceiver panels:
        - Temperature vs time.
        - Optional power levels if exposed.

The agent should support templating so selecting a node auto-populates NIC and interfaces.

### 3.3 Switch-Level Drill-Down

Dashboard: “Switch Port Detail”.

- Variables:
    - `cluster`, `switch`, `role` (e.g., spine, leaf, TOR), `ifname`.
- Panels:
    - Switch summary:
        - Total ports, ports down, ports erroring.
        - Aggregate RX/TX across all ports.
    - Port table:
        - One row per port, columns:
            - Port name.
            - Link up/down.
            - Speed.
            - Error/drops rate.
            - FEC correction/uncorrected counts.
            - Transceiver temperature.
    - Port timeseries:
        - RX/TX rates.
        - Errors/drops.
        - FEC metrics.
        - Optic temperature.

The agent should generate per-port detail views (using Grafana repeat/templating) to avoid manually defining thousands of panels at scale.

### 3.4 Cluster-Wide Fabric View

Dashboard: “Fabric Health”.

- Focus on large-scale scenarios (25k GPUs / 3k+ nodes).
- Panels:
    - Histograms of:
        - Port utilization (% of line rate).
        - Transceiver temperature distribution.
        - Error/drops per port over last 5 min.
    - Aggregated metrics:
        - Total RX/TX per cluster/role.
        - Per-rack or per-pod aggregates (using labels).
    - Outlier detectors:
        - Panels listing ports with metrics above configurable z-score or threshold (implemented via recording rules).

The agent should rely on Prometheus recording rules (which the agent can propose/configure) to pre-aggregate by cluster, role, node, switch, and interface, reducing per-query overhead.

***

## 4. Agent Functional Requirements

### 4.1 Inputs to the Agent

- Prometheus/metrics configuration:
    - Endpoint URL(s).
    - Job names for:
        - amdgpu-exporter.
        - amdnic-exporter.
        - node-exporter.
        - sonic-exporter.
- Label mappings:
    - E.g., `cluster_label: "cluster"`, `node_label: "instance"`, `if_label: "ifname"`, `switch_label: "switch"`.
- Scale hints:
    - Approximate counts (nodes, switches, ports) so the agent can decide:
        - When to use repeated panels vs tables vs histograms.
- Alerting thresholds:
    - Error rate thresholds.
    - Temperature thresholds.
    - Utilization thresholds.


### 4.2 Core Behaviors

- Discovery:
    - Query Prometheus to infer:
        - Cluster(s) present.
        - Node list and roles.
        - Switch list and roles.
        - NIC and port inventory.
- Dashboard synthesis:
    - Generate Grafana JSON for:
        - Top-level overview.
        - Node Network Detail.
        - Switch Port Detail.
        - Fabric Health.
    - Apply consistent color and threshold schemes (e.g., green/yellow/red).
- Idempotent updates:
    - On repeated runs:
        - Update dashboards if metrics schema (labels, metric names) or cluster size changes.
        - Preserve user-added panels if possible (e.g., via extra row they can add).
- Scale-aware layout:
    - For small clusters (e.g., 9 nodes, 10 switches):
        - Allow more per-port timeseries visualizations.
    - For large clusters:
        - Emphasize aggregated views, histograms, tables.
        - Use Grafana “repeat” and template variables rather than hard-coded panels.


### 4.3 Non-Functional Requirements

- Performance:
    - Dashboards should load in <5 seconds for typical queries in a 3k-node cluster, assuming Prometheus has appropriate recording rules and retention.
- Reliability:
    - Degrade gracefully when some exporters are missing or down (e.g., hide GPU-related panels if amdgpu-exporter not present).
- Security:
    - No dashboard-wide secrets.
    - Assume Grafana’s usual auth; agent only deals with dashboard definitions.

***

## 5. Summary View UX Requirements

The “quick summary of results” must:

- Present a concise **health tile row**:
    - “Healthy ports”.
    - “Ports with issues”.
    - “Hot optics”.
    - “High-utilization ports”.
- Include a **click-through path**:
    - Clicking on a problem count opens:
        - Node Network Detail filtered to affected node(s), or
        - Switch Port Detail filtered to affected switch/port.
- Provide **multi-level filters**:
    - Filter by cluster, role, node/switch to make the 25k GPU scale manageable.
- Offer a **compact table**:
    - Top offenders (nodes/switches/ports) with health indicators color-coded.

***

## 6. Future Extensions (Nice-to-Haves)

- Correlation with AI workload:
    - Show per-job or per-queue labels if available (e.g., from scheduler exporter) to correlate heavy jobs with network hotspots.
- Latency / RDMA metrics:
    - Incorporate RDMA/IB counters (if you later add an exporter).
- Alert rule generation:
    - Agent could propose Prometheus alert rules matching the dashboard’s thresholds, keeping UI and alerts in sync.

This PRD should be implementable as a dashboard-generation agent that talks to Prometheus and Grafana’s HTTP APIs, and that is aware of your four exporters, providing an at-a-glance health view with deep drill-down suitable for both your current 9-node / 10-switch setup and future 3k+ node, 25k GPU fabrics.
-e 

FILE: ./docs/SWITCH_DEBUG.md
---
# Switch Diagnostics & Fabric Troubleshooting Handbook (SWITCH_DEBUG)

This guide serves as a comprehensive handbook for diagnosing, validating, and debugging 3-tier Layer 3 Ethernet/RoCE fabrics (Leaf, Spine, Superspine) running SONiC OS. It provides a phased engineering approach for identifying root causes with detailed diagnostic outputs.

## Fabric Architecture Overview

The target topology consists of a **3-Tier CLOS Network**:
*   **Tier 1 (Leaf)**: Connected to GPU Nodes.
*   **Tier 2 (Spine)**: Interconnects Leaves.
*   **Tier 3 (Superspine)**: Global interconnect.

We employ a **Distributed Discovery** model:
1.  **Distributed Collection**: Ansible playbooks (`switch_info.yaml`, `switch_debug.yaml`, `net_debug.yaml`) run in parallel to gather local state and perform automated health checks.
2.  **Centralized Aggregation**: `fabric_check.py` stitches this data together to form a global view.

---

## Usage

### Running Switch Diagnostics

```bash
# Run comprehensive health checks in RoCEv2 mode (default)
ansible-playbook playbooks/networking/switch_debug.yaml

# Run in UEC mode (Ultra Ethernet with packet spray)
ansible-playbook switch_debug.yaml -e "uec=true"

# Customize GPU subnet for ECMP validation
ansible-playbook playbooks/networking/switch_debug.yaml -e "gpu_subnet=192.168.0.0/16"

# Test specific phases only
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase1
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase2
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase3,phase4

# Run optimization compliance checks (mode-specific)
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase5
ansible-playbook playbooks/networking/switch_debug.yaml --tags phase5 -e "uec=true"
```


### Output Files

Each playbook run generates two types of output:

**Summary (Console Output):**
- Concise PASS/FAIL/WARN status for each check
- Quick assessment of switch health
- Location of detailed diagnostic logs

**Detailed Diagnostics (`results/switch_debug/<hostname>/switch_debug_details.<timestamp>.log`):**
- Comprehensive diagnostic information for every FAIL/WARN condition
- Expected vs. Found configurations
- Problem descriptions and impact analysis
- Specific troubleshooting actions with exact SONiC commands

---

## Phase 1: Basic Health (Physical & Data Link)

**Goal**: Ensure all physical links are UP, stable, and operating at the correct speed (400G).

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **Zombie Links** | All Admin UP links are Oper UP | Physical layer issues, unusable links |
| **Port Speeds** | All ports at 400G | Reduced bandwidth, possible breakout misconfiguration |

### Example Summary Output
```
Phase 1: Zombie Links (Admin UP/Oper DOWN): PASS
Phase 1: Port Speeds (Expected 400G): FAIL - speed mismatch, check breakout config
```

### Manual Verification

#### Switch Side (SONiC)
```bash
# Check interface status
show interfaces status
# Verify Speed (400G) and Admin/Oper Status (UP/UP)

# Check transceiver presence
show interfaces transceiver presence
# Look for "Not Present" or bad EEPROM reads

# Check link flapping
show interface counters -a | grep -E "Down"
# High "LinkDown" counts indicate flapping cable or bad lane
```

#### Host Side (GPU Nodes)
```bash
# Physical link state
ibstat | grep "State:"
# Expected: State: Active (on all ports)

# Module/Cable health
ethtool -m <interface>
# Check for temperature/voltage alarms
```

### Detailed Diagnostic Example (Zombie Links)
```
=== FAIL DIAGNOSTIC: Zombie Links Detected ===
Expected: All interfaces with Admin=UP should have Oper=UP
Found: Links administratively enabled but operationally down
Problem: Physical layer issues preventing link establishment
Affected Interfaces:
  Ethernet0   up    down   400G
  Ethernet8   up    down   400G
Recommended Actions:
  1. Check cable seating on both ends
  2. Verify transceiver is properly inserted
  3. Check for transceiver faults: show interfaces transceiver dom
  4. Verify remote peer interface is admin UP
  5. Check LLDP neighbors to confirm expected peer
```

---

## Phase 2: Network & Routing (BGP/ECMP)

**Goal**: Verify that Layer 3 routing is established and equal-cost multipath (ECMP) is functioning.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **BGP Sessions** | All neighbors in Established state | Routing underlay not converged |
| **ECMP Paths** | Multiple routes detected for destinations | Traffic not load-balanced |

### Example Summary Output
```
Phase 2: BGP Sessions established: FAIL - sessions down, check neighbors/ASN
Phase 2: ECMP Paths detected: FAIL - no multipath routes, check BGP
```

### Manual Verification
```bash
# BGP Summary (Underlay)
show ip bgp summary
# Check "State/PfxRcd". Should be numeric (e.g., "123")
# If "Active" or "Connect", the session is down

# Route Counts (Multipath)
show ip route
# Ensure expected number of ECMP paths (e.g., 32 or 64)

# EVPN Status (if applicable)
show bgp l2vpn evpn
# Verify Type-2 routes (MAC/IP) are being learned

# Routing Policies
show route-map
# Verify maps correctly permit/deny prefixes
```

### Detailed Diagnostic Example (BGP Sessions Down)
```
=== FAIL DIAGNOSTIC: BGP Sessions Down ===
Expected: All BGP neighbors in Established state (numeric PfxRcd)
Found: BGP neighbors in Active, Connect, or Idle state
Problem: Routing underlay not fully converged
Affected Neighbors:
  10.1.1.1    Active    0
  10.1.1.2    Connect   0
Recommended Actions:
  1. Verify IP connectivity: ping <neighbor-ip>
  2. Check ASN configuration matches on both sides
  3. Verify BGP neighbor config: vtysh -c 'show run bgp'
  4. Check for firewalls blocking TCP 179
  5. Review BGP logs: show logging | grep bgp
```

---

## Phase 3: Performance & Congestion (RDMA/PFC)

**Goal**: Ensure the fabric is "Lossless" and congestion-free for RDMA traffic.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **Interface Errors/Drops** | Zero errors and drops | Signal integrity issues, packet loss |
| **PFC Activity** | Minimal PFC frames (RX=0, TX=0) | Network congestion, backpressure |

### Example Summary Output
```
Phase 3: Interface Errors/Drops: PASS
Phase 3: PFC Activity (RX: 0, TX: 0): FAIL - PFC backpressure, check congestion
```

### Manual Verification

#### Switch Buffers & PFC
```bash
# PFC Counters
show pfc counters
# Look for climbing "RX Pause" or "TX Pause" counters
# Rx Pause climbing on Leaf = Bottleneck in Spine
# Tx Pause climbing on Leaf = Host backpressuring switch

# Queue Drops
show queue counters
# "DROPS" should be 0 on lossless queues (UC3)
# Drops mean PFC failed to trigger fast enough

# Error Counters (Signal Integrity)
show interface counters errors
# Rx/Tx Err should be 0
# Symbol Errors indicate bad fiber/optical lanes
```

### Detailed Diagnostic Example (PFC Activity)
```
=== FAIL DIAGNOSTIC: PFC Activity Detected ===
Expected: Zero PFC frames (RX=0, TX=0) under normal operation
Found: RX=12345, TX=6789
Problem: Network congestion triggering flow control
  - RX PFC > 0: This switch receiving backpressure from downstream
    Indicates congestion in spine or superspine layers
  - TX PFC > 0: This switch sending backpressure upstream
    Indicates local buffer filling or host congestion
Recommended Actions:
  1. Check queue depths: show queue watermark
  2. Verify buffer configuration: show buffer priority-group
  3. Check for queue drops: show queue counters
  4. Review WRED/ECN thresholds: show qos wred-policy ROCE
  5. Monitor for PFC storms: watch 'show pfc counters'
```

---

## Phase 4: Signal Integrity & Error Analysis

**Goal**: Detect physical layer or signal quality issues.

### Checks Performed

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **RX ERR Count** | Zero receive errors | Data corruption possible |
| **TX ERR Count** | Zero transmit errors | Data corruption possible |
| **RX DRP Count** | Zero receive drops | Packet loss |
| **TX DRP Count** | Zero transmit drops | Packet loss |
| **RX OVR Count** | Zero receive overruns | Buffer exhaustion |
| **TX OVR Count** | Zero transmit overruns | Buffer exhaustion |
| **FEC Enabled** | FEC active on all 400G/200G ports | Higher bit error rate (WARN) |

### Example Summary Output
```
Phase 4: RX ERR Count (0): PASS
Phase 4: TX ERR Count (0): PASS
Phase 4: RX DRP Count (0): PASS
Phase 4: TX DRP Count (0): PASS
Phase 4: RX OVR Count (0): PASS
Phase 4: TX OVR Count (0): PASS
Phase 4: FEC Enabled on Ports: WARN - FEC disabled on some ports, check transceiver compatibility
```

### Manual Verification
```bash
# Check detailed error counters
show interface counters detailed

# Check FEC status
show interfaces status | grep -i fec

# Check for CRC errors
show interface counters | grep -i crc

# Monitor symbol error rate
show interfaces transceiver dom
```

### Detailed Diagnostic Example (FEC Disabled Warning)
```
=== WARN DIAGNOSTIC: FEC Disabled on Some Ports ===
Expected: FEC (RS or FC) enabled on all 400G/200G interfaces
Found: 4 interfaces without FEC
Warning: FEC provides error correction critical for high-speed links
Impact: Higher bit error rate, potential link instability
Recommended Actions:
  1. Check transceiver compatibility with RS-FEC
  2. Verify config: show interfaces status | grep -v rs
  3. Enable FEC if supported: config interface <if> fec rs
  4. Some DAC cables may not support FEC (acceptable)
```

---

## Phase 5: Optimization & Compliance (Mode-Specific)

**Goal**: Verify QoS configurations match recommended settings for the active networking mode.

### Mode Selection

The playbook supports two distinct operating modes controlled by the `uec` variable:

- **RoCEv2 Mode (`uec: false`)**: Lossless Ethernet with PFC, DCQCN, and ECN
- **UEC Mode (`uec: true`)**: Ultra Ethernet with packet spraying and lossy transport

### RoCEv2 Mode Checks (uec: false)

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **WRED ROCE Policy - Min Threshold** | 256 cells | Suboptimal ECN marking |
| **WRED ROCE Policy - Max Threshold** | 1024 cells | Suboptimal ECN marking |
| **WRED ROCE Policy - Drop Probability** | Low (20%) | Excessive drops or no ECN |
| **WRED ROCE Policy - ECN** | Green (enabled) | No congestion signaling |
| **CONFIG_DB WRED Min** | 256KB persisted | Configuration not saved |
| **CONFIG_DB WRED Max** | 1024KB persisted | Configuration not saved |
| **CONFIG_DB ECN Green** | green persisted | Configuration not saved |
| **PFC Priorities** | [3, 4] | Wrong traffic classes protected |
| **PFC Watchdog** | Drop action enabled | PFC deadlocks possible |
| **PFC Watchdog Detect Timer** | 200ms | Delayed storm detection |
| **PFC Watchdog Restore Timer** | 400ms | Slow recovery from storms |
| **ARS Adaptive Routing** | flowlet-quality mode | Suboptimal path selection |
| **UC3 Queue Health** | Zero drops | PFC not triggering correctly (WARN) |

### UEC Mode Checks (uec: true)

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **WRED UEC Policy - Min Threshold** | 64 cells (shallow) | Deep queues, high latency |
| **WRED UEC Policy - Max Threshold** | 256 cells (moderate) | Excessive queuing delay |
| **WRED UEC Policy - Drop Probability** | 5% (non-zero) | No drop signaling |
| **WRED UEC Policy - ECN** | Green (enabled) | Missing congestion signal |
| **PFC Configuration** | Disabled on all UEC queues | Unexpected flow control |
| **PFC Suppression** | Zero PFC frames (RX+TX=0) | PFC misconfiguration |
| **ARS Adaptive Routing** | packet-spray mode | Wrong spray behavior |
| **CONFIG_DB ARS Profile** | packet-spray persisted | Configuration not saved |
| **DLB Hardware Spray Health** | Hardware groups active | Spray not functioning |
| **UEC Queue Health** | ECN marks + low drops | Excessive drops or no ECN |

### Common Checks (Both Modes)

| Check | Expected | Impact if Failed |
|-------|----------|------------------|
| **Config DB Consistency** | Expected entry count (~1298) | Configuration issues |
| **Telemetry Service** | Active | Limited observability (WARN) |

### Example Summary Output (RoCEv2 Mode)

```
Phase 5: WRED ROCE Policy - Min Threshold (256): PASS
Phase 5: WRED ROCE Policy - Max Threshold (1024): FAIL - check threshold config
Phase 5: WRED ROCE Policy - Drop Probability (20%): PASS
Phase 5: WRED ROCE Policy - ECN Green: FAIL - ECN not enabled
Phase 5: CONFIG_DB WRED Min (256KB): PASS
Phase 5: CONFIG_DB WRED Max (1024KB): FAIL - mismatch or missing
Phase 5: CONFIG_DB ECN Green: FAIL - not enabled
Phase 5: PFC Configuration - Priorities ([3, 4]): PASS
Phase 5: PFC Configuration - Watchdog (drop, detect=200ms, restore=400ms): PASS
Phase 5: PFC Watchdog Detect Timer: PASS (200ms)
Phase 5: PFC Watchdog Restore Timer: PASS (400ms)
Phase 5: ARS Adaptive Routing (Expected: mode=flowlet-quality): PASS
Phase 5: UC3 Queue Health (Expected: 0 drops): WARN - drops detected, check PFC
Phase 5: Config DB Consistency (Current: 1298 ROCE/ARS entries): PASS
Phase 5: Telemetry Service (Expected: active | Current: active): PASS
```

### Example Summary Output (UEC Mode)

```
Phase 5: WRED UEC Policy - Min Threshold (64): PASS
Phase 5: WRED UEC Policy - Max Threshold (256): PASS
Phase 5: WRED UEC Policy - Drop Probability (5%): PASS
Phase 5: WRED UEC Policy - ECN Green: PASS
Phase 5: PFC Configuration: FAIL - PFC enabled on UEC queues, must be disabled
Phase 5: PFC Suppression (UEC): PASS - zero PFC frames
Phase 5: ARS Adaptive Routing (Expected: mode=packet-spray): PASS
Phase 5: DLB Spray Health (UEC): WARN - bcmcmd unavailable or no DLB groups
Phase 5: UEC Queue Health (Expected: ECN marks with low drops): PASS
Phase 5: Config DB Consistency (Current: 1298 ROCE/ARS entries): PASS
Phase 5: Telemetry Service (Expected: active | Current: active): PASS
```


### Phase 5 Compliance Report

The playbook also generates a detailed compliance report:

```
========== Phase 5 Optimization Compliance (Rail-1-L1: leaf) ==========
WRED ROCE Policy:
  - Min Threshold (256): PASS
  - Max Threshold (1024): FAIL - check threshold config
  - Drop Probability (20%): PASS
  - ECN Green: FAIL - ECN not enabled
PFC Configuration:
  - Priorities [3, 4]: PASS
  - Watchdog (drop): FAIL - watchdog not configured
ARS Adaptive Routing:
  - Mode (flowlet-quality): FAIL - wrong ARS mode
QoS Buffers:
  - UC3 Queue Health: WARN - drops detected, check PFC
System:
  - Config DB Entries: 1298 (PASS)
  - Telemetry: PASS
================================================================================
```

### Manual Verification
```bash
# Check WRED Policy
show qos wred-policy ROCE

# Check PFC Configuration
show pfc priority

# Check ARS Configuration
show ars

# Check Queue Counters
show queue counters

# Check Telemetry
systemctl status telemetry

# Review Config DB
redis-cli -n 4 keys "*ROCE*"
redis-cli -n 4 keys "*ARS*"
```

### Detailed Diagnostic Example (WRED Policy Mismatch)
```
=== FAIL DIAGNOSTIC: WRED ROCE Policy Mismatch ===
Expected Configuration:
  - minimum-threshold: 256
  - maximum-threshold: 1024
  - drop-probability: 20%
  - ecn: green
Current Configuration:
  minimum-threshold: 128
  maximum-threshold: 512
  drop-probability: 10%
  ecn: none
Problem: WRED/ECN thresholds not optimized for RoCEv2 lossless operation
Impact: Suboptimal congestion signaling, potential packet drops
Recommended Actions:
  1. Apply correct WRED policy: config qos wred-policy ROCE
  2. Set thresholds based on BDP calculation
  3. Enable ECN for RoCE queues
  4. Verify: show qos wred-policy ROCE
```

---

## Diagnostic Logging Format

All FAIL and WARN conditions generate detailed diagnostics in the `detail_log` file with this consistent structure:

```
=== [FAIL|WARN] DIAGNOSTIC: <Problem Title> ===
Expected: <what should be>
Found: <what was actually found>
Problem: <why this is an issue>
Impact: <consequences>
<Optional: Detailed Data>
Recommended Actions:
  1. <specific SONiC command or action>
  2. <next action>
  3. <verification step>
  ...
```

---

## Phase 4: Workload Verification (Performance)

**Goal**: Validate actual data throughput and latency across the fabric "Rails".

### Strategy: Rail-Optimized Testing
Test "Rail 1" (NIC #1 on all nodes) simultaneously, then "Rail 2", etc. This isolates specific sets of Spine/Superspine switches associated with that rail.

### 1. Bandwidth (`ib_write_bw`)
"The Gold Standard" for point-to-point throughput.

*   **Server**:
    ```bash
    ib_write_bw -d mlx5_0 -p 18515 -q 1
    ```
*   **Client**:
    ```bash
    ib_write_bw -d mlx5_0 -p 18515 -q 1 <SERVER_IP> --report_gbits
    ```
    *   *Acceptance*: **>380 Gbps** (for 400G link).

### 2. Connectivity & Latency (`rping`)
Quick verification of RDMA CM connection establishment.

*   **Server**:
    ```bash
    rping -s -a <SERVER_IP> -v -C 3
    ```
*   **Client**:
    ```bash
    rping -c -a <SERVER_IP> -v -C 3
    ```

---

## Fabric-Wide Verification Workflow

To verify a single "Rail" (e.g., NIC #1 on all nodes), follow this flow:

| Step | Level | Tool | Goal |
|---|---|---|---|
| **1. Physical** | Host | `ibstat` | Confirm all NICs are `LinkUp`. |
| **2. Physical** | Switch | `show interface status` | Verify speeds (400G) and cable presence. |
| **3. Logical** | Switch | `show bgp summary` | Ensure fabric routing is established. |
| **4. Bandwidth** | Host | `ib_write_bw` | Run rail-optimized bandwidth tests. |
| **5. Congestion** | Switch | `show priority-flow-control watch` | Check for PFC storms during tests. |
| **6. Errors** | Switch | `show interface counters errors` | Check for symbol errors or drops. |
| **7. QoS** | Switch | `show qos wred-policy ROCE` | Verify ECN/WRED configuration. |

---

## Tool Reference & Feature Matrix

The following playbooks map to the debugging phases:

| Debug Phase | Primary Playbook | Key Checks |
| :--- | :--- | :--- |
| **Automated Root Cause** | `switch_debug.yaml` | 19 comprehensive checks across 5 phases |
| **Automated Root Cause** | `net_debug.yaml` | 25 comprehensive checks across 5 phases |
| **1. Basic Health** | `switch_info.yaml` | Interfaces UP, Transceivers Present |
| **2. Routing** | `switch_info.yaml` | BGP Neighbors, Route Counts |
| **3. Congestion** | `switch_info.yaml` | `show pfc counters`, Queue Drops |
| **4. Workload** | Manual / Script | `ib_write_bw`, `rping` |
| **Configuration Backup** | `switch_config.yaml` (default) | Save running ConfigDB to JSON |
| **Configuration Restore** | `switch_config.yaml --tags load` | Load configs with merge or replace |

### Switch Debug Check Summary (48 Total Checks)

The playbook performs **48 comprehensive health checks** across 5 phases, with mode-specific logic for RoCEv2 vs UEC:

#### ✅ Phase 1: Physical Layer (2 checks)
1. Zombie Links (Admin UP/Oper DOWN) - Both modes
2. Port Speeds (400G) - Both modes

#### ✅ Phase 2: Routing Layer (3 checks)
3. BGP Sessions Established - Both modes
4. ECMP Paths Detected - Both modes (WARN bypass in UEC)
5. GPU Subnet ECMP Paths - Both modes (NEW)

#### ✅ Phase 3: Congestion & Errors (3 checks)
6. Interface Errors/Drops - Both modes
7. PFC Activity (RoCE: modest/balanced expected) - RoCE mode
8. PFC Activity (UEC: zero PFC expected) - UEC mode

#### ✅ Phase 4: Signal Integrity (12 checks)
9. RX ERR Count - Both modes
10. TX ERR Count - Both modes
11. RX DRP Count (RoCE: strict zero) - RoCE mode
12. TX DRP Count (RoCE: strict zero) - RoCE mode
13. RX DRP Count (UEC: tolerated) - UEC mode
14. TX DRP Count (UEC: tolerated) - UEC mode
15. RX OVR Count - Both modes
16. TX OVR Count - Both modes
17. FEC Enabled on Ports - Both modes
18. FEC Uncorrected Errors (NEW) - Both modes
19. FEC Mode (RS-FEC) (NEW) - Both modes
20. DCN Counters (NEW) - UEC mode only

#### ✅ Phase 5: QoS Optimization (28 checks)

**WRED Policy Validation (11 checks):**
21. WRED ROCE Min Threshold - RoCE mode
22. WRED ROCE Max Threshold - RoCE mode
23. WRED ROCE Drop Probability - RoCE mode
24. WRED ROCE ECN Green - RoCE mode
25. CONFIG_DB WRED Min (NEW) - RoCE mode
26. CONFIG_DB WRED Max (NEW) - RoCE mode
27. CONFIG_DB ECN Green (NEW) - RoCE mode
28. WRED UEC Min Threshold (NEW) - UEC mode
29. WRED UEC Max Threshold (NEW) - UEC mode
30. WRED UEC Drop Probability (NEW) - UEC mode
31. WRED UEC ECN Green (NEW) - UEC mode

**PFC Configuration (6 checks):**
32. PFC Priorities [3, 4] - RoCE mode
33. PFC Watchdog Action - RoCE mode
34. PFC Watchdog Detect Timer (NEW) - RoCE mode
35. PFC Watchdog Restore Timer (NEW) - RoCE mode
36. PFC Disabled (NEW) - UEC mode
37. PFC Suppression (zero frames) (NEW) - UEC mode

**Adaptive Routing (4 checks):**
38. ARS Mode (flowlet-quality) - RoCE mode
39. ARS Mode (packet-spray) (NEW) - UEC mode
40. CONFIG_DB ARS Profile (NEW) - UEC mode
41. DLB Hardware Spray Health (NEW) - UEC mode

**Policy-Based Routing (1 check):**
42. PBR Policies (NEW) - Both modes

**Queue Health (2 checks):**
43. UC3 Queue Health (zero drops) - RoCE mode
44. UEC Queue Health (ECN + low drops) (NEW) - UEC mode

**System Validation (2 checks):**
45. Config DB Consistency - Both modes
46. Telemetry Service - Both modes

**TOTAL BREAKDOWN:**
- **Core checks (both modes):** 34 checks
- **RoCE-specific checks:** 14 checks
- **UEC-specific checks:** 14 checks
- **Total unique checks:** 48 checks

**(NEW)** indicates checks added for UEC mode support and enhanced validation.

**Every check provides:**
- Concise PASS/FAIL/WARN summary
- Detailed diagnostic information for failures
- Specific remediation steps with exact SONiC commands

### Feature Matrix (Implemented)

| Feature | Implementation | Tool |
| :--- | :--- | :--- |
| **Fabric Sweep** | Distributed LLDP + Global Check | `switch_info.yaml` |
| **Duplicate GUIDs** | Global Aggregation | `fabric_check.py` |
| **Zombie Links** | Phy UP / Proto DOWN detection | `switch_debug.yaml` |
| **BGP Status** | Session state and ECMP validation | `switch_debug.yaml` |
| **PFC Monitoring** | Real-time backpressure detection | `switch_debug.yaml` |
| **Signal Integrity** | FEC and error counter monitoring | `switch_debug.yaml` |
| **QoS Compliance** | WRED/PFC/ARS configuration validation | `switch_debug.yaml` |
| **Bit Error Rate** | Symbol Error Monitoring | `net_debug.yaml` |
| **RDMA Tuning** | DCQCN, ECN, QoS Config Dump | Both playbooks |

---

## Comprehensive Health Check Matrix

This table documents all health checks performed by `switch_debug.yaml`, showing mode applicability, SONiC commands, validation logic, and pass/warn/fail criteria.

| Mode | Check                  | Target                          | Logic                                                  | Pass/Warn/Fail Criteria                                                              |
| ---- | ---------------------- | ------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------------------ |
| Both | Zombie Links           | show interfaces status          | Parse ports with admin UP/oper DOWN in AI fabric       | PASS: None detected<br>WARN: N/A<br>FAIL: Any detected - check cabling/optics          |
| Both | Port Speeds            | show interfaces status          | Verify speed=400G (or expected breakout) on AI ports   | PASS: All at expected speed<br>WARN: N/A<br>FAIL: Mismatched/downlinks               |
| Both | BGP Sessions           | show bgp summary                | Count Established sessions vs expected neighbors       | PASS: All required Established<br>WARN: Some idle<br>FAIL: Sessions down             |
| Both | ECMP Paths             | show ip route \<AI-subnet\>       | Count multipath next-hops per key subnet               | PASS: Expected fan-out (>=N paths)<br>WARN: Reduced<br>FAIL: Single path        |
| Both | GPU Subnet ECMP        | show ip route \<gpu_subnet\>      | Count nexthop entries for AI fabric subnet             | PASS: >= 2 paths detected<br>WARN: Single path or no route<br>FAIL: N/A |
| Both | Interface Errors/Drops | show interfaces counters        | Track delta CRC/errors/discards over sample window     | PASS: Near-zero increment<br>WARN: Low/static rate<br>FAIL: Growing errors         |
| RoCE | PFC Activity           | show pfc counters               | Compare RX/TX pause frames on RoCE priority under load | PASS: Modest, balanced RX/TX<br>WARN: Zero under load<br>FAIL: Excessive/storm   |
| UEC  | PFC Activity           | show pfc counters               | Verify zero PFC on UEC queues/priorities               | PASS: RX:0, TX:0<br>WARN: N/A<br>FAIL: Any PFC detected                     |
| Both | RX ERR Count           | show interfaces counters        | Sum RX errors across AI ports                          | PASS: 0<br>WARN: Low/static<br>FAIL: Incrementing rapidly                          |
| Both | TX ERR Count           | show interfaces counters        | Sum TX errors across AI ports                          | PASS: 0<br>WARN: Low/static<br>FAIL: Incrementing rapidly                          |
| RoCE | RX DRP Count           | show interfaces counters        | Sum RX drops across AI ports                           | PASS: 0<br>WARN: Occasional<br>FAIL: Persistent/high                               |
| RoCE | TX DRP Count           | show interfaces counters        | Sum TX drops across AI ports                           | PASS: 0<br>WARN: Occasional<br>FAIL: Persistent/high                               |
| UEC  | RX DRP Count           | show interfaces counters        | Sum RX drops across AI ports                           | PASS: 0<br>INFO: Drops tolerated in UEC<br>FAIL: N/A                               |
| UEC  | TX DRP Count           | show interfaces counters        | Sum TX drops across AI ports                           | PASS: 0<br>INFO: Drops tolerated in UEC<br>FAIL: N/A                               |
| Both | RX OVR Count           | show interfaces counters        | Sum RX overruns across AI ports                        | PASS: 0<br>WARN: Few<br>FAIL: Growing under load                                   |
| Both | TX OVR Count           | show interfaces counters        | Sum TX overruns across AI ports                        | PASS: 0<br>WARN: Few<br>FAIL: Growing under load                                   |
| Both | FEC Enabled            | show interfaces status          | Check FEC mode on all AI ports                         | PASS: Enabled everywhere<br>WARN: Some disabled<br>FAIL: Most disabled           |
| Both | FEC Uncorrected Errors | show interfaces fec status      | Parse Uncorrected column, fail if > 0                  | PASS: Zero uncorrected errors<br>WARN: N/A<br>FAIL: Uncorrected errors detected |
| Both | FEC Mode (RS-FEC)      | show interfaces fec status      | Verify all active ports use RS-FEC                     | PASS: All ports RS-FEC<br>WARN: N/A<br>FAIL: Non-RS FEC detected |
| UEC  | DCN Counters           | show queue counters \| grep dcn  | Check for Drop Congestion Notification signals        | PASS: DCN signaling active<br>INFO: DCN not exposed<br>FAIL: N/A |
| RoCE | WRED Min Threshold     | show qos wred-policy ROCE       | Verify RoCE queue min thresh=256 cells                 | PASS: 256<br>WARN: N/A<br>FAIL: Mismatch - check DCQCN headroom                  |
| RoCE | WRED Max Threshold     | show qos wred-policy ROCE       | Verify RoCE queue max thresh=1024 cells                | PASS: 1024<br>WARN: N/A<br>FAIL: Mismatch                                        |
| RoCE | WRED Drop Probability  | show qos wred-policy ROCE       | Verify RoCE queue drop prob low (0-5%)                 | PASS: Low<br>WARN: N/A<br>FAIL: High (e.g. 20%) - use ECN not drops              |
| RoCE | WRED ECN Green         | show qos wred-policy ROCE       | Verify ECN enabled on RoCE queue                       | PASS: Enabled<br>WARN: N/A<br>FAIL: Disabled                                 |
| RoCE | CONFIG_DB WRED Min     | cat /etc/sonic/config_db.json   | Verify WRED_PROFILE.ROCE.green_min_threshold=256       | PASS: 256KB<br>WARN: N/A<br>FAIL: Mismatch or missing |
| RoCE | CONFIG_DB WRED Max     | cat /etc/sonic/config_db.json   | Verify WRED_PROFILE.ROCE.green_max_threshold=1024      | PASS: 1024KB<br>WARN: N/A<br>FAIL: Mismatch or missing |
| RoCE | CONFIG_DB ECN Green    | cat /etc/sonic/config_db.json   | Verify WRED_PROFILE.ROCE.ecn=green                     | PASS: green<br>WARN: N/A<br>FAIL: Not enabled |
| UEC  | WRED Min Threshold     | show qos wred-policy UEC        | Verify UEC queue min thresh low (shallow)              | PASS: Low value (64)<br>WARN: N/A<br>FAIL: Too high - deep queues                |
| UEC  | WRED Max Threshold     | show qos wred-policy UEC        | Verify UEC queue max thresh moderate                   | PASS: Moderate (256)<br>WARN: N/A<br>FAIL: Too high                               |
| UEC  | WRED Drop Probability  | show qos wred-policy UEC        | Verify UEC queue drop prob non-zero (tolerable drops)  | PASS: Non-zero (5%)<br>WARN: N/A<br>FAIL: Zero - needs drops for congestion signal |
| UEC  | WRED ECN Green         | show qos wred-policy UEC        | Verify ECN enabled on UEC queue                        | PASS: Enabled<br>WARN: N/A<br>FAIL: Disabled                                |
| RoCE | PFC Priorities         | show pfc priority               | Verify PFC on expected priorities (e.g. [3, 4])        | PASS: [3, 4]<br>WARN: N/A<br>FAIL: Wrong priorities                                      |
| RoCE | PFC Watchdog           | show pfcwd config               | Verify watchdog drop, detect=200ms, restore=400ms      | PASS: Configured correctly<br>WARN: N/A<br>FAIL: Missing/misconfig                   |
| RoCE | PFC Watchdog Detect    | show pfcwd config               | Parse and validate detect timer                        | PASS: 200ms<br>WARN: N/A<br>FAIL: Not 200ms |
| RoCE | PFC Watchdog Restore   | show pfcwd config               | Parse and validate restore timer                       | PASS: 400ms<br>WARN: N/A<br>FAIL: Not 400ms |
| UEC  | PFC Disabled           | show pfc priority               | Verify no PFC on UEC priorities                        | PASS: None enabled<br>WARN: N/A<br>FAIL: PFC on UEC queues                    |
| UEC  | PFC Suppression        | show pfc counters               | Sum all RX+TX PFC frames, must be zero                 | PASS: Zero PFC frames<br>WARN: N/A<br>FAIL: PFC frames detected |
| RoCE | ARS Adaptive Routing   | show ars                        | Verify mode=flowlet-quality                            | PASS: flowlet-quality<br>WARN: N/A<br>FAIL: Mode mismatch                       |
| UEC  | ARS Adaptive Routing   | show ars                        | Verify mode=packet-spray                               | PASS: packet-spray<br>WARN: N/A<br>FAIL: Mode mismatch                       |
| UEC  | CONFIG_DB ARS Profile  | cat /etc/sonic/config_db.json   | Verify ARS_PROFILE mode field                          | PASS: packet-spray mode<br>WARN: N/A<br>FAIL: Mode mismatch |
| UEC  | DLB Hardware Spray     | docker exec syncd bcmcmd "dlb stat show" | Verify hardware-level DLB groups active     | PASS: Hardware spray active<br>WARN: bcmcmd unavailable<br>FAIL: N/A |
| RoCE | UC3 Queue Health       | show queue counters             | Verify 0 drops on RoCE queue (UC3)                     | PASS: 0 drops<br>WARN: Rare drops<br>FAIL: Sustained drops                         |
| UEC  | UEC Queue Health       | show queue counters             | Verify ECN marks + low drops on UEC queue              | PASS: ECN+modest drops<br>WARN: High drops<br>FAIL: No ECN/deep queues      |
| Both | Config DB Consistency  | cat /etc/sonic/config_db.json   | Count ROCE/ARS entries vs expected                     | PASS: Matches expected (e.g. 1298)<br>WARN: N/A<br>FAIL: Mismatch                    |
| Both | PBR Policies           | show policy-map                 | Detect source-based routing policies                   | PASS: Policies configured on AI interfaces<br>INFO: No PBR configured<br>FAIL: N/A  |
| Both | Telemetry Service      | systemctl status telemetry      | Verify telemetry/gNMI process active                   | PASS: Active<br>WARN: Intermittent<br>FAIL: Inactive                               |


**Total Checks:** 48 (34 core + 14 mode-specific)

**Mode Legend:**
- **Both**: Applies to both RoCEv2 and UEC modes
- **RoCE**: RoCEv2 mode only (uec: false) - Lossless with PFC/DCQCN
- **UEC**: Ultra Ethernet mode only (uec: true) - Lossy with packet spray

---

## Future Enhancements

- [ ] **Automated WRED/PFC Configuration**: Apply recommended settings automatically
- [ ] **Real-time PFC Storm Detection**: Daemonized monitoring with alerts
- [ ] **Credit-Loop Detection**: Advanced routing table analysis
- [ ] **Historical Trend Analysis**: Track counter changes over time
- [ ] **Correlation with Host Events**: Cross-reference switch and host issues

-e 

FILE: ./docs/FABRIC_DISCOVERY.md
---
# Fabric Discovery Documentation

**Network Topology Discovery & Analytics for HPC Fabrics**

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Components](#components)
- [Quick Start](#quick-start)
- [Output Files](#output-files)
- [Configuration](#configuration)
- [Advanced Features](#advanced-features)
- [Troubleshooting](#troubleshooting)

---

## Overview

The **Fabric Discovery** toolset provides comprehensive network topology discovery and health analytics for HPC clusters with SONiC-based Ethernet fabrics. It automatically discovers multi-tier topologies, validates fabric health, and generates actionable reports.

### Key Capabilities

- **Automated Discovery**: Collects LLDP, interface status, and error counters from all devices
- **Multi-Tier Topology**: Automatically identifies Host → Leaf → Spine → Superspine hierarchies
- **Rail-Aware Analytics**: Tracks multi-rail connections and validates balance
- **Dynamic Rules Generation**: Auto-discovers fabric patterns and creates validation specifications
- **Health Validation**: Detects link failures, speed mismatches, rail imbalances, port errors
- **Rich Visualizations**: Interactive HTML dashboards with topology graphs and connection matrices
- **Multi-Format Export**: JSON, CSV, Markdown, HTML, DOT

---

## Architecture

The toolset is organized into three main Python scripts that form a processing pipeline:

```
┌─────────────────────────────────────────┐
│        fabric_discovery.yaml            │
│          (Ansible Playbook)             │
└────────────────────┬────────────────────┘
                     │
        ┌────────────┴────────────┐
        │                         │
        ▼                         ▼
┌───────────────┐          ┌──────────────┐
│   Ubuntu      │          │   SONiC      │
│   Servers     │          │   Switches   │
│               │          │              │
│ • lldpcli     │          │ • show lldp  │
│ • ip -j addr  │          │ • show int   │
└───────┬───────┘          └──────┬───────┘
        │                         │
        │     sonic_parser.py     │
        │            ▼            │
        └────────────┬────────────┘
                     │
                     ▼
            ┌────────────────┐
            │   hostvars     │
            │    (JSON)      │
            └───────┬────────┘
                    │
                    ▼
          ╔═══════════════════════╗
          ║ fabric_discovery.py   ║  ← Discovery & Aggregation
          ╚══════════┬════════════╝
                     │
         ┌───────────┴────────────────────┐
         │                                │
         ▼                                ▼
  fabric_topology.json           fabric_rules.yaml
  (Source of Truth)               (Dynamic Specs)
         │
         ▼
  ╔═══════════════════════╗
  ║  fabric_analyzer.py   ║  ← Intelligence & Validation
  ╚══════════┬════════════╝
             │
             ▼
  fabric_validation.json
  (Validation Results)
             │
             ▼
  ╔═══════════════════════╗
  ║  fabric_report.py     ║  ← Report Generation
  ╚══════════┬════════════╝
             │
    ┌────────┴──────────┐
    ▼                   ▼
Reports (MD/CSV/DOT)  Dashboard (HTML)
```

---

## Components

### 1. `fabric_discovery.py` - Core Discovery Engine

**Purpose**: Discovers fabric topology, generates source of truth, and dynamic validation rules

**Responsibilities**:
- Load and normalize data from Ansible hostvars
- Build fabric graph (devices and links)
- Assign device roles (leaf, spine, superspine, host)
- Detect rail mappings and IP patterns
- Auto-discover MTU, Speed, and FEC settings from switches
- Generate `fabric_topology.json` (source of truth)
- Generate `fabric_rules.yaml` (dynamic validation specifications)

**Key Functions**:
- `analyze_fabric()` - Main topology construction
- `generate_dynamic_rules()` - Auto-generates validation specs
- `validate_fabric()` - Basic health checks (link status, speed)

**Inputs**:
- `results/fabric_discovery/raw_data/hostvars_dump.json`

**Outputs**:
- `fabric_topology.json` - Complete topology model
- `fabric_rules.yaml` - Auto-generated validation rules

**Usage**:
```bash
python3 scripts/networking/fabric_discovery.py \
  --input results/fabric_discovery/raw_data/hostvars_dump.json \
  --output-dir results/fabric_discovery/
```

### 2. `fabric_analyzer.py` - Intelligence & Validation Engine

**Purpose**: Deep validation and analysis against design specifications

**Responsibilities**:
- Load topology from `fabric_topology.json`
- Load validation rules from `fabric_rules.yaml`
- Perform comprehensive validation checks:
  - Connectivity validation (expected link counts)
  - Physical layer validation (speed, FEC, errors)
  - Topology consistency (graph rules)
  - Capacity analysis (oversubscription)
  - Rail balance analysis
  - Architecture & Multi-Plane consistency
  - BGP session validation (Establishment and AS alignment)
  - Congestion management audit (PFC/ECN configuration)
  - Missing link diagnosis and remediation
  - Intelligent Cable Swap Analysis (Minimum Graph Difference)
- Generate validation results JSON

**Key Classes**:
- `FabricModel` - Data model wrapper
- `FabricDesignSpec` - Validation rules loader
- `FabricValidator` - Main validation engine

**Validation Checks**:
1. **Connectivity**: Expected vs actual link counts
2. **Physical Layer**: Speed/FEC mismatches, port errors
3. **Topology**: Leaf-spine link patterns, rail topology
4. **Capacity**: Uplink/downlink ratio, oversubscription
5. **Balance**: Host distribution across leaves
6. **BGP**: Routing session health and session count
7. **Congestion**: PFC/DCQCN configuration audit
8. **Remediation**: Intelligent cable swap plans (MGD)

**Inputs**:
- `fabric_topology.json`
- `fabric_rules.yaml` (optional, uses defaults if missing)

**Outputs**:
- `fabric_validation.json` - Structured validation results

**Usage**:
```bash
python3 scripts/fabric_analyzer.py \
  --features results/fabric_discovery/fabric_topology.json \
  --output-dir results/fabric_discovery/
```

### 3. `fabric_report.py` - Report Generator

**Purpose**: Generate all user-facing reports from topology and validation data

**Responsibilities**:
- Load topology and validation JSON files
- Generate markdown reports (summary, validation, topology)
- Generate CSV exports (inventory, links, connections, issues, port_errors, health_score)
- Generate DOT topology diagrams
- Does NOT perform analysis - pure reporting

**Report Types**:

#### Markdown Reports:
- **fabric_summary.md** (Discovery Report):
  - Executive summary with health metrics
  - Key statistics (devices, links, rails, errors)
  - Critical issues list
  - Connection matrices (switch-to-switch, host-to-leaf)
  - Rail balance tables
  - Port error details

- **fabric_validation.md** (Validation Report):
  - Fabric efficiency metrics
  - Validation checks summary table
  - Topology validation details
  - Physical layer findings
  - Missing links analysis with remediation
  - Cable swap recommendations
  - Architecture & rail topology
  - Capacity & oversubscription
  - IP configuration validation
  - BGP and congestion audits
  - Prioritized action checklist

- **fabric_topology.md** (Topology Details):
  - Comprehensive topology breakdown
  - Leaf-spine link patterns
  - Spine-superspine mappings
  - Per-host connection patterns

#### CSV Exports (in `exports/`):
- `devices.csv` - Device inventory
- `links.csv` - All fabric links
- `connections.csv` - Point-to-point connections
- `issues.csv` - Detected issues
- `port_errors.csv` - Port-level error counters
- `health_score.csv` - Health metrics breakdown

#### Graphviz Diagrams:
- `fabric_topology.dot` - Visual topology diagram

**Inputs**:
- `fabric_topology.json`
- `fabric_validation.json`

**Outputs**:
- All markdown, CSV, and DOT files

**Usage**:
```bash
python3 scripts/networking/fabric_report.py \
  --topology results/fabric_discovery/fabric_topology.json \
  --validation results/fabric_discovery/fabric_validation.json \
  --output-dir results/fabric_discovery/
```

---

## Quick Start

### 1. Run the Complete Pipeline

```bash
cd /path/to/scaleout-utils
ansible-playbook -i config/inventory.ini fabric_discovery.yaml
```

This executes the full pipeline:
1. Collects data from hosts and switches
2. Runs `fabric_discovery.py` to build topology
3. Runs `fabric_analyzer.py` to validate fabric
4. Runs `fabric_report.py` to generate all reports
5. Runs `fabric_dashboard.py` to create interactive HTML

### 2. Review Results

```bash
# Quick health check
cat results/fabric_discovery/fabric_summary.md

# Detailed validation
cat results/fabric_discovery/fabric_validation.md

# Open dashboard
xdg-open results/fabric_discovery/fabric_dashboard.html
```

---

## Output Files

### Primary Outputs

| File | Type | Generated By | Description |
|------|------|--------------|-------------|
| `fabric_topology.json` | JSON | fabric_discovery.py | Source of truth - complete topology model |
| `fabric_rules.yaml` | YAML | fabric_discovery.py | Auto-generated validation specifications |
| `fabric_validation.json` | JSON | fabric_analyzer.py | Structured validation results |
| `fabric_summary.md` | Markdown | fabric_report.py | Executive summary report |
| `fabric_validation.md` | Markdown | fabric_report.py | Detailed validation report with recommendations |
| `fabric_topology.md` | Markdown | fabric_report.py | Granular topology breakdown |
| `fabric_dashboard.html` | HTML | fabric_dashboard.py | Interactive web dashboard |

### CSV Exports

All located in `results/fabric_discovery/exports/`:

| File | Description | Columns |
|------|-------------|---------|
| `devices.csv` | Device inventory | Device, Role, Management_IP, Tier |
| `links.csv` | All links | Link_ID, Source, Source_Port, Target, Target_Port, Speed, Status, Health, Rail, Type |
| `connections.csv` | P2P connections | a_node, a_port, a_portname, a_type, z_node, z_port, z_portname, z_type |
| `issues.csv` | Detected issues | Issue_Type, Description, Severity, Device |
| `port_errors.csv` | Port errors | Device, Port, RX_ERR, TX_ERR, RX_DRP, TX_DRP, Total_Errors |
| `health_score.csv` | Health metrics | Category, Metric, Value, Status, Description |

---

## Configuration

### `fabric_rules.yaml` Structure

Auto-generated on first run, can be customized:

```yaml
validation_rules:
  # GLOBAL - Network-wide settings
  global:
    transport_mode: uec          # Transport: uec, roce_lossless, roce_lossy
    mtu: 9100                    # Auto-discovered from switches
    speed: '400G'                # Auto-discovered from links
    fec: 'rs'                    # Auto-discovered from switches
    host_nics: 10                # Average NICs per host
    total_host_links: 72         # Total host-switch links
    total_switch_links: 144      # Total inter-switch links

  # NODES - Discovered device counts
  nodes:
    hosts: 9
    leaves: 4
    spines: 4
    superspines: 2

  # LINKS - Expected link counts per connection type
  links:
    leaf_spine_l1: 8             # Links from L1 leaves to spines
    leaf_spine_l2: 10            # Links from L2 leaves to spines
    spine_superspine: 18         # Links from spines to superspines
    hosts_per_leaf: 4            # Expected hosts per leaf

  # RAILS - Expected definition of rails
  rails:
    groups: 2                    # Number of rail groups

    # Rail Alignment - Grouping of RDMA devices by network rail
    alignment:
      Rail1: [ionic_4, ionic_5, ionic_7, ionic_8]
      Rail2: [ionic_0, ionic_1, ionic_2, ionic_3]

    # Rail Balance - Host distribution rules across leaf switches
    balance:
      allowed_host_counts: [4, 5]
      enforce_balance: true

  # ERROR THRESHOLDS - Validation criteria for physical layer
  error_thresholds:
    symbol_errors: 0
    crc_errors: 0
    flaps: 5

  # IP PATTERN - Expected IP addressing scheme
  ip_pattern: "172.<RailSubnet>.<LeafGroup>.<HostID>"

  # RDMA SUBNETS - Mapping of RDMA devices to IP subnets
  rdma_subnets:
    ionic_0: 1
    ionic_1: 225
    # ...

  # TOPOLOGY - Port range definitions for switch interconnections
  topology:
    leaf_spine_ports:
      l1_s1: {start: 256, end: 288, step: 4}
      l1_s2: {start: 312, end: 344, step: 4}
      # ...

  # HOST EXCEPTIONS - Hosts to exclude from validation
  host_exceptions:
    problem-host-01: ignore      # Exclude from all checks
    maintenance-host-02: warning # Downgrade errors to warnings
```

### Customization Example

To adapt for a different fabric design:

```yaml
# Custom fabric with 6 ports to each spine
links:
  leaf_spine_l1: 6     # Changed from 8
  leaf_spine_l2: 6     # Changed from 10

topology:
  leaf_spine_ports:
    l1_s1: {start: 128, end: 152, step: 4}  # Custom port range
```

---

## Advanced Features

### Dynamic Rule Generation

`fabric_discovery.py` automatically:
- Detects primary link speed (most common)
- Discovers MTU and FEC settings from switches
- Calculates expected link counts from actual topology
- Identifies rail alignment from switch naming
- Generates IP address patterns
- Maps RDMA devices to subnets

### Rail Detection

Rails are identified by:
1. Switch naming convention (Rail1-L1, Rail2-S1, etc.)
2. RDMA device connectivity patterns
3. IP subnet analysis

### Health Scoring

```
Health % = (Healthy Links / Total Links) * 100

Healthy Link Criteria:
- Status: UP
- No RX/TX errors
- No drops
- Speed matches expected
- FEC configured correctly
```

### Validation Flow

```
fabric_discovery.py
    ↓ Discovers topology
    ↓ Generates fabric_rules.yaml
    ↓
fabric_analyzer.py
    ↓ Loads fabric_rules.yaml
    ↓ Validates against specifications
    ↓ Generates fabric_validation.json
    ↓
fabric_report.py
    ↓ Loads topology + validation
    ↓ Generates all reports
```

---

## Troubleshooting

### Missing Links

**Symptom**: Validation report shows missing links

**Diagnosis**:
1. Check `fabric_summary.md` Critical Issues section
2. Review `fabric_validation.md` Missing Links section
3. Look for "Admin Up, Oper Down" (physical issue) vs "Admin Down" (config issue)

**Resolution**:
- Physical issues: Check cables, transceivers
- Config issues: Enable ports with `config interface startup <port>`

### Incorrect Rail Balance

**Symptom**: ⚠️ Imbalanced shown in Rail Balance section

**Diagnosis**:
1. Check `fabric_summary.md` Rail Balance table
2. Verify `fabric_rules.yaml` alignment section matches actual cabling

**Resolution**:
- Review `fabric_validation.md` Cable Swap Analysis
- Physical cable swaps may be needed

### Speed Mismatches

**Symptom**: Speed Mismatch warnings

**Resolution**:
```bash
# On switch with mismatch
config interface speed Ethernet<X> 400000
```

### BGP Session Failures

**Symptom**: BGP sessions in `Idle` or `Active` state (not `Established`)

**Diagnosis**:
1. Check `fabric_validation.md` BGP Configuration section
2. Run `vtysh -c 'show ip bgp summary'` on the switch

**Resolution**:
- Check IP connectivity between peers
- Verify AS numbers in `fabric_rules.yaml` match switch config

### PFC/Congestion Issues

**Symptom**: Warnings in Congestion Audit section

**Resolution**:
- Ensure PFC is disabled for UEC mode
- Verify ECN thresholds match design specs

### Custom Topology Not Recognized

**Issue**: Validation errors for non-standard topology

**Resolution**:
Edit `fabric_rules.yaml` to match your design:
```yaml
links:
  leaf_spine_l1: <your_count>
  hosts_per_leaf: <your_count>
```

---

## Integration

### Continuous Monitoring

```bash
# Cron job for daily health checks
0 6 * * * cd /path/to/scaleout-utils && \
  ansible-playbook -i config/iansible-playbook playbooks/networking/fabric_discovery.yaml --tags validatel -s "Fabric Health Report" admin@example.com < results/fabric_discovery/fabric_summary.md
```

### CI/CD Integration

```yaml
# GitLab CI example
fabric_validation:
  script:
    - ansible-playbook playbooks/networking/fabric_discovery.yaml --tags discovery.yaml
    - python3 -c "import json; data=json.load(open('results/fabric_discovery/fabric_topology.json')); exit(1 if data['summary']['critical'] > 0 else 0)"
  artifacts:
    paths:
      - results/fabric_discovery/
```

---

## Best Practices

1. **Version Control**: Keep `fabric_rules.yaml` in git to track topology changes
2. **Baseline**: Save `fabric_topology.json` after initial deployment as baseline
3. **Regular Runs**: Schedule discovery daily to catch issues early
4. **Exception Handling**: Use `host_exceptions` for planned maintenance
5. **Documentation**: Keep topology diagrams updated with each change

---

## See Also

- [FABRIC_ANALYZER.md](FABRIC_ANALYZER.md) - Deep dive into validation engine
- [fabric_discovery.yaml](fabric_discovery.yaml) - Ansible playbook details
- [fabric_rules.yaml](results/fabric_discovery/fabric_rules.yaml) - Validation specifications
-e 

FILE: ./docs/SWITCH_CONFIG_SPEC.md
---
# Switch Configuration Design YAML - Compact Template Syntax

## Overview

The `switch_config_spec.yaml` file uses a highly compact, template-based syntax to define network switch configurations for an entire fabric.

## File Structure

```yaml
templates:
  <RoleName>:
    <SONiC ConfigDB Tables...>

inventory:
  <Hostname>:
    role: <RoleName>
    vars:
      <variable_name>: <value>
```

## Key Features

### 1. Role-Based Templates

Switches are grouped by role (e.g., Leaf, Spine, SuperSpine) with a single template defining the common configuration for all switches in that role.

**Current Implementation**: All switches use the `Common` template since their configurations are structurally identical, with differences handled through variable substitution.

### 2. Variable Substitution

Templates use Jinja2-style `{{ variable }}` syntax for parameters that vary per switch:

**Supported Variables**:
- `{{ hostname }}` - Switch hostname
- `{{ asn }}` - BGP Autonomous System Number
- `{{ loopback_ip }}` - Loopback IP address (format: `10.x.x.x/32`)

**Example**:
```yaml
templates:
  Common:
    DEVICE_METADATA|localhost:
      hostname: '{{ hostname }}'
    BGP_GLOBALS|default:
      local_asn: '{{ asn }}'
    LOOPBACK_INTERFACE|Loopback0|{{ loopback_ip }}: {}
```

### 3. Range-Based Port Compression

Port configurations use range syntax to collapse hundreds of individual entries into a single line:

**Syntax**: `Ethernet[Start-End:Step]`

**Examples**:
- `Ethernet[0-508:4]` → Expands to: Ethernet0, Ethernet4, Ethernet8, ..., Ethernet508
- `Ethernet[256-288:4]` → Expands to: Ethernet256, Ethernet260, ..., Ethernet288

**Applies to**:
- Port configurations: `PORT: { Ethernet[0-508:4]: {...} }`
- Port binding tables: `ARS_PORT_BIND: { Ethernet[0-508:4]: {...} }`
- Any table with Ethernet port keys

### 4. Recursive Compression

The compression algorithm recursively traverses the entire YAML tree, finding and compressing `EthernetX` patterns at any nesting level:

**Nested Table Example**:
```yaml
ARS_PORT_BIND:
  Ethernet[0-508:4]:
    profile: default
```

**Flat Key Example**:
```yaml
BUFFER_PG|Ethernet[0-100:4]|3:
  profile: '[BUFFER_PROFILE|pg_lossless_400000_40m_profile]'
```

## Inventory Schema

Each switch in the inventory defines:

```yaml
<Hostname>:
  role: <TemplateName>
  vars:
    hostname: <SwitchHostname>
    asn: <BGPAutonomousSystemNumber>
    loopback_ip: <LoopbackIP/Mask>
```

**Example**:
```yaml
inventory:
  Rail1-L1:
    role: Common
    vars:
      hostname: Rail1-L1
      asn: '65011'
      loopback_ip: 10.252.128.11/32
  SSP1:
    role: Common
    vars:
      hostname: SSP1
      asn: '65000'
      loopback_ip: 10.252.128.30/32
```

## Configuration Generation Workflow

### Using `switch_config.py`

```bash
# Generate configurations for all hosts
python3 scripts/networking/switch_config.py --spec switch_config_spec.yaml

# Synchronize inventory variables from existing golden configs
python3 scripts/networking/switch_config.py --spec switch_config_spec.yaml --input "results/switch_config/*/config_db.latest.json"
```

**Processing Steps**:
1. Load the YAML design file
2. For each switch in `inventory`:
   - Retrieve the role template
   - Substitute `{{ variables }}` with instance-specific values
   - Expand `Ethernet[range]` syntax into individual ports
   - Generate `switch_config.sh` script

### Output

Scripts are generated to: `results/switch_config/<hostname>/switch_config.sh`

Each script is a fully executable Bash script containing:
- Port configurations (speed, MTU, FEC, admin status)
- PortChannel/LAG configurations
- VLAN configurations
- IP address assignments
- Loopback interface setup
- BGP configuration (via vtysh)
- Load balancing settings

### Adaptive Defaults

The generator includes an **Adaptive Defaults** engine that ensures 100% fidelity with target "golden" configurations without cluttering the spec file:

1. **Information Retrieval**: For each switch, it looks for `results/switch_config/<hostname>/config_db.latest.json`.
2. **Gap Filling**: Any tables, entries, or specific fields (MAC addresses, ASNs, Router IDs) missing from the `switch_config_spec.yaml` are automatically merged from the latest configuration.
3. **Template Supremacy**: Values explicitly defined in the templates or inventory always override defaults.
4. **Precision Pruning**: Any extra configuration in the template that is NOT present in the target golden file is automatically pruned to achieve a bit-for-bit match.

---

## Compression Techniques Used

### Level 1: Range Compression (10x reduction)
Individual port keys collapsed into ranges:
- **Before**: 128 individual `Ethernet0:`, `Ethernet4:`, ... entries
- **After**: 1-3 range entries like `Ethernet[0-508:4]:`

### Level 2: Template Extraction (3x reduction)
Common configuration extracted into reusable templates:
- **Before**: 10 complete switch configs (1,300 lines each)
- **After**: 1 template (1,250 lines) + 10 inventory entries (10 lines each)

### Level 3: Variable Parametrization (minimal overhead)
Unique values replaced with variables:
- **Before**: Hardcoded values in each template
- **After**: `{{ variable }}` placeholders + inventory values

### Combined Result
- **Original**: ~95,000 lines (raw ConfigDB JSON converted to YAML)
- **First Compression**: ~13,000 lines (range compression only)
- **Full Optimization**: **~1,345 lines** (template + ranges + variables)
- **Reduction**: **98.6%**

## Trade-offs

### What's Included
- All core switch configuration tables
- Port settings and profiles
- VLAN and interface configs
- Loopback interfaces
- BGP global settings
- Load balancing, ARS, BFD, Buffer, ACL, CRM, and system tables

### What's Excluded (for line count reduction)
- **Interface P2P IPs** (`INTERFACE` table) - Link-specific, would add ~100 lines per switch
- **BGP Neighbor Configs** (`BGP_NEIGHBOR` table) - Peering-specific, would add ~50 lines per switch

**Note**: These can be re-added to the template if needed, or managed externally via IPAM/automation tools.

## Extending the Design

### Adding New Roles

To support role-specific configurations (e.g., different Leaf vs Spine templates):

1. Extract role-specific template in `refactor_to_templates.py`:
```python
roles = {
    'Leaf': ['Rail1-L1', 'Rail1-L2', ...],
    'Spine': ['Rail1-S1', 'Rail1-S2', ...],
    'SuperSpine': ['SSP1', 'SSP2']
}
```

2. Update inventory to reference the appropriate role:
```yaml
Rail1-L1:
  role: Leaf
```

### Adding New Variables

To parametrize additional fields:

1. Extract the variable in `refactor_to_templates.py`:
```python
variables[management_ip] = 'mgmt_ip'
```

2. Add to inventory:
```yaml
vars:
  mgmt_ip: 192.168.1.10/24
```

3. Use in template:
```yaml
MGMT_INTERFACE|eth0|{{ mgmt_ip }}: {}
```

## File Locations

- **Spec File**: `switch_config_spec.yaml`
- **Generator Script**: `scripts/networking/switch_config.py`
- **Compression Script**: `compress_design_yaml.py`
- **Template Extractor**: `refactor_to_templates.py`
- **Generated Configs**: `results/switch_config/<hostname>/switch_config.sh`

## Summary

This compact syntax achieves a **98.6% reduction** in configuration file size while maintaining full fidelity for switch configuration generation. The design is human-readable, easily maintainable, and supports both manual editing and automated generation workflows.
-e 

FILE: ./docs/AINIC_TEST.md
---
# Pollara AI-NIC Benchmarking Test Reference

## Pre-Checks

- Configure and validate IP connectivity between AI-NIC devices across hosts.
- Ensure PFC is configured on Pollara – also enable it on intermediate switches with matching no-drop queue values.
- Ensure MTU is set to 9K on interfaces and intermediate switches.
- Make sure AI-NIC Host Tools are installed (installs ib-perf tools).
- Match QP, message size, etc., across server and client when running IB test.
- For GPU-to-GPU, build IB with ROCm option.
- If using RDMA CM (“-R”), specify source interface with --bind_source_ip for chosen RoCE device.
- Use TransferBench to determine the nearest NIC to a GPU.
- With kernel v6.8+, run installer with 1.117.1-a-31 or later.

## Running IB Benchmark

IB tests are available at:

`/ainic_bundle-version/host_sw_pkg/rdmadriver/src/drivers-linux/perftest/`

### IB CLI Options

- `ib_write_bw`: RDMA write ops.
- `-d`: RoCE device name.
- `-i`: Port number for RoCE device.
- `-x`: GID index.
- `-s`: message size (bytes).
- `-q`: Number of Queue Pairs.
- `-D`: Duration (seconds).
- `--tclass`: Traffic Class value.
- `-b`: Bidirectional.
- `-F`: New connection per iteration.
- `--report_gbits`: Bandwidth in Gbps.
- `-p`: Port number for connections.

Other relevant commands:

- `numactl --cpunodebind=netdev:${ETH_INTERFACE}`: CPU cores from NUMA node.
- `numactl --localalloc`: Memory from NUMA node.

## Show GID Device Info Example

Server:

```bash
amd@mia1-p01-g01:~$ ip -br a
lo               UNKNOWN        127.0.0.1/8 ::1/128
enp81s0f0np0     DOWN
eno1             UP             10.36.40.109/21 fe80::925a:8ff:fe26:4c10/64
eno0             UP             10.24.16.109/21 fe80::925a:8ff:fe26:4c20/64
tw-eth3          UP             10.101.1.131/31 fe80::690:81ff:fe36:8a30/64
enp81s0f1np1     DOWN
tw-eth0          UP             10.101.1.101/31 fe80::690:81ff:fe36:b0b8/64
tw-eth2          UP             10.101.1.121/31 fe80::690:81ff:fe36:8850/64
tw-eth1          UP             10.101.1.111/31 fe80::690:81ff:fe36:c498/64
tw-eth7          UP             10.101.1.171/31 fe80::690:81ff:fe36:7f38/64
tw-eth4          UP             10.101.1.141/31 fe80::690:81ff:fe36:bb20/64
tw-eth6          UP             10.101.1.161/31 fe80::690:81ff:fe36:89d0/64
tw-eth5          UP             10.101.1.151/31 fe80::690:81ff:fe36:c540/64
enxbe3af2b6059f  DOWN
docker0          DOWN           172.17.0.1/16
amd@mia1-p01-g01:~$ show_gid
DEV     PORT    INDEX   GID                                     IPv4            VER     DEV
---     ----    -----   ---                                     ------------    ---     ---
rdma0   1       0       fe80:0000:0000:0000:0690:81ff:fe36:b0b8                 v2      tw-eth0
rdma0   1       1       0000:0000:0000:0000:0000:ffff:0a65:0165 10.101.1.101    v2      tw-eth0
rdma1   1       0       fe80:0000:0000:0000:0690:81ff:fe36:c498                 v2      tw-eth1
rdma1   1       1       0000:0000:0000:0000:0000:ffff:0a65:016f 10.101.1.111    v2      tw-eth1
rdma2   1       0       fe80:0000:0000:0000:0690:81ff:fe36:8850                 v2      tw-eth2
rdma2   1       1       0000:0000:0000:0000:0000:ffff:0a65:0179 10.101.1.121    v2      tw-eth2
rdma3   1       0       fe80:0000:0000:0000:0690:81ff:fe36:8a30                 v2      tw-eth3
rdma3   1       1       0000:0000:0000:0000:0000:ffff:0a65:0183 10.101.1.131    v2      tw-eth3
rdma4   1       0       fe80:0000:0000:0000:0690:81ff:fe36:bb20                 v2      tw-eth4
rdma4   1       1       0000:0000:0000:0000:0000:ffff:0a65:018d 10.101.1.141    v2      tw-eth4
rdma5   1       0       fe80:0000:0000:0000:0690:81ff:fe36:c540                 v2      tw-eth5
rdma5   1       1       0000:0000:0000:0000:0000:ffff:0a65:0197 10.101.1.151    v2      tw-eth5
rdma6   1       0       fe80:0000:0000:0000:0690:81ff:fe36:89d0                 v2      tw-eth6
rdma6   1       1       0000:0000:0000:0000:0000:ffff:0a65:01a1 10.101.1.161    v2      tw-eth6
rdma7   1       0       fe80:0000:0000:0000:0690:81ff:fe36:7f38                 v2      tw-eth7
rdma7   1       1       0000:0000:0000:0000:0000:ffff:0a65:01ab 10.101.1.171    v2      tw-eth7
n_gids_found=16
```

Client:

```bash
amd@mia1-p01-g02:~$ ip -br a
lo               UNKNOWN        127.0.0.1/8 ::1/128
enp81s0f0np0     DOWN
eno1             UP             10.36.40.110/21 fe80::925a:8ff:fe26:4d10/64
tw-eth3          UP             10.101.2.131/31 fe80::690:81ff:fe38:190/64
eno0             UP             10.24.16.110/21 fe80::925a:8ff:fe26:48a0/64
enp81s0f1np1     DOWN
tw-eth0          UP             10.101.2.101/31 fe80::690:81ff:fe38:53c8/64
tw-eth2          UP             10.101.2.121/31 fe80::690:81ff:fe38:4cf0/64
tw-eth1          UP             10.101.2.111/31 fe80::690:81ff:fe38:1f0/64
tw-eth7          UP             10.101.2.171/31 fe80::690:81ff:fe37:2a98/64
tw-eth4          UP             10.101.2.141/31 fe80::690:81ff:fe38:54e8/64
tw-eth6          UP             10.101.2.161/31 fe80::690:81ff:fe38:5c20/64
tw-eth5          UP             10.101.2.151/31 fe80::690:81ff:fe37:6008/64
enxbe3af2b6059f  DOWN
docker0          DOWN           172.17.0.1/16
amd@mia1-p01-g02:~$ show_gid
DEV     PORT    INDEX   GID                                     IPv4            VER     DEV
---     ----    -----   ---                                     ------------    ---     ---
rdma0   1       0       fe80:0000:0000:0000:0690:81ff:fe38:53c8                 v2      tw-eth0
rdma0   1       1       0000:0000:0000:0000:0000:ffff:0a65:0265 10.101.2.101    v2      tw-eth0
rdma1   1       0       fe80:0000:0000:0000:0690:81ff:fe38:01f0                 v2      tw-eth1
rdma1   1       1       0000:0000:0000:0000:0000:ffff:0a65:026f 10.101.2.111    v2      tw-eth1
rdma2   1       0       fe80:0000:0000:0000:0690:81ff:fe38:4cf0                 v2      tw-eth2
rdma2   1       1       0000:0000:0000:0000:0000:ffff:0a65:0279 10.101.2.121    v2      tw-eth2
rdma3   1       0       fe80:0000:0000:0000:0690:81ff:fe38:0190                 v2      tw-eth3
rdma3   1       1       0000:0000:0000:0000:0000:ffff:0a65:0283 10.101.2.131    v2      tw-eth3
rdma4   1       0       fe80:0000:0000:0000:0690:81ff:fe38:54e8                 v2      tw-eth4
rdma4   1       1       0000:0000:0000:0000:0000:ffff:0a65:028d 10.101.2.141    v2      tw-eth4
rdma5   1       0       fe80:0000:0000:0000:0690:81ff:fe37:6008                 v2      tw-eth5
rdma5   1       1       0000:0000:0000:0000:0000:ffff:0a65:0297 10.101.2.151    v2      tw-eth5
rdma6   1       0       fe80:0000:0000:0000:0690:81ff:fe38:5c20                 v2      tw-eth6
rdma6   1       1       0000:0000:0000:0000:0000:ffff:0a65:02a1 10.101.2.161    v2      tw-eth6
rdma7   1       0       fe80:0000:0000:0000:0690:81ff:fe37:2a98                 v2      tw-eth7
rdma7   1       1       0000:0000:0000:0000:0000:ffff:0a65:02ab 10.101.2.171    v2      tw-eth7
n_gids_found=16
```

## Running ib_write_bw Test

**Minimal example for CPU-to-CPU bandwidth test:**

```bash
# On server node
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
  ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b \
  --tclass 96 -s 1M --report_gbits -p 5001

# On client node (connect to server IP 10.24.16.109)
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
  ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b \
  --tclass 96 -s 1M --report_gbits -p 5001 10.24.16.109
```

**Key parameters:**
- `-d rdma0`: RoCE device
- `-D 60`: Duration in seconds
- `-q 4`: Number of queue pairs
- `-s 1M`: Message size
- `--tclass 96`: Traffic class for QoS

## IB CLI – Sweep Size

**Start the server:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ib_write_bw -d rdma0 -i 1 -F -x 1 -q 4 -b --tclass 96 -a --report_gbits -p 5001
```

**Start the client:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ib_write_bw -d rdma0 -i 1 -F -x 1 -q 4 -b --tclass 96 -a --report_gbits -p 5001 10.24.16.109
```

### GPU2GPU (Peermem)

**Verify PeerMem:**

```bash
lsmod | grep ib_peer_mem
```

**Check ROCm option:**

```bash
$PERTEST/ib_write_bw -h | grep -i rocm
```

**If not present, build perftest:**

```bash
cd host_sw_pkg/rdmadriver/src/drivers-linux/perftest
./autogen.sh
./configure --prefix=$(pwd) --enable-rocm --with-rocm=/opt/rocm
make
make install
```

## NIC to GPU Affinity (TransferBench Usage)

Sample output:

```bash
NIC  | Device Name | Active | PCIe Bus ID  | NUMA | Closest GPU(s) | GID Index | GID Descriptor
-----+-------------+--------+--------------+------+----------------+-----------+-------------------
0    | rdma0       | Yes    | 0000:0d:00.0 | 0    | 0              | 1         | RoCEv2 IPv4-mapped IPv6
```

_NIC GPU affinity may not be symmetric._

## IB CLI – GPU2GPU Duration Based

**Server:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ./ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 --use_rocm=0
```

**Client:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ./ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 --use_rocm=0 10.24.16.109
```

## DMABuf Support

**Verify kernel:**

```bash
grep -e 'CONFIG_PCI_P2PDMA\|CONFIG_DMABUF_MOVE_NOTIFY\|CONFIG_UDMABUF' /boot/config-$(uname -r)
```

**Build rdma-perftest for DMABuf:**

```bash
export COMMON_DIR=/opt
cd $COMMON_DIR
git clone https://github.com/ROCm/rdma-perftest.git
export RDMA_PERFTEST=${COMMON_DIR}/rdma-perftest
cd $RDMA_PERFTEST
./autogen.sh
./configure --prefix=${RDMA_PERFTEST}/install -enable-rocm --with-rocm=/opt/rocm --enable-rocm-dmabuf
make
make install
```

**Check options:**

```bash
cd ${RDMA_PERFTEST}/install/bin
./ib_write_bw --help | grep rocm
```

**Server: Sample DMAbuf run:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    $RDMA_PERFTEST/install/bin/ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 --use_rocm=0 --use_rocm_dmabuf
```

**Client:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    $RDMA_PERFTEST/install/bin/ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 10.24.16.109 --use_rocm=0 --use_rocm_dmabuf
```

### Single Node RCCL Benchmarking

```bash
ROCM_PATH=/opt/rocm
RCCL_HOME_DIR=/opt/rccl
export PATH=${ROCM_PATH}/bin:${PATH}
export LD_LIBRARY_PATH=${ROCM_PATH}/lib:${LD_LIBRARY_PATH}
export LD_PRELOAD=${RCCL_HOME_DIR}/build/release/librccl.so.1.0
all_reduce_perf -b 1M -e 8G -f 2 -g 8 -n 50
```

### Multi-Node RCCL Benchmarking

**Pre-checks**

- Ensure UCX, MPI, RCCL, RCC-Tests and AMD-ANP built as documented.
- Run fabric ping test.
- Configure PFC/DCQCN and QoS across NICs and switches.
- Run both CPU2CPU and GPU2GPU IB tests.

**Running all_reduce benchmark:**

This script runs RCCL benchmarks (all_reduce, all_gather, etc.) on a specified set of nodes with configurable parameters.

```bash
OMPI_INSTALL_DIR=/opt/ompi-5.0.8/install
ROCM_PATH=/opt/rocm
RCCL_HOME_DIR=/opt/rccl
ANP_HOME_DIR=/opt/anp
NCCL_IB_HCA_LIST=rdma_0:1,rdma_1:1,rdma_2:1,rdma_3:1,rdma_4:1,rdma_5:1,rdma_6:1,rdma_7:1
OOB_IF=eno0
NODES=2
NUM_PROCESS=$((8*NODES))
NUM_CHANNEL=64
NUM_QP_PER_CHANNEL=1
RCCL_OVER_VF=0
COLLECTIVE=all_reduce
START_SIZE=8
END_SIZE=16G
NUM_ITER=20
NUM_WARMUP=5
export PATH=${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH}
export LD_LIBRARY_PATH=${OMPI_INSTALL_DIR}/lib:${ROCM_PATH}/lib:${LD_LIBRARY_PATH}
export LD_PRELOAD=${ANP_HOME_DIR}/build/release/librccl-net.so:${RCCL_HOME_DIR}/build/release/librccl.so.1.0
mpirun --np ${NUM_PROCESS} --allow-run-as-root \
  -H ${HOST_LIST} \
  --bind-to numa \
  -x NCCL_IB_GID_INDEX=1 \
  -x NCCL_GDR_FLUSH_DISABLE=1 \
  -x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 \
  -x NCCL_GDRCOPY_ENABLE=0 \
  -x PATH=${PATH} \
  -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
  -x NCCL_IB_HCA=${NCCL_IB_HCA_LIST} \
  --mca btl ^vader,openib \
  --mca btl_tcp_if_include ${OOB_IF} \
  -x NCCL_IB_QPS_PER_CONNECTION=${NUM_QP_PER_CHANNEL} \
  -x NCCL_TOPO_DUMP_FILE=/tmp/system_run2.txt \
  -x LD_PRELOAD=${LD_PRELOAD} \
  ${RCCL_TESTS}/build/${COLLECTIVE}_perf -b ${START_SIZE} -e ${END_SIZE} -f 2 -g 1 -n ${NUM_ITER} -c 1 -w ${NUM_WARMUP}
```

### Running RCCL Benchmark Using DMABUF

To enable DMABUF support for RCCL benchmarks, use the environment variable flag in your `mpirun` command:

```bash
-x NCCL_DMABUF_ENABLE=1
```

#### Script Options Flag Usage

- **ROCM_PATH**
  Set this variable to the correct ROCm installation path.
- **HOSTN_IP**
  Set the IP addresses of the hosts used in testing.
  _Usually given as a comma-separated list; script example is for 2 nodes._
- **COLLECTIVE**
  Set to one of the supported collectives:
  `all_reduce`, `all_gather`, `reduce_scatter`, `broadcast`, `alltoall`, or `alltoallv`.
  _Default value: `all_reduce` if not provided as an argument._
- **START_MSG_SIZE**
  Smallest message size to test or minimum payload, in bytes.
  _Default value: `1K` if not provided as an argument._
- **END_MSG_SIZE**
  Upper limit for payload size.
  _Default value: `16G` if not provided as an argument._
- **NUM_ITER**
  Number of measurement iterations to test each size before gathering statistics.
  _Default value: `20` if not provided as an argument._
- **NUM_WARMUP**
  Number of warmup iterations before starting measurements.
  _Default value: `5` if not provided as an argument._
- **/home/amd/ompi-4.1.6/install/bin/mpirun**
  Set this to the correct MPI path for your cluster.
- **np 16**
  Total number of processes to launch.
  _Set this to the number of GPUs in the cluster. Example: 2 nodes × 8 GPUs each = 16._
- **NCCL_IB_HCA**
  Specify RoCEv2 HCAs to use for this test.
  _Example: use 8 RoCEv2 HCAs with identical names across all cluster nodes._
- **UCX_NET_DEVICES**
  Specify NICs to use for UCX.
  _Example: use 8 NICs with identical naming across nodes._
- **mca btl_tcp_if_include mgmt-net0**
  Specify which management interface MPI should use for TCP communication between ranks.
  _Example: configure the management network for control-plane MPI traffic._

---

## Quick Start CLI Summary

### 1. Validate AI-NIC/Network Connectivity

```bash
ping ${REMOTE_AINIC_IP}
ethtool ${NIC_NAME}
```

### 2. Check NUMA Affinity and RDMA Devices

```bash
rocm-smi --showtoponuma                 # GPU to NUMA map
for iface in $(ls /sys/class/net/ | grep -Ev '^(lo|docker)'); do \
  numa_node=$(cat /sys/class/net/$iface/device/numa_node 2>/dev/null); \
  echo "$iface NUMA: $numa_node"; \
done
show_gid                                # Get RoCE device info
```

### 3. CPU-to-CPU Bandwidth Test

**Server:**

```bash
numactl --cpunodebind=netdev:${SERVER_NIC} --localalloc \
  ib_write_bw -d ${ROCE_DEVICE} -i ${PORT} -D 60 -F -x 1 -q 4 --tclass 96 -s 1M --report_gbits -b -p 5001
```

**Client:**

```bash
numactl --cpunodebind=netdev:${CLIENT_NIC} --localalloc \
  ib_write_bw -d ${ROCE_DEVICE} -i ${PORT} -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 ${SERVER_IP}
```

### 4. GPU-to-GPU Bandwidth Test (ROCm PeerMem/DMABuf)

**Check PeerMem loaded:**

```bash
lsmod | grep ib_peer_mem
```

**Server:**

```bash
PERFTEST_INSTALL_DIR=/opt/rdma-perftest/install/bin
numactl --cpunodebind=netdev:${SERVER_NIC} --localalloc \
  $PERFTEST_INSTALL_DIR/ib_write_bw -d ${ROCE_DEVICE} -i ${PORT} -D 60 -F -x 1 -q 4 --tclass 96 -s 1M --report_gbits -b -p 5001 --use_rocm=${GID}
```

**Client:**

```bash
PERFTEST_INSTALL_DIR=/opt/rdma-perftest/install/bin
numactl --cpunodebind=netdev:${CLIENT_NIC} --localalloc \
  $PERFTEST_INSTALL_DIR/ib_write_bw -d ${ROCE_DEVICE} -i ${PORT} -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 --use_rocm=${GID} ${SERVER_IP}
```

**Check kernel DMABuf support:**

```bash
grep -e 'CONFIG_PCI_P2PDMA\|CONFIG_DMABUF_MOVE_NOTIFY\|CONFIG_UDMABUF' /boot/config-$(uname -r)
```

### 5. Running RCCL Benchmark with DMABUF

**Include this flag in the mpirun command:**

```bash
-x NCCL_DMABUF_ENABLE=1
```

**Minimal `mpirun` template:**

```bash
mpirun --allow-run-as-root -np ${NUM_GPUS} \
  --mca pml ucx --mca btl ^openib --mca btl_tcp_if_include=${MGMT_IF} \
  -x NCCL_DMABUF_ENABLE=1 \
  -x PATH=${PATH} \
  -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
  -x NCCL_IB_HCA=${NCCL_IB_HCA_LIST} \
  -x UCX_NET_DEVICES=${NIC_LIST} \
  ${RCCL_TESTS_DIR}/${COLLECTIVE}_perf -b ${START_SIZE} -e ${END_SIZE}
```

---

**Parameter Quick Reference**

```txt
- Variables: `${SERVER_NIC}`, `${CLIENT_NIC}`, `${ROCE_DEVICE}`, `${PORT}`, `${SERVER_IP}`, `${GID}`, `${NUM_GPUS}`, `${MGMT_IF}`, `${HCA_LIST}`, `${NIC_LIST}`, `${RCCL_TESTS_DIR}`, `${COLLECTIVE}`, `${START_SIZE}`, `${END_SIZE}`, `${NUM_ITER}`, `${NUM_WARMUP}`
```

- Typical Collectives: `all_reduce`, `all_gather`, `reduce_scatter`, `broadcast`, `alltoall`, `alltoallv`
- Use ROCm path: `/opt/rocm` unless customized

---
-e 

FILE: ./docs/SONIC_COMMANDS.md
---
# SONiC OS Command Reference Guide

A comprehensive reference for commonly used SONiC OS commands, organized by functional area with practical usage examples and operational context.

---

## Table of Contents

1. [Session and Privilege Management](#session-and-privilege-management)
2. [Configuration Lifecycle](#configuration-lifecycle)
3. [File and Config DB Operations](#file-and-config-db-operations)
4. [System Information](#system-information)
5. [Interface Management](#interface-management)
6. [Routing and VRF](#routing-and-vrf)
7. [QoS, Buffers, and PFC](#qos-buffers-and-pfc)
8. [WRED/ECN Configuration](#wredecn-configuration)
9. [ARS Adaptive Routing](#ars-adaptive-routing)
10. [Monitoring and Diagnostics](#monitoring-and-diagnostics)
11. [Platform and IPMI](#platform-and-ipmi)

---

## Session and Privilege Management

### Enter Root Shell
```bash
sudo -i
```
**Purpose**: Start a root shell from the admin account to run privileged operations such as editing system files or reloading configuration.

**When to use**: Before modifying `/etc/sonic/config_db.json`, installing packages, or performing system-level changes.

### Enter SONiC Industry-Standard CLI
```bash
sonic-cli
# or
soniccli
```
**Purpose**: Enter the SONiC industry-standard CLI (Broadcom/Dell style) where you use `configure terminal`, interface config, QoS, BGP, etc.

**When to use**: For standard network configuration tasks using familiar Cisco-like command syntax.

### Exit Shell or CLI Mode
```bash
exit
```
**Purpose**: Leave the current shell or CLI mode.
- From `sonic-cli`: returns to Linux shell
- From subshells: moves one level up

### Enter FRR Routing CLI
```bash
vtysh
```
**Purpose**: Enter the FRR routing CLI used for low-level BGP/OSPF configuration and verification when not using industry-standard CLI abstractions.

**When to use**: Advanced routing protocol debugging, viewing detailed BGP neighbor states, or configuring BGP directly.

---

## Configuration Lifecycle

### Enter Configuration Mode
```bash
# From sonic-cli
configure terminal
```
**Purpose**: Move to global configuration mode to make persistent config changes (QoS, ARS, interfaces, etc.).

**When to use**: Before modifying any switch configuration (interfaces, routing, QoS).

### Save Configuration
```bash
write memory
```
**Purpose**: Save the current running configuration to non-volatile storage so it survives reboots.

**When to use**: After completing configuration changes that you want to persist.

### Reload Configuration from Config DB
```bash
sudo config reload
sudo config reload -y  # Auto-confirm, no prompt
```
**Purpose**: Reload the entire system configuration from `/etc/sonic/config_db.json`; with `-y` it auto-confirms and restarts relevant services.

**When to use**:
- After manually editing `config_db.json`
- To revert to last saved configuration
- During troubleshooting to ensure clean config state

**Warning**: This will restart services and may cause brief traffic interruption.

### Reboot Switch
```bash
sudo reboot
# or
reboot
```
**Purpose**: Reboot the switch, typically after major OS or config DB changes when a full restart is desired.

**When to use**:
- After firmware upgrades
- After kernel parameter changes
- When services are not responding properly

---

## File and Config DB Operations

### Navigate to SONiC Configuration Directory
```bash
cd /etc/sonic/
```
**Purpose**: Change into the main SONiC configuration directory that holds `config_db.json` and other config artifacts.

### List Files with Details
```bash
ls -l
```
**Purpose**: List files with permissions and timestamps; used to confirm copies/permissions of config files.

### Backup Configuration Database
```bash
cp config_db.json config_db.json.backup
sudo cp config_db.json config_db.json.$(date +%Y%m%d_%H%M%S)
```
**Purpose**: Create a backup copy of the current configuration database before manual edits.

**Best Practice**: Always backup before editing `config_db.json`.

### Change File Permissions
```bash
chmod 777 <file>
sudo chmod 777 <file>
```
**Purpose**: Change file permissions to world-read/write/execute, typically to allow editing of a config snapshot.

**Warning**: `777` is overly permissive. Use `644` for config files: `sudo chmod 644 config_db.json`

### Edit Configuration Database
```bash
sudo vi /etc/sonic/config_db.json
```
**Purpose**: Edit the SONiC configuration database directly with vi; powerful but risky, usually done for advanced or unsupported changes.

**Warning**:
- Manual edits can break the system if JSON syntax is invalid
- Use `config reload -y` after editing
- Always backup first

### View Configuration Database
```bash
sudo cat /etc/sonic/config_db.json
sudo cat /etc/sonic/config_db.json | jq '.'  # Pretty-print with jq
```
**Purpose**: Dump the current config DB to the terminal for inspection or quick diffing.

**Useful for**: Verifying changes, comparing with backups, debugging configuration issues.

---

## System Information

### Display OS Version
```bash
show version
```
**Purpose**: Display OS version, platform, and build information for the switch.

**Example Output**:
```
SONiC Software Version: SONiC.202305.01-870c6f71c
Distribution: Debian 11.7
Kernel: 5.10.0-18-2-amd64
Build Date: Wed 31 May 2023 12:00:00 UTC
```

### View Command History
```bash
history
```
**Purpose**: Show previously executed shell commands; useful for auditing what changes were made.

**Pro Tip**: `history | grep <command>` to find previously run commands.

### Monitor CPU and Process Usage
```bash
top
htop  # If available, more user-friendly
```
**Purpose**: View real-time CPU and process usage to check for high-load daemons.

**When to use**: Investigating performance issues, high CPU, or stuck processes.

### Check Telemetry Service
```bash
show services | grep -i telem
sudo systemctl status telemetry
```
**Purpose**: List running services and filter for telemetry to see if streaming telemetry daemons are present.

**When to use**: Verifying observability infrastructure is running.

---


---

## Zero Touch Provisioning (ZTP)

### Disable ZTP
```bash
sudo ztp disable
```
**Purpose**: Disable Zero Touch Provisioning service. ZTP is often enabled by default and attempts to provision the switch from a DHCP server. It should be disabled if you are configuring the switch manually or via Ansible.

**When to use**: On initial boot if ZTP is running and interrupting operations.

### Set Hostname
```bash
sudo hostname <name>
# Example:
sudo hostname Rail-1-S2
```
**Purpose**: Set the system hostname immediately. Note that for persistence this should differ from `config_db.json`, but `sudo hostname` changes the kernel hostname instantly.

---

## Interface Management

### Show Interface Status
```bash
show interfaces status
```
**Purpose**: Summarize all interfaces (admin/oper status, speed, type, alias) to confirm link state.

**Example Output**:
```
Interface    Lanes    Speed    MTU    Alias             Oper    Admin
-----------  -------  -------  -----  ----------------  ------  -------
Ethernet0    0        400G     9100   Ethernet1/1       up      up
Ethernet4    1        400G     9100   Ethernet1/2       down    up
```

**Look for**: "Zombie links" where Admin=up but Oper=down.

### Show Interface Counters
```bash
show interfaces counters
show interfaces counters errors      # Only error counters
show interfaces counters -a          # All counters including link events
show interfaces counters -c          # Clear on read
```
**Purpose**: Display per-interface packet and byte counters for traffic and error visibility.

### Show Detailed Interface Counters
```bash
show interfaces counters detailed <interface>
# Example:
show interfaces counters detailed Ethernet56
```
**Purpose**: Display extremely detailed packet counters for a specific interface, including size buckets (64, 65-127, etc.), unicast/multicast types, and jabbers/oversize errors.

**Example Output**:
```
admin@Rail1-S2:~$ show interfaces counters detailed Ethernet56
Packets Received 64 Octets..................... 0
Packets Received 65-127 Octets................. 305,596,541
Packets Received 128-255 Octets................ 686
Packets Received 256-511 Octets................ 64,359
Packets Received 512-1023 Octets............... 41,761
Packets Received 1024-1518 Octets.............. 33,092
Packets Received 1519-2047 Octets.............. 75,504
Packets Received 2048-4095 Octets.............. 275,932
Packets Received 4096-9216 Octets.............. 15,951,843,487
Packets Received 9217-16383 Octets............. 0

Total Packets Received Without Errors.......... 16,257,931,362
Unicast Packets Received....................... 16,257,839,906
Multicast Packets Received..................... 91,456
Broadcast Packets Received..................... 0

Jabbers Received............................... 0
Fragments Received............................. 0
Undersize Received............................. 0
Overruns Received.............................. N/A

Packets Transmitted 64 Octets.................. 0
Packets Transmitted 65-127 Octets.............. 320,353,613
Packets Transmitted 128-255 Octets............. 744
Packets Transmitted 256-511 Octets............. 57,368
Packets Transmitted 512-1023 Octets............ 34,791
Packets Transmitted 1024-1518 Octets........... 49,632
Packets Transmitted 1519-2047 Octets........... 62,920
Packets Transmitted 2048-4095 Octets........... 264,270
Packets Transmitted 4096-9216 Octets........... 14,127,463,513
Packets Transmitted 9217-16383 Octets.......... 0

Total Packets Transmitted Successfully......... 14,448,286,851
Unicast Packets Transmitted.................... 14,448,195,392
Multicast Packets Transmitted.................. 91,459
Broadcast Packets Transmitted.................. 0
Time Since Counters Last Cleared............... 2024-09-15 09:10:00.194864
```

**When to use**: diagnosing MTU issues (oversize), physical layer noise (jabbers), or traffic distribution (size buckets).

### Show Interface Rates
```bash
show interfaces counters rate
```
**Purpose**: Show per-interface traffic rates (bps/pps) over an interval, useful for load and congestion analysis.

**Example Output**:
```
IFACE       RX_BPS    RX_PPS    TX_BPS    TX_PPS
Ethernet0   380.2G    31.2M     379.8G    31.1M
```

### Interface Help
```bash
show interfaces ?
```
**Purpose**: Display context-sensitive help for additional `show interfaces` sub-commands.

### Administratively Disable/Enable Interface
```bash
sudo ifconfig Ethernet300 down
sudo ifconfig Ethernet300 up
```
**Purpose**: Bring a physical interface administratively down or up from the Linux side (e.g., for maintenance or experiments).

**Alternative** (from sonic-cli):
```bash
configure terminal
interface Ethernet 300
shutdown            # Disable
no shutdown         # Enable
```

### Show LLDP Neighbors
```bash
show lldp neighbors
show lldp table      # Abbreviated as 'show lldp t'
```
**Purpose**: Display LLDP neighbor information to verify physical topology and peer identities.

**Example Output**:
```
Interface    NeighborDevice           NeighborPort
-----------  -----------------------  --------------
Ethernet0    spine-01-01              Ethernet1/1
Ethernet4    spine-01-02              Ethernet1/1
```

**When to use**: Validating physical cabling matches design, troubleshooting "which port connects where."

---

## Routing and VRF

### Show IP Routing Table
```bash
show ip route
show ip route <prefix>     # Show routes for specific prefix
```
**Purpose**: Dump the routing table, including connected, static, and BGP-learned routes.

**When to use**:
- Verifying ECMP path count
- Checking route propagation
- Debugging routing issues

**Look for**: Multiple `nexthop via` entries indicating ECMP.

### Show BGP Summary
```bash
show ip bgp summary
```
**Purpose**: Summarize BGP sessions (state, prefixes, uptime) for quick routing-plane health checks.

**Example Output**:
```
Neighbor        V    AS   MsgRcvd   MsgSent   Up/Down    State/PfxRcd
10.1.1.1        4  65100      1234      1234  00:12:34   123
10.1.1.2        4  65100         0         0  00:00:00   Active
```

**Look for**: State should be numeric (prefix count), not "Active" or "Connect" (down).

### Show VRFs
```bash
show vrf
```
**Purpose**: List VRFs configured on the switch and their status.

**When to use**: Multi-tenant environments or traffic isolation scenarios.

---

## QoS, Buffers, and PFC

### Show QoS Configuration
```bash
show qos
show qos -h          # Help
show qos --help
```
**Purpose**: Display QoS configuration (scheduling, maps, policies) or built-in help for QoS commands.

### Show Buffer Configuration
```bash
show buffer configuration
show buffer profile
show buffer priority-group
```
**Purpose**: Inspect buffer profiles, allocations, and priority-group mappings to understand memory usage per traffic class.

**When to use**:
- Sizing buffers for lossless RDMA
- Troubleshooting buffer exhaustion

### Show Queue Counters
```bash
show queue counters
show queue counters Ethernet56      # Show counters for specific interface
show queue counters | grep UC3      # Filter for UC3 (RoCE queue)
```
**Purpose**: Show per-queue packet counts and drops.

**Example Output**:
```
admin@Rail1-S2:~$ show queue counters Ethernet56
      Port    TxQ    Counter/pkts    Counter/bytes    Drop/pkts    Drop/bytes    Pkts/s    Bytes/s    Bits/s
----------  -----  --------------  ---------------  -----------  ------------  --------  ---------  --------
Ethernet56    UC0            4120           753400            0             0         0          0         0
Ethernet56    UC1               0                0            0             0         0          0         0
Ethernet56    UC2               0                0            0             0         0          0         0
Ethernet56    UC3     52965146597  219799895633206            0             0         0          0         0
Ethernet56    UC4               0                0            0             0         0          0         0
Ethernet56    UC5               0                0            0             0         0          0         0
Ethernet56    UC6       597627999      45098973378            0             0         0          0         0
Ethernet56    UC7               0                0            2           180         0          0         0
Ethernet56    MC8               0                0            0             0         0          0         0
Ethernet56    MC9               0                0            0             0         0          0         0
Ethernet56   MC10               0                0            0             0         0          0         0
Ethernet56   MC11               0                0            0             0         0          0         0
```

**Critical**: **Drops should be 0** on lossless (UC) queues. Any drops indicate PFC failure or buffer overflow.

### Show Queue Watermarks
```bash
show queue watermark
show queue watermark unicast
```
**Purpose**: Display queue watermark levels to see peak buffer usage and potential congestion.

**When to use**: Understanding maximum queue depth reached during traffic bursts.

### Show Queue Configuration
```bash
show queue
```
**Purpose**: Summarize queues configured on interfaces, mapping to priorities and profiles.

### Show PFC Configuration
```bash
show pfc
show pfc priority
show pfc priority --help
```
**Purpose**: View global PFC settings and which priorities are configured as lossless.

**Example Output**:
```
Interface    Priority    Status
-----------  ----------  --------
Ethernet0    3           on
Ethernet0    4           on
```

### Show PFC Counters
```bash
show pfc counters
```
**Purpose**: Show PFC frame statistics per interface/priority to detect congestion signaling, deadlocks, or asymmetry.

**Note**: This command does **not** support filtering by interface argument (e.g., `show pfc counters Ethernet0` will fail). Use `grep` to filter:
```bash
show pfc counters | grep Ethernet0
```

**Example Output**:
```
Interface    Priority    RX Pause    TX Pause
-----------  ----------  ----------  ----------
Ethernet0    3           1234        0
Ethernet0    4           0           5678
```

**Interpretation**:
- **RX Pause > 0**: Downstream congestion (switch receiving backpressure)
- **TX Pause > 0**: Upstream congestion (switch sending backpressure)
- **Both high**: Potential PFC storm or deadlock

### Show Priority Group Mapping
```bash
show qos priority-group
```
**Purpose**: Display mapping between traffic priorities and buffer priority groups.

---

## WRED/ECN Configuration

### Create/Modify WRED Policy
```bash
configure terminal
qos wred-policy ROCE
  green minimum-threshold 256 maximum-threshold 1024 drop-probability 20
  ecn green
  exit
```
**Purpose**: Configure WRED/ECN policy named "ROCE" targeting specific queues.

**Parameters**:
- **minimum-threshold**: Queue depth to start ECN marking (in packets or cells)
- **maximum-threshold**: Queue depth for maximum marking/drop probability
- **drop-probability**: Percentage of packets to mark/drop above max threshold
- **ecn green**: Enable ECN marking instead of dropping

**Example Values** (400G, 10µs RTT):
```bash
qos wred-policy ROCE
  green minimum-threshold 256
  green maximum-threshold 1024
  green drop-probability 20
  ecn green
```

### Apply WRED Policy to Queue
```bash
configure terminal
interface range Ethernet 0-508
  queue 3 wred-policy ROCE
  exit
```
**Purpose**: Bind WRED profile to UC3 (RoCE) queue on interface range.

### View WRED Policy
```bash
show qos wred-policy ROCE
```
**Purpose**: Display configured WRED thresholds and ECN settings.

---

## Priority Flow Control (PFC) Configuration

### Enable PFC on Priorities
```bash
configure terminal
interface range Ethernet 0-508
  priority-flow-control priority 3
  priority-flow-control priority 4
  exit
```
**Purpose**: Enable PFC on priorities 3 and 4 (lossless RoCE traffic) on interface range.

### Configure PFC Watchdog
```bash
configure terminal
interface range Ethernet 0-508
  priority-flow-control watchdog action drop
  priority-flow-control watchdog on detect-time 200 restore-time 400
  exit
```
**Purpose**: Configure PFC watchdog to detect deadlocks and recover.

**Parameters**:
- **action drop**: Drop traffic on deadlock detection (alternative: `alert`)
- **detect-time**: Milliseconds to declare deadlock (e.g., 200ms)
- **restore-time**: Milliseconds to wait before re-enabling PFC (e.g., 400ms)

### Apply QoS Maps
```bash
configure terminal
interface range Ethernet 0-508
  qos-map pfc-priority-queue ROCE
  qos-map pfc-priority-pg ROCE
  exit
```
**Purpose**: Bind PFC priorities to queues and priority-groups using the ROCE map.

### Disable PFC and Watchdog Global
```bash
sonic-cli -c "configure terminal" \
  -c "interface range Ethernet 0-588" \
  -c "no qos-map pfc-priority-pg" \
  -c "no priority-flow-control priority" \
  -c "no priority-flow-control watchdog action" \
  -c "no priority-flow-control watchdog on-detect-time" \
  -c "no priority-flow-control watchdog restore-time" \
  -c "end" \
  -c "write memory"
```
**Purpose**: Programmatically disable all PFC and PFC Watchdog features on all interfaces in a single command line. This is useful for quickly ensuring a "clean slate" or reverting to Lossy mode across the entire switch without entering interactive mode.

### Remove PFC Configuration
```bash
configure terminal
interface range Ethernet 0-508
  no priority-flow-control priority 3
  no qos-map pfc-priority-queue
  exit
```
**Purpose**: Remove PFC settings from interfaces.

---

## ARS Adaptive Routing

### Show ARS Configuration
```bash
show ars
```
**Purpose**: Show Adaptive Routing (ARS) configuration and status, including which objects and modes are active.

**Example Output**:
```
ARS Status: Enabled
ARS Mode: flowlet-quality
Flowlet Timeout: 512 µs
```

### Configure ARS Object
```bash
configure terminal
ars object default
  mode flowlet-quality
  exit
```
**Purpose**: Configure the default ARS object with routing behavior.

**ARS Modes**:
| Mode | Description | Use Case |
|------|-------------|----------|
| **fixed** | Static ECMP hashing | Default, predictable |
| **packet-random** | Per-packet random spray | Maximum entropy, causes reordering |
| **packet-quality** | Per-packet based on link quality | Better than random, still reorders |
| **flowlet-quality** | Flow-aware with quality metrics | **Recommended for RoCE** (avoids reordering) |

### Configure ARS Route-Map
```bash
configure terminal
route-map ars-map permit 10
  set ars-object default
  exit
```
**Purpose**: Create route-map to attach ARS object to traffic flows.

### Bind ARS to Interfaces
```bash
configure terminal
interface range Ethernet 0-508
  ars bind default
  exit
```
**Purpose**: Bind the default ARS object to interface range so traffic uses adaptive routing.

**Best Practice**: Only bind ARS on **inter-switch links** (leaf↔spine), **NOT** on host-facing ports.

### Remove ARS Configuration
```bash
configure terminal
route-map ars-map permit 10
  no set ars-object
  exit
```

---

## Monitoring and Diagnostics

### Clear Counters

#### Clear Interface Counters
```bash
sonic-clear counters
```
**Purpose**: Clear generic interface counters on all ports.

#### Clear Queue Counters
```bash
sonic-clear queuecounters
```
**Purpose**: Reset all queue counters to zero.

#### Clear PFC Counters
```bash
sonic-clear pfccounters
```
**Purpose**: Clear PFC counters across interfaces and priorities.

#### Clear QoS Counters
```bash
sonic-clear qos counters
```
**Purpose**: Reset QoS-related counters (e.g., WRED drops).

**When to use**: Before test runs to get clean baseline measurements.

### Real-Time Monitoring with Watch
```bash
watch '<command>'
watch -n 1 'show pfc counters'              # Update every 1 second
watch 'show queue counters | grep UC3'      # Monitor UC3 queue
watch 'show interfaces counters rate | grep Ethernet0'
```
**Purpose**: Re-run a show command periodically for real-time monitoring during experiments.

**Default interval**: 2 seconds
**Custom interval**: `-n <seconds>`

**Examples**:
```bash
# Monitor PFC activity in real-time
watch -n 1 'show pfc counters | grep -v "^Interface"'

# Monitor queue drops on UC3
watch 'show queue counters | grep UC3'

# Monitor interface rates for specific ports
watch 'show interfaces counters rate | grep -E "Ethernet(0|4|8|12)"'
```

### Filtered Monitoring
```bash
show interfaces counters rate | grep -E "Ethernet(0|4|8)"
show queue counters | grep UC3
show pfc counters | awk '$3 > 0 || $4 > 0'    # Show only interfaces with PFC activity
```
**Purpose**: Filter output to specific interfaces, queues, or conditions for focused analysis.

---

## Show ECN Statistics
```bash
show ecn
show ecn -h
show ecn ?
```
**Purpose**: Display ECN configuration and counters, or get help for ECN-related commands.

**When to use**: Verifying ECN marking rates under congestion, validating DCQCN tuning.

---

## Platform and IPMI

### Show IPMI LAN Configuration
```bash
ipmitool lan print
ipmitool lan print 1
sudo ipmitool lan print
```
**Purpose**: Query BMC/IPMI LAN configuration such as IP, gateway, and MAC from the switch platform.

**Example Output**:
```
IP Address              : 10.255.255.10
Subnet Mask             : 255.255.255.0
Default Gateway IP      : 10.255.255.1
MAC Address             : aa:bb:cc:dd:ee:ff
```

**When to use**: Out-of-band management troubleshooting, verifying IPMI network settings.

---

## Quick Reference: Common Workflows

### Workflow 1: Baseline Traffic Measurement
```bash
# Clear all counters
sonic-clear counters
sonic-clear queuecounters
sonic-clear pfccounters

# Wait for traffic...
sleep 60

# Collect measurements
show interfaces counters rate
show queue counters | grep UC3
show pfc counters
```

### Workflow 2: Validate Lossless RoCE Configuration
```bash
# Check PFC is enabled on priority 3 & 4
show pfc priority

# Verify WRED policy
show qos wred-policy ROCE

# Check ARS mode
show ars

# Verify no queue drops
show queue counters | grep UC

# Check for PFC activity (should be minimal)
show pfc counters
```

### Workflow 3: Backup and Edit Config DB
```bash
# Backup current config
sudo cp /etc/sonic/config_db.json /etc/sonic/config_db.json.backup

# Edit config
sudo vi /etc/sonic/config_db.json

# Validate JSON syntax (optional, if jq available)
sudo cat /etc/sonic/config_db.json | jq '.' > /dev/null

# Reload configuration
sudo config reload -y

# Verify changes
show qos wred-policy ROCE
show pfc priority
```

### Workflow 4: Troubleshoot High PFC Activity
```bash
# Identify interfaces with PFC storms
show pfc counters | awk 'NR==1 || $3 > 1000 || $4 > 1000'

# Check queue occupancy
show queue watermark unicast

# Look for errors on interfaces
show interfaces counters errors

# Check buffer configuration
show buffer priority-group
show buffer profile
```

### Workflow 5: Monitor Test Run in Real-Time
```bash
# Terminal 1: Monitor PFC
watch -n 1 'show pfc counters | grep -v "^Interface"'

# Terminal 2: Monitor UC3 queue
watch 'show queue counters | grep UC3'

# Terminal 3: Monitor interface rates
watch 'show interfaces counters rate | grep -E "Ethernet(0|4|8)"'

# After test: Check for any drops or errors
show queue counters | grep UC
show pfc counters
show interfaces counters errors
```

---

## Best Practices

### Configuration Management
1. **Always backup** before editing `config_db.json`
2. **Use `sonic-cli` for standard changes** instead of manual JSON editing
3. **Test in staging** before applying to production
4. **Save configs** with `write memory` after successful changes
5. **Version control** configs in Git with timestamps

### Monitoring
1. **Clear counters** before baseline measurements
2. **Use `watch`** for real-time monitoring during tests
3. **Set up telemetry** for continuous observability
4. **Define SLOs** for PFC, drops, and errors
5. **Automate validation** with scripts or Ansible

### QoS and PFC
1. **Enable PFC only on needed priorities** (e.g., 3 & 4), not all 8
2. **Configure PFC watchdog** to prevent deadlocks
3. **Size buffers analytically** based on RTT × Bandwidth
4. **Derive WRED thresholds** from BDP calculations
5. **Apply settings consistently** across leaf/spine/superspine

### ARS Adaptive Routing
1. **Use `flowlet-quality`** for RoCE fabrics
2. **Bind ARS only to inter-switch links**, not host ports
3. **Test before production** to validate no packet reordering
4. **Monitor convergence** time under link failures

### Troubleshooting
1. **Start with physical layer** (links, transceivers)
2. **Verify routing next** (BGP, ECMP paths)
3. **Check for congestion** (PFC, queue drops)
4. **Validate config consistency** across fabric tiers
5. **Use detailed logs** when counters don't explain issues

---

## Command Cheat Sheet

### Quick Diagnostics
```bash
# Health check
show version
show interfaces status
show ip bgp summary
show pfc counters
show queue counters

# Clear baselines
sonic-clear counters
sonic-clear queuecounters
sonic-clear pfccounters

# Real-time monitoring
watch 'show pfc counters'
watch 'show queue counters | grep UC3'
```

### Configuration Snippets

#### Enable Lossless RoCE on All Ports
```bash
configure terminal
interface range Ethernet 0-508
  priority-flow-control priority 3
  priority-flow-control priority 4
  priority-flow-control watchdog action drop
  priority-flow-control watchdog on detect-time 200 restore-time 400
  qos-map pfc-priority-queue ROCE
  queue 3 wred-policy ROCE
  exit
write memory
```

#### Configure ARS Flowlet-Quality
```bash
configure terminal
ars object default
  mode flowlet-quality
  exit
route-map ars-map permit 10
  set ars-object default
  exit
interface range Ethernet 0-508
  ars bind default
  exit
write memory
```

---

## Further Reading

- **SONiC Documentation**: https://github.com/sonic-net/SONiC/wiki
- **FRR Routing Suite**: https://docs.frrouting.org/
- **RoCEv2 Lossless Design**: RDMA Consortium Best Practices
- **PFC Deep Dive**: IEEE 802.1Qbb Priority-based Flow Control
- **ECN/DCQCN**: RFC 3168 (ECN), RFC 8257 (Data Center TCP)

---

**Document Version**: 1.0
**Last Updated**: 2025-12-27
**Maintained By**: Network Engineering Team
-e 

FILE: ./docs/README.md
---
# Documentation

This directory contains detailed guides, architecture documents, and reference materials for the Scaleout Utilities suite.

## Guides

### AI-NIC / Host Networking
*   **[`AINIC_INSTALL.md`](AINIC_INSTALL.md)**: Installation and setup guide for AMD AI-NICs.
*   **[`AINIC_UPGRADE.md`](AINIC_UPGRADE.md)**: Procedures for upgrading AI-NIC firmware and drivers.
*   **[`AINIC_TEST.md`](AINIC_TEST.md)**: Validation and testing procedures for host networking.
*   **[`AINIC_DEBUG.md`](AINIC_DEBUG.md)**: Troubleshooting guide for common AI-NIC issues.
*   **[`NET_DEBUG.md`](NET_DEBUG.md)**: Handbook for the `net_debug` host diagnostic tool.

### Switch & Fabric
*   **[`SWITCH_GUIDE.md`](SWITCH_GUIDE.md)**: Comprehensive guide to Switch configuration, design, and optimization.
*   **[`SWITCH_DEBUG.md`](SWITCH_DEBUG.md)**: Handbook for the `switch_debug` diagnostic toolsuite.
*   **[`SWITCH_CONFIG.md`](SWITCH_CONFIG.md)**: Reference for the switch configuration generator and templates.
*   **[`SWITCH_CONFIG_SPEC.md`](SWITCH_CONFIG_SPEC.md)**: Specification for the switch config YAML schema.
*   **[`SWITCH_COMPARE.md`](SWITCH_COMPARE.md)**: Guide to using the config comparison tool.
*   **[`SONIC_COMMANDS.md`](SONIC_COMMANDS.md)**: Cheatsheet of useful SONiC CLI commands.

### Architecture & Discovery
*   **[`FABRIC_DISCOVERY.md`](FABRIC_DISCOVERY.md)**: Documentation for the fabric discovery and topology mapping engine.
*   **[`FABRIC_ANALYZER.md`](FABRIC_ANALYZER.md)**: Guide to the fabric analysis and reporting tools.
*   **[`TELEMETRY_PRD.md`](TELEMETRY_PRD.md)**: Product Requirement Document for telemetry features.
-e 

FILE: ./project-instructions.md
---
# Project Instructions for Python, Bash, and AMD/ROCm Development

## Overview
This project focuses on developing HPC and AI solutions using Python and Bash targeting AMD GPUs via the ROCm platform. The codebase includes:
- **Python Modules**: Python modules for ML, data processing, and ROCm SDK integration
- **Bash Scripts**: Bash scripts for environment setup, builds, and system diagnostics
- **ROCm Libraries**: Use of ROCm libraries like hip, MIOpen, RCCL, and rocm-llvm-python bindings for performance-critical paths

## Coding Standards
- **Python Style**: Follow PEP 8 for Python code style and use `black` for auto-formatting.
- **Naming Conventions**: Use clear, descriptive function and variable names reflecting HPC and ROCm concepts.
- **Bash Standards**: Bash scripts should use `set -euo pipefail` and be POSIX compliant where possible.
- **Bash Variable Placeholders**: When documenting bash commands with placeholder variables, always use `${VARIABLE_NAME}` format instead of `<variable>` format. This maintains consistency with bash variable expansion syntax and avoids confusion with shell operators.
- **Modularity**: Modularize code to separate kernel programming, host-side orchestration, and utility scripting.
- **ROCm Documentation**: Document complex ROCm interactions and kernel launches inline with references to AMD ROCm programming guide.

## Security Best Practices
- **Secret Management**: Never commit API keys, passwords, or tokens. Use `.env` files (added to `.gitignore`) and `python-dotenv` for local development.
- **Input Validation**: Validate all external inputs in Bash scripts and Python functions to prevent injection attacks.
- **Least Privilege**: Run scripts and services with the minimum necessary permissions. Avoid using `sudo` unless explicitly required for system configuration.

## Error Handling Standards
- **Bash**: Use `trap` to catch signals and clean up temporary files. Ensure `set -euo pipefail` is used.
- **Python**: Use specific `try-except` blocks. Avoid bare `except:` clauses. Log errors with context using the `logging` module, not `print`.

## Documentation Standards
- **Python**: Use Google Style docstrings for all functions, classes, and modules.
- **Bash**: Include a header in every script describing its purpose, usage, arguments, and dependencies.
- **README**: Every directory should have a `README.md` explaining its contents and how to run the code within.

## AI Coding Best Practices
- **TDD**: Use test-driven development: Start new features and bug fixes by adding or extending unit or integration tests.
- **Incremental Changes**: Keep AI edits small and incremental; confirm via test runs and CI before large merges.
- **Commit Habits**: Commit often with clear messages specifying feature or fix purpose.
- **Plan Review**: Require plan review when using AI agents for multi-file or architectural changes, especially with ROCm device-specific optimizations.

## Git Workflow & Version Control
- **Conventional Commits**: Use the Conventional Commits specification (e.g., `feat:`, `fix:`, `docs:`, `chore:`) for clear history.
- **Branching**: Create feature branches from `main`. Keep branches short-lived.
- **Review**: All code changes must go through a pull request (PR) review process.

## Environment Setup
- **ROCm Path**: ROCm installation path: `/opt/rocm`
- **Python Env**: Python environment: Use Python 3.10+ with `venv`. Install dependencies via `pip install -r requirements.txt`.
- **Dependency Management**: Pin all package versions in `requirements.txt` to ensure reproducibility. Use `pip-tools` or `pip freeze` to generate lock files.
- **Libraries**: Expected libraries: `rocm-llvm-python`, `torch` (PyTorch ROCm variant), `onnxruntime-rocm`
- **Environment Variables**: Bash scripts expect environment variables like `ROCM_PATH`, `HIP_PATH`, and `PYTORCH_ROCM_ARCH` to be set appropriately.

## Testing and Validation
- **Unit Tests**: Unit tests located in `/tests/python` (if applicable).
- **Bash Tests**: Bash script tests (if applicable).
- **CI/CD**: Use continuous integration workflows with ROCm-enabled runners for test coverage.
- **Metrics**: GPU utilization and performance benchmarks must be reported and reviewed alongside code changes.

## Performance Profiling
- **Tools**: Use `rocprof` for low-level GPU profiling and `omniperf` for comprehensive performance analysis.
- **Benchmarking**: Establish baselines before optimization. Record metrics (throughput, latency, memory usage) for every significant change.

## Common Commands
- **Activate Venv**: Activate Python venv: `source .venv/bin/activate`
- **Python Tests**: Run Python tests: `pytest tests/python`
- **Bash Tests**: Run Bash tests: `bats tests/scripts`
- **Build & Run**: Build and run ROCm projects: `bash scripts/all.sh && ./run_app`
- **GPU Status**: Check GPU status: `rocminfo` and `rocm-smi`

## References
- **ROCm Guide**: ROCm Programming Guide: https://rocm.docs.amd.com/en/latest/
- **Python Bindings**: rocm-llvm-python bindings: https://github.com/ROCm/rocm-llvm-python
- **PyTorch ROCm**: PyTorch ROCm platform: https://pytorch.org/get-started/locally/
- **Best Practices**: AMD HPC and kernel programming best practices

## Workflow Notes
- **Branch Strategy**: Keep source branches short-lived, and merge only after all tests pass.
- **Code Reviews**: Use code reviews to validate GPU-specific optimizations and AI-generated code.
- **Maintenance**: Regularly update this file with new tooling or platform changes.


-e 

FILE: ./results/fabric_discovery/fabric_validation.md
---
# Fabric Validation & Recommendations 

**Generated**: 2026-01-11 13:30:28

---

## Executive Summary

### Fabric Efficiency

155.6% (112/72 leaf-spine links active)

### Validation Checks Performed

| Check Category | Status | Pass | Warn | Fail | Details |
|---|---|---|---|---|---|
| Physical Layer (Speed, FEC, Errors) | ✅ PASS | 0 | - | 0 | See [Physical Layer Validation](#physical-layer-validation) |
| Missing Links | ✅ PASS | - | - | 0 | See [Missing Links](#missing-links) |
| Cable Swap Detection | ❌ FAIL (14) | - | - | 14 | See [Cable Swap Analysis](#cable-swap-analysis) |
| Architecture & Rail Topology | ✅ PASS | 1 | - | 0 | See [Rail Topology](#rail-topology) |
| Topology Consistency (Graph Rules) | ✅ PASS | 0 | - | 0 | See [Topology Consistency](#topology-consistency) |
| Rail Balance Analysis | ⚠️ WARN | 2 | 2 | 0 | See [Rail Balance Analysis](#rail-balance-analysis) |
| Capacity & Oversubscription | ⚠️ WARN | 2 | 2 | 0 | See [Capacity & Oversubscription](#capacity--oversubscription) |
| IP Configuration | ⚠️ WARN (18) | - | 18 | - | See [IP Configuration](#ip-configuration) |
| BGP Routing Sessions | ❌ FAIL | 0 | 5 | 1 | See [BGP Configuration](#bgp-configuration) |
| Congestion Audit (DCQCN) | ⚠️ SKIP | - | 1 | - | See [Congestion Audit](#congestion-audit) |

### Rail Status Summary

| Rail | Leaf-Spine Status | Spine-SS Status | Host Balance | Links (Act/Exp) |
|---|---|---|---|---|
## Topology Validation Summary

| Check ID | Connection | Expected | Actual | Status | Details |
|---|---|---|---|---|---|
| LS-001 | Rail1-L1 ↔ Rail1-S1 | 8 | 14 | ⚠️ WARN | Unexpected: ['Ethernet308', 'Ethernet296', 'Ethernet288', 'Ethernet300', 'Ethernet292', 'Ethernet304'] |
| LS-002 | Rail1-L1 ↔ Rail1-S2 | 8 | 14 | ⚠️ WARN | Unexpected: ['Ethernet360', 'Ethernet364', 'Ethernet356', 'Ethernet348', 'Ethernet344', 'Ethernet352'] |
| LS-003 | Rail1-L2 ↔ Rail1-S1 | 10 | 14 | ⚠️ WARN | Unexpected: ['Ethernet308', 'Ethernet304', 'Ethernet300', 'Ethernet296'] |
| LS-004 | Rail1-L2 ↔ Rail1-S2 | 10 | 14 | ⚠️ WARN | Unexpected: ['Ethernet360', 'Ethernet352', 'Ethernet364', 'Ethernet356'] |
| LS-005 | Rail2-L1 ↔ Rail2-S1 | 8 | 14 | ⚠️ WARN | Unexpected: ['Ethernet308', 'Ethernet296', 'Ethernet288', 'Ethernet300', 'Ethernet292', 'Ethernet304'] |
| LS-006 | Rail2-L1 ↔ Rail2-S2 | 8 | 14 | ⚠️ WARN | Unexpected: ['Ethernet360', 'Ethernet364', 'Ethernet356', 'Ethernet348', 'Ethernet344', 'Ethernet352'] |
| LS-007 | Rail2-L2 ↔ Rail2-S1 | 10 | 14 | ⚠️ WARN | Unexpected: ['Ethernet308', 'Ethernet304', 'Ethernet300', 'Ethernet296'] |
| LS-008 | Rail2-L2 ↔ Rail2-S2 | 10 | 14 | ⚠️ WARN | Unexpected: ['Ethernet360', 'Ethernet352', 'Ethernet364', 'Ethernet356'] |
| SS-001 | Rail1-S1 ↔ SSP1 | 18 | 18 | ✅ PASS | OK |
| SS-002 | Rail1-S2 ↔ SSP2 | 18 | 18 | ✅ PASS | OK |
| SS-003 | Rail2-S1 ↔ SSP1 | 18 | 18 | ✅ PASS | OK |
| SS-004 | Rail2-S2 ↔ SSP2 | 18 | 18 | ✅ PASS | OK |
| Rail1 | ✅ | ✅ | ⚠️ | 56 / 36 |
| Rail2 | ✅ | ✅ | ⚠️ | 56 / 36 |

---

## Validation Checks 

### Physical Layer Validation

✅ **No Action Required**: All links have matching speed, FEC settings, and no errors detected.

### Missing Links

✅ **No Action Required**: All expected links are present and operational.

### Cable Swap Analysis

The following table details specific cable misconfigurations where the physical connection does not match the expected design.

**Validation Rules:**
- **Rail 1 Alignment**: Expects `ionic_4`, `ionic_5`, `ionic_7`, `ionic_8`
- **Rail 2 Alignment**: Expects `ionic_0`, `ionic_1`, `ionic_2`, `ionic_3`
- **Leaf Group**: Host IP `172.<RailID><PodID>.<LeafGroup>.<HostID>` must match the switch suffix (e.g. `.1` -> `L1`).

**Physical Interface Layout (AMD MI355X Servers):**
- `enp9s0` is the **leftmost** interface when viewing the server from the rear
- `enp233s0` is the **rightmost** interface when viewing the server from the rear
- This helps identify which physical cable to swap during troubleshooting

| Host Link | RDMA Port | Current Link | Recommended Link |
|---|---|---|---|
| amd-mi355x-des2-1:enP1p10s0 | ionic_4 | Rail2-L2.8:Ethernet28 | Rail1-L2.8:Ethernet28 |
| amd-mi355x-des2-1:enP1p214s0 | ionic_7 | Rail2-L2.6:Ethernet20 | Rail1-L2.6:Ethernet20 |
| amd-mi355x-des2-1:enP1p56s0 | ionic_5 | Rail2-L2.7:Ethernet24 | Rail1-L2.7:Ethernet24 |
| amd-mi355x-des2-1:enp172s0 | ionic_2 | Rail1-L2.5:Ethernet16 | Rail2-L2.5:Ethernet16 |
| amd-mi355x-des2-1:enp217s0 | ionic_3 | Rail1-L2.6:Ethernet20 | Rail2-L2.6:Ethernet20 |
| amd-mi355x-des2-1:enp58s0 | ionic_1 | Rail1-L2.7:Ethernet24 | Rail2-L2.7:Ethernet24 |
| amd-mi355x-des2-1:enp6s0 | ionic_0 | Rail1-L2.8:Ethernet28 | Rail2-L2.8:Ethernet28 |
| amd-mi355x-des2-2:enP1p10s0 | ionic_4 | Rail2-L2.4:Ethernet12 | Rail1-L2.4:Ethernet12 |
| amd-mi355x-des2-2:enP1p214s0 | ionic_7 | Rail2-L2.2:Ethernet4 | Rail1-L2.2:Ethernet4 |
| amd-mi355x-des2-2:enP1p56s0 | ionic_5 | Rail2-L2.3:Ethernet8 | Rail1-L2.3:Ethernet8 |
| amd-mi355x-des2-2:enp172s0 | ionic_2 | Rail1-L2.1:Ethernet0 | Rail2-L2.1:Ethernet0 |
| amd-mi355x-des2-2:enp217s0 | ionic_3 | Rail1-L2.2:Ethernet4 | Rail2-L2.2:Ethernet4 |
| amd-mi355x-des2-2:enp58s0 | ionic_1 | Rail1-L2.3:Ethernet8 | Rail2-L2.3:Ethernet8 |
| amd-mi355x-des2-2:enp6s0 | ionic_0 | Rail1-L2.4:Ethernet12 | Rail2-L2.4:Ethernet12 |

**💡 Recommendations**:
1. **Physical Cable Swaps**: For each entry above, physically swap the cable from the 'Current Link' to the 'Recommended Link'
2. **Verification**: After swapping, verify with `ip addr` and `ibstat` that IP and RDMA device align correctly
3. **Documentation**: Update physical cable documentation to reflect correct topology
4. **Root Cause**: If swaps are frequent, review initial cabling process and labeling standards

### Architecture & Rail Topology

Analysis of architecture Type (Rail-Only vs Standard) and Multi-Plane consistency.

| Check | Status | Details |
|---|---|---|
| Architecture | ✅ PASS | Standard Leaf-Spine (4 spines) |
### Topology Consistency

✅ **No Action Required**: Topology graph is consistent with rules.

### Rail Balance Analysis

**Issue**: Host distribution is uneven across leaf switches.

| Leaf | Expected Hosts | Actual Hosts | Status |
|---|---|---|---|
| Rail1-L2 | 6 | **7** | ⚠️ IMBALANCED |
| Rail2-L2 | 6 | **7** | ⚠️ IMBALANCED |

**💡 Recommendations**:
1. **Redistribute Hosts**: Move host connections to achieve target of ? hosts per leaf
2. **Verify Topology**: Ensure physical cabling matches the intended design
3. **Check LLDP**: Confirm LLDP neighbors report correct switch connections
4. **Impact Assessment**: Imbalanced distribution may affect failover capacity and bandwidth

### Capacity & Oversubscription

| Tier | Device | Uplink BW | Downlink BW | Ratio | Status |
|---|---|---|---|---|---|
| Leaf | Rail1-L1 | 11200G | 9600G | 0.86:1 | ℹ️ INFO (0.9:1 Undersubscribed) |
| Leaf | Rail1-L2 | 11200G | 11200G | 1.00:1 | ✅ PASS (1:1) |
| Leaf | Rail2-L1 | 11200G | 9600G | 0.86:1 | ℹ️ INFO (0.9:1 Undersubscribed) |
| Leaf | Rail2-L2 | 11200G | 11200G | 1.00:1 | ✅ PASS (1:1) |

**💡 Status**: All devices have adequate capacity with no oversubscription. No changes needed.

### IP Configuration

| Issue | Device | Description | Severity |
|---|---|---|---|
| ️ RDMA/IP Mismatch | amd-mi355x-ses2-1:enp233s0 | RDMA ionic_6 maps to Subnet 1 but IP is 172.33.1.0 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi350x-ses2-1:enp233s0 | RDMA ionic_6 maps to Subnet 1 but IP is 172.33.1.8 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enp58s0 | RDMA ionic_1 maps to Subnet 65 but IP is 172.33.2.4 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enp6s0 | RDMA ionic_0 maps to Subnet 65 but IP is 172.33.2.6 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enp172s0 | RDMA ionic_2 maps to Subnet 65 but IP is 172.33.2.0 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enp217s0 | RDMA ionic_3 maps to Subnet 65 but IP is 172.33.2.2 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enp58s0 | RDMA ionic_1 maps to Subnet 65 but IP is 172.33.2.12 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enp6s0 | RDMA ionic_0 maps to Subnet 65 but IP is 172.33.2.14 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enp172s0 | RDMA ionic_2 maps to Subnet 65 but IP is 172.33.2.8 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enp217s0 | RDMA ionic_3 maps to Subnet 65 but IP is 172.33.2.10 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enP1p56s0 | RDMA ionic_5 maps to Subnet 33 but IP is 172.65.2.4 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enP1p10s0 | RDMA ionic_4 maps to Subnet 33 but IP is 172.65.2.6 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enP1p169s0 | RDMA ionic_6 maps to Subnet 1 but IP is 172.65.2.0 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enP1p214s0 | RDMA ionic_7 maps to Subnet 33 but IP is 172.65.2.2 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enP1p56s0 | RDMA ionic_5 maps to Subnet 33 but IP is 172.65.2.12 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enP1p10s0 | RDMA ionic_4 maps to Subnet 33 but IP is 172.65.2.14 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enP1p169s0 | RDMA ionic_6 maps to Subnet 1 but IP is 172.65.2.8 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enP1p214s0 | RDMA ionic_7 maps to Subnet 33 but IP is 172.65.2.10 (Subnet 65) | Warning |

**💡 Recommendations**:
1. Check the netplan configuration (`/etc/netplan/*.yaml`) to ensure:
   - Correct mapping between MAC addresses and interface names
   - Proper IP address assignment to each interface
   - Consistent NIC card ordering is maintained across all hosts
2. Verify RDMA device to subnet mappings align with `fabric_rules.yaml`
3. Consider using fixed MAC addresses in netplan to prevent interface name changes after reboots

### Congestion Audit (DCQCN/PFC)

Audit of Flow Control, ECN thresholds, and Headroom calculations.

| Check | Status | Details |
|---|---|---|
| DCQCN Audit | ⚠️ SKIP | ECN thresholds not captured |
### BGP Configuration

Validation of BGP routing session health across spine and superspine switches.

> [!WARNING]
> Unconfigured or idle BGP sessions will severely impact load distribution across ECMP paths, leading to congestion, packet drops, and degraded application performance. All fabric uplinks should have active BGP sessions established.

| Device | Status | Total Sessions | Established | Idle/Unconfigured | Details |
|---|---|---|---|---|---|
| Rail1-S1 | ⚠️ WARN | 46 | 46 | 8 | 46/46 established, 8 unconfigured (AS 0) |
| Rail1-S2 | ⚠️ WARN | 54 | 46 | 8 | 46/54 established, 8 unconfigured (AS 0) |
| Rail2-S1 | ⚠️ WARN | 54 | 46 | 8 | 46/54 established, 8 unconfigured (AS 0) |
| Rail2-S2 | ⚠️ WARN | 54 | 46 | 8 | 46/54 established, 8 unconfigured (AS 0) |
| SSP1 | ⚠️ WARN | 36 | 36 | 16 | 36/36 established, 16 unconfigured (AS 0) |
| SSP2 | ❌ FAIL | 52 | 36 | 16 | 36/52 established (69%), 16 unconfigured |

**💡 Recommendations:**

1. **Configure Missing BGP Neighbors**: Interfaces showing `AS 0` indicate unconfigured BGP sessions
   - Review BGP configuration: `vtysh -c 'show run bgp'`
   - Verify peer IP addresses and AS numbers
   - Check interface IP configuration: `show ip interface`

2. **Troubleshoot Idle Sessions**: Active BGP peers stuck in Idle state
   - Verify IP connectivity to peer: `ping <peer-ip>`
   - Check BGP daemon status: `docker ps | grep bgp`
   - Review BGP logs: `show logging | grep -i bgp`
   - Confirm no firewall blocking TCP port 179

3. **Impact Assessment**:
   - **Load Distribution**: Missing BGP sessions reduce available ECMP paths
   - **Packet Drops**: Traffic concentrated on fewer links causes congestion
   - **Performance**: Application latency increases due to buffer fills
   - **Resilience**: Network has reduced redundancy in case of link failures

4. **Verification After Fix**:
   - Confirm sessions are established: `vtysh -c 'show ip bgp summary'`
   - Verify route exchange: `vtysh -c 'show ip bgp neighbors <peer> routes'`
   - Check ECMP path count: `ip route show | grep nexthop`
   - Monitor link utilization: `show interfaces counters rates`


---

## Conclusion: Prioritized Action Checklist

✅ **No action items** - All validation checks passed!
-e 

FILE: ./results/fabric_discovery/fabric_details.md
---
# Fabric Topology Details

**Generated**: 2026-01-06 05:13:15

## Topology Overview

- **Rail**
  - 2 rails; each rail has 2 leafs and 2 spines.
- **Leaf**
  - Each leaf connects to both spines in its rail.
  - Leaf L1 uses spine ports 1–4 (2 links per port).
  - Leaf L2 uses spine ports 8–12 (2 links per port).
- **Spine**
  - Each spine connects to its superspine on 9 superspine ports (per rail).
  - Uses spine ports 33–41 for uplinks.
- **SuperSpine**
  - SSP1 carries Rail1 on ports 1–9 and Rail2 on 15–23.
  - SSP2 mirrors this for the second spine of each rail.
- **Host**
  - Each host has 4 links per rail.
  - Consistent mapping of server index → leaf ports on both rails (ports 1–8 for servers 1–4, ports 9–10 additionally for server5 on L2).

## Devices and roles

| Type | Name |
|---|---|
| Rail | Rail1, Rail2 |
| Leaf | Rail1–2-L1, Rail1–2-L2 |
| Spine | Rail1–2-S1, Rail1–2-S2 |
| SuperSpine | SSP1–2 |
| Host | amd-mi355x-1, amd-mi355x-2, amd-mi355x-3, amd-mi355x-4, amd-mi355x-5, amd-mi355x-6, amd-mi355x-7, amd-mi355x-8, amd-mi355x-9, amd-mi355x-des2-1, amd-mi355x-des2-2, amd-mi350, 355x-ses2-1 |

## Leaf–spine links per rail

### Per-rail summary

| Rail | Leaf | Spine | Links | Leaf host-ports used | Spine ports used | Pattern description |
|---|---|---|---|---|---|---|
| Rail1 | Rail1-L1 | Rail1-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail1 | Rail1-L1 | Rail1-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail1 | Rail1-L2 | Rail1-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |
| Rail1 | Rail1-L2 | Rail1-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |
| Rail2 | Rail2-L1 | Rail2-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail2 | Rail2-L1 | Rail2-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail2 | Rail2-L2 | Rail2-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |
| Rail2 | Rail2-L2 | Rail2-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |

### Totals

| Rail | Total leaf–spine links |
|---|---|
| Rail1 | 56 |
| Rail2 | 56 |
| All | 112 |

## Spine–superspine links

### Per-spine summary

| Spine | SuperSpine | Links | Spine ports used (dup) | SuperSpine ports used (dup) | Rail |
|---|---|---|---|---|---|
| Rail1-S1 | SSP1 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1 |
| Rail1-S2 | SSP2 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1 |
| Rail2-S1 | SSP1 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2 |
| Rail2-S2 | SSP2 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2 |

### Superspine port allocation

| SuperSpine | Rail | Port range used | Source spines |
|---|---|---|---|
| SSP1 | Rail1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1-S1 |
| SSP1 | Rail2 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2-S1 |
| SSP2 | Rail1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1-S2 |
| SSP2 | Rail2 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2-S2 |

### Totals

| Rail | Total spine–superspine links |
|---|---|
| Rail1 | 36 |
| Rail2 | 36 |
| All | 72 |

## Leaf–host links

### Per-leaf summary

| Leaf | Hosts covered | Leaf ports used | Links | Rail |
|---|---|---|---|---|
| Rail1-L1 | amd-mi355x-1, amd-mi355x-3, amd-mi355x-5, amd-mi355x-7, amd-mi350, 355x-ses2-1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92 | 24 | Rail1 |
| Rail1-L2 | amd-mi355x-2, amd-mi355x-4, amd-mi355x-6, amd-mi355x-8, amd-mi355x-9, amd-mi355x-des2-1, amd-mi355x-des2-2 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 | 28 | Rail1 |
| Rail2-L1 | amd-mi355x-1, amd-mi355x-3, amd-mi355x-5, amd-mi355x-7, amd-mi350, 355x-ses2-1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92 | 24 | Rail2 |
| Rail2-L2 | amd-mi355x-2, amd-mi355x-4, amd-mi355x-6, amd-mi355x-8, amd-mi355x-9, amd-mi355x-des2-1, amd-mi355x-des2-2 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 | 28 | Rail2 |

### Per-host pattern (logical)

| Host | Rail1 leafs/ports | Rail2 leafs/ports | Links per host |
|---|---|---|---|
| amd-mi350x-ses2-1 | Rail1-L1: 16, 20, 24, 28 | Rail2-L1: 16, 20, 24, 28 | 8 |
| amd-mi355x-1 | Rail1-L1: 32, 36, 40, 44 | Rail2-L1: 32, 36, 40, 44 | 8 |
| amd-mi355x-2 | Rail1-L2: 32, 36, 40, 44 | Rail2-L2: 32, 36, 40, 44 | 8 |
| amd-mi355x-3 | Rail1-L1: 48, 52, 56, 60 | Rail2-L1: 48, 52, 56, 60 | 8 |
| amd-mi355x-4 | Rail1-L2: 48, 52, 56, 60 | Rail2-L2: 48, 52, 56, 60 | 8 |
| amd-mi355x-5 | Rail1-L1: 64, 68, 72, 76 | Rail2-L1: 64, 68, 72, 76 | 8 |
| amd-mi355x-6 | Rail1-L2: 64, 68, 72, 76 | Rail2-L2: 64, 68, 72, 76 | 8 |
| amd-mi355x-7 | Rail1-L1: 80, 84, 88, 92 | Rail2-L1: 80, 84, 88, 92 | 8 |
| amd-mi355x-8 | Rail1-L2: 80, 84, 88, 92 | Rail2-L2: 80, 84, 88, 92 | 8 |
| amd-mi355x-9 | Rail1-L2: 96, 100, 104, 108 | Rail2-L2: 96, 100, 104, 108 | 8 |
| amd-mi355x-des2-1 | Rail1-L2: 16, 20, 24, 28 | Rail2-L2: 16, 20, 24, 28 | 8 |
| amd-mi355x-des2-2 | Rail1-L2: 0, 4, 8, 12 | Rail2-L2: 0, 4, 8, 12 | 8 |
| amd-mi355x-ses2-1 | Rail1-L1: 0, 4, 8, 12 | Rail2-L1: 0, 4, 8, 12 | 8 |

### Totals

| Rail | Total leaf–host links |
|---|---|
| Rail1 | 52 |
| Rail2 | 52 |
| All | 104 |
-e 

FILE: ./results/fabric_discovery/fabric_topology.md
---
# Fabric Topology Details

**Generated**: 2026-01-11 13:30:28

## Topology Overview

- **Rail**
  - 2 rails; each rail has 2 leafs and 2 spines.
- **Leaf**
  - Each leaf connects to both spines in its rail.
  - Leaf L1 uses spine ports 1–4 (2 links per port).
  - Leaf L2 uses spine ports 8–12 (2 links per port).
- **Spine**
  - Each spine connects to its superspine on 9 superspine ports (per rail).
  - Uses spine ports 33–41 for uplinks.
- **SuperSpine**
  - SSP1 carries Rail1 on ports 1–9 and Rail2 on 15–23.
  - SSP2 mirrors this for the second spine of each rail.
- **Host**
  - Each host has 4 links per rail.
  - Consistent mapping of server index → leaf ports on both rails (ports 1–8 for servers 1–4, ports 9–10 additionally for server5 on L2).

## Devices and roles

| Type | Name |
|---|---|
| Rail | Rail1, Rail2 |
| Leaf | Rail1–2-L1, Rail1–2-L2 |
| Spine | Rail1–2-S1, Rail1–2-S2 |
| SuperSpine | SSP1–2 |
| Host | amd-mi355x-1, amd-mi355x-2, amd-mi355x-3, amd-mi355x-4, amd-mi355x-5, amd-mi355x-6, amd-mi355x-7, amd-mi355x-8, amd-mi355x-9, amd-mi355x-des2-1, amd-mi355x-des2-2, amd-mi350, 355x-ses2-1 |

## Leaf–spine links per rail

### Per-rail summary

| Rail | Leaf | Spine | Links | Leaf host-ports used | Spine ports used | Pattern description |
|---|---|---|---|---|---|---|
| Rail1 | Rail1-L1 | Rail1-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail1 | Rail1-L1 | Rail1-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail1 | Rail1-L2 | Rail1-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |
| Rail1 | Rail1-L2 | Rail1-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |
| Rail2 | Rail2-L1 | Rail2-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail2 | Rail2-L1 | Rail2-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail2 | Rail2-L2 | Rail2-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |
| Rail2 | Rail2-L2 | Rail2-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |

### Totals

| Rail | Total leaf–spine links |
|---|---|
| Rail1 | 56 |
| Rail2 | 56 |
| All | 112 |

## Spine–superspine links

### Per-spine summary

| Spine | SuperSpine | Links | Spine ports used (dup) | SuperSpine ports used (dup) | Rail |
|---|---|---|---|---|---|
| Rail1-S1 | SSP1 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1 |
| Rail1-S2 | SSP2 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1 |
| Rail2-S1 | SSP1 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2 |
| Rail2-S2 | SSP2 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2 |

### Superspine port allocation

| SuperSpine | Rail | Port range used | Source spines |
|---|---|---|---|
| SSP1 | Rail1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1-S1 |
| SSP1 | Rail2 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2-S1 |
| SSP2 | Rail1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1-S2 |
| SSP2 | Rail2 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2-S2 |

### Totals

| Rail | Total spine–superspine links |
|---|---|
| Rail1 | 36 |
| Rail2 | 36 |
| All | 72 |

## Leaf–host links

### Per-leaf summary

| Leaf | Hosts covered | Leaf ports used | Links | Rail |
|---|---|---|---|---|
| Rail1-L1 | amd-mi355x-1, amd-mi355x-3, amd-mi355x-5, amd-mi355x-7, amd-mi350, 355x-ses2-1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92 | 24 | Rail1 |
| Rail1-L2 | amd-mi355x-2, amd-mi355x-4, amd-mi355x-6, amd-mi355x-8, amd-mi355x-9, amd-mi355x-des2-1, amd-mi355x-des2-2 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 | 28 | Rail1 |
| Rail2-L1 | amd-mi355x-1, amd-mi355x-3, amd-mi355x-5, amd-mi355x-7, amd-mi350, 355x-ses2-1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92 | 24 | Rail2 |
| Rail2-L2 | amd-mi355x-2, amd-mi355x-4, amd-mi355x-6, amd-mi355x-8, amd-mi355x-9, amd-mi355x-des2-1, amd-mi355x-des2-2 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 | 28 | Rail2 |

### Per-host pattern (logical)

| Host | Rail1 leafs/ports | Rail2 leafs/ports | Links per host |
|---|---|---|---|
| amd-mi350x-ses2-1 | Rail1-L1: 16, 20, 24, 28 | Rail2-L1: 16, 20, 24, 28 | 8 |
| amd-mi355x-1 | Rail1-L1: 32, 36, 40, 44 | Rail2-L1: 32, 36, 40, 44 | 8 |
| amd-mi355x-2 | Rail1-L2: 32, 36, 40, 44 | Rail2-L2: 32, 36, 40, 44 | 8 |
| amd-mi355x-3 | Rail1-L1: 48, 52, 56, 60 | Rail2-L1: 48, 52, 56, 60 | 8 |
| amd-mi355x-4 | Rail1-L2: 48, 52, 56, 60 | Rail2-L2: 48, 52, 56, 60 | 8 |
| amd-mi355x-5 | Rail1-L1: 64, 68, 72, 76 | Rail2-L1: 64, 68, 72, 76 | 8 |
| amd-mi355x-6 | Rail1-L2: 64, 68, 72, 76 | Rail2-L2: 64, 68, 72, 76 | 8 |
| amd-mi355x-7 | Rail1-L1: 80, 84, 88, 92 | Rail2-L1: 80, 84, 88, 92 | 8 |
| amd-mi355x-8 | Rail1-L2: 80, 84, 88, 92 | Rail2-L2: 80, 84, 88, 92 | 8 |
| amd-mi355x-9 | Rail1-L2: 96, 100, 104, 108 | Rail2-L2: 96, 100, 104, 108 | 8 |
| amd-mi355x-des2-1 | Rail1-L2: 16, 20, 24, 28 | Rail2-L2: 16, 20, 24, 28 | 8 |
| amd-mi355x-des2-2 | Rail1-L2: 0, 4, 8, 12 | Rail2-L2: 0, 4, 8, 12 | 8 |
| amd-mi355x-ses2-1 | Rail1-L1: 0, 4, 8, 12 | Rail2-L1: 0, 4, 8, 12 | 8 |

### Totals

| Rail | Total leaf–host links |
|---|---|
| Rail1 | 52 |
| Rail2 | 52 |
| All | 104 |
-e 

FILE: ./results/fabric_discovery/fabric_summary.md
---
# Fabric Discovery Report
**Generated**: 2026-01-11 13:30:28

## Executive Summary
### Overall Health
- ✅ **301** healthy links (100.0%)
- ⚠️ **38** warnings (12.6%)
- ❌ **14** critical issues (4.7%)
- **Architecture**: Split Rail-Optimized

### Key Statistics
- **Total Devices**: 23 (4 Leaf | 4 Spine | 2 SSP | 13 Host)
- **Total Links**: 301
- **Total Rails**: 2
- **Port Errors**: 248
- **Speed Mismatches**: 0

## Critical Issues (52)
| # | Issue | Severity |
|---|-------|----------|
| 1 | ⚠️ PFC Enabled on Rail1-L1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 2 | ⚠️ PFC Enabled on Rail1-L1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 3 | ⚠️ PFC Enabled on Rail1-L2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 4 | ⚠️ PFC Enabled on Rail1-L2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 5 | ⚠️ PFC Enabled on Rail1-S1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 6 | ⚠️ PFC Enabled on Rail1-S1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 7 | ⚠️ PFC Enabled on Rail1-S2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 8 | ⚠️ PFC Enabled on Rail1-S2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 9 | ⚠️ PFC Enabled on Rail2-L1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 10 | ⚠️ PFC Enabled on Rail2-L1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 11 | ⚠️ PFC Enabled on Rail2-L2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 12 | ⚠️ PFC Enabled on Rail2-L2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 13 | ⚠️ PFC Enabled on Rail2-S1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 14 | ⚠️ PFC Enabled on Rail2-S1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 15 | ⚠️ PFC Enabled on Rail2-S2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 16 | ⚠️ PFC Enabled on Rail2-S2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 17 | ⚠️ PFC Enabled on SSP1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 18 | ⚠️ PFC Enabled on SSP1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 19 | ⚠️ PFC Enabled on SSP2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 20 | ⚠️ PFC Enabled on SSP2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 21 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-ses2-1:enp233s0: RDMA ionic_6 maps to Subnet 1 but IP is 172.33.1.0 (Subnet 33) | 🟡 Warning |
| 22 | ⚠️ RDMA/IP Mismatch: Host amd-mi350x-ses2-1:enp233s0: RDMA ionic_6 maps to Subnet 1 but IP is 172.33.1.8 (Subnet 33) | 🟡 Warning |
| 23 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enp58s0: RDMA ionic_1 maps to Subnet 65 but IP is 172.33.2.4 (Subnet 33) | 🟡 Warning |
| 24 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enp6s0: RDMA ionic_0 maps to Subnet 65 but IP is 172.33.2.6 (Subnet 33) | 🟡 Warning |
| 25 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enp172s0: RDMA ionic_2 maps to Subnet 65 but IP is 172.33.2.0 (Subnet 33) | 🟡 Warning |
| 26 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enp217s0: RDMA ionic_3 maps to Subnet 65 but IP is 172.33.2.2 (Subnet 33) | 🟡 Warning |
| 27 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enp58s0: RDMA ionic_1 maps to Subnet 65 but IP is 172.33.2.12 (Subnet 33) | 🟡 Warning |
| 28 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enp6s0: RDMA ionic_0 maps to Subnet 65 but IP is 172.33.2.14 (Subnet 33) | 🟡 Warning |
| 29 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enp172s0: RDMA ionic_2 maps to Subnet 65 but IP is 172.33.2.8 (Subnet 33) | 🟡 Warning |
| 30 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enp217s0: RDMA ionic_3 maps to Subnet 65 but IP is 172.33.2.10 (Subnet 33) | 🟡 Warning |
| 31 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enP1p56s0: RDMA ionic_5 maps to Subnet 33 but IP is 172.65.2.4 (Subnet 65) | 🟡 Warning |
| 32 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enP1p10s0: RDMA ionic_4 maps to Subnet 33 but IP is 172.65.2.6 (Subnet 65) | 🟡 Warning |
| 33 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enP1p169s0: RDMA ionic_6 maps to Subnet 1 but IP is 172.65.2.0 (Subnet 65) | 🟡 Warning |
| 34 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enP1p214s0: RDMA ionic_7 maps to Subnet 33 but IP is 172.65.2.2 (Subnet 65) | 🟡 Warning |
| 35 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enP1p56s0: RDMA ionic_5 maps to Subnet 33 but IP is 172.65.2.12 (Subnet 65) | 🟡 Warning |
| 36 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enP1p10s0: RDMA ionic_4 maps to Subnet 33 but IP is 172.65.2.14 (Subnet 65) | 🟡 Warning |
| 37 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enP1p169s0: RDMA ionic_6 maps to Subnet 1 but IP is 172.65.2.8 (Subnet 65) | 🟡 Warning |
| 38 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enP1p214s0: RDMA ionic_7 maps to Subnet 33 but IP is 172.65.2.10 (Subnet 65) | 🟡 Warning |
| 39 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enp58s0 (ionic_1) connected to Rail1-L2.3:Ethernet8 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.3:Ethernet8 to Rail2-L2.3:Ethernet8 | 🔴 Critical |
| 40 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enp6s0 (ionic_0) connected to Rail1-L2.4:Ethernet12 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.4:Ethernet12 to Rail2-L2.4:Ethernet12 | 🔴 Critical |
| 41 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enp172s0 (ionic_2) connected to Rail1-L2.1:Ethernet0 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.1:Ethernet0 to Rail2-L2.1:Ethernet0 | 🔴 Critical |
| 42 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enp217s0 (ionic_3) connected to Rail1-L2.2:Ethernet4 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.2:Ethernet4 to Rail2-L2.2:Ethernet4 | 🔴 Critical |
| 43 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enp58s0 (ionic_1) connected to Rail1-L2.7:Ethernet24 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.7:Ethernet24 to Rail2-L2.7:Ethernet24 | 🔴 Critical |
| 44 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enp6s0 (ionic_0) connected to Rail1-L2.8:Ethernet28 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.8:Ethernet28 to Rail2-L2.8:Ethernet28 | 🔴 Critical |
| 45 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enp172s0 (ionic_2) connected to Rail1-L2.5:Ethernet16 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.5:Ethernet16 to Rail2-L2.5:Ethernet16 | 🔴 Critical |
| 46 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enp217s0 (ionic_3) connected to Rail1-L2.6:Ethernet20 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.6:Ethernet20 to Rail2-L2.6:Ethernet20 | 🔴 Critical |
| 47 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enP1p56s0 (ionic_5) connected to Rail2-L2.3:Ethernet8 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.3:Ethernet8 to Rail1-L2.3:Ethernet8 | 🔴 Critical |
| 48 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enP1p10s0 (ionic_4) connected to Rail2-L2.4:Ethernet12 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.4:Ethernet12 to Rail1-L2.4:Ethernet12 | 🔴 Critical |
| 49 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enP1p214s0 (ionic_7) connected to Rail2-L2.2:Ethernet4 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.2:Ethernet4 to Rail1-L2.2:Ethernet4 | 🔴 Critical |
| 50 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enP1p56s0 (ionic_5) connected to Rail2-L2.7:Ethernet24 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.7:Ethernet24 to Rail1-L2.7:Ethernet24 | 🔴 Critical |
| 51 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enP1p10s0 (ionic_4) connected to Rail2-L2.8:Ethernet28 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.8:Ethernet28 to Rail1-L2.8:Ethernet28 | 🔴 Critical |
| 52 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enP1p214s0 (ionic_7) connected to Rail2-L2.6:Ethernet20 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.6:Ethernet20 to Rail1-L2.6:Ethernet20 | 🔴 Critical |

## Fabric Topology Overview

### Switch to Switch Connection Matrix
| Device | SSP1 | SSP2 | Rail1-S1 | Rail1-S2 | Rail2-S1 | Rail2-S2 | Rail1-L1 | Rail1-L2 | Rail2-L1 | Rail2-L2 |
|---|---|---|---|---|---|---|---|---|---|---|
| **SSP1** | . |  | 18 |  | 18 |  |  |  |  |  |
| **SSP2** |  | . |  | 18 |  | 18 |  |  |  |  |
| **Rail1-S1** | 18 |  | . |  |  |  | 14 | 14 |  |  |
| **Rail1-S2** |  | 18 |  | . |  |  | 14 | 14 |  |  |
| **Rail2-S1** | 18 |  |  |  | . |  |  |  | 14 | 14 |
| **Rail2-S2** |  | 18 |  |  |  | . |  |  | 14 | 14 |
| **Rail1-L1** |  |  | 14 | 14 |  |  | . |  |  |  |
| **Rail1-L2** |  |  | 14 | 14 |  |  |  | . |  |  |
| **Rail2-L1** |  |  |  |  | 14 | 14 |  |  | . |  |
| **Rail2-L2** |  |  |  |  | 14 | 14 |  |  |  | . |

### Host to Leaf Connection Matrix
| Device | Rail1-L1 | Rail1-L2 | Rail2-L1 | Rail2-L2 |
|---|---|---|---|---|
| **amd-mi350x-ses2-1** | 4 |  | 4 |  |
| **amd-mi355x-1** | 4 |  | 4 |  |
| **amd-mi355x-2** |  | 4 |  | 4 |
| **amd-mi355x-3** | 4 |  | 4 |  |
| **amd-mi355x-4** |  | 4 |  | 4 |
| **amd-mi355x-5** | 4 |  | 4 |  |
| **amd-mi355x-6** |  | 4 |  | 4 |
| **amd-mi355x-7** | 4 |  | 4 |  |
| **amd-mi355x-8** |  | 4 |  | 4 |
| **amd-mi355x-9** |  | 4 |  | 4 |
| **amd-mi355x-des2-1** |  | 4 |  | 4 |
| **amd-mi355x-des2-2** |  | 4 |  | 4 |
| **amd-mi355x-ses2-1** | 4 |  | 4 |  |

## Configuration Audits

### Rail Balance (Hosts per Leaf per Rail)
| Leaf | Rail 0 | Rail 1 | Rail 2 | Rail 3 | Status |
|------|--------|--------|--------|--------|--------|
| Frontend-DN | 0 | 0 | 0 | 0 | ✅ Balanced |
| Rail1-L1 | 0 | 0 | 6 | 6 | ✅ Balanced |
| Rail1-L2 | 0 | 0 | 5 | 5 | ✅ Balanced |
| Rail2-L1 | 6 | 6 | 0 | 0 | ✅ Balanced |
| Rail2-L2 | 7 | 7 | 2 | 2 | ⚠️ Imbalanced |

### RDMA Mapping Consistency
| Interface | RDMA Device | Status |
|-----------|-------------|--------|

## Port Error Details

### Switch Port Error Details
| Device | Port | RX_ERR | TX_ERR | RX_DRP | TX_DRP | Total |
|--------|------|--------|--------|--------|--------|-------|
| Rail1-L1 | Ethernet88 | 0 | 0 | 233817 | 0 | **233817** |
| Rail1-L1 | Ethernet92 | 0 | 0 | 224833 | 0 | **224833** |
| Rail1-L1 | Ethernet48 | 0 | 0 | 213416 | 0 | **213416** |
| Rail1-L1 | Ethernet80 | 0 | 0 | 211520 | 0 | **211520** |
| Rail1-L1 | Ethernet52 | 0 | 0 | 197602 | 0 | **197602** |
| Rail1-L1 | Ethernet84 | 0 | 0 | 195263 | 0 | **195263** |
| Rail1-L1 | Ethernet64 | 0 | 0 | 195184 | 0 | **195184** |
| Rail1-L1 | Ethernet60 | 0 | 0 | 193724 | 0 | **193724** |
| Rail1-L1 | Ethernet56 | 0 | 0 | 192103 | 0 | **192103** |
| Rail1-L1 | Ethernet68 | 0 | 0 | 185872 | 0 | **185872** |
| Rail1-L1 | Ethernet72 | 0 | 0 | 180771 | 0 | **180771** |
| Rail1-L1 | Ethernet36 | 0 | 0 | 179537 | 0 | **179537** |
| Rail1-L2 | Ethernet92 | 0 | 0 | 176622 | 0 | **176622** |
| Rail1-S2 | Ethernet88 | 0 | 0 | 175898 | 0 | **175898** |
| Rail1-S2 | Ethernet92 | 0 | 0 | 175683 | 0 | **175683** |
| Rail1-S2 | Ethernet64 | 0 | 0 | 175681 | 0 | **175681** |
| Rail1-S2 | Ethernet76 | 0 | 0 | 174885 | 0 | **174885** |
| Rail1-S2 | Ethernet104 | 0 | 0 | 174549 | 1 | **174550** |
| Rail1-S2 | Ethernet108 | 0 | 0 | 174504 | 0 | **174504** |
| Rail1-S2 | Ethernet72 | 0 | 0 | 174451 | 0 | **174451** |
| Rail1-L1 | Ethernet76 | 0 | 0 | 173851 | 0 | **173851** |
| Rail1-S2 | Ethernet100 | 0 | 0 | 172984 | 4 | **172988** |
| Rail1-S2 | Ethernet84 | 0 | 0 | 171105 | 0 | **171105** |
| Rail1-S2 | Ethernet80 | 0 | 0 | 169715 | 0 | **169715** |
| Rail1-L1 | Ethernet32 | 0 | 0 | 169339 | 0 | **169339** |
| Rail1-S2 | Ethernet68 | 0 | 0 | 168928 | 0 | **168928** |
| Rail1-S2 | Ethernet96 | 0 | 0 | 166336 | 0 | **166336** |
| Rail1-L1 | Ethernet40 | 0 | 0 | 163753 | 0 | **163753** |
| Rail1-L2 | Ethernet88 | 0 | 0 | 163694 | 0 | **163694** |
| Rail1-L1 | Ethernet44 | 0 | 0 | 150387 | 0 | **150387** |
| Rail1-L2 | Ethernet80 | 0 | 0 | 149784 | 0 | **149784** |
| Rail2-L2 | Ethernet84 | 0 | 0 | 148290 | 0 | **148290** |
| Rail2-L2 | Ethernet80 | 0 | 0 | 135722 | 0 | **135722** |
| Rail2-L2 | Ethernet88 | 0 | 0 | 106134 | 0 | **106134** |
| Rail2-L2 | Ethernet36 | 0 | 0 | 96459 | 0 | **96459** |
| Rail2-L1 | Ethernet88 | 0 | 0 | 92338 | 0 | **92338** |
| Rail2-L1 | Ethernet92 | 0 | 0 | 91853 | 0 | **91853** |
| Rail2-L1 | Ethernet80 | 0 | 0 | 88219 | 0 | **88219** |
| Rail1-L2 | Ethernet32 | 0 | 0 | 87083 | 0 | **87083** |
| Rail2-L2 | Ethernet68 | 0 | 0 | 86660 | 0 | **86660** |
| Rail2-L2 | Ethernet92 | 0 | 0 | 84228 | 0 | **84228** |
| Rail2-L2 | Ethernet32 | 0 | 0 | 83360 | 0 | **83360** |
| Rail1-L2 | Ethernet40 | 0 | 0 | 80841 | 0 | **80841** |
| Rail2-L1 | Ethernet84 | 0 | 0 | 80579 | 0 | **80579** |
| Rail1-L2 | Ethernet84 | 0 | 0 | 77805 | 0 | **77805** |
| Rail2-L2 | Ethernet40 | 0 | 0 | 77301 | 0 | **77301** |
| Rail2-L2 | Ethernet76 | 0 | 0 | 74613 | 0 | **74613** |
| Rail1-L2 | Ethernet64 | 0 | 0 | 72960 | 0 | **72960** |
| Rail2-L1 | Ethernet68 | 0 | 0 | 71806 | 0 | **71806** |
| Rail1-L2 | Ethernet76 | 0 | 0 | 70254 | 0 | **70254** |
| Rail1-L2 | Ethernet68 | 0 | 0 | 70184 | 0 | **70184** |
| Rail1-L2 | Ethernet72 | 0 | 0 | 67879 | 0 | **67879** |
| Rail2-L1 | Ethernet72 | 0 | 0 | 65002 | 0 | **65002** |
| Rail2-L2 | Ethernet72 | 0 | 0 | 64313 | 0 | **64313** |
| Rail2-L2 | Ethernet64 | 0 | 0 | 64128 | 0 | **64128** |
| Rail2-L1 | Ethernet60 | 0 | 0 | 62607 | 0 | **62607** |
| Rail1-L2 | Ethernet44 | 0 | 0 | 60128 | 0 | **60128** |
| Rail1-L2 | Ethernet36 | 0 | 0 | 57613 | 0 | **57613** |
| Rail2-L1 | Ethernet56 | 0 | 0 | 52908 | 0 | **52908** |
| Rail2-L1 | Ethernet64 | 0 | 0 | 52469 | 0 | **52469** |
| Rail2-L1 | Ethernet52 | 0 | 0 | 49270 | 0 | **49270** |
| Rail2-L1 | Ethernet48 | 0 | 0 | 45653 | 0 | **45653** |
| Rail2-L2 | Ethernet44 | 0 | 0 | 44956 | 0 | **44956** |
| Rail2-L1 | Ethernet32 | 0 | 0 | 35243 | 0 | **35243** |
| Rail2-L1 | Ethernet76 | 0 | 0 | 32732 | 0 | **32732** |
| Rail2-L1 | Ethernet40 | 0 | 0 | 31579 | 0 | **31579** |
| Rail2-L1 | Ethernet36 | 0 | 0 | 29823 | 0 | **29823** |
| Rail1-L2 | Ethernet56 | 0 | 0 | 29156 | 0 | **29156** |
| Rail2-L1 | Ethernet44 | 0 | 0 | 25188 | 0 | **25188** |
| Rail1-L2 | Ethernet48 | 0 | 0 | 22595 | 0 | **22595** |
| Rail1-L2 | Ethernet60 | 0 | 0 | 22318 | 0 | **22318** |
| Rail1-L2 | Ethernet52 | 0 | 0 | 20337 | 0 | **20337** |
| Rail2-L2 | Ethernet56 | 0 | 0 | 20261 | 0 | **20261** |
| Rail2-L2 | Ethernet60 | 0 | 0 | 19477 | 0 | **19477** |
| Rail2-L2 | Ethernet48 | 0 | 0 | 16315 | 0 | **16315** |
| Rail2-L2 | Ethernet52 | 0 | 0 | 16258 | 0 | **16258** |
| Rail1-L2 | Ethernet352 | 0 | 0 | 6372 | 0 | **6372** |
| Rail1-L2 | Ethernet328 | 0 | 0 | 6250 | 0 | **6250** |
| Rail1-L2 | Ethernet344 | 0 | 0 | 6176 | 0 | **6176** |
| Rail1-L2 | Ethernet336 | 0 | 0 | 5770 | 0 | **5770** |
| Rail1-L2 | Ethernet340 | 0 | 0 | 5499 | 0 | **5499** |
| Rail2-L2 | Ethernet352 | 0 | 0 | 5404 | 0 | **5404** |
| Rail1-L2 | Ethernet364 | 0 | 0 | 5237 | 0 | **5237** |
| Rail2-L2 | Ethernet328 | 0 | 0 | 5162 | 0 | **5162** |
| Rail1-L2 | Ethernet268 | 0 | 0 | 5013 | 0 | **5013** |
| Rail1-L2 | Ethernet288 | 0 | 0 | 4997 | 0 | **4997** |
| Rail2-L2 | Ethernet336 | 0 | 0 | 4958 | 0 | **4958** |
| Rail2-L2 | Ethernet324 | 0 | 0 | 4924 | 0 | **4924** |
| Rail1-L2 | Ethernet280 | 0 | 0 | 4894 | 0 | **4894** |
| Rail1-L2 | Ethernet300 | 0 | 0 | 4822 | 0 | **4822** |
| Rail1-L2 | Ethernet316 | 0 | 0 | 4747 | 0 | **4747** |
| Rail2-L2 | Ethernet340 | 0 | 0 | 4571 | 0 | **4571** |
| Rail2-L2 | Ethernet364 | 0 | 0 | 4477 | 0 | **4477** |
| Rail2-L2 | Ethernet348 | 0 | 0 | 4453 | 0 | **4453** |
| Rail1-L2 | Ethernet272 | 0 | 0 | 4412 | 0 | **4412** |
| Rail2-L2 | Ethernet356 | 0 | 0 | 4343 | 0 | **4343** |
| Rail1-L2 | Ethernet296 | 0 | 0 | 4336 | 0 | **4336** |
| Rail2-L2 | Ethernet332 | 0 | 0 | 4149 | 0 | **4149** |
| Rail2-L1 | Ethernet308 | 0 | 0 | 4077 | 0 | **4077** |
| Rail1-L2 | Ethernet260 | 0 | 0 | 4058 | 0 | **4058** |
| Rail2-L2 | Ethernet360 | 0 | 0 | 3596 | 0 | **3596** |
| Rail2-L1 | Ethernet276 | 0 | 0 | 3568 | 0 | **3568** |
| Rail2-L2 | Ethernet344 | 0 | 0 | 3497 | 0 | **3497** |
| Rail2-L2 | Ethernet320 | 0 | 0 | 3451 | 0 | **3451** |
| Rail2-L1 | Ethernet284 | 0 | 0 | 3386 | 0 | **3386** |
| Rail2-L1 | Ethernet312 | 0 | 0 | 3124 | 0 | **3124** |
| Rail1-L2 | Ethernet332 | 0 | 0 | 3093 | 0 | **3093** |
| Rail1-L2 | Ethernet360 | 0 | 0 | 3050 | 0 | **3050** |
| Rail2-L1 | Ethernet260 | 0 | 0 | 2998 | 0 | **2998** |
| Rail2-L1 | Ethernet292 | 0 | 0 | 2837 | 0 | **2837** |
| Rail2-L1 | Ethernet316 | 0 | 0 | 2756 | 0 | **2756** |
| Rail2-L2 | Ethernet292 | 0 | 0 | 2756 | 0 | **2756** |
| Rail2-L1 | Ethernet272 | 0 | 0 | 2724 | 0 | **2724** |
| Rail2-L2 | Ethernet296 | 0 | 0 | 2724 | 0 | **2724** |
| Rail2-L1 | Ethernet332 | 0 | 0 | 2693 | 0 | **2693** |
| Rail2-L2 | Ethernet264 | 0 | 0 | 2690 | 0 | **2690** |
| Rail2-L2 | Ethernet288 | 0 | 0 | 2688 | 0 | **2688** |
| Rail2-L1 | Ethernet256 | 0 | 0 | 2669 | 0 | **2669** |
| Rail1-L2 | Ethernet284 | 0 | 0 | 2648 | 0 | **2648** |
| Rail2-L1 | Ethernet360 | 0 | 0 | 2621 | 0 | **2621** |
| Rail2-L2 | Ethernet272 | 0 | 0 | 2620 | 0 | **2620** |
| Rail2-L1 | Ethernet280 | 0 | 0 | 2618 | 0 | **2618** |
| Rail2-L2 | Ethernet308 | 0 | 0 | 2596 | 0 | **2596** |
| Rail2-L1 | Ethernet296 | 0 | 0 | 2595 | 0 | **2595** |
| Rail2-L2 | Ethernet284 | 0 | 0 | 2594 | 0 | **2594** |
| Rail2-L2 | Ethernet268 | 0 | 0 | 2590 | 0 | **2590** |
| Rail2-L1 | Ethernet348 | 0 | 0 | 2586 | 0 | **2586** |
| Rail2-L1 | Ethernet344 | 0 | 0 | 2573 | 0 | **2573** |
| Rail2-L2 | Ethernet256 | 0 | 0 | 2551 | 0 | **2551** |
| Rail2-L1 | Ethernet304 | 0 | 0 | 2544 | 0 | **2544** |
| Rail1-L2 | Ethernet304 | 0 | 0 | 2523 | 0 | **2523** |
| Rail2-L1 | Ethernet352 | 0 | 0 | 2481 | 0 | **2481** |
| Rail2-L1 | Ethernet364 | 0 | 0 | 2443 | 0 | **2443** |
| Rail2-L2 | Ethernet312 | 0 | 0 | 2438 | 0 | **2438** |
| Rail2-L2 | Ethernet280 | 0 | 0 | 2437 | 0 | **2437** |
| Rail2-L1 | Ethernet336 | 0 | 0 | 2421 | 0 | **2421** |
| Rail2-L1 | Ethernet328 | 0 | 0 | 2359 | 0 | **2359** |
| Rail1-L2 | Ethernet264 | 0 | 0 | 2358 | 0 | **2358** |
| Rail1-L2 | Ethernet356 | 0 | 0 | 2347 | 0 | **2347** |
| Rail2-L1 | Ethernet340 | 0 | 0 | 2347 | 0 | **2347** |
| Rail2-L1 | Ethernet268 | 0 | 0 | 2343 | 0 | **2343** |
| Rail2-L1 | Ethernet324 | 0 | 0 | 2334 | 0 | **2334** |
| Rail2-L2 | Ethernet276 | 0 | 0 | 2301 | 0 | **2301** |
| Rail2-L2 | Ethernet300 | 0 | 0 | 2300 | 0 | **2300** |
| Rail1-L2 | Ethernet276 | 0 | 0 | 2294 | 0 | **2294** |
| Rail2-L1 | Ethernet320 | 0 | 0 | 2290 | 0 | **2290** |
| Rail1-L1 | Ethernet332 | 0 | 0 | 2276 | 0 | **2276** |
| Rail1-L2 | Ethernet324 | 0 | 0 | 2262 | 0 | **2262** |
| Rail2-L1 | Ethernet356 | 0 | 0 | 2245 | 0 | **2245** |
| Rail1-L1 | Ethernet288 | 0 | 0 | 2206 | 0 | **2206** |
| Rail1-L1 | Ethernet328 | 0 | 0 | 2184 | 0 | **2184** |
| Rail2-L2 | Ethernet260 | 0 | 0 | 2181 | 0 | **2181** |
| Rail1-L2 | Ethernet308 | 0 | 0 | 2158 | 0 | **2158** |
| Rail1-L2 | Ethernet256 | 0 | 0 | 2149 | 0 | **2149** |
| Rail1-L1 | Ethernet352 | 0 | 0 | 2148 | 0 | **2148** |
| Rail2-L2 | Ethernet304 | 0 | 0 | 2141 | 0 | **2141** |
| Rail1-L1 | Ethernet344 | 0 | 0 | 2138 | 0 | **2138** |
| Rail1-L1 | Ethernet356 | 0 | 0 | 2102 | 0 | **2102** |
| Rail1-L1 | Ethernet324 | 1 | 0 | 2094 | 0 | **2095** |
| Rail1-L1 | Ethernet284 | 0 | 0 | 2054 | 0 | **2054** |
| Rail1-L1 | Ethernet280 | 0 | 0 | 2043 | 0 | **2043** |
| Rail1-L1 | Ethernet364 | 0 | 0 | 2040 | 0 | **2040** |
| Rail1-L1 | Ethernet360 | 0 | 0 | 2038 | 0 | **2038** |
| Rail1-L1 | Ethernet340 | 0 | 0 | 2031 | 0 | **2031** |
| Rail1-L1 | Ethernet304 | 0 | 0 | 2019 | 0 | **2019** |
| Rail1-L2 | Ethernet348 | 0 | 0 | 2000 | 0 | **2000** |
| Rail1-L2 | Ethernet312 | 0 | 0 | 1984 | 0 | **1984** |
| Rail1-L1 | Ethernet320 | 0 | 0 | 1978 | 0 | **1978** |
| Rail2-L1 | Ethernet264 | 0 | 0 | 1958 | 0 | **1958** |
| Rail1-L1 | Ethernet336 | 0 | 0 | 1909 | 0 | **1909** |
| Rail1-L1 | Ethernet300 | 0 | 0 | 1898 | 0 | **1898** |
| Rail1-L1 | Ethernet268 | 1 | 0 | 1890 | 0 | **1891** |
| Rail1-L1 | Ethernet264 | 0 | 0 | 1875 | 0 | **1875** |
| Rail1-L1 | Ethernet260 | 1 | 0 | 1838 | 0 | **1839** |
| Rail1-L1 | Ethernet272 | 0 | 0 | 1838 | 0 | **1838** |
| Rail1-L1 | Ethernet292 | 0 | 0 | 1812 | 0 | **1812** |
| Rail1-L1 | Ethernet348 | 0 | 0 | 1807 | 0 | **1807** |
| Rail1-L1 | Ethernet276 | 0 | 0 | 1776 | 0 | **1776** |
| Rail1-L1 | Ethernet256 | 0 | 0 | 1769 | 0 | **1769** |
| Rail1-L1 | Ethernet312 | 0 | 0 | 1741 | 0 | **1741** |
| Rail1-L2 | Ethernet292 | 0 | 0 | 1733 | 0 | **1733** |
| Rail1-L2 | Ethernet320 | 0 | 0 | 1708 | 0 | **1708** |
| Rail1-L1 | Ethernet316 | 0 | 0 | 1698 | 0 | **1698** |
| Rail1-L1 | Ethernet308 | 0 | 0 | 1684 | 0 | **1684** |
| Rail2-L2 | Ethernet316 | 0 | 0 | 1672 | 0 | **1672** |
| Rail1-L1 | Ethernet296 | 0 | 0 | 1515 | 0 | **1515** |
| Rail2-L1 | Ethernet288 | 0 | 0 | 1423 | 0 | **1423** |
| Rail2-L1 | Ethernet300 | 0 | 0 | 1170 | 0 | **1170** |
| Rail1-S1 | Ethernet96 | 0 | 0 | 358 | 0 | **358** |
| Rail1-S1 | Ethernet80 | 0 | 0 | 353 | 0 | **353** |
| Rail1-S1 | Ethernet72 | 0 | 0 | 324 | 0 | **324** |
| Rail1-S1 | Ethernet88 | 0 | 0 | 313 | 0 | **313** |
| Rail1-S1 | Ethernet64 | 0 | 0 | 310 | 0 | **310** |
| Rail1-S1 | Ethernet100 | 0 | 0 | 287 | 1 | **288** |
| Rail1-S1 | Ethernet84 | 0 | 0 | 288 | 0 | **288** |
| Rail1-S1 | Ethernet104 | 0 | 0 | 281 | 1 | **282** |
| Rail1-S1 | Ethernet92 | 0 | 0 | 251 | 0 | **251** |
| Rail1-S1 | Ethernet76 | 0 | 0 | 243 | 0 | **243** |
| Rail1-S1 | Ethernet108 | 0 | 0 | 240 | 2 | **242** |
| Rail1-S1 | Ethernet68 | 0 | 0 | 184 | 0 | **184** |
| Rail1-S2 | Ethernet52 | 0 | 0 | 0 | 7 | **7** |
| Rail1-S1 | Ethernet32 | 0 | 0 | 0 | 6 | **6** |
| Rail1-S1 | Ethernet36 | 0 | 0 | 0 | 6 | **6** |
| Rail1-S1 | Ethernet40 | 0 | 0 | 0 | 6 | **6** |
| Rail1-S1 | Ethernet28 | 0 | 0 | 0 | 5 | **5** |
| Rail1-S2 | Ethernet36 | 0 | 0 | 0 | 5 | **5** |
| Rail1-S1 | Ethernet44 | 0 | 0 | 0 | 4 | **4** |
| Rail1-S1 | Ethernet52 | 0 | 0 | 0 | 4 | **4** |
| Rail1-S2 | Ethernet32 | 0 | 0 | 0 | 4 | **4** |
| Rail1-S2 | Ethernet48 | 0 | 0 | 0 | 4 | **4** |
| Rail1-S2 | Ethernet44 | 0 | 0 | 0 | 3 | **3** |
| Rail2-S1 | Ethernet40 | 0 | 0 | 0 | 3 | **3** |
| Rail2-S1 | Ethernet44 | 0 | 0 | 0 | 3 | **3** |
| Rail2-S2 | Ethernet36 | 0 | 0 | 0 | 3 | **3** |
| Rail1-S1 | Ethernet0 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet16 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet24 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet4 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet48 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet0 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet20 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet24 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet28 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet4 | 0 | 0 | 0 | 2 | **2** |
| Rail2-S1 | Ethernet104 | 0 | 0 | 0 | 2 | **2** |
| Rail2-S1 | Ethernet52 | 0 | 0 | 0 | 2 | **2** |
| Rail2-S2 | Ethernet40 | 0 | 0 | 0 | 2 | **2** |
| Rail2-S2 | Ethernet44 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet12 | 0 | 0 | 0 | 1 | **1** |
| Rail1-S1 | Ethernet20 | 0 | 0 | 0 | 1 | **1** |
| Rail1-S1 | Ethernet8 | 0 | 0 | 0 | 1 | **1** |
| Rail1-S2 | Ethernet16 | 0 | 0 | 0 | 1 | **1** |
| Rail1-S2 | Ethernet8 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S1 | Ethernet100 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S1 | Ethernet32 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S1 | Ethernet48 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S1 | Ethernet96 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S2 | Ethernet100 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S2 | Ethernet104 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S2 | Ethernet108 | 0 | 0 | 0 | 1 | **1** |

### Host Port Error Details
| Device | Port | RSFEC Uncorr | Rx Bad | Tx Bad | Total |
|--------|------|--------------|--------|--------|-------|
| amd-mi355x-des2-1 | enp58s0 | 37 | 0 | 0 | **37** |
| amd-mi355x-des2-1 | enP1p10s0 | 36 | 0 | 0 | **36** |
| amd-mi355x-des2-1 | enp172s0 | 32 | 0 | 0 | **32** |
| amd-mi355x-des2-1 | enp217s0 | 32 | 0 | 0 | **32** |
| amd-mi355x-des2-1 | enP1p214s0 | 31 | 0 | 0 | **31** |
| amd-mi355x-des2-1 | enP1p56s0 | 29 | 0 | 0 | **29** |
| amd-mi355x-des2-1 | enP1p169s0 | 29 | 0 | 0 | **29** |
| amd-mi355x-des2-1 | enP1p6s0 | 18 | 0 | 0 | **18** |

## Full Connection Breakdown
```text

🔹 SSP1 [SUPERSPINE] (Total: 36)
    └── Rail1-S1             (spine): 18 links
    └── Rail2-S1             (spine): 18 links

🔹 SSP2 [SUPERSPINE] (Total: 36)
    └── Rail1-S2             (spine): 18 links
    └── Rail2-S2             (spine): 18 links

🔹 Rail1-S1 [SPINE] (Total: 46)
    └── Rail1-L1             (leaf): 14 links
    └── Rail1-L2             (leaf): 14 links
    └── SSP1                 (superspine): 18 links

🔹 Rail1-S2 [SPINE] (Total: 46)
    └── Rail1-L1             (leaf): 14 links
    └── Rail1-L2             (leaf): 14 links
    └── SSP2                 (superspine): 18 links

🔹 Rail2-S1 [SPINE] (Total: 46)
    └── Rail2-L1             (leaf): 14 links
    └── Rail2-L2             (leaf): 14 links
    └── SSP1                 (superspine): 18 links

🔹 Rail2-S2 [SPINE] (Total: 46)
    └── Rail2-L1             (leaf): 14 links
    └── Rail2-L2             (leaf): 14 links
    └── SSP2                 (superspine): 18 links

🔹 Rail1-L1 [LEAF] (Total: 52)
    └── Rail1-S1             (spine): 14 links
    └── Rail1-S2             (spine): 14 links
    └── amd-mi350x-ses2-1    (host): 4 links
    └── amd-mi355x-1         (host): 4 links
    └── amd-mi355x-3         (host): 4 links
    └── amd-mi355x-5         (host): 4 links
    └── amd-mi355x-7         (host): 4 links
    └── amd-mi355x-ses2-1    (host): 4 links

🔹 Rail1-L2 [LEAF] (Total: 56)
    └── Rail1-S1             (spine): 14 links
    └── Rail1-S2             (spine): 14 links
    └── amd-mi355x-2         (host): 4 links
    └── amd-mi355x-4         (host): 4 links
    └── amd-mi355x-6         (host): 4 links
    └── amd-mi355x-8         (host): 4 links
    └── amd-mi355x-9         (host): 4 links
    └── amd-mi355x-des2-1    (host): 4 links
    └── amd-mi355x-des2-2    (host): 4 links

🔹 Rail2-L1 [LEAF] (Total: 52)
    └── Rail2-S1             (spine): 14 links
    └── Rail2-S2             (spine): 14 links
    └── amd-mi350x-ses2-1    (host): 4 links
    └── amd-mi355x-1         (host): 4 links
    └── amd-mi355x-3         (host): 4 links
    └── amd-mi355x-5         (host): 4 links
    └── amd-mi355x-7         (host): 4 links
    └── amd-mi355x-ses2-1    (host): 4 links

🔹 Rail2-L2 [LEAF] (Total: 56)
    └── Rail2-S1             (spine): 14 links
    └── Rail2-S2             (spine): 14 links
    └── amd-mi355x-2         (host): 4 links
    └── amd-mi355x-4         (host): 4 links
    └── amd-mi355x-6         (host): 4 links
    └── amd-mi355x-8         (host): 4 links
    └── amd-mi355x-9         (host): 4 links
    └── amd-mi355x-des2-1    (host): 4 links
    └── amd-mi355x-des2-2    (host): 4 links

🔹 amd-mi350x-ses2-1 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-1 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-2 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-3 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-4 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-5 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-6 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-7 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-8 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-9 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-des2-1 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-des2-2 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-ses2-1 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 Frontend-DN [UNKNOWN] (Total: 13)
    └── amd-mi350x-ses2-1    (host): 1 links
    └── amd-mi355x-1         (host): 1 links
    └── amd-mi355x-2         (host): 1 links
    └── amd-mi355x-3         (host): 1 links
    └── amd-mi355x-4         (host): 1 links
    └── amd-mi355x-5         (host): 1 links
    └── amd-mi355x-6         (host): 1 links
    └── amd-mi355x-7         (host): 1 links
    └── amd-mi355x-8         (host): 1 links
    └── amd-mi355x-9         (host): 1 links
    └── amd-mi355x-des2-1    (host): 1 links
    └── amd-mi355x-des2-2    (host): 1 links
    └── amd-mi355x-ses2-1    (host): 1 links
```
-e 

FILE: ./full_docs.md
---
-e 

FILE: ./playbooks/install/README.md
---
# Installation Playbooks

Playbooks for managing software installation, updates, and system configuration on servers.

## Playbooks

| Playbook | Description |
|----------|-------------|
| `ainic_upgrade.yaml` | Upgrades the AI-NIC software stack (firmware/drivers). |
| `packages_install.yaml` | Installs common system packages and utilities. |
| `create_user.yaml` | Manages user creation and SSH key setup. |
| `user_access.yaml` | Configures user access and permissions. |
| `update_upgrade.yaml` | Performs system package updates (`apt update/upgrade`) and kernel upgrades. |
| `rocm_install.yaml` | Installs the AMD ROCm stack. |
| `metrics_install.yaml` | Deploys monitoring agents (Prometheus, Grafana exporters). |
| `server_setup.yaml` | Baseline server configuration (users, packages, tuning). |
| `networking_install.yaml` | Builds and installs network stack (UCX, OMPI, RCCL). |
| `networking_config.yaml` | IP address and route configuration (requires manual vars). |

## Usage & Tags

For detailed information on any playbook, please read the **header comments** in the `yaml` file itself. They contain full descriptions of purposes, variables, and available tags.

### `update_upgrade.yaml`
Updates system packages and kernels.
- `upgrade`: Performs `apt update` and `apt upgrade`.
- `reboot`: Reboots the servers if a reboot is pending or required.

### `rocm_install.yaml`
- `install`: Installs the ROCm packages.
- `check`: Verifies the installation (`ams-smi`, `rocminfo`).

### `networking_install.yaml`
- `ucx`: Builds/Installs UCX.
- `mpi`: Builds/Installs OpenMPI.
- `rccl`: Builds/Installs RCCL.
- `deps`: Installs build dependencies only.

### `create_user.yaml`
- `user_access`: Creates the user and sets password.
- `ssh_key`: Sets up authorized_keys.
- `groups`: Adds user to docker/render groups.

## Documentation

- **Installation Guide**: [`AINIC_INSTALL.md`](../../docs/AINIC_INSTALL.md)
- **Upgrade Guide**: [`AINIC_UPGRADE.md`](../../docs/AINIC_UPGRADE.md)
-e 

FILE: ./playbooks/test/README.md
---
# Test & Benchmark Playbooks

Playbooks for running distributed benchmarks and performance validations.

## Playbooks

| Playbook | Description |
|----------|-------------|
| `benchmark_rccl.yaml` | Runs distributed RCCL benchmarks (all_reduce, etc.) across the GPU cluster. |
| `benchmark_ib.yaml` | Runs synthetic IB/RDMA bandwidth and latency tests. |
| `benchmark_grok.yaml` | Runs Grok/LLM workload simulations. |
| `benchmark_primus.yaml` | Runs Primus synthetic benchmarks. |
| `healthcheck_gpu.yaml` | Checks GPU health status, temperatures, and error counters. |
| `healthcheck_net.yaml` | Verifies network link health and error rates. |
| `healthcheck_cpu.yaml` | Basic CPU load and health checks. |
| `agfhc_test.yaml` | Runs the AMD GPU Fabric Health Check (AGFHC) suite. |

## Usage & Tags

For detailed information on any playbook, please read the **header comments** in the `yaml` file itself. They contain full descriptions of purposes, variables, and available tags.

### `benchmark_rccl.yaml`
- `install`: Compiles/installs the benchmark binaries.
- `run`: Executes the benchmark.
- `fetch`: Retrieves log files to the controller.

### `healthcheck_gpu.yaml`
- `check`: Runs the health check.
- `summary`: Displays a quick status summary.

### `agfhc_test.yaml`
- `install`: Installs AGFHC tools.
- `run`: Executes the standard test suite.
- `fetch`: Retrieves reports.

## Documentation

- **Testing Guide**: [`AINIC_TEST.md`](../../docs/AINIC_TEST.md)
-e 

FILE: ./playbooks/networking/results/fabric_discovery/fabric_validation.md
---
# Fabric Validation & Recommendations 

**Generated**: 2026-01-11 09:12:32

---

## Executive Summary

### Fabric Efficiency

155.6% (112/72 leaf-spine links active)

### Validation Checks Performed

| Check Category | Status | Pass | Warn | Fail | Details |
|---|---|---|---|---|---|
| Physical Layer (Speed, FEC, Errors) | ✅ PASS | 0 | - | 0 | See [Physical Layer Validation](#physical-layer-validation) |
| Missing Links | ✅ PASS | - | - | 0 | See [Missing Links](#missing-links) |
| Cable Swap Detection | ❌ FAIL (14) | - | - | 14 | See [Cable Swap Analysis](#cable-swap-analysis) |
| Architecture & Rail Topology | ✅ PASS | 1 | - | 0 | See [Rail Topology](#rail-topology) |
| Topology Consistency (Graph Rules) | ✅ PASS | 0 | - | 0 | See [Topology Consistency](#topology-consistency) |
| Rail Balance Analysis | ⚠️ WARN | 2 | 2 | 0 | See [Rail Balance Analysis](#rail-balance-analysis) |
| Capacity & Oversubscription | ⚠️ WARN | 2 | 2 | 0 | See [Capacity & Oversubscription](#capacity--oversubscription) |
| IP Configuration | ⚠️ WARN (18) | - | 18 | - | See [IP Configuration](#ip-configuration) |
| BGP Routing Sessions | ❌ FAIL | 0 | 5 | 1 | See [BGP Configuration](#bgp-configuration) |
| Congestion Audit (DCQCN) | ⚠️ SKIP | - | 1 | - | See [Congestion Audit](#congestion-audit) |

### Rail Status Summary

| Rail | Leaf-Spine Status | Spine-SS Status | Host Balance | Links (Act/Exp) |
|---|---|---|---|---|
## Topology Validation Summary

| Check ID | Connection | Expected | Actual | Status | Details |
|---|---|---|---|---|---|
| LS-001 | Rail1-L1 ↔ Rail1-S1 | 8 | 14 | ⚠️ WARN | Unexpected: ['Ethernet292', 'Ethernet296', 'Ethernet288', 'Ethernet304', 'Ethernet300', 'Ethernet308'] |
| LS-002 | Rail1-L1 ↔ Rail1-S2 | 8 | 14 | ⚠️ WARN | Unexpected: ['Ethernet364', 'Ethernet344', 'Ethernet352', 'Ethernet356', 'Ethernet360', 'Ethernet348'] |
| LS-003 | Rail1-L2 ↔ Rail1-S1 | 10 | 14 | ⚠️ WARN | Unexpected: ['Ethernet300', 'Ethernet296', 'Ethernet308', 'Ethernet304'] |
| LS-004 | Rail1-L2 ↔ Rail1-S2 | 10 | 14 | ⚠️ WARN | Unexpected: ['Ethernet352', 'Ethernet364', 'Ethernet356', 'Ethernet360'] |
| LS-005 | Rail2-L1 ↔ Rail2-S1 | 8 | 14 | ⚠️ WARN | Unexpected: ['Ethernet292', 'Ethernet296', 'Ethernet288', 'Ethernet304', 'Ethernet300', 'Ethernet308'] |
| LS-006 | Rail2-L1 ↔ Rail2-S2 | 8 | 14 | ⚠️ WARN | Unexpected: ['Ethernet364', 'Ethernet344', 'Ethernet352', 'Ethernet356', 'Ethernet360', 'Ethernet348'] |
| LS-007 | Rail2-L2 ↔ Rail2-S1 | 10 | 14 | ⚠️ WARN | Unexpected: ['Ethernet300', 'Ethernet296', 'Ethernet308', 'Ethernet304'] |
| LS-008 | Rail2-L2 ↔ Rail2-S2 | 10 | 14 | ⚠️ WARN | Unexpected: ['Ethernet352', 'Ethernet364', 'Ethernet356', 'Ethernet360'] |
| SS-001 | Rail1-S1 ↔ SSP1 | 18 | 18 | ✅ PASS | OK |
| SS-002 | Rail1-S2 ↔ SSP2 | 18 | 18 | ✅ PASS | OK |
| SS-003 | Rail2-S1 ↔ SSP1 | 18 | 18 | ✅ PASS | OK |
| SS-004 | Rail2-S2 ↔ SSP2 | 18 | 18 | ✅ PASS | OK |
| Rail1 | ✅ | ✅ | ⚠️ | 56 / 36 |
| Rail2 | ✅ | ✅ | ⚠️ | 56 / 36 |

---

## Validation Checks 

### Physical Layer Validation

✅ **No Action Required**: All links have matching speed, FEC settings, and no errors detected.

### Missing Links

✅ **No Action Required**: All expected links are present and operational.

### Cable Swap Analysis

The following table details specific cable misconfigurations where the physical connection does not match the expected design.

**Validation Rules:**
- **Rail 1 Alignment**: Expects `ionic_4`, `ionic_5`, `ionic_7`, `ionic_8`
- **Rail 2 Alignment**: Expects `ionic_0`, `ionic_1`, `ionic_2`, `ionic_3`
- **Leaf Group**: Host IP `172.<RailID><PodID>.<LeafGroup>.<HostID>` must match the switch suffix (e.g. `.1` -> `L1`).

**Physical Interface Layout (AMD MI355X Servers):**
- `enp9s0` is the **leftmost** interface when viewing the server from the rear
- `enp233s0` is the **rightmost** interface when viewing the server from the rear
- This helps identify which physical cable to swap during troubleshooting

| Host Link | RDMA Port | Current Link | Recommended Link |
|---|---|---|---|
| amd-mi355x-des2-1:enP1p10s0 | ionic_4 | Rail2-L2.8:Ethernet28 | Rail1-L2.8:Ethernet28 |
| amd-mi355x-des2-1:enP1p214s0 | ionic_7 | Rail2-L2.6:Ethernet20 | Rail1-L2.6:Ethernet20 |
| amd-mi355x-des2-1:enP1p56s0 | ionic_5 | Rail2-L2.7:Ethernet24 | Rail1-L2.7:Ethernet24 |
| amd-mi355x-des2-1:enp172s0 | ionic_2 | Rail1-L2.5:Ethernet16 | Rail2-L2.5:Ethernet16 |
| amd-mi355x-des2-1:enp217s0 | ionic_3 | Rail1-L2.6:Ethernet20 | Rail2-L2.6:Ethernet20 |
| amd-mi355x-des2-1:enp58s0 | ionic_1 | Rail1-L2.7:Ethernet24 | Rail2-L2.7:Ethernet24 |
| amd-mi355x-des2-1:enp6s0 | ionic_0 | Rail1-L2.8:Ethernet28 | Rail2-L2.8:Ethernet28 |
| amd-mi355x-des2-2:enP1p10s0 | ionic_4 | Rail2-L2.4:Ethernet12 | Rail1-L2.4:Ethernet12 |
| amd-mi355x-des2-2:enP1p214s0 | ionic_7 | Rail2-L2.2:Ethernet4 | Rail1-L2.2:Ethernet4 |
| amd-mi355x-des2-2:enP1p56s0 | ionic_5 | Rail2-L2.3:Ethernet8 | Rail1-L2.3:Ethernet8 |
| amd-mi355x-des2-2:enp172s0 | ionic_2 | Rail1-L2.1:Ethernet0 | Rail2-L2.1:Ethernet0 |
| amd-mi355x-des2-2:enp217s0 | ionic_3 | Rail1-L2.2:Ethernet4 | Rail2-L2.2:Ethernet4 |
| amd-mi355x-des2-2:enp58s0 | ionic_1 | Rail1-L2.3:Ethernet8 | Rail2-L2.3:Ethernet8 |
| amd-mi355x-des2-2:enp6s0 | ionic_0 | Rail1-L2.4:Ethernet12 | Rail2-L2.4:Ethernet12 |

**💡 Recommendations**:
1. **Physical Cable Swaps**: For each entry above, physically swap the cable from the 'Current Link' to the 'Recommended Link'
2. **Verification**: After swapping, verify with `ip addr` and `ibstat` that IP and RDMA device align correctly
3. **Documentation**: Update physical cable documentation to reflect correct topology
4. **Root Cause**: If swaps are frequent, review initial cabling process and labeling standards

### Architecture & Rail Topology

Analysis of architecture Type (Rail-Only vs Standard) and Multi-Plane consistency.

| Check | Status | Details |
|---|---|---|
| Architecture | ✅ PASS | Standard Leaf-Spine (4 spines) |
### Topology Consistency

✅ **No Action Required**: Topology graph is consistent with rules.

### Rail Balance Analysis

**Issue**: Host distribution is uneven across leaf switches.

| Leaf | Expected Hosts | Actual Hosts | Status |
|---|---|---|---|
| Rail1-L2 | 6 | **7** | ⚠️ IMBALANCED |
| Rail2-L2 | 6 | **7** | ⚠️ IMBALANCED |

**💡 Recommendations**:
1. **Redistribute Hosts**: Move host connections to achieve target of ? hosts per leaf
2. **Verify Topology**: Ensure physical cabling matches the intended design
3. **Check LLDP**: Confirm LLDP neighbors report correct switch connections
4. **Impact Assessment**: Imbalanced distribution may affect failover capacity and bandwidth

### Capacity & Oversubscription

| Tier | Device | Uplink BW | Downlink BW | Ratio | Status |
|---|---|---|---|---|---|
| Leaf | Rail1-L1 | 11200G | 9600G | 0.86:1 | ℹ️ INFO (0.9:1 Undersubscribed) |
| Leaf | Rail1-L2 | 11200G | 11200G | 1.00:1 | ✅ PASS (1:1) |
| Leaf | Rail2-L1 | 11200G | 9600G | 0.86:1 | ℹ️ INFO (0.9:1 Undersubscribed) |
| Leaf | Rail2-L2 | 11200G | 11200G | 1.00:1 | ✅ PASS (1:1) |

**💡 Status**: All devices have adequate capacity with no oversubscription. No changes needed.

### IP Configuration

| Issue | Device | Description | Severity |
|---|---|---|---|
| ️ RDMA/IP Mismatch | amd-mi355x-ses2-1:enp233s0 | RDMA ionic_6 maps to Subnet 1 but IP is 172.33.1.0 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi350x-ses2-1:enp233s0 | RDMA ionic_6 maps to Subnet 1 but IP is 172.33.1.8 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enp58s0 | RDMA ionic_1 maps to Subnet 65 but IP is 172.33.2.4 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enp6s0 | RDMA ionic_0 maps to Subnet 65 but IP is 172.33.2.6 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enp172s0 | RDMA ionic_2 maps to Subnet 65 but IP is 172.33.2.0 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enp217s0 | RDMA ionic_3 maps to Subnet 65 but IP is 172.33.2.2 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enp58s0 | RDMA ionic_1 maps to Subnet 65 but IP is 172.33.2.12 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enp6s0 | RDMA ionic_0 maps to Subnet 65 but IP is 172.33.2.14 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enp172s0 | RDMA ionic_2 maps to Subnet 65 but IP is 172.33.2.8 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enp217s0 | RDMA ionic_3 maps to Subnet 65 but IP is 172.33.2.10 (Subnet 33) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enP1p56s0 | RDMA ionic_5 maps to Subnet 33 but IP is 172.65.2.4 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enP1p10s0 | RDMA ionic_4 maps to Subnet 33 but IP is 172.65.2.6 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enP1p169s0 | RDMA ionic_6 maps to Subnet 1 but IP is 172.65.2.0 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-2:enP1p214s0 | RDMA ionic_7 maps to Subnet 33 but IP is 172.65.2.2 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enP1p56s0 | RDMA ionic_5 maps to Subnet 33 but IP is 172.65.2.12 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enP1p10s0 | RDMA ionic_4 maps to Subnet 33 but IP is 172.65.2.14 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enP1p169s0 | RDMA ionic_6 maps to Subnet 1 but IP is 172.65.2.8 (Subnet 65) | Warning |
| ️ RDMA/IP Mismatch | amd-mi355x-des2-1:enP1p214s0 | RDMA ionic_7 maps to Subnet 33 but IP is 172.65.2.10 (Subnet 65) | Warning |

**💡 Recommendations**:
1. Check the netplan configuration (`/etc/netplan/*.yaml`) to ensure:
   - Correct mapping between MAC addresses and interface names
   - Proper IP address assignment to each interface
   - Consistent NIC card ordering is maintained across all hosts
2. Verify RDMA device to subnet mappings align with `fabric_rules.yaml`
3. Consider using fixed MAC addresses in netplan to prevent interface name changes after reboots

### Congestion Audit (DCQCN/PFC)

Audit of Flow Control, ECN thresholds, and Headroom calculations.

| Check | Status | Details |
|---|---|---|
| DCQCN Audit | ⚠️ SKIP | ECN thresholds not captured |
### BGP Configuration

Validation of BGP routing session health across spine and superspine switches.

> [!WARNING]
> Unconfigured or idle BGP sessions will severely impact load distribution across ECMP paths, leading to congestion, packet drops, and degraded application performance. All fabric uplinks should have active BGP sessions established.

| Device | Status | Total Sessions | Established | Idle/Unconfigured | Details |
|---|---|---|---|---|---|
| Rail1-S1 | ⚠️ WARN | 46 | 46 | 8 | 46/46 established, 8 unconfigured (AS 0) |
| Rail1-S2 | ⚠️ WARN | 54 | 46 | 8 | 46/54 established, 8 unconfigured (AS 0) |
| Rail2-S1 | ⚠️ WARN | 54 | 46 | 8 | 46/54 established, 8 unconfigured (AS 0) |
| Rail2-S2 | ⚠️ WARN | 54 | 46 | 8 | 46/54 established, 8 unconfigured (AS 0) |
| SSP1 | ⚠️ WARN | 36 | 36 | 16 | 36/36 established, 16 unconfigured (AS 0) |
| SSP2 | ❌ FAIL | 52 | 36 | 16 | 36/52 established (69%), 16 unconfigured |

**💡 Recommendations:**

1. **Configure Missing BGP Neighbors**: Interfaces showing `AS 0` indicate unconfigured BGP sessions
   - Review BGP configuration: `vtysh -c 'show run bgp'`
   - Verify peer IP addresses and AS numbers
   - Check interface IP configuration: `show ip interface`

2. **Troubleshoot Idle Sessions**: Active BGP peers stuck in Idle state
   - Verify IP connectivity to peer: `ping <peer-ip>`
   - Check BGP daemon status: `docker ps | grep bgp`
   - Review BGP logs: `show logging | grep -i bgp`
   - Confirm no firewall blocking TCP port 179

3. **Impact Assessment**:
   - **Load Distribution**: Missing BGP sessions reduce available ECMP paths
   - **Packet Drops**: Traffic concentrated on fewer links causes congestion
   - **Performance**: Application latency increases due to buffer fills
   - **Resilience**: Network has reduced redundancy in case of link failures

4. **Verification After Fix**:
   - Confirm sessions are established: `vtysh -c 'show ip bgp summary'`
   - Verify route exchange: `vtysh -c 'show ip bgp neighbors <peer> routes'`
   - Check ECMP path count: `ip route show | grep nexthop`
   - Monitor link utilization: `show interfaces counters rates`


---

## Conclusion: Prioritized Action Checklist

✅ **No action items** - All validation checks passed!
-e 

FILE: ./playbooks/networking/results/fabric_discovery/fabric_topology.md
---
# Fabric Topology Details

**Generated**: 2026-01-11 09:12:32

## Topology Overview

- **Rail**
  - 2 rails; each rail has 2 leafs and 2 spines.
- **Leaf**
  - Each leaf connects to both spines in its rail.
  - Leaf L1 uses spine ports 1–4 (2 links per port).
  - Leaf L2 uses spine ports 8–12 (2 links per port).
- **Spine**
  - Each spine connects to its superspine on 9 superspine ports (per rail).
  - Uses spine ports 33–41 for uplinks.
- **SuperSpine**
  - SSP1 carries Rail1 on ports 1–9 and Rail2 on 15–23.
  - SSP2 mirrors this for the second spine of each rail.
- **Host**
  - Each host has 4 links per rail.
  - Consistent mapping of server index → leaf ports on both rails (ports 1–8 for servers 1–4, ports 9–10 additionally for server5 on L2).

## Devices and roles

| Type | Name |
|---|---|
| Rail | Rail1, Rail2 |
| Leaf | Rail1–2-L1, Rail1–2-L2 |
| Spine | Rail1–2-S1, Rail1–2-S2 |
| SuperSpine | SSP1–2 |
| Host | amd-mi355x-1, amd-mi355x-2, amd-mi355x-3, amd-mi355x-4, amd-mi355x-5, amd-mi355x-6, amd-mi355x-7, amd-mi355x-8, amd-mi355x-9, amd-mi355x-des2-1, amd-mi355x-des2-2, amd-mi350, 355x-ses2-1 |

## Leaf–spine links per rail

### Per-rail summary

| Rail | Leaf | Spine | Links | Leaf host-ports used | Spine ports used | Pattern description |
|---|---|---|---|---|---|---|
| Rail1 | Rail1-L1 | Rail1-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail1 | Rail1-L1 | Rail1-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail1 | Rail1-L2 | Rail1-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |
| Rail1 | Rail1-L2 | Rail1-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |
| Rail2 | Rail2-L1 | Rail2-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail2 | Rail2-L1 | Rail2-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52 (dup) | 1 links per spine port 0–52 |
| Rail2 | Rail2-L2 | Rail2-S1 | 14 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |
| Rail2 | Rail2-L2 | Rail2-S2 | 14 | 312, 316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 356, 360, 364 (dup) | 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 (dup) | 1 links per spine port 56–108 |

### Totals

| Rail | Total leaf–spine links |
|---|---|
| Rail1 | 56 |
| Rail2 | 56 |
| All | 112 |

## Spine–superspine links

### Per-spine summary

| Spine | SuperSpine | Links | Spine ports used (dup) | SuperSpine ports used (dup) | Rail |
|---|---|---|---|---|---|
| Rail1-S1 | SSP1 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1 |
| Rail1-S2 | SSP2 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1 |
| Rail2-S1 | SSP1 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2 |
| Rail2-S2 | SSP2 | 18 | 256, 260, 264, 268, 272, 276, 280, 284, 288, 292, 296, 300, 304, 308, 312, 316, 320, 324 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2 |

### Superspine port allocation

| SuperSpine | Rail | Port range used | Source spines |
|---|---|---|---|
| SSP1 | Rail1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1-S1 |
| SSP1 | Rail2 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2-S1 |
| SSP2 | Rail1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68 | Rail1-S2 |
| SSP2 | Rail2 | 112, 116, 120, 124, 128, 132, 136, 140, 144, 148, 152, 156, 160, 164, 168, 172, 176, 180 | Rail2-S2 |

### Totals

| Rail | Total spine–superspine links |
|---|---|
| Rail1 | 36 |
| Rail2 | 36 |
| All | 72 |

## Leaf–host links

### Per-leaf summary

| Leaf | Hosts covered | Leaf ports used | Links | Rail |
|---|---|---|---|---|
| Rail1-L1 | amd-mi355x-1, amd-mi355x-3, amd-mi355x-5, amd-mi355x-7, amd-mi350, 355x-ses2-1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92 | 24 | Rail1 |
| Rail1-L2 | amd-mi355x-2, amd-mi355x-4, amd-mi355x-6, amd-mi355x-8, amd-mi355x-9, amd-mi355x-des2-1, amd-mi355x-des2-2 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 | 28 | Rail1 |
| Rail2-L1 | amd-mi355x-1, amd-mi355x-3, amd-mi355x-5, amd-mi355x-7, amd-mi350, 355x-ses2-1 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92 | 24 | Rail2 |
| Rail2-L2 | amd-mi355x-2, amd-mi355x-4, amd-mi355x-6, amd-mi355x-8, amd-mi355x-9, amd-mi355x-des2-1, amd-mi355x-des2-2 | 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108 | 28 | Rail2 |

### Per-host pattern (logical)

| Host | Rail1 leafs/ports | Rail2 leafs/ports | Links per host |
|---|---|---|---|
| amd-mi350x-ses2-1 | Rail1-L1: 16, 20, 24, 28 | Rail2-L1: 16, 20, 24, 28 | 8 |
| amd-mi355x-1 | Rail1-L1: 32, 36, 40, 44 | Rail2-L1: 32, 36, 40, 44 | 8 |
| amd-mi355x-2 | Rail1-L2: 32, 36, 40, 44 | Rail2-L2: 32, 36, 40, 44 | 8 |
| amd-mi355x-3 | Rail1-L1: 48, 52, 56, 60 | Rail2-L1: 48, 52, 56, 60 | 8 |
| amd-mi355x-4 | Rail1-L2: 48, 52, 56, 60 | Rail2-L2: 48, 52, 56, 60 | 8 |
| amd-mi355x-5 | Rail1-L1: 64, 68, 72, 76 | Rail2-L1: 64, 68, 72, 76 | 8 |
| amd-mi355x-6 | Rail1-L2: 64, 68, 72, 76 | Rail2-L2: 64, 68, 72, 76 | 8 |
| amd-mi355x-7 | Rail1-L1: 80, 84, 88, 92 | Rail2-L1: 80, 84, 88, 92 | 8 |
| amd-mi355x-8 | Rail1-L2: 80, 84, 88, 92 | Rail2-L2: 80, 84, 88, 92 | 8 |
| amd-mi355x-9 | Rail1-L2: 96, 100, 104, 108 | Rail2-L2: 96, 100, 104, 108 | 8 |
| amd-mi355x-des2-1 | Rail1-L2: 16, 20, 24, 28 | Rail2-L2: 16, 20, 24, 28 | 8 |
| amd-mi355x-des2-2 | Rail1-L2: 0, 4, 8, 12 | Rail2-L2: 0, 4, 8, 12 | 8 |
| amd-mi355x-ses2-1 | Rail1-L1: 0, 4, 8, 12 | Rail2-L1: 0, 4, 8, 12 | 8 |

### Totals

| Rail | Total leaf–host links |
|---|---|
| Rail1 | 52 |
| Rail2 | 52 |
| All | 104 |
-e 

FILE: ./playbooks/networking/results/fabric_discovery/fabric_summary.md
---
# Fabric Discovery Report
**Generated**: 2026-01-11 09:12:32

## Executive Summary
### Overall Health
- ✅ **301** healthy links (100.0%)
- ⚠️ **38** warnings (12.6%)
- ❌ **14** critical issues (4.7%)
- **Architecture**: Split Rail-Optimized

### Key Statistics
- **Total Devices**: 23 (4 Leaf | 4 Spine | 2 SSP | 13 Host)
- **Total Links**: 301
- **Total Rails**: 2
- **Port Errors**: 248
- **Speed Mismatches**: 0

## Critical Issues (52)
| # | Issue | Severity |
|---|-------|----------|
| 1 | ⚠️ PFC Enabled on Rail1-L1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 2 | ⚠️ PFC Enabled on Rail1-L1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 3 | ⚠️ PFC Enabled on Rail1-L2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 4 | ⚠️ PFC Enabled on Rail1-L2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 5 | ⚠️ PFC Enabled on Rail1-S1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 6 | ⚠️ PFC Enabled on Rail1-S1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 7 | ⚠️ PFC Enabled on Rail1-S2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 8 | ⚠️ PFC Enabled on Rail1-S2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 9 | ⚠️ PFC Enabled on Rail2-L1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 10 | ⚠️ PFC Enabled on Rail2-L1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 11 | ⚠️ PFC Enabled on Rail2-L2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 12 | ⚠️ PFC Enabled on Rail2-L2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 13 | ⚠️ PFC Enabled on Rail2-S1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 14 | ⚠️ PFC Enabled on Rail2-S1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 15 | ⚠️ PFC Enabled on Rail2-S2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 16 | ⚠️ PFC Enabled on Rail2-S2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 17 | ⚠️ PFC Enabled on SSP1:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 18 | ⚠️ PFC Enabled on SSP1:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 19 | ⚠️ PFC Enabled on SSP2:Ethernet512 (Should be Disabled for UEC) | 🟡 Warning |
| 20 | ⚠️ PFC Enabled on SSP2:Ethernet513 (Should be Disabled for UEC) | 🟡 Warning |
| 21 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-ses2-1:enp233s0: RDMA ionic_6 maps to Subnet 1 but IP is 172.33.1.0 (Subnet 33) | 🟡 Warning |
| 22 | ⚠️ RDMA/IP Mismatch: Host amd-mi350x-ses2-1:enp233s0: RDMA ionic_6 maps to Subnet 1 but IP is 172.33.1.8 (Subnet 33) | 🟡 Warning |
| 23 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enp58s0: RDMA ionic_1 maps to Subnet 65 but IP is 172.33.2.4 (Subnet 33) | 🟡 Warning |
| 24 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enp6s0: RDMA ionic_0 maps to Subnet 65 but IP is 172.33.2.6 (Subnet 33) | 🟡 Warning |
| 25 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enp172s0: RDMA ionic_2 maps to Subnet 65 but IP is 172.33.2.0 (Subnet 33) | 🟡 Warning |
| 26 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enp217s0: RDMA ionic_3 maps to Subnet 65 but IP is 172.33.2.2 (Subnet 33) | 🟡 Warning |
| 27 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enp58s0: RDMA ionic_1 maps to Subnet 65 but IP is 172.33.2.12 (Subnet 33) | 🟡 Warning |
| 28 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enp6s0: RDMA ionic_0 maps to Subnet 65 but IP is 172.33.2.14 (Subnet 33) | 🟡 Warning |
| 29 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enp172s0: RDMA ionic_2 maps to Subnet 65 but IP is 172.33.2.8 (Subnet 33) | 🟡 Warning |
| 30 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enp217s0: RDMA ionic_3 maps to Subnet 65 but IP is 172.33.2.10 (Subnet 33) | 🟡 Warning |
| 31 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enP1p56s0: RDMA ionic_5 maps to Subnet 33 but IP is 172.65.2.4 (Subnet 65) | 🟡 Warning |
| 32 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enP1p10s0: RDMA ionic_4 maps to Subnet 33 but IP is 172.65.2.6 (Subnet 65) | 🟡 Warning |
| 33 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enP1p169s0: RDMA ionic_6 maps to Subnet 1 but IP is 172.65.2.0 (Subnet 65) | 🟡 Warning |
| 34 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-2:enP1p214s0: RDMA ionic_7 maps to Subnet 33 but IP is 172.65.2.2 (Subnet 65) | 🟡 Warning |
| 35 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enP1p56s0: RDMA ionic_5 maps to Subnet 33 but IP is 172.65.2.12 (Subnet 65) | 🟡 Warning |
| 36 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enP1p10s0: RDMA ionic_4 maps to Subnet 33 but IP is 172.65.2.14 (Subnet 65) | 🟡 Warning |
| 37 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enP1p169s0: RDMA ionic_6 maps to Subnet 1 but IP is 172.65.2.8 (Subnet 65) | 🟡 Warning |
| 38 | ⚠️ RDMA/IP Mismatch: Host amd-mi355x-des2-1:enP1p214s0: RDMA ionic_7 maps to Subnet 33 but IP is 172.65.2.10 (Subnet 65) | 🟡 Warning |
| 39 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enp58s0 (ionic_1) connected to Rail1-L2.3:Ethernet8 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.3:Ethernet8 to Rail2-L2.3:Ethernet8 | 🔴 Critical |
| 40 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enp6s0 (ionic_0) connected to Rail1-L2.4:Ethernet12 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.4:Ethernet12 to Rail2-L2.4:Ethernet12 | 🔴 Critical |
| 41 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enp172s0 (ionic_2) connected to Rail1-L2.1:Ethernet0 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.1:Ethernet0 to Rail2-L2.1:Ethernet0 | 🔴 Critical |
| 42 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enp217s0 (ionic_3) connected to Rail1-L2.2:Ethernet4 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.2:Ethernet4 to Rail2-L2.2:Ethernet4 | 🔴 Critical |
| 43 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enp58s0 (ionic_1) connected to Rail1-L2.7:Ethernet24 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.7:Ethernet24 to Rail2-L2.7:Ethernet24 | 🔴 Critical |
| 44 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enp6s0 (ionic_0) connected to Rail1-L2.8:Ethernet28 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.8:Ethernet28 to Rail2-L2.8:Ethernet28 | 🔴 Critical |
| 45 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enp172s0 (ionic_2) connected to Rail1-L2.5:Ethernet16 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.5:Ethernet16 to Rail2-L2.5:Ethernet16 | 🔴 Critical |
| 46 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enp217s0 (ionic_3) connected to Rail1-L2.6:Ethernet20 (Wrong Rail) -> Recommendation: Swap cable from Rail1-L2.6:Ethernet20 to Rail2-L2.6:Ethernet20 | 🔴 Critical |
| 47 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enP1p56s0 (ionic_5) connected to Rail2-L2.3:Ethernet8 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.3:Ethernet8 to Rail1-L2.3:Ethernet8 | 🔴 Critical |
| 48 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enP1p10s0 (ionic_4) connected to Rail2-L2.4:Ethernet12 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.4:Ethernet12 to Rail1-L2.4:Ethernet12 | 🔴 Critical |
| 49 | ❌ Cable Swap Detected: Host amd-mi355x-des2-2 intf enP1p214s0 (ionic_7) connected to Rail2-L2.2:Ethernet4 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.2:Ethernet4 to Rail1-L2.2:Ethernet4 | 🔴 Critical |
| 50 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enP1p56s0 (ionic_5) connected to Rail2-L2.7:Ethernet24 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.7:Ethernet24 to Rail1-L2.7:Ethernet24 | 🔴 Critical |
| 51 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enP1p10s0 (ionic_4) connected to Rail2-L2.8:Ethernet28 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.8:Ethernet28 to Rail1-L2.8:Ethernet28 | 🔴 Critical |
| 52 | ❌ Cable Swap Detected: Host amd-mi355x-des2-1 intf enP1p214s0 (ionic_7) connected to Rail2-L2.6:Ethernet20 (Wrong Rail) -> Recommendation: Swap cable from Rail2-L2.6:Ethernet20 to Rail1-L2.6:Ethernet20 | 🔴 Critical |

## Fabric Topology Overview

### Switch to Switch Connection Matrix
| Device | SSP1 | SSP2 | Rail1-S1 | Rail1-S2 | Rail2-S1 | Rail2-S2 | Rail1-L1 | Rail1-L2 | Rail2-L1 | Rail2-L2 |
|---|---|---|---|---|---|---|---|---|---|---|
| **SSP1** | . |  | 18 |  | 18 |  |  |  |  |  |
| **SSP2** |  | . |  | 18 |  | 18 |  |  |  |  |
| **Rail1-S1** | 18 |  | . |  |  |  | 14 | 14 |  |  |
| **Rail1-S2** |  | 18 |  | . |  |  | 14 | 14 |  |  |
| **Rail2-S1** | 18 |  |  |  | . |  |  |  | 14 | 14 |
| **Rail2-S2** |  | 18 |  |  |  | . |  |  | 14 | 14 |
| **Rail1-L1** |  |  | 14 | 14 |  |  | . |  |  |  |
| **Rail1-L2** |  |  | 14 | 14 |  |  |  | . |  |  |
| **Rail2-L1** |  |  |  |  | 14 | 14 |  |  | . |  |
| **Rail2-L2** |  |  |  |  | 14 | 14 |  |  |  | . |

### Host to Leaf Connection Matrix
| Device | Rail1-L1 | Rail1-L2 | Rail2-L1 | Rail2-L2 |
|---|---|---|---|---|
| **amd-mi350x-ses2-1** | 4 |  | 4 |  |
| **amd-mi355x-1** | 4 |  | 4 |  |
| **amd-mi355x-2** |  | 4 |  | 4 |
| **amd-mi355x-3** | 4 |  | 4 |  |
| **amd-mi355x-4** |  | 4 |  | 4 |
| **amd-mi355x-5** | 4 |  | 4 |  |
| **amd-mi355x-6** |  | 4 |  | 4 |
| **amd-mi355x-7** | 4 |  | 4 |  |
| **amd-mi355x-8** |  | 4 |  | 4 |
| **amd-mi355x-9** |  | 4 |  | 4 |
| **amd-mi355x-des2-1** |  | 4 |  | 4 |
| **amd-mi355x-des2-2** |  | 4 |  | 4 |
| **amd-mi355x-ses2-1** | 4 |  | 4 |  |

## Configuration Audits

### Rail Balance (Hosts per Leaf per Rail)
| Leaf | Rail 0 | Rail 1 | Rail 2 | Rail 3 | Status |
|------|--------|--------|--------|--------|--------|
| Frontend-DN | 0 | 0 | 0 | 0 | ✅ Balanced |
| Rail1-L1 | 0 | 0 | 6 | 6 | ✅ Balanced |
| Rail1-L2 | 0 | 0 | 5 | 5 | ✅ Balanced |
| Rail2-L1 | 6 | 6 | 0 | 0 | ✅ Balanced |
| Rail2-L2 | 7 | 7 | 2 | 2 | ⚠️ Imbalanced |

### RDMA Mapping Consistency
| Interface | RDMA Device | Status |
|-----------|-------------|--------|

## Port Error Details

### Switch Port Error Details
| Device | Port | RX_ERR | TX_ERR | RX_DRP | TX_DRP | Total |
|--------|------|--------|--------|--------|--------|-------|
| Rail1-L1 | Ethernet48 | 0 | 0 | 205501 | 0 | **205501** |
| Rail1-L1 | Ethernet92 | 0 | 0 | 195127 | 0 | **195127** |
| Rail1-L1 | Ethernet88 | 0 | 0 | 193930 | 0 | **193930** |
| Rail1-L1 | Ethernet64 | 0 | 0 | 191772 | 0 | **191772** |
| Rail1-L1 | Ethernet52 | 0 | 0 | 189099 | 0 | **189099** |
| Rail1-L1 | Ethernet60 | 0 | 0 | 185794 | 0 | **185794** |
| Rail1-L1 | Ethernet56 | 0 | 0 | 182198 | 0 | **182198** |
| Rail1-L1 | Ethernet36 | 0 | 0 | 176871 | 0 | **176871** |
| Rail1-L1 | Ethernet68 | 0 | 0 | 176645 | 0 | **176645** |
| Rail1-S2 | Ethernet88 | 0 | 0 | 175898 | 0 | **175898** |
| Rail1-L1 | Ethernet72 | 0 | 0 | 175866 | 0 | **175866** |
| Rail1-S2 | Ethernet92 | 0 | 0 | 175683 | 0 | **175683** |
| Rail1-S2 | Ethernet64 | 0 | 0 | 175681 | 0 | **175681** |
| Rail1-S2 | Ethernet76 | 0 | 0 | 174885 | 0 | **174885** |
| Rail1-S2 | Ethernet104 | 0 | 0 | 174549 | 1 | **174550** |
| Rail1-S2 | Ethernet108 | 0 | 0 | 174504 | 0 | **174504** |
| Rail1-S2 | Ethernet72 | 0 | 0 | 174451 | 0 | **174451** |
| Rail1-L1 | Ethernet80 | 0 | 0 | 174215 | 0 | **174215** |
| Rail1-L1 | Ethernet76 | 0 | 0 | 173245 | 0 | **173245** |
| Rail1-S2 | Ethernet100 | 0 | 0 | 172984 | 4 | **172988** |
| Rail1-L1 | Ethernet84 | 0 | 0 | 171984 | 0 | **171984** |
| Rail1-S2 | Ethernet84 | 0 | 0 | 171105 | 0 | **171105** |
| Rail1-S2 | Ethernet80 | 0 | 0 | 169715 | 0 | **169715** |
| Rail1-S2 | Ethernet68 | 0 | 0 | 168928 | 0 | **168928** |
| Rail1-L1 | Ethernet32 | 0 | 0 | 167491 | 0 | **167491** |
| Rail1-S2 | Ethernet96 | 0 | 0 | 166336 | 0 | **166336** |
| Rail1-L1 | Ethernet40 | 0 | 0 | 158038 | 0 | **158038** |
| Rail1-L1 | Ethernet44 | 0 | 0 | 146120 | 0 | **146120** |
| Rail1-L2 | Ethernet92 | 0 | 0 | 140064 | 0 | **140064** |
| Rail1-L2 | Ethernet88 | 0 | 0 | 129270 | 0 | **129270** |
| Rail1-L2 | Ethernet80 | 0 | 0 | 116056 | 0 | **116056** |
| Rail2-L2 | Ethernet84 | 0 | 0 | 111800 | 0 | **111800** |
| Rail2-L2 | Ethernet80 | 0 | 0 | 108683 | 0 | **108683** |
| Rail2-L2 | Ethernet88 | 0 | 0 | 92665 | 0 | **92665** |
| Rail2-L2 | Ethernet36 | 0 | 0 | 85692 | 0 | **85692** |
| Rail2-L2 | Ethernet68 | 0 | 0 | 77357 | 0 | **77357** |
| Rail2-L1 | Ethernet88 | 0 | 0 | 74121 | 0 | **74121** |
| Rail2-L2 | Ethernet32 | 0 | 0 | 72201 | 0 | **72201** |
| Rail1-L2 | Ethernet32 | 0 | 0 | 71428 | 0 | **71428** |
| Rail2-L2 | Ethernet92 | 0 | 0 | 69908 | 0 | **69908** |
| Rail2-L1 | Ethernet92 | 0 | 0 | 69322 | 0 | **69322** |
| Rail1-L2 | Ethernet40 | 0 | 0 | 68860 | 0 | **68860** |
| Rail1-L2 | Ethernet84 | 0 | 0 | 68757 | 0 | **68757** |
| Rail2-L2 | Ethernet40 | 0 | 0 | 68353 | 0 | **68353** |
| Rail2-L1 | Ethernet68 | 0 | 0 | 64924 | 0 | **64924** |
| Rail1-L2 | Ethernet64 | 0 | 0 | 63906 | 0 | **63906** |
| Rail2-L2 | Ethernet76 | 0 | 0 | 63640 | 0 | **63640** |
| Rail2-L1 | Ethernet84 | 0 | 0 | 63365 | 0 | **63365** |
| Rail2-L1 | Ethernet80 | 0 | 0 | 61613 | 0 | **61613** |
| Rail1-L2 | Ethernet72 | 0 | 0 | 61320 | 0 | **61320** |
| Rail2-L1 | Ethernet60 | 0 | 0 | 55980 | 0 | **55980** |
| Rail1-L2 | Ethernet76 | 0 | 0 | 54373 | 0 | **54373** |
| Rail2-L2 | Ethernet72 | 0 | 0 | 52965 | 0 | **52965** |
| Rail2-L2 | Ethernet64 | 0 | 0 | 52162 | 0 | **52162** |
| Rail1-L2 | Ethernet68 | 0 | 0 | 51620 | 0 | **51620** |
| Rail2-L1 | Ethernet72 | 0 | 0 | 50992 | 0 | **50992** |
| Rail1-L2 | Ethernet44 | 0 | 0 | 50966 | 0 | **50966** |
| Rail2-L1 | Ethernet64 | 0 | 0 | 49531 | 0 | **49531** |
| Rail2-L1 | Ethernet56 | 0 | 0 | 46652 | 0 | **46652** |
| Rail1-L2 | Ethernet36 | 0 | 0 | 45874 | 0 | **45874** |
| Rail2-L1 | Ethernet52 | 0 | 0 | 45135 | 0 | **45135** |
| Rail2-L1 | Ethernet48 | 0 | 0 | 40279 | 0 | **40279** |
| Rail2-L2 | Ethernet44 | 0 | 0 | 39970 | 0 | **39970** |
| Rail2-L1 | Ethernet32 | 0 | 0 | 31732 | 0 | **31732** |
| Rail2-L1 | Ethernet76 | 0 | 0 | 31342 | 0 | **31342** |
| Rail2-L1 | Ethernet40 | 0 | 0 | 28514 | 0 | **28514** |
| Rail2-L1 | Ethernet36 | 0 | 0 | 28237 | 0 | **28237** |
| Rail1-L2 | Ethernet56 | 0 | 0 | 26363 | 0 | **26363** |
| Rail2-L1 | Ethernet44 | 0 | 0 | 20980 | 0 | **20980** |
| Rail1-L2 | Ethernet48 | 0 | 0 | 18841 | 0 | **18841** |
| Rail1-L2 | Ethernet60 | 0 | 0 | 17413 | 0 | **17413** |
| Rail1-L2 | Ethernet52 | 0 | 0 | 16739 | 0 | **16739** |
| Rail2-L2 | Ethernet56 | 0 | 0 | 16419 | 0 | **16419** |
| Rail2-L2 | Ethernet48 | 0 | 0 | 15103 | 0 | **15103** |
| Rail2-L2 | Ethernet60 | 0 | 0 | 14690 | 0 | **14690** |
| Rail2-L2 | Ethernet52 | 0 | 0 | 9863 | 0 | **9863** |
| Rail1-L2 | Ethernet352 | 0 | 0 | 5775 | 0 | **5775** |
| Rail1-L2 | Ethernet328 | 0 | 0 | 5614 | 0 | **5614** |
| Rail1-L2 | Ethernet344 | 0 | 0 | 5365 | 0 | **5365** |
| Rail1-L2 | Ethernet336 | 0 | 0 | 4991 | 0 | **4991** |
| Rail1-L2 | Ethernet340 | 0 | 0 | 4815 | 0 | **4815** |
| Rail1-L2 | Ethernet268 | 0 | 0 | 4797 | 0 | **4797** |
| Rail1-L2 | Ethernet288 | 0 | 0 | 4783 | 0 | **4783** |
| Rail1-L2 | Ethernet280 | 0 | 0 | 4731 | 0 | **4731** |
| Rail2-L2 | Ethernet352 | 0 | 0 | 4695 | 0 | **4695** |
| Rail1-L2 | Ethernet364 | 0 | 0 | 4661 | 0 | **4661** |
| Rail1-L2 | Ethernet300 | 0 | 0 | 4658 | 0 | **4658** |
| Rail1-L2 | Ethernet316 | 0 | 0 | 4533 | 0 | **4533** |
| Rail2-L2 | Ethernet328 | 0 | 0 | 4394 | 0 | **4394** |
| Rail1-L2 | Ethernet272 | 0 | 0 | 4258 | 0 | **4258** |
| Rail2-L2 | Ethernet336 | 0 | 0 | 4242 | 0 | **4242** |
| Rail2-L2 | Ethernet324 | 0 | 0 | 4210 | 0 | **4210** |
| Rail1-L2 | Ethernet296 | 0 | 0 | 4200 | 0 | **4200** |
| Rail2-L2 | Ethernet340 | 0 | 0 | 3970 | 0 | **3970** |
| Rail1-L2 | Ethernet260 | 0 | 0 | 3909 | 0 | **3909** |
| Rail2-L2 | Ethernet364 | 0 | 0 | 3881 | 0 | **3881** |
| Rail2-L2 | Ethernet348 | 0 | 0 | 3854 | 0 | **3854** |
| Rail2-L2 | Ethernet356 | 0 | 0 | 3704 | 0 | **3704** |
| Rail2-L2 | Ethernet332 | 0 | 0 | 3659 | 0 | **3659** |
| Rail2-L1 | Ethernet308 | 0 | 0 | 3598 | 0 | **3598** |
| Rail2-L1 | Ethernet276 | 0 | 0 | 3196 | 0 | **3196** |
| Rail2-L2 | Ethernet344 | 0 | 0 | 3150 | 0 | **3150** |
| Rail2-L2 | Ethernet360 | 0 | 0 | 3140 | 0 | **3140** |
| Rail2-L2 | Ethernet320 | 0 | 0 | 3139 | 0 | **3139** |
| Rail2-L1 | Ethernet284 | 0 | 0 | 3014 | 0 | **3014** |
| Rail1-L2 | Ethernet332 | 0 | 0 | 2864 | 0 | **2864** |
| Rail1-L2 | Ethernet360 | 0 | 0 | 2748 | 0 | **2748** |
| Rail2-L1 | Ethernet260 | 0 | 0 | 2719 | 0 | **2719** |
| Rail2-L1 | Ethernet312 | 0 | 0 | 2634 | 0 | **2634** |
| Rail2-L2 | Ethernet292 | 0 | 0 | 2606 | 0 | **2606** |
| Rail1-L2 | Ethernet284 | 0 | 0 | 2584 | 0 | **2584** |
| Rail2-L2 | Ethernet296 | 0 | 0 | 2560 | 0 | **2560** |
| Rail2-L1 | Ethernet292 | 0 | 0 | 2528 | 0 | **2528** |
| Rail2-L2 | Ethernet264 | 0 | 0 | 2500 | 0 | **2500** |
| Rail2-L2 | Ethernet272 | 0 | 0 | 2495 | 0 | **2495** |
| Rail2-L1 | Ethernet316 | 0 | 0 | 2463 | 0 | **2463** |
| Rail2-L1 | Ethernet272 | 0 | 0 | 2462 | 0 | **2462** |
| Rail2-L2 | Ethernet288 | 0 | 0 | 2461 | 0 | **2461** |
| Rail2-L2 | Ethernet268 | 0 | 0 | 2445 | 0 | **2445** |
| Rail2-L2 | Ethernet284 | 0 | 0 | 2424 | 0 | **2424** |
| Rail1-L2 | Ethernet304 | 0 | 0 | 2412 | 0 | **2412** |
| Rail2-L2 | Ethernet308 | 0 | 0 | 2374 | 0 | **2374** |
| Rail2-L2 | Ethernet256 | 0 | 0 | 2368 | 0 | **2368** |
| Rail2-L1 | Ethernet256 | 0 | 0 | 2353 | 0 | **2353** |
| Rail2-L1 | Ethernet280 | 0 | 0 | 2315 | 0 | **2315** |
| Rail1-L2 | Ethernet264 | 0 | 0 | 2303 | 0 | **2303** |
| Rail2-L2 | Ethernet280 | 0 | 0 | 2269 | 0 | **2269** |
| Rail2-L1 | Ethernet296 | 0 | 0 | 2265 | 0 | **2265** |
| Rail2-L2 | Ethernet312 | 0 | 0 | 2239 | 0 | **2239** |
| Rail1-L2 | Ethernet276 | 0 | 0 | 2238 | 0 | **2238** |
| Rail2-L2 | Ethernet276 | 0 | 0 | 2193 | 0 | **2193** |
| Rail1-L2 | Ethernet356 | 0 | 0 | 2145 | 0 | **2145** |
| Rail2-L1 | Ethernet304 | 0 | 0 | 2132 | 0 | **2132** |
| Rail2-L2 | Ethernet300 | 0 | 0 | 2108 | 0 | **2108** |
| Rail1-L2 | Ethernet308 | 0 | 0 | 2095 | 0 | **2095** |
| Rail1-L2 | Ethernet324 | 0 | 0 | 2075 | 0 | **2075** |
| Rail1-L2 | Ethernet256 | 0 | 0 | 2067 | 0 | **2067** |
| Rail2-L1 | Ethernet268 | 0 | 0 | 2018 | 0 | **2018** |
| Rail2-L2 | Ethernet260 | 0 | 0 | 1999 | 0 | **1999** |
| Rail2-L2 | Ethernet304 | 0 | 0 | 1960 | 0 | **1960** |
| Rail1-L2 | Ethernet312 | 0 | 0 | 1899 | 0 | **1899** |
| Rail1-L2 | Ethernet348 | 0 | 0 | 1786 | 0 | **1786** |
| Rail1-L2 | Ethernet292 | 0 | 0 | 1661 | 0 | **1661** |
| Rail2-L1 | Ethernet264 | 0 | 0 | 1658 | 0 | **1658** |
| Rail1-L1 | Ethernet288 | 0 | 0 | 1622 | 0 | **1622** |
| Rail1-L2 | Ethernet320 | 0 | 0 | 1603 | 0 | **1603** |
| Rail2-L2 | Ethernet316 | 0 | 0 | 1579 | 0 | **1579** |
| Rail2-L1 | Ethernet360 | 0 | 0 | 1572 | 0 | **1572** |
| Rail2-L1 | Ethernet332 | 0 | 0 | 1538 | 0 | **1538** |
| Rail1-L1 | Ethernet284 | 0 | 0 | 1496 | 0 | **1496** |
| Rail1-L1 | Ethernet280 | 0 | 0 | 1494 | 0 | **1494** |
| Rail2-L1 | Ethernet348 | 0 | 0 | 1482 | 0 | **1482** |
| Rail2-L1 | Ethernet344 | 0 | 0 | 1477 | 0 | **1477** |
| Rail1-L1 | Ethernet304 | 0 | 0 | 1466 | 0 | **1466** |
| Rail1-L1 | Ethernet260 | 1 | 0 | 1380 | 0 | **1381** |
| Rail1-L1 | Ethernet268 | 1 | 0 | 1377 | 0 | **1378** |
| Rail1-L1 | Ethernet272 | 0 | 0 | 1375 | 0 | **1375** |
| Rail2-L1 | Ethernet352 | 0 | 0 | 1353 | 0 | **1353** |
| Rail1-L1 | Ethernet300 | 0 | 0 | 1347 | 0 | **1347** |
| Rail1-L1 | Ethernet276 | 0 | 0 | 1346 | 0 | **1346** |
| Rail1-L1 | Ethernet256 | 0 | 0 | 1345 | 0 | **1345** |
| Rail1-L1 | Ethernet312 | 0 | 0 | 1341 | 0 | **1341** |
| Rail2-L1 | Ethernet340 | 0 | 0 | 1336 | 0 | **1336** |
| Rail2-L1 | Ethernet364 | 0 | 0 | 1329 | 0 | **1329** |
| Rail2-L1 | Ethernet336 | 0 | 0 | 1309 | 0 | **1309** |
| Rail2-L1 | Ethernet324 | 0 | 0 | 1306 | 0 | **1306** |
| Rail1-L1 | Ethernet316 | 0 | 0 | 1294 | 0 | **1294** |
| Rail1-L1 | Ethernet292 | 0 | 0 | 1288 | 0 | **1288** |
| Rail1-L1 | Ethernet264 | 0 | 0 | 1283 | 0 | **1283** |
| Rail2-L1 | Ethernet328 | 0 | 0 | 1282 | 0 | **1282** |
| Rail1-L1 | Ethernet308 | 0 | 0 | 1270 | 0 | **1270** |
| Rail2-L1 | Ethernet320 | 0 | 0 | 1243 | 0 | **1243** |
| Rail2-L1 | Ethernet356 | 0 | 0 | 1157 | 0 | **1157** |
| Rail2-L1 | Ethernet288 | 0 | 0 | 1148 | 0 | **1148** |
| Rail1-L1 | Ethernet332 | 0 | 0 | 1136 | 0 | **1136** |
| Rail1-L1 | Ethernet296 | 0 | 0 | 1049 | 0 | **1049** |
| Rail1-L1 | Ethernet328 | 0 | 0 | 1048 | 0 | **1048** |
| Rail1-L1 | Ethernet324 | 1 | 0 | 1010 | 0 | **1011** |
| Rail1-L1 | Ethernet352 | 0 | 0 | 1011 | 0 | **1011** |
| Rail1-L1 | Ethernet344 | 0 | 0 | 1002 | 0 | **1002** |
| Rail1-L1 | Ethernet340 | 0 | 0 | 993 | 0 | **993** |
| Rail1-L1 | Ethernet356 | 0 | 0 | 986 | 0 | **986** |
| Rail1-L1 | Ethernet360 | 0 | 0 | 973 | 0 | **973** |
| Rail2-L1 | Ethernet300 | 0 | 0 | 961 | 0 | **961** |
| Rail1-L1 | Ethernet364 | 0 | 0 | 960 | 0 | **960** |
| Rail1-L1 | Ethernet320 | 0 | 0 | 957 | 0 | **957** |
| Rail1-L1 | Ethernet336 | 0 | 0 | 863 | 0 | **863** |
| Rail1-L1 | Ethernet348 | 0 | 0 | 812 | 0 | **812** |
| Rail1-S1 | Ethernet96 | 0 | 0 | 358 | 0 | **358** |
| Rail1-S1 | Ethernet80 | 0 | 0 | 353 | 0 | **353** |
| Rail1-S1 | Ethernet72 | 0 | 0 | 324 | 0 | **324** |
| Rail1-S1 | Ethernet88 | 0 | 0 | 313 | 0 | **313** |
| Rail1-S1 | Ethernet64 | 0 | 0 | 310 | 0 | **310** |
| Rail1-S1 | Ethernet100 | 0 | 0 | 287 | 1 | **288** |
| Rail1-S1 | Ethernet84 | 0 | 0 | 288 | 0 | **288** |
| Rail1-S1 | Ethernet104 | 0 | 0 | 281 | 1 | **282** |
| Rail1-S1 | Ethernet92 | 0 | 0 | 251 | 0 | **251** |
| Rail1-S1 | Ethernet76 | 0 | 0 | 243 | 0 | **243** |
| Rail1-S1 | Ethernet108 | 0 | 0 | 240 | 2 | **242** |
| Rail1-S1 | Ethernet68 | 0 | 0 | 184 | 0 | **184** |
| Rail1-S2 | Ethernet52 | 0 | 0 | 0 | 7 | **7** |
| Rail1-S1 | Ethernet32 | 0 | 0 | 0 | 6 | **6** |
| Rail1-S1 | Ethernet36 | 0 | 0 | 0 | 6 | **6** |
| Rail1-S1 | Ethernet40 | 0 | 0 | 0 | 6 | **6** |
| Rail1-S1 | Ethernet28 | 0 | 0 | 0 | 5 | **5** |
| Rail1-S2 | Ethernet36 | 0 | 0 | 0 | 5 | **5** |
| Rail1-S1 | Ethernet44 | 0 | 0 | 0 | 4 | **4** |
| Rail1-S1 | Ethernet52 | 0 | 0 | 0 | 4 | **4** |
| Rail1-S2 | Ethernet32 | 0 | 0 | 0 | 4 | **4** |
| Rail1-S2 | Ethernet48 | 0 | 0 | 0 | 4 | **4** |
| Rail1-S2 | Ethernet44 | 0 | 0 | 0 | 3 | **3** |
| Rail2-S1 | Ethernet40 | 0 | 0 | 0 | 3 | **3** |
| Rail2-S1 | Ethernet44 | 0 | 0 | 0 | 3 | **3** |
| Rail2-S2 | Ethernet36 | 0 | 0 | 0 | 3 | **3** |
| Rail1-S1 | Ethernet0 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet16 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet24 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet4 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet48 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet0 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet20 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet24 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet28 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S2 | Ethernet4 | 0 | 0 | 0 | 2 | **2** |
| Rail2-S1 | Ethernet104 | 0 | 0 | 0 | 2 | **2** |
| Rail2-S1 | Ethernet52 | 0 | 0 | 0 | 2 | **2** |
| Rail2-S2 | Ethernet40 | 0 | 0 | 0 | 2 | **2** |
| Rail2-S2 | Ethernet44 | 0 | 0 | 0 | 2 | **2** |
| Rail1-S1 | Ethernet12 | 0 | 0 | 0 | 1 | **1** |
| Rail1-S1 | Ethernet20 | 0 | 0 | 0 | 1 | **1** |
| Rail1-S1 | Ethernet8 | 0 | 0 | 0 | 1 | **1** |
| Rail1-S2 | Ethernet16 | 0 | 0 | 0 | 1 | **1** |
| Rail1-S2 | Ethernet8 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S1 | Ethernet100 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S1 | Ethernet32 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S1 | Ethernet48 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S1 | Ethernet96 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S2 | Ethernet100 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S2 | Ethernet104 | 0 | 0 | 0 | 1 | **1** |
| Rail2-S2 | Ethernet108 | 0 | 0 | 0 | 1 | **1** |

### Host Port Error Details
| Device | Port | RSFEC Uncorr | Rx Bad | Tx Bad | Total |
|--------|------|--------------|--------|--------|-------|
| amd-mi355x-des2-1 | enp58s0 | 37 | 0 | 0 | **37** |
| amd-mi355x-des2-1 | enP1p10s0 | 36 | 0 | 0 | **36** |
| amd-mi355x-des2-1 | enp172s0 | 32 | 0 | 0 | **32** |
| amd-mi355x-des2-1 | enp217s0 | 32 | 0 | 0 | **32** |
| amd-mi355x-des2-1 | enP1p214s0 | 31 | 0 | 0 | **31** |
| amd-mi355x-des2-1 | enP1p56s0 | 29 | 0 | 0 | **29** |
| amd-mi355x-des2-1 | enP1p169s0 | 29 | 0 | 0 | **29** |
| amd-mi355x-des2-1 | enP1p6s0 | 18 | 0 | 0 | **18** |

## Full Connection Breakdown
```text

🔹 SSP1 [SUPERSPINE] (Total: 36)
    └── Rail1-S1             (spine): 18 links
    └── Rail2-S1             (spine): 18 links

🔹 SSP2 [SUPERSPINE] (Total: 36)
    └── Rail1-S2             (spine): 18 links
    └── Rail2-S2             (spine): 18 links

🔹 Rail1-S1 [SPINE] (Total: 46)
    └── Rail1-L1             (leaf): 14 links
    └── Rail1-L2             (leaf): 14 links
    └── SSP1                 (superspine): 18 links

🔹 Rail1-S2 [SPINE] (Total: 46)
    └── Rail1-L1             (leaf): 14 links
    └── Rail1-L2             (leaf): 14 links
    └── SSP2                 (superspine): 18 links

🔹 Rail2-S1 [SPINE] (Total: 46)
    └── Rail2-L1             (leaf): 14 links
    └── Rail2-L2             (leaf): 14 links
    └── SSP1                 (superspine): 18 links

🔹 Rail2-S2 [SPINE] (Total: 46)
    └── Rail2-L1             (leaf): 14 links
    └── Rail2-L2             (leaf): 14 links
    └── SSP2                 (superspine): 18 links

🔹 Rail1-L1 [LEAF] (Total: 52)
    └── Rail1-S1             (spine): 14 links
    └── Rail1-S2             (spine): 14 links
    └── amd-mi350x-ses2-1    (host): 4 links
    └── amd-mi355x-1         (host): 4 links
    └── amd-mi355x-3         (host): 4 links
    └── amd-mi355x-5         (host): 4 links
    └── amd-mi355x-7         (host): 4 links
    └── amd-mi355x-ses2-1    (host): 4 links

🔹 Rail1-L2 [LEAF] (Total: 56)
    └── Rail1-S1             (spine): 14 links
    └── Rail1-S2             (spine): 14 links
    └── amd-mi355x-2         (host): 4 links
    └── amd-mi355x-4         (host): 4 links
    └── amd-mi355x-6         (host): 4 links
    └── amd-mi355x-8         (host): 4 links
    └── amd-mi355x-9         (host): 4 links
    └── amd-mi355x-des2-1    (host): 4 links
    └── amd-mi355x-des2-2    (host): 4 links

🔹 Rail2-L1 [LEAF] (Total: 52)
    └── Rail2-S1             (spine): 14 links
    └── Rail2-S2             (spine): 14 links
    └── amd-mi350x-ses2-1    (host): 4 links
    └── amd-mi355x-1         (host): 4 links
    └── amd-mi355x-3         (host): 4 links
    └── amd-mi355x-5         (host): 4 links
    └── amd-mi355x-7         (host): 4 links
    └── amd-mi355x-ses2-1    (host): 4 links

🔹 Rail2-L2 [LEAF] (Total: 56)
    └── Rail2-S1             (spine): 14 links
    └── Rail2-S2             (spine): 14 links
    └── amd-mi355x-2         (host): 4 links
    └── amd-mi355x-4         (host): 4 links
    └── amd-mi355x-6         (host): 4 links
    └── amd-mi355x-8         (host): 4 links
    └── amd-mi355x-9         (host): 4 links
    └── amd-mi355x-des2-1    (host): 4 links
    └── amd-mi355x-des2-2    (host): 4 links

🔹 amd-mi350x-ses2-1 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-1 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-2 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-3 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-4 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-5 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-6 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-7 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 amd-mi355x-8 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-9 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-des2-1 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-des2-2 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L2             (leaf): 4 links
    └── Rail2-L2             (leaf): 4 links

🔹 amd-mi355x-ses2-1 [HOST] (Total: 9)
    └── Frontend-DN          (unknown): 1 links
    └── Rail1-L1             (leaf): 4 links
    └── Rail2-L1             (leaf): 4 links

🔹 Frontend-DN [UNKNOWN] (Total: 13)
    └── amd-mi350x-ses2-1    (host): 1 links
    └── amd-mi355x-1         (host): 1 links
    └── amd-mi355x-2         (host): 1 links
    └── amd-mi355x-3         (host): 1 links
    └── amd-mi355x-4         (host): 1 links
    └── amd-mi355x-5         (host): 1 links
    └── amd-mi355x-6         (host): 1 links
    └── amd-mi355x-7         (host): 1 links
    └── amd-mi355x-8         (host): 1 links
    └── amd-mi355x-9         (host): 1 links
    └── amd-mi355x-des2-1    (host): 1 links
    └── amd-mi355x-des2-2    (host): 1 links
    └── amd-mi355x-ses2-1    (host): 1 links
```
-e 

FILE: ./playbooks/networking/README.md
---
# Networking & Fabric Playbooks

Playbooks for discovering, diagnosing, and managing the Ethernet/RoCE fabric (Switches and Host Networking).

## Playbooks

| Playbook | Description | Scripts Used |
|----------|-------------|--------------|
| `fabric_discovery.yaml` | Crawls the fabric to map topology and verify connectivity using LLDP and ARP. | `fabric_discovery.py`, `fabric_analyzer.py` |
| `net_debug.yaml` | Detailed host-side network diagnostics (RoCE, PCIe, Signal Integrity). | `scaleout_net.fact`, `net_summary.py` |
| `net_info.yaml` | Collects basic network information and "fingerprints" from hosts. | `net_summary.py` |
| `switch_config.yaml` | Pushes configurations to SONiC switches (QoS, Buffers, ACLs). | `switch_config.py` |
| `switch_debug.yaml` | Comprehensive switch-side deep diagnostic suite (Phased analysis). | `sonic_parser.py`, `switch_summary.py` |
| `switch_info.yaml` | Gathers operational state from switches (Neighbors, Counters, Routes). | `sonic_parser.py` |
| `switch_metrics.yaml` | Collects periodic metrics from proper telemetry endpoints. | `switch_summary.py` |

## Usage & Tags

For detailed information on any playbook, please read the **header comments** in the `yaml` file itself. They contain full descriptions of purposes, variables, and available tags.

### `fabric_discovery.yaml`
- `gather`: Collects IP/MAC/LLDP data from hosts.
- `analyze`: Processes collected data to build topology and validate links.

### `switch_config.yaml`
- `generate`: Generates switch config files locally.
- `push`: Applies generated configs to switches.
- `verify`: Checks if applied config matches intent.

### `net_debug.yaml`
- `phase1`: Quick link status and basic health.
- `phase2`: Error counters and signal integrity.
- `phase3`: Performance and stress tests.

## Documentation

- **Fabric Discovery**: [`FABRIC_DISCOVERY.md`](../../docs/FABRIC_DISCOVERY.md)
- **Switch Diagnostics**: [`SWITCH_DEBUG.md`](../../docs/SWITCH_DEBUG.md)
- **Switch Configuration**: [`SWITCH_CONFIG.md`](../../docs/SWITCH_CONFIG.md)
- **Host Networking**: [`NET_DEBUG.md`](../../docs/NET_DEBUG.md)
- **Operational Guide**: [`SWITCH_GUIDE.md`](../../docs/SWITCH_GUIDE.md)
-e 

FILE: ./playbooks/README.md
---
# Ansible Playbooks

This directory groups Ansible playbooks by their primary function: Networking, Installation, and Testing.

## Directory Structure

| Directory | Description |
|-----------|-------------|
| **[`networking`](networking/README.md)** | Fabric discovery, switch management, and network diagnostics. |
| **[`install`](install/README.md)** | System installation, software upgrades, and user management. |
| **[`test`](test/README.md)** | Performance benchmarking and health checks. |
| **[`ops`](ops/README.md)** | Operational tasks (reboots, maintenance) - *if applicable*. |

## Common Usage

Run a playbook with:
```bash
ansible-playbook playbooks/<category>/<playbook_name>.yaml
```

To limit to specific hosts:
```bash
ansible-playbook -i inventory.ini playbooks/networking/switch_info.yaml --limit switch01
```

## Documentation

For detailed guides, refer to [`docs/README.md`](../docs/README.md).

- **Switch Guide**: [`SWITCH_GUIDE.md`](../docs/SWITCH_GUIDE.md)
- **Fabric Discovery**: [`FABRIC_DISCOVERY.md`](../docs/FABRIC_DISCOVERY.md)
- **Host Networking**: [`NET_DEBUG.md`](../docs/NET_DEBUG.md)
-e 

FILE: ./README.md
---
# Scaleout Utilities

A comprehensive collection of Ansible playbooks and scripts for efficiently installing, configuring, validating, and benchmarking AMD ROCm and AI-NIC (Pollara) clusters.

## 🚀 Quick Start

### 1. Initialize Environment
Run the setup script to create a Python virtual environment, install dependencies, and generate the initial configuration.

```bash
./setup.sh
source .scaleout-utils-venv/bin/activate
```

### 2. Configure Inventory
The setup script generates a default inventory at `config/inventory.ini`. Edit this file to add your target servers.

**Note:** The primary group for managed nodes is `[node_servers]`.

```ini
[node_servers]
# Add your servers here
server1 ansible_host=192.168.1.101 ansible_user=ubuntu
server2 ansible_host=192.168.1.102 ansible_user=ubuntu
```

### 3. Verify Connectivity
Ensure you can reach all nodes:

```bash
ansible node_servers -m ping
```

---

## 🛠️ Usage

This repository provides three main "runner" scripts to orchestrate common workflows.

### 1. Installation (`install.sh`)
Automates the full deployment stack in a logical order:
1.  **System**: Updates & essential packages (`update_upgrade`, `packages_install`).
2.  **Config**: Server setup (users, docker) (`server_setup`).
3.  **Hardware**: ROCm stack & AI-NIC drivers/firmware (`rocm_install`, `ainic_upgrade`).
4.  **Networking**: Builds UCX, OpenMPI, RCCL (`networking_install`).
5.  **Tuning**: GRUB, performance settings, and metrics exporters (`perf_config`, `metrics_install`).

```bash
./install.sh
```

### 2. Networking (`networking.sh`)
Manages networking discovery, monitoring, and switch configuration.
- **Discovery**: `net_info`, `fabric_discovery`.
- **Metrics**: `switch_metrics`.
- **Debug**: Detailed debug logging (commented out by default).

```bash
./networking.sh
```

### 3. Validation & Testing (`test.sh`)
Runs health checks and benchmarks to validate the cluster.
- **Health Checks**: CPU, GPU, Network, and Fabric (`healthcheck_*`).
- **Benchmarks**: InfiniBand, RCCL, Primus, Grok (commented out by default).

```bash
./test.sh
```

### Playbook Details & Tags
For detailed information on a specific playbook, including its available **tags**, **variables**, and detailed **description**, please refer to the header comments inside each YAML file.

Example:
```yaml
# Playbook: rocm_install.yaml
# Description: Installs AMD ROCm stack...
# Tags:
#   - install: Installs packages
#   - check: Verifies installation
```

## 📂 Project Structure

```
scaleout-utils/
├── playbooks/              # Ansible playbooks
│   ├── install/            # Installation & Setup (ROCm, AI-NIC, Tools)
│   ├── networking/         # Fabric Discovery, Switch Config, Debug
│   └── test/               # Benchmarks & Health Checks
├── scripts/                # Python support scripts
├── results/                # Standardized output directory for logs/reports
├── config/                 # Inventory and configuration files
├── setup.sh                # Environment initialization script
├── install.sh              # Installation workflow runner
├── networking.sh           # Networking workflow runner
└── test.sh                 # Testing/Validation workflow runner
```

## ⚙️ Configuration & Tips

### Virtual Environment
Always ensure the virtual environment is active before running scripts manually:
```bash
source .scaleout-utils-venv/bin/activate
```

### Inventory Groups
- `[node_servers]`: Your compute/AI nodes (was `ubuntu_servers`).
- `[switch_servers]`: Managed switches (if applicable).
- `[amd_servers]`: Alias often utilized for GPU monitoring tasks.

### Result Standardization
All playbooks are configured to output logs and results to the `results/` directory at the project root. This ensures you can easily find logs for any operation:
- `results/networking/`
- `results/test/`
- `results/switch_config/`

### Proxy Handling
If you are behind a jump host or proxy, configure your inventory variables:

```ini
[node_servers:vars]
ansible_ssh_common_args='-o ProxyCommand="ssh -W %h:%p -q user@jumpbox"'
```
-e 

