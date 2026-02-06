# Test & Benchmark Playbooks

Playbooks for running distributed benchmarks and performance validations.

## Playbooks

| Playbook                | Description                                                                 |
| ----------------------- | --------------------------------------------------------------------------- |
| `benchmark_rccl.yaml`   | Runs distributed RCCL benchmarks (all_reduce, etc.) across the GPU cluster. |
| `benchmark_ib.yaml`     | Runs synthetic IB/RDMA bandwidth and latency tests.                         |
| `benchmark_grok.yaml`   | Runs Grok/LLM workload simulations.                                         |
| `benchmark_primus.yaml` | Runs Primus synthetic benchmarks.                                           |
| `healthcheck_gpu.yaml`  | Checks GPU health status, temperatures, and error counters.                 |
| `healthcheck_net.yaml`  | Verifies network link health and error rates.                               |
| `healthcheck_cpu.yaml`  | Basic CPU load and health checks.                                           |
| `agfhc_test.yaml`       | Runs the AMD GPU Fabric Health Check (AGFHC) suite.                         |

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
