#!/bin/bash

export PROJECT="cluster-manager"

# Ensure no environment is active
[ -n "$VIRTUAL_ENV" ] && deactivate
while [ -n "$CONDA_DEFAULT_ENV" ]; do conda deactivate ; done

echo "========================================"
echo "Setup: ${PROJECT}"
echo "========================================"

echo "Installing System Dependencies"
if ! timeout 300s sudo apt update; then
    echo -e "\033[91m✖ apt update timed out or failed\033[0m"
    return 1 2>/dev/null || exit 1
fi
if ! timeout 600s sudo apt install -y sshpass ipmitool python3-venv python3-pip; then
    echo -e "\033[91m✖ apt install timed out or failed\033[0m"
    return 1 2>/dev/null || exit 1
fi

echo "Setup Python Virtual Environment"
VENV=".${PROJECT}-venv"
if [ ! -d "$VENV" ]; then
    python3 -m venv $VENV
fi
source "$VENV/bin/activate"

export WORKSPACE=${WORKSPACE:-"$HOME/workspace"}
export WORKDIR="$PWD"

# Add project alias to venv activation
if ! grep -q "source .*\.project_rc" "$VENV/bin/activate"; then
    echo "source \"$WORKDIR/.project_rc\"" >> "$VENV/bin/activate"
fi

echo "========================================"
echo "Installing Python Dependencies"
if ! timeout 300s pip install --upgrade pip wheel setuptools; then
    echo -e "\033[91m✖ bootstrap pip install timed out or failed\033[0m"
    return 1 2>/dev/null || exit 1
fi
if ! timeout 1200s pip install --upgrade -r requirements.txt; then
    echo -e "\033[91m✖ requirements install timed out or failed\033[0m"
    return 1 2>/dev/null || exit 1
fi

pip list

# Determine directories
PROJECT_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || echo "$PWD")"
DEFAULT_RESULTS_DIR="${PROJECT_ROOT}/results"
DEFAULT_CONFIG_DIR="${PROJECT_ROOT}/config"

echo "========================================"
echo "Setup Environment Variables"

# Write .env with current values (always overwrite to prevent stale config)
cat > .env << ENVEOF
PROJECT=${PROJECT}
RESULTS_DIR=${DEFAULT_RESULTS_DIR}
CONFIG_DIR=${DEFAULT_CONFIG_DIR}
ENVEOF

echo ".env file content:"
cat .env
source .env || {
    echo -e "\033[91m✖ Failed to source .env\033[0m"
    return 1 2>/dev/null || exit 1
}
export CONFIG_DIR RESULTS_DIR

echo "========================================"
echo "Generating Inventory"

# Create config directory
mkdir -p config

# Only create inventory.ini if it does not exist
if [ ! -f config/local-inventory.ini ]; then
    cat > config/local-inventory.ini << EOF
# inventory.ini - Enhanced Ansible Inventory with Groups and Local Option

# Group for local server (localhost)
[local_server]
localhost ansible_connection=local

# Group for gpu compute servers
[node_servers]
localhost ansible_connection=local

[node_servers:vars]
ansible_user=${USER}
EOF
fi

if [ ! -L config/inventory.ini ]; then
    ln -s ${WORKDIR}/config/local-inventory.ini ${WORKDIR}/config/inventory.ini
fi

echo "Inventory generated at config/inventory.ini"

echo "========================================"
echo "Start Dashboard Server..."
DASHBOARD_PORT="${DASHBOARD_PORT:-8686}"
DASHBOARD_LOG="/tmp/${PROJECT}-dashboard.log"

echo "Stopping any existing server on port ${DASHBOARD_PORT}..."
fuser -k ${DASHBOARD_PORT}/tcp 2>/dev/null || true
sleep 1
pkill -f "cluster_manager_api" 2>/dev/null || true
sleep 1

echo "Starting HTTP Server (Port ${DASHBOARD_PORT}) in background..."
nohup ./${VENV}/bin/python3 scripts/cluster_manager_api.py \
  --host 0.0.0.0 \
  --port "$DASHBOARD_PORT" \
  --repo-root . \
  > "$DASHBOARD_LOG" 2>&1 &
DASHBOARD_PID=$!

echo "Waiting for server to initialize..."
MAX_RETRIES=10
COUNT=0
while [ $COUNT -lt $MAX_RETRIES ]; do
    if curl -s --max-time 2 "http://localhost:${DASHBOARD_PORT}/api/health" > /dev/null 2>&1; then
        echo -e "\033[92m✔ Dashboard is UP at http://localhost:${DASHBOARD_PORT}/dashboard\033[0m"
        break
    fi
    sleep 1
    COUNT=$((COUNT + 1))
done

if [ $COUNT -eq $MAX_RETRIES ]; then
    echo -e "\033[91m✖ Dashboard failed to start. Check ${DASHBOARD_LOG}\033[0m"
fi

echo "========================================"
echo "Checking Installation"
ansible --version
python3 -V
pip check

echo "Environment setup completed."
echo "========================================"
