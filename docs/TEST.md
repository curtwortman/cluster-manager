# Cluster Manager: Test & Verification Handbook

## Overview

This guide covers how to validate the system health, verify the installation, and benchmark the performance of the Cluster Manager environment. It serves as a handbook for ensuring your cluster is operating at peak efficiency.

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

1. **Discovery**:
   - Collects GPU info (`playbooks/test/gpu_info.yaml`).
   - Collects Network info (`playbooks/test/nic_info.yaml`).
   - Discovers Fabric Topology (`fabric_discovery.yaml`).
2. **Metrics**:
   - Captures switch and interface metrics (`switch_metrics.yaml`).
3. **Detailed Debugging**:
   - **`nic_debug.yaml`**: Deep dive into NIC configurations, PCIe errors, link flaps, and RDMA settings.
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

| Recipe      | Scope           | Est. Duration                |
| ----------- | --------------- | ---------------------------- |
| `all_lvl5`  | Comprehensive   | ~2 Hours                     |
| `hbm_lvl5`  | HBM Stress      | ~2 Hours/iter (4 iters rec.) |
| `minihpl`   | HPL-like Load   | ~4 Hours                     |
| `xgmi_lvl1` | Infinity Fabric | ~5 Minutes                   |
| `pcie_lvl2` | PCIe Integrity  | ~10 Minutes                  |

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
