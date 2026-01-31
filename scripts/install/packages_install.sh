#!/bin/bash

# Script: packages_install.sh
# Description: Bash equivalent of playbook/install/packages_install.yaml
# Supports Ubuntu 22.04 and 24.04.
#
# Usage:
#   ./packages_install.sh [tag]...
#   ./packages_install.sh all
#
# Available tags:
#   essential       - Core utilities
#   development     - Compilers and build tools
#   system          - Monitoring and system utilities
#   python          - Python environment and packages
#   networking      - Networking tools and ocp-diag-pcicrawler
#   all             - Run all tasks

set -e

# Colors for output
GREEN='\033[0;32m'
NC='\033[0m' # No Color

log() {
    echo -e "${GREEN}[$(date +'%Y-%m-%dT%H:%M:%S%z')]: $1${NC}"
}

# Check if running as root
if [ "$EUID" -ne 0 ]; then
  echo "Please run as root"
  exit 1
fi

# Get OS details
if ! command -v lsb_release &> /dev/null; then
    echo "Error: lsb_release not found."
    exit 1
fi

UBUNTU_VERSION=$(lsb_release -rs)
DISTRO=$(lsb_release -is)
KERNEL_VERSION=$(uname -r)

# Verify Ubuntu Version
if [ "$DISTRO" != "Ubuntu" ]; then
    echo "Error: This script is for Ubuntu only."
    exit 1
fi

# Version check using dpkg --compare-versions if available, otherwise simple string check for typical LTS
if command -v dpkg &> /dev/null; then
    if dpkg --compare-versions "$UBUNTU_VERSION" "lt" "22.04" || dpkg --compare-versions "$UBUNTU_VERSION" "gt" "24.04"; then
        echo "Error: Playbook requires Ubuntu 22.04 or 24.04. Detected: $UBUNTU_VERSION"
        exit 1
    fi
else
    # Fallback to simple check if dpkg is somehow missing (unlikely on Ubuntu)
    if [[ "$UBUNTU_VERSION" != "22.04" && "$UBUNTU_VERSION" != "24.04" ]]; then
       echo "Warning: Strict version check fell back to string comparison. Detected $UBUNTU_VERSION."
    fi
fi

log "Detected Ubuntu $UBUNTU_VERSION with Kernel $KERNEL_VERSION"

# Update apt cache

# Update apt cache
log "Updating apt cache..."
apt-get update

install_essential() {
    log "Installing essential packages..."
    local PACKAGES=(
        vim wget curl gpg cmake zip git htop unzip tree jq nmap
        openssh-client openssh-server numactl linux-tools-generic
        apt-transport-https ca-certificates software-properties-common lsb-release
    )
    # Using DEBIAN_FRONTEND=noninteractive to avoid prompts
    DEBIAN_FRONTEND=noninteractive apt-get install -y "${PACKAGES[@]}"
}

install_development() {
    log "Installing development packages..."
    local PACKAGES=(
        automake autoconf make build-essential gcc-12 g++-12
        ninja-build pkg-config dpkg-dev libtool libgtest-dev
    )
    DEBIAN_FRONTEND=noninteractive apt-get install -y "${PACKAGES[@]}"
}

install_system() {
    log "Installing system packages..."
    local PACKAGES=(
        lm-sensors smartmontools gdisk parted gnupg lsof iputils-ping
        pciutils usbutils rsync sysstat bc fio libnuma-dev ipmitool
        "linux-tools-${KERNEL_VERSION}"
        "linux-headers-${KERNEL_VERSION}"
        "linux-modules-extra-${KERNEL_VERSION}"
    )
    DEBIAN_FRONTEND=noninteractive apt-get install -y "${PACKAGES[@]}"
}

install_python() {
    log "Running Python setup..."

    # Verify Python3
    python3 --version

    local DEV_PACKAGES=(
        python3-pip python3-venv python3-dev
        python3-setuptools python3-wheel
    )
    DEBIAN_FRONTEND=noninteractive apt-get install -y "${DEV_PACKAGES[@]}"

    if [ "$UBUNTU_VERSION" == "22.04" ]; then
        log "Installing Python packages with pip3 (Ubuntu 22.04 specific)..."
        pip3 install huggingface_hub hf_transfer

        log "Upgrading pip and setuptools..."
        pip3 install --upgrade pip wheel setuptools packaging
    else
        log "Skipping pip installs for non-22.04 versions (PEP 668 managed environments typical in 24.04)"
    fi

    log "Setting up python symlink..."
    ln -sf /usr/bin/python3 /usr/bin/python

    # Verify symlink
    ls -l /usr/bin/python
}

install_networking() {
    log "Installing networking packages..."
    local PACKAGES=(
        net-tools sshpass expect pssh policycoreutils ucx-utils
        rdmacm-utils libnl-3-dev libnl-route-3-dev traceroute
        iproute2 ethtool lldpd nmap samba-common-bin ibverbs-utils
        infiniband-diags
    )
    DEBIAN_FRONTEND=noninteractive apt-get install -y "${PACKAGES[@]}"

    log "Setting up ocp-diag-pcicrawler..."
    local REPO_URL="https://github.com/opencomputeproject/ocp-diag-pcicrawler.git"
    local DEST_DIR="/opt/ocp-diag-pcicrawler"

    if [ -d "$DEST_DIR" ]; then
        log "Updating ocp-diag-pcicrawler..."
        if [ -d "$DEST_DIR/.git" ]; then
             git -C "$DEST_DIR" pull
        else
             log "Directory exists but is not a git repo. Skipping update."
        fi
    else
        log "Cloning ocp-diag-pcicrawler..."
        git clone "$REPO_URL" "$DEST_DIR"
    fi

    if [ -f "$DEST_DIR/setup.py" ]; then
        log "Installing ocp-diag-pcicrawler via setup.py..."
        cd "$DEST_DIR" && python3 setup.py install
    else
        log "Warning: setup.py not found in $DEST_DIR"
    fi
}

# Variable for Docker packages (from vars, though not used in tasks)
# Not implemented as a task in the original playbook
install_docker() {
    log "Docker installation requested but not implemented in the reference playbook tasks. Skipping."
}

# Argument Parsing
if [ $# -eq 0 ]; then
    # Default behavior: run all
    install_essential
    install_development
    install_system
    install_python
    install_networking
else
    for arg in "$@"; do
        case $arg in
            essential|essential_packages)
                install_essential
                ;;
            development|development_packages)
                install_development
                ;;
            system|system_packages)
                install_system
                ;;
            python)
                install_python
                ;;
            networking)
                install_networking
                ;;
            docker)
                install_docker
                ;;
            all)
                install_essential
                install_development
                install_system
                install_python
                install_networking
                ;;
            *)
                echo "Unknown tag: $arg"
                echo "Available tags: essential, development, system, python, networking, all"
                exit 1
                ;;
        esac
    done
fi

log "Installation complete."
