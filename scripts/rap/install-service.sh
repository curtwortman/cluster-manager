#!/bin/bash
# Installation script for RAP (RDMA Auto-Provisioning) service

set -euo pipefail

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Installing RAP service..."

# Ensure scripts are executable
chmod +x "${SCRIPT_DIR}/dcqcn_cfg.sh"
chmod +x "${SCRIPT_DIR}/disable_acs.sh"
chmod +x "${SCRIPT_DIR}/qos_cfg.sh"

# Create service file with correct paths
SERVICE_FILE="/etc/systemd/system/rap.service"

sudo tee "${SERVICE_FILE}" > /dev/null <<EOF
[Unit]
Description=RAP - RDMA Auto-Provisioning (DCQCN, ACS, QoS)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/bash -c '${SCRIPT_DIR}/disable_acs.sh && ${SCRIPT_DIR}/qos_cfg.sh && ${SCRIPT_DIR}/dcqcn_cfg.sh'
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

