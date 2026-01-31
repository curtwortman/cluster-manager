#!/bin/bash
# Metrics Installation Script - Supports controller, GPU, and switch nodes
# Usage: NODE_TYPE=gpu PROMETHEUS=false GRAFANA=false ./metrics_install.sh

set -e

# Configuration
NODE_TYPE="${NODE_TYPE:-controller}"
PROMETHEUS="${PROMETHEUS:-true}"
GRAFANA="${GRAFANA:-true}"
GPU_EXPORTER="${GPU_EXPORTER:-false}"
GPU_EXPORTER_VER="${GPU_EXPORTER_VER:-1.4.0}"
NIC_EXPORTER="${NIC_EXPORTER:-false}"
NIC_EXPORTER_VER="${NIC_EXPORTER_VER:-1.0.0}"
NODE_EXPORTER="${NODE_EXPORTER:-true}"
NODE_EXPORTER_VER="${NODE_EXPORTER_VER:-1.8.2}"
SONIC_EXPORTER="${SONIC_EXPORTER:-false}"

# ============================================================================
# INSTALLATION FUNCTIONS
# ============================================================================

install_base_dependencies() {
    echo "Installing base dependencies..."
    # SONiC switches might not have apt or internet access setup the same way
    if [[ -f /etc/sonic/version.yml ]]; then
        echo "Detected SONiC environment. Skipping apt update/install."
        return
    fi

    KERNEL_VERSION=$(uname -r)

    sudo apt update
    sudo apt install -y wget curl apt-transport-https software-properties-common gpg \
        vim jq ca-certificates linux-headers-${KERNEL_VERSION} linux-modules-extra-${KERNEL_VERSION}
}

install_gpu_exporter() {
    echo ""
    echo "=== Installing AMD GPU Exporter ==="

    # Add ROCm repo and key
    sudo mkdir -p /etc/apt/keyrings
    wget -qO- https://repo.radeon.com/rocm/rocm.gpg.key | gpg --dearmor | sudo tee /etc/apt/keyrings/rocm.gpg > /dev/null

    # Source /etc/os-release to get UBUNTU_CODENAME
    source /etc/os-release

    echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/rocm.gpg] https://repo.radeon.com/device-metrics-exporter/apt/$GPU_EXPORTER_VER $UBUNTU_CODENAME main" | sudo tee /etc/apt/sources.list.d/amd-exporter.list

    sudo apt update
    sudo apt install -y amdgpu-exporter

    # Configure port to 5000 (default)
    sudo mkdir -p /etc/metrics
    sudo wget -q -O /etc/metrics/config.json https://raw.githubusercontent.com/ROCm/device-metrics-exporter/main/example/config.json
    # Ensure port is set to 5000
    sudo sed -i 's/"ServerPort": [0-9]*/"ServerPort": 5000/' /etc/metrics/config.json

    sudo systemctl enable --now amd-metrics-exporter.service

    if sudo systemctl is-active --quiet amd-metrics-exporter.service; then
        echo "✓ AMD GPU Exporter is running on port 5000"
    else
        echo "✗ AMD GPU Exporter failed to start. Check: sudo journalctl -u amd-metrics-exporter.service"
        exit 1
    fi
}

install_nic_exporter() {
    echo ""
    echo "=== Installing AMD NIC Exporter ==="

    # Add ROCm repo and key (if not already done)
    sudo mkdir -p /etc/apt/keyrings
    if [ ! -f /etc/apt/keyrings/rocm.gpg ]; then
        wget -qO- https://repo.radeon.com/rocm/rocm.gpg.key | gpg --dearmor | sudo tee /etc/apt/keyrings/rocm.gpg > /dev/null
    fi

    # Source /etc/os-release to get UBUNTU_CODENAME
    source /etc/os-release

    echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/rocm.gpg] https://repo.radeon.com/device-metrics-exporter/nic/apt/$NIC_EXPORTER_VER $UBUNTU_CODENAME main" | sudo tee /etc/apt/sources.list.d/amdnic-exporter.list

    sudo apt update
    sudo apt install -y amdnic-exporter

    # Enable and start service
    sudo systemctl daemon-reload
    sudo systemctl enable --now amd-nic-metrics-exporter.service

    if sudo systemctl is-active --quiet amd-nic-metrics-exporter.service; then
        echo "✓ AMD NIC Exporter is running on port 5001"
    else
        echo "✗ AMD NIC Exporter failed to start. Check: sudo journalctl -u amd-nic-metrics-exporter.service"
        exit 1
    fi
}

install_node_exporter() {
    echo ""
    echo "=== Installing Node Exporter ==="

    if command -v node_exporter >/dev/null 2>&1; then
        echo "Node exporter already installed, skipping..."
        return
    fi

    cd /tmp
    echo "Downloading Node Exporter v${NODE_EXPORTER_VER}..."
    wget -q "https://github.com/prometheus/node_exporter/releases/download/v${NODE_EXPORTER_VER}/node_exporter-${NODE_EXPORTER_VER}.linux-amd64.tar.gz"

    tar xzf "node_exporter-${NODE_EXPORTER_VER}.linux-amd64.tar.gz"
    sudo cp "node_exporter-${NODE_EXPORTER_VER}.linux-amd64/node_exporter" /usr/local/bin/
    rm -rf "node_exporter-${NODE_EXPORTER_VER}.linux-amd64"*

    # Create systemd service
    cat <<EOF | sudo tee /etc/systemd/system/node_exporter.service
[Unit]
Description=Node Exporter
After=network.target

[Service]
User=nobody
ExecStart=/usr/local/bin/node_exporter --web.listen-address=":9100"
Restart=always

[Install]
WantedBy=multi-user.target
EOF

    sudo systemctl daemon-reload
    sudo systemctl enable --now node_exporter

    if sudo systemctl is-active --quiet node_exporter; then
        echo "✓ Node Exporter is running on port 9100"
    else
        echo "✗ Node Exporter failed to start. Check: sudo journalctl -u node_exporter"
        exit 1
    fi
}

install_sonic_exporter() {
    echo ""
    echo "=== Installing SONiC Exporter ==="

    if ! command -v docker &> /dev/null; then
        echo "Error: docker is not installed. SONiC exporter requires docker."
        exit 1
    fi

    # Check if container already exists and remove it if so (reinstall)
    if sudo docker ps -a --format '{{.Names}}' | grep -q "^sonic-exporter$"; then
        echo "Removing existing sonic-exporter container..."
        sudo docker rm -f sonic-exporter
    fi

    echo "Starting sonic-exporter container..."
    # Command from https://github.com/STORDIS/monsoon
    sudo docker run -e SONIC_EXPORTER_ADDRESS="0.0.0.0" \
        --name sonic-exporter \
        --network=host \
        --pid=host \
        --privileged \
        --restart=always \
        -d \
        -v /var/run/redis:/var/run/redis \
        -v /usr/bin/vtysh:/usr/bin/vtysh \
        -v /usr/bin/docker:/usr/bin/docker \
        -v /var/run/docker.sock:/var/run/docker.sock \
        -v /usr/bin/ntpq:/usr/bin/ntpq \
        -v /usr/lib/x86_64-linux-gnu/:/usr/lib/x86_64-linux-gnu/ \
        -v /usr/bin/cgexec:/usr/bin/cgexec \
        --log-opt mode=non-blocking \
        --log-opt max-buffer-size=4m \
        --log-driver json-file \
        --log-opt max-size=10m \
        --log-opt max-file=3 \
        --log-opt compress=true \
        stordis/sonic-exporter:main

    sleep 5
    if sudo docker ps --format '{{.Names}}' | grep -q "^sonic-exporter$"; then
        echo "✓ SONiC Exporter is running on port 9101"
    else
        echo "✗ SONiC Exporter failed to start. Check: sudo docker logs sonic-exporter"
        exit 1
    fi
}

install_prometheus() {
    echo ""
    echo "=== Installing Prometheus ==="

    sudo useradd --no-create-home --shell /bin/false prometheus 2>/dev/null || true
    sudo mkdir -p /etc/prometheus /var/lib/prometheus

    cd /tmp
    PROMETHEUS_VER=$(curl -s https://api.github.com/repos/prometheus/prometheus/releases/latest | grep tag_name | cut -d '"' -f 4 | tr -d 'v')
    echo "Downloading Prometheus ${PROMETHEUS_VER}..."
    wget -q https://github.com/prometheus/prometheus/releases/download/v${PROMETHEUS_VER}/prometheus-${PROMETHEUS_VER}.linux-amd64.tar.gz
    tar xzf prometheus-${PROMETHEUS_VER}.linux-amd64.tar.gz

    sudo cp prometheus-${PROMETHEUS_VER}.linux-amd64/prometheus /usr/local/bin/
    sudo cp prometheus-${PROMETHEUS_VER}.linux-amd64/promtool /usr/local/bin/
    [ -d "prometheus-${PROMETHEUS_VER}.linux-amd64/consoles" ] && sudo cp -r prometheus-${PROMETHEUS_VER}.linux-amd64/consoles /etc/prometheus
    [ -d "prometheus-${PROMETHEUS_VER}.linux-amd64/console_libraries" ] && sudo cp -r prometheus-${PROMETHEUS_VER}.linux-amd64/console_libraries /etc/prometheus
    rm -rf /tmp/prometheus-${PROMETHEUS_VER}*

    [[ ! -f /etc/prometheus/prometheus.yml ]] && cat <<'EOF' | sudo tee /etc/prometheus/prometheus.yml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'amd-gpu'
    static_configs:
      - targets: ['mia1-p01-g01:5000', 'mia1-p01-g02:5000', 'mia1-p01-g03:5000', 'mia1-p01-g04:5000', 'mia1-p01-g05:5000', 'mia1-p01-g06:5000', 'mia1-p01-g07:5000', 'mia1-p01-g08:5000']
    scrape_interval: 15s

  - job_name: 'amd-nic'
    static_configs:
      - targets: ['mia1-p01-g01:5001', 'mia1-p01-g02:5001', 'mia1-p01-g03:5001', 'mia1-p01-g04:5001', 'mia1-p01-g05:5001', 'mia1-p01-g06:5001', 'mia1-p01-g07:5001', 'mia1-p01-g08:5001']
    scrape_interval: 15s

  - job_name: 'node'
    static_configs:
      - targets: ['mia1-p01-g01:9100', 'mia1-p01-g02:9100', 'mia1-p01-g03:9100', 'mia1-p01-g04:9100', 'mia1-p01-g05:9100', 'mia1-p01-g06:9100', 'mia1-p01-g07:9100', 'mia1-p01-g08:9100']
    scrape_interval: 15s
EOF

    sudo chown -R prometheus:prometheus /etc/prometheus /var/lib/prometheus
    sudo chown prometheus:prometheus /usr/local/bin/prometheus /usr/local/bin/promtool

    cat <<'EOF' | sudo tee /etc/systemd/system/prometheus.service
[Unit]
Description=Prometheus
Wants=network-online.target
After=network-online.target

[Service]
User=prometheus
Group=prometheus
Type=simple
ExecStart=/usr/local/bin/prometheus \
    --config.file=/etc/prometheus/prometheus.yml \
    --storage.tsdb.path=/var/lib/prometheus

[Install]
WantedBy=multi-user.target
EOF

    sudo systemctl daemon-reload
    sudo systemctl enable --now prometheus
    sleep 2

    if sudo systemctl is-active --quiet prometheus; then
        echo "✓ Prometheus is running on port 9090"
    else
        echo "✗ Prometheus failed to start. Check: sudo journalctl -u prometheus -n 50"
        exit 1
    fi
}

install_grafana() {
    echo ""
    echo "=== Installing Grafana ==="

    sudo wget -q -O - https://packages.grafana.com/gpg.key | sudo gpg --dearmor -o /usr/share/keyrings/grafana-archive-keyring.gpg
    echo "deb [signed-by=/usr/share/keyrings/grafana-archive-keyring.gpg] https://packages.grafana.com/oss/deb stable main" | sudo tee /etc/apt/sources.list.d/grafana.list

    sudo apt update
    sudo apt install -y grafana

    sudo systemctl enable --now grafana-server
    sleep 2

    if sudo systemctl is-active --quiet grafana-server; then
        echo "✓ Grafana is running on port 3000"
    else
        echo "✗ Grafana failed to start. Check: sudo journalctl -u grafana-server -n 50"
        exit 1
    fi
}

# ============================================================================
# SUMMARY FUNCTIONS
# ============================================================================

show_summary() {
    echo ""
    echo "=== Installation Complete for $NODE_TYPE node ==="
    echo ""
    echo "Installed Services:"
    [[ "$GPU_EXPORTER" == "true" ]] && echo "  ✓ GPU Exporter:   $(sudo systemctl is-active amd-metrics-exporter.service 2>/dev/null || echo 'not running') on port 5000"
    [[ "$NIC_EXPORTER" == "true" ]] && echo "  ✓ NIC Exporter:   $(sudo systemctl is-active amd-nic-metrics-exporter.service 2>/dev/null || echo 'not running') on port 5001"
    [[ "$NODE_EXPORTER" == "true" ]] && echo "  ✓ Node Exporter:  $(sudo systemctl is-active node_exporter 2>/dev/null || echo 'not running') on port 9100"
    [[ "$SONIC_EXPORTER" == "true" ]] && echo "  ✓ SONiC Exporter: $(sudo docker ps --format '{{.Names}}' | grep -q '^sonic-exporter$' && echo 'active' || echo 'not running') on port 9101"
    [[ "$PROMETHEUS" == "true" ]] && echo "  ✓ Prometheus:     $(sudo systemctl is-active prometheus 2>/dev/null || echo 'not running') on port 9090"
    [[ "$GRAFANA" == "true" ]] && echo "  ✓ Grafana:        $(sudo systemctl is-active grafana-server 2>/dev/null || echo 'not running') on port 3000"
    echo ""

    HOST_IP=$(hostname -I | awk '{print $1}')
    echo "Access URLs:"
    [[ "$GPU_EXPORTER" == "true" ]] && echo "  GPU Exporter:   http://${HOST_IP}:5000/metrics"
    [[ "$NIC_EXPORTER" == "true" ]] && echo "  NIC Exporter:   http://${HOST_IP}:5001/metrics"
    [[ "$NODE_EXPORTER" == "true" ]] && echo "  Node Exporter:  http://${HOST_IP}:9100/metrics"
    [[ "$SONIC_EXPORTER" == "true" ]] && echo "  SONiC Exporter: http://${HOST_IP}:9101/metrics"
    [[ "$PROMETHEUS" == "true" ]] && echo "  Prometheus:     http://${HOST_IP}:9090"
    [[ "$GRAFANA" == "true" ]] && echo "  Grafana:        http://${HOST_IP}:3000"
    echo ""

    if [[ "$GRAFANA" == "true" ]]; then
        echo "Grafana Credentials:"
        echo "  Username: admin"
        echo "  Password: admin (change on first login)"
        echo ""
    fi

    echo "Next Steps:"
    if [[ "$NODE_TYPE" == "gpu" ]]; then
        echo "  1. Add this GPU node to Prometheus on controller:"
        echo "     - targets: ['$(hostname):9100'] (Node)"
        echo "     - targets: ['$(hostname):5000'] (GPU)"
        echo "     - targets: ['$(hostname):5001'] (NIC)"
    elif [[ "$NODE_TYPE" == "switch" ]]; then
        echo "  1. Add this switch to Prometheus on controller:"
        echo "     - targets: ['$(hostname):9101'] (SONiC Exporter)"
    else
        if [[ "$PROMETHEUS" == "true" ]]; then
            echo "  1. Edit /etc/prometheus/prometheus.yml with your targets"
            echo "  2. Restart Prometheus: sudo systemctl restart prometheus"
        fi
        if [[ "$GRAFANA" == "true" ]]; then
            echo "  3. Access Grafana and change admin password"
            echo "  4. Add Prometheus data source: http://localhost:9090"
            echo "  5. Import dashboards: 1860 (Node Exporter), 2 (Prometheus)"
        fi
    fi
    echo ""
}

# ============================================================================
# MAIN
# ============================================================================

main() {
    echo "=== Starting Metrics Installation for $NODE_TYPE ==="
    install_base_dependencies

    if [[ "$NODE_TYPE" == "gpu" ]]; then
        # Auto-enable exporters for GPU nodes if not explicitly disabled
        GPU_EXPORTER="${GPU_EXPORTER:-true}"
        NIC_EXPORTER="${NIC_EXPORTER:-true}"
        NODE_EXPORTER="${NODE_EXPORTER:-true}"
    fi

    if [[ "$NODE_TYPE" == "switch" ]]; then
        SONIC_EXPORTER="${SONIC_EXPORTER:-true}"
        GPU_EXPORTER="false"
        NIC_EXPORTER="false"
        NODE_EXPORTER="false"
    fi

    if [[ "$GPU_EXPORTER" == "true" ]]; then
        install_gpu_exporter
    else
        echo "=== Skipping AMD GPU Exporter (GPU_EXPORTER=false) ==="
    fi

    if [[ "$NIC_EXPORTER" == "true" ]]; then
        install_nic_exporter
    else
        echo "=== Skipping AMD NIC Exporter (NIC_EXPORTER=false) ==="
    fi

    if [[ "$NODE_EXPORTER" == "true" ]]; then
        install_node_exporter
    else
        echo "=== Skipping Node Exporter (NODE_EXPORTER=false) ==="
    fi

    if [[ "$SONIC_EXPORTER" == "true" ]]; then
        install_sonic_exporter
    else
        echo "=== Skipping SONiC Exporter (SONIC_EXPORTER=false) ==="
    fi

    if [[ "$PROMETHEUS" == "true" ]]; then
        install_prometheus
    else
        echo "=== Skipping Prometheus (PROMETHEUS=false) ==="
    fi

    if [[ "$GRAFANA" == "true" ]]; then
        install_grafana
    else
        echo "=== Skipping Grafana (GRAFANA=false) ==="
    fi

    show_summary
}

main "$@"
