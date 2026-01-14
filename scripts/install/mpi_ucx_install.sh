#!/bin/bash
## Script version 1.0
## RUN THIS FROM THE FOLDER YOU WANT ALL THE TOOLS INSTALLED
## Script takes current working directory, set the install/target directory to what you want
WORKDIR=$PWD
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
LOG_FILE="install_log_${TIMESTAMP}.log"
# --- Configuration Variables ---
## change this if ROCm is installed in a non-standard path
## Set UCX version to major.minor.patch
## Set MPI version to major.minor.patch
## Setting this is required for correct URL parsing
ROCM_PATH=/opt/rocm
UCX_VERSION="1.15.0"
MPI_VERSION="4.1.6"
# Set this if you want to install TB along with UCX and MPI. Set to y to install TB along with UCX and MPI
TRANSFERBENCH_INSTALL="n"
# Set this if you want to skip UCX and MPI and install TB only.
TRANSFERBENCH_INSTALL_ONLY="n"
## Auto-configured based on previous step
UCX_TARBALL="ucx-${UCX_VERSION}.tar.gz"
UCX_DOWNLOAD_URL="https://github.com/openucx/ucx/releases/download/v${UCX_VERSION}/${UCX_TARBALL}"
UCX_DIR="ucx-${UCX_VERSION}"
MPI_TARBALL="openmpi-${MPI_VERSION}.tar.gz"
MPI_DOWNLOAD_URL="https://download.open-mpi.org/release/open-mpi/v$(echo "${MPI_VERSION}" | cut -d. -f1-2)/openmpi-${MPI_VERSION}.tar.gz"
MPI_DIR="ompi-${MPI_VERSION}"
#Start terminal logs
if [ "${TRANSFERBENCH_INSTALL_ONLY}" = "y" ]; then
    echo "======================="
    echo "Script starting at $(date +"%Y-%m-%d %H:%M:%S %Z")"
    echo "Skipping UCX and MPI, installing only TB"
    echo "======================="
fi

if [ "$TRANSFERBENCH_INSTALL_ONLY" = "n" ] && [ "$TRANSFERBENCH_INSTALL" = "n" ]; then
    echo "======================="
    echo "Script starting at $(date +"%Y-%m-%d %H:%M:%S %Z")"
    echo "Skipping TB install, installing only UCX and MPI"
    echo "UCX version is v${UCX_VERSION}"
    echo "OpenMPI verison is v${MPI_VERSION}"
    echo "Log file for this run is ${LOG_FILE}"
    echo "======================="
fi

if [ "$TRANSFERBENCH_INSTALL_ONLY" = "n" ] && [ "$TRANSFERBENCH_INSTALL" = "y" ]; then
    echo "======================="
    echo "Script starting at $(date +"%Y-%m-%d %H:%M:%S %Z")"
    echo "Installing UCX, MPI, and TransferBench"
    echo "UCX version is v${UCX_VERSION}"
    echo "OpenMPI verison is v${MPI_VERSION}"
    echo "TransferBench will be cloned from https://github.com/ROCm/TransferBench"
    echo "Log file for this run is ${LOG_FILE}"
    echo "======================="
fi

exec >"${LOG_FILE}" 2>&1
# We want detailed logging only for the log file from now on, till the end
# For terminal log use /dev/tty and for log file use exec >
set -x
echo "========================="
echo "Starting build script at ${TIMESTAMP}"
echo "Logging all output to: ${LOG_FILE}"
echo "========================="
echo "SCRIPT VARIABLES"
echo "========================="
echo "ROCM_PATH: ${ROCM_PATH}"
echo "UCX_VERSION: ${UCX_VERSION}"
echo "MPI_VERSION: ${MPI_VERSION}"
echo "TransferBench repo is https://github.com/ROCm/TransferBench"
echo "WORKDIR: ${WORKDIR}"
echo "========================="
echo "========================="

#Check if this is TB only installation
if [ "${TRANSFERBENCH_INSTALL_ONLY}" != "y" ]; then
    cd "${WORKDIR}" || { echo "ERROR: Could not change to WORKDIR. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
    echo "Attempting to download + build + install UCX..." > /dev/tty
    # Build + install UCX
    if [ ! -d "${UCX_DIR}" ]; then
        echo "Downloading and building UCX ${UCX_VERSION}..."
        wget "${UCX_DOWNLOAD_URL}" || { echo "ERROR: Failed to download UCX. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        mkdir -p "${UCX_DIR}" || { echo "ERROR: Failed to create UCX directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        tar -zxf "${UCX_TARBALL}" -C "${UCX_DIR}" --strip-components=1 || { echo "ERROR: Failed to extract UCX. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        cd "${UCX_DIR}" || { echo "ERROR: Could not change to UCX directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        mkdir build || { echo "ERROR: Failed to create UCX build directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        cd build || { echo "ERROR: Could not change to UCX build directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        ../configure --prefix="${WORKDIR}/${UCX_DIR}/install" --with-rocm="${ROCM_PATH}" || { echo "ERROR: UCX configure failed. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        make -j16 || { echo "ERROR: UCX make failed. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        make install || { echo "ERROR: UCX install failed. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        echo "UCX ${UCX_VERSION} built and installed successfully."
        export UCX_INSTALL_DIR="${WORKDIR}/${UCX_DIR}/install"
        echo "UCX_INSTALL_DIR set to: ${UCX_INSTALL_DIR}"
        printf "\tUCX successfully installed to %s\n" "${UCX_INSTALL_DIR}\n" > /dev/tty
    else
        echo "UCX source directory '${UCX_DIR}' already exists. Skipping UCX download and build."
        printf "\tUCX source directory '${UCX_DIR}' already exists. Skipping UCX download and build.\n" > /dev/tty
    fi
    cd "${WORKDIR}" || { echo "ERROR: Could not return to WORKDIR. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
    echo "Attempting to download + build + install MPI..." > /dev/tty
    # Build + install OMPI
    if [ ! -d "${MPI_DIR}" ]; then
        echo "Downloading and building OpenMPI ${MPI_VERSION}..."
        wget "${MPI_DOWNLOAD_URL}" || { echo "ERROR: Failed to download OpenMPI. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        mkdir -p "${MPI_DIR}" || { echo "ERROR: Failed to create OpenMPI directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        tar -zxf "${MPI_TARBALL}" -C "${MPI_DIR}" --strip-components=1 || { echo "ERROR: Failed to extract OpenMPI. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        cd "${MPI_DIR}" || { echo "ERROR: Could not change to OpenMPI directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        mkdir build || { echo "ERROR: Failed to create OpenMPI build directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        cd build || { echo "ERROR: Could not change to OpenMPI build directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        ../configure --prefix="${WORKDIR}/${MPI_DIR}/install" --with-ucx="${UCX_INSTALL_DIR}" --disable-oshmem --disable-mpi-fortran || { echo "ERROR: OpenMPI configure failed. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        make -j16 || { echo "ERROR: OpenMPI make failed. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        make install || { echo "ERROR: OpenMPI install failed. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        echo "OpenMPI ${MPI_VERSION} built and installed successfully."
        export MPI_INSTALL_DIR="${WORKDIR}/${MPI_DIR}/install"
        echo "MPI_INSTALL_DIR set to: ${MPI_INSTALL_DIR}"
        printf "\tOMPI successfully installed to %s\n" "${MPI_INSTALL_DIR}\n" > /dev/tty
    else
        echo "OpenMPI source directory '${MPI_DIR}' already exists. Skipping OpenMPI download and build."
        printf "\tOpenMPI source directory '${MPI_DIR}' already exists. Skipping OpenMPI download and build." > /dev/tty
    fi
    #Check if TB should also be installed
    if [ "${TRANSFERBENCH_INSTALL}" = "y" ]; then
        echo "Attempting to clone + build TransferBench..." > /dev/tty
        echo "Attempting to build TransferBench..."
        cd "${WORKDIR}" || { echo "ERROR: Could not return to WORKDIR for TransferBench. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
        if [ ! -d "TransferBench" ]; then
            echo "Cloning TransferBench from https://github.com/ROCm/TransferBench..."
            git clone https://github.com/ROCm/TransferBench || { echo "ERROR: Failed to clone TransferBench. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
            cd TransferBench || { echo "ERROR: Could not change to TransferBench directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
            echo "Building TransferBench..."
            # Pass MPI_HOME to TransferBench makefile
            make || { echo "ERROR: TransferBench make failed. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
            echo "TransferBench built successfully."
            printf "\tTransferBench successfully installed to %s\n" "${MPI_INSTALL_DIR}" > /dev/tty
        else
            printf "\tTransferBench directory 'TransferBench' already exists. Skipping cloning and build." > /dev/tty
            echo "TransferBench directory 'TransferBench' already exists. Skipping cloning and build."
        fi
    fi
#Install only TB
else
    cd "${WORKDIR}" || { echo "ERROR: Could not return to WORKDIR for TransferBench. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
    echo "Attempting to clone and install TransferBench......" > /dev/tty
    echo "Attempting to clone and install TransferBench......"
    if [ ! -d "TransferBench" ]; then
            echo "Cloning TransferBench from https://github.com/ROCm/TransferBench..."
            git clone https://github.com/ROCm/TransferBench || { echo "ERROR: Failed to clone TransferBench. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
            cd TransferBench || { echo "ERROR: Could not change to TransferBench directory. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
            echo "Building TransferBench..."
            make || { echo "ERROR: TransferBench make failed. Exiting."; echo "ERROR: Exiting due to failure." > /dev/tty; exit 1; }
            echo "TransferBench built successfully."
            printf "\tTransferBench successfully installed to %s\n" "${WORKDIR}/TransferBench\n" > /dev/tty
    else
        printf "\tTransferBench directory 'TransferBench' already exists. Skipping cloning and build." > /dev/tty
        echo "TransferBench directory 'TransferBench' already exists. Skipping cloning and build."
    fi
fi
echo "Script execution completed at $(date +"%Y%m%d_%H%M%S")" > /dev/tty
echo "All output logged to: ${LOG_FILE}" > /dev/tty
