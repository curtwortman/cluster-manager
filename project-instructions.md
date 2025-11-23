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


