#!/bin/bash
# Installation script for RAP (RDMA Auto-Provisioning) service

set -euo pipefail

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Installing RAP service..."

# Ensure scripts are executable
chmod +x "${SCRIPT_DIR}/dcqcn_cfg.sh"
chmod +x "${SCRIPT_DIR}/disable_acs.sh"
chmod +x "${SCRIPT_DIR}/disable_pfc.sh"
chmod +x "${SCRIPT_DIR}/disable_dcqcn.sh"
chmod +x "${SCRIPT_DIR}/qos_cfg.sh"
chmod +x "${SCRIPT_DIR}/qos_cfg_uec.sh"
chmod +x "${SCRIPT_DIR}/set_ulimits.sh"

# Create service file with correct paths
SERVICE_FILE="/etc/systemd/system/rap.service"

UEC=${UEC:-true}
if [ "${UEC}" = "true" ]; then
  # UEC - disable ACS, PFC, DCQCN; set QoS UEC; set ulimits
  EXEC_START="/bin/bash -c '/opt/rap/disable_acs.sh && /opt/rap/disable_pfc.sh && /opt/rap/disable_dcqcn.sh && /opt/rap/qos_cfg_uec.sh && /opt/rap/set_ulimits.sh'"
else
  # ROCE - disable ACS; set QoS ROCE; set ulimits
  EXEC_START="/bin/bash -c '/opt/rap/disable_acs.sh  /opt/rap/qos_cfg.sh && /opt/rap/set_ulimits.sh'"
fi

sudo tee "${SERVICE_FILE}" > /dev/null <<EOF
[Unit]
Description=RAP - RDMA Auto-Provisioning (DCQCN, ACS, QoS)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=$EXEC_START
StandardOutput=journal
StandardError=journal
Restart=no

[Install]
WantedBy=multi-user.target
EOF

# Reload systemd to recognize the new service
sudo systemctl daemon-reload

# Enable the service to start at boot
sudo systemctl enable rap.service

echo "RAP service installed successfully!"
echo ""
echo "Available commands:"
echo "  - Start service:        sudo systemctl start rap.service"
echo "  - Check status:         sudo systemctl status rap.service"
echo "  - Restart service:      sudo systemctl restart rap.service"
echo "  - View logs:            sudo journalctl -u rap.service"
echo "  - Disable auto-start:   sudo systemctl disable rap.service"
echo ""
echo "The service will run automatically on next boot."

