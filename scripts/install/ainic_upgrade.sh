#!/bin/bash
#===============================================================================
# Script: ainic_upgrade.sh
# Description: Upgrade AMD Pollara AI-NIC host software and firmware
# Usage: sudo ./ainic_upgrade.sh [bundle_name] [bundle_file] [tmp_dir] [src_dir]
# Example: sudo ./ainic_upgrade.sh
#          sudo ./ainic_upgrade.sh ainic_bundle_1.117.5-a-38
# Defaults: bundle_name=ainic_bundle_1.117.5-a-38
#           bundle_file=${bundle_name}.tar.gz
#           tmp_dir=/opt/amd
#           src_dir=/data/networking
#===============================================================================

set -euo pipefail

# Check if running as root
if [ "$EUID" -ne 0 ]; then
  echo "ERROR: This script must be run as root or with sudo"
  exit 1
fi

# Parse arguments with defaults
AINIC_VERSION=${1:-"1.117.5-a-22"}
AINIC_NAME="ainic_bundle_${AINIC_VERSION}"
AINIC_FILE="${AINIC_NAME}.tar.gz"
TMP_DIR=${2:-"/opt/amd"}
SRC_DIR=${3:-"/data/networking"}
AINIC_PATH="${SRC_DIR}/${AINIC_FILE}"
DEST_DIR="${TMP_DIR}/${AINIC_NAME}"

# Convert AINIC_VERSION hyphens to dots for DKMS (e.g. 1.117.5-a-38 -> 1.117.5.a.38)
DKMS_VERSION=${AINIC_VERSION//-/.}

# Verify bundle file exists
if [ ! -f "$AINIC_PATH" ]; then
  echo "ERROR: Bundle file not found: $AINIC_PATH"
  exit 1
fi

echo "=========================================="
echo "AMD Pollara AI-NIC Upgrade"
echo "=========================================="
echo "Source: $AINIC_PATH"
echo "Extract to: $DEST_DIR"
echo "DKMS Version: $DKMS_VERSION"
echo ""

# Create temporary directory
mkdir -p "$TMP_DIR"

# Extract AINIC bundle
echo "--- Extracting AINIC bundle..."
tar -xzf "$AINIC_PATH" -C "$TMP_DIR"

# Extract host software package
echo "--- Extracting host software package..."
tar -xzf "$DEST_DIR/host_sw_pkg.tar.gz" -C "$DEST_DIR"

# Uninstall existing host software
echo "--- Uninstalling AINIC host software..."
cd "$DEST_DIR/host_sw_pkg"
sudo ./install.sh --uninstall -y

# Remove existing host software
echo "--- Removing all existing AINIC DKMS modules (tawk-ipc, pds, ionic)..."
dkms status | awk -F'[,/]' '/^(tawk-ipc|pds|ionic)/ {gsub(/ /,"",$1); gsub(/ /,"",$2); print $1"/"$2}' | sort -u | while read -r mod_ver; do
  if [ -n "$mod_ver" ]; then
    echo "Removing $mod_ver..."
    sudo dkms remove "$mod_ver" --all || true
  fi
done

# In case of errors, kill amdgpu and renable after instllation finished
echo "--- Disable amdgpu module..."
sudo modprobe -r amdgpu

# Reinstall grub and regenerate grub configuration
sudo dpkg --configure -a
sudo grub-install --target=x86_64-efi --efi-directory=/boot/efi --bootloader-id=ubuntu
sudo update-grub

# Install host software
echo "--- Installing AINIC host software..."
cd "$DEST_DIR/host_sw_pkg"
sudo ./install.sh -y

# Install firmware
echo "--- Installing AINIC firmware..."
cd "$DEST_DIR"
LOG_FILE="fw_update_to_${AINIC_NAME}.log"
nicctl update firmware -i firmware/ainic_fw_salina.tar -l "$LOG_FILE"

# Reset cards
echo "--- Resetting AI-NIC cards..."
nicctl reset card --all

# Verify installation
echo ""
echo "=========================================="
echo "Verifying NICCTL Installation"
echo "=========================================="

if ! command -v nicctl >/dev/null 2>&1; then
  echo "ERROR: NICCTL not found in PATH!"
  exit 1
fi
echo "NICCTL Path: $(which nicctl)"
echo "--- NICCTL Version ---"
nicctl --version
echo "--- Host Software Version ---"
nicctl show version host-software
echo "--- Firmware Version ---"
nicctl show version firmware
echo "--- RDMA Link Status ---"
rdma link
echo "--- RDMA GID ---"
show_gid

echo ""
echo "=========================================="
echo "AINIC Upgrade Complete!"
echo "=========================================="
echo "Firmware update log: $DEST_DIR/$LOG_FILE"
echo ""
echo "NOTE: A system reboot is recommended to ensure all changes take effect."
echo "      Run: sudo reboot"
