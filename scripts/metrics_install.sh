#!/bin/bash

# Prometheus and Grafana Installation Script for Metrics Host
# This script installs Prometheus and Grafana on a dedicated monitoring host
# and configures them to scrape metrics from AMD GPU, NIC, and Node exporters

set -e  # Exit on any error

echo "=== Starting Prometheus and Grafana Installation ==="

# Update system and install base dependencies
echo "Installing base dependencies..."
sudo apt update
sudo apt install -y wget curl apt-transport-https software-properties-common

# ---- INSTALL PROMETHEUS ----
echo ""
echo "=== Installing Prometheus ==="

# Create Prometheus user, group, and directories
echo "Creating Prometheus user and directories..."
sudo useradd --no-create-home --shell /bin/false prometheus || true
sudo mkdir -p /etc/prometheus /var/lib/prometheus

# Download and extract latest Prometheus release
echo "Downloading Prometheus..."
cd /tmp
PROM_VERSION=$(curl -s https://api.github.com/repos/prometheus/prometheus/releases/latest | grep tag_name | cut -d '"' -f 4 | tr -d 'v')
echo "Latest Prometheus version: ${PROM_VERSION}"
wget -q https://github.com/prometheus/prometheus/releases/download/v${PROM_VERSION}/prometheus-${PROM_VERSION}.linux-amd64.tar.gz
tar xzf prometheus-${PROM_VERSION}.linux-amd64.tar.gz

# Move Prometheus binaries and config
echo "Installing Prometheus binaries..."
sudo cp prometheus-${PROM_VERSION}.linux-amd64/prometheus /usr/local/bin/
sudo cp prometheus-${PROM_VERSION}.linux-amd64/promtool /usr/local/bin/

# Copy consoles if they exist (older versions have them, newer versions don't)
if [ -d "prometheus-${PROM_VERSION}.linux-amd64/consoles" ]; then
    sudo cp -r prometheus-${PROM_VERSION}.linux-amd64/consoles /etc/prometheus
fi
if [ -d "prometheus-${PROM_VERSION}.linux-amd64/console_libraries" ]; then
    sudo cp -r prometheus-${PROM_VERSION}.linux-amd64/console_libraries /etc/prometheus
fi

# Clean up downloaded files
echo "Cleaning up temporary files..."
rm -rf /tmp/prometheus-${PROM_VERSION}*

# Configure Prometheus scrape targets
echo "Configuring Prometheus..."
[[ ! -f /etc/prometheus/prometheous.yml ]] && cat <<EOF | sudo tee /etc/prometheus/prometheus.yml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'amd-gpu'
    static_configs:
      # Uncomment and customize for your environment:
      #- targets: ['10.24.16.109:5000', '10.24.16.110:5000', '10.24.16.111:5000', '10.24.16.112:5000', '10.24.16.113:5000', '10.24.16.114:5000', '10.24.16.115:5000', '10.24.16.116:5000']
      - targets: ['mia1-p01-g01:5000', 'mia1-p01-g02:5000', 'mia1-p01-g03:5000', 'mia1-p01-g04:5000', 'mia1-p01-g05:5000', 'mia1-p01-g06:5000', 'mia1-p01-g07:5000', 'mia1-p01-g08:5000']
    scrape_interval: 15s
    metrics_path: '/metrics'

  - job_name: 'amd-nic'
    static_configs:
      # Uncomment and customize for your environment:
      #- targets: ['10.24.16.109:5001', '10.24.16.110:5001', '10.24.16.111:5001', '10.24.16.112:5001', '10.24.16.113:5001', '10.24.16.114:5001', '10.24.16.115:5001', '10.24.16.116:5001']
      - targets: ['mia1-p01-g01:5001', 'mia1-p01-g02:5001', 'mia1-p01-g03:5001', 'mia1-p01-g04:5001', 'mia1-p01-g05:5001', 'mia1-p01-g06:5001', 'mia1-p01-g07:5001', 'mia1-p01-g08:5001']
    scrape_interval: 15s
    metrics_path: '/metrics'

  - job_name: 'node'
    static_configs:
      # Uncomment and customize for your environment:
      #- targets: ['10.24.16.109:9100', '10.24.16.110:9100', '10.24.16.111:9100', '10.24.16.112:9100', '10.24.16.113:9100', '10.24.16.114:9100', '10.24.16.115:9100', '10.24.16.116:9100']
      - targets: ['mia1-p01-g01:9100', 'mia1-p01-g02:9100', 'mia1-p01-g03:9100', 'mia1-p01-g04:9100', 'mia1-p01-g05:9100', 'mia1-p01-g06:9100', 'mia1-p01-g07:9100', 'mia1-p01-g08:9100']
    scrape_interval: 15s
    metrics_path: '/metrics'
EOF

# Set permissions
echo "Setting Prometheus permissions..."
sudo chown -R prometheus:prometheus /etc/prometheus /var/lib/prometheus
sudo chown prometheus:prometheus /usr/local/bin/prometheus /usr/local/bin/promtool

# Create Prometheus systemd service
echo "Creating Prometheus systemd service..."
cat <<EOF | sudo tee /etc/systemd/system/prometheus.service
[Unit]
Description=Prometheus
Wants=network-online.target
After=network-online.target

[Service]
User=prometheus
Group=prometheus
Type=simple
ExecStart=/usr/local/bin/prometheus \\
    --config.file=/etc/prometheus/prometheus.yml \\
    --storage.tsdb.path=/var/lib/prometheus

[Install]
WantedBy=multi-user.target
EOF

# Start Prometheus
echo "Starting Prometheus service..."
sudo systemctl daemon-reload
sudo systemctl enable --now prometheus

# Verify Prometheus is running
sleep 2
if sudo systemctl is-active --quiet prometheus; then
    echo "✓ Prometheus is running"
else
    echo "✗ Prometheus failed to start. Check logs with: sudo journalctl -u prometheus -n 50"
    exit 1
fi

# ---- INSTALL GRAFANA ----
echo ""
echo "=== Installing Grafana ==="

# Add Grafana APT repository
echo "Adding Grafana repository..."
sudo wget -q -O - https://packages.grafana.com/gpg.key | sudo gpg --dearmor -o /usr/share/keyrings/grafana-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/grafana-archive-keyring.gpg] https://packages.grafana.com/oss/deb stable main" | sudo tee /etc/apt/sources.list.d/grafana.list

# Install Grafana
echo "Installing Grafana..."
sudo apt update
sudo apt install -y grafana

# Enable and start Grafana service
echo "Starting Grafana service..."
sudo systemctl enable --now grafana-server

# Verify Grafana is running
sleep 2
if sudo systemctl is-active --quiet grafana-server; then
    echo "✓ Grafana is running"
else
    echo "✗ Grafana failed to start. Check logs with: sudo journalctl -u grafana-server -n 50"
    exit 1
fi

# ---- INSTALLATION COMPLETE ----
echo ""
echo "=== Installation Complete ==="
echo ""
echo "Services Status:"
echo "  Prometheus: $(sudo systemctl is-active prometheus) on port 9090"
echo "  Grafana:    $(sudo systemctl is-active grafana-server) on port 3000"
echo ""
echo "Access URLs:"
echo "  Prometheus: http://$(hostname -I | awk '{print $1}'):9090"
echo "  Grafana:    http://$(hostname -I | awk '{print $1}'):3000"
echo ""
echo "Grafana Default Credentials:"
echo "  Username: admin"
echo "  Password: admin (you will be prompted to change on first login)"
echo ""
echo "Next Steps:"
echo "  1. Access Grafana and change the default admin password"
echo "  2. Add Prometheus as a data source in Grafana:"
echo "     - URL: http://localhost:9090"
echo "  3. Import dashboards for GPU, NIC, and Node metrics (1860 - node exporter, 23434 - gpu exporter)"
echo "  4. Customize /etc/prometheus/prometheus.yml with your target hosts"
echo "  5. Restart Prometheus after config changes: sudo systemctl restart prometheus"
echo ""
