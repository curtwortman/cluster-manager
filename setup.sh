#!/bin/bash

export PROJECT="scaleout-utils"

# Ensure no environment is active
[ -n "$VIRTUAL_ENV" ] && deactivate
while [ -n "$CONDA_DEFAULT_ENV" ]; do conda deactivate ; done

echo "========================================"
echo "Setup: ${PROJECT}"
echo "========================================"

echo "Installing System Dependencies"
sudo apt update
sudo apt install -y sshpass ipmitool python3-venv python3-pip

echo "Setup Python Virtual Environment"
VENV=".${PROJECT}-venv"
if [ ! -d "$VENV" ]; then
    python3 -m venv $VENV
fi
source $VENV/bin/activate

# Add project alias to venv activation
if ! grep -q "source .project_rc" $VENV/bin/activate; then
    echo "source \"$WORKDIR/.project_rc\"" >> $VENV/bin/activate
fi

export WORKSPACE=${WORKSPACE:-"$HOME/workspace"}
export WORKDIR="$PWD"

echo "========================================"
echo "Installing Python Dependencies"
pip install --upgrade pip wheel setuptools
pip install --upgrade -r requirements.txt

pip list

# Determine directories
PROJECT_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || echo "$PWD")"
DEFAULT_RESULTS_DIR="${PROJECT_ROOT}/results"
DEFAULT_CONFIG_DIR="${PROJECT_ROOT}/config"

echo "========================================"
echo "Setup Environment Variables"

# Check if .env exists, if not create it
if [ ! -f .env ]; then
    echo "Creating .env file..."
    touch .env
fi

# Function to add variable to .env if not exists
add_env_var() {
    local key=$1
    local value=$2
    if ! grep -q "^${key}=" .env; then
        echo "${key}=${value}" >> .env
        echo "Added ${key} to .env"
    fi
}

add_env_var "PROJECT" "${PROJECT}"
add_env_var "RESULTS_DIR" "${DEFAULT_RESULTS_DIR}"
add_env_var "CONFIG_DIR" "${DEFAULT_CONFIG_DIR}"

echo ".env file content:"
cat .env
source .env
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
pkill -f "scaleout_api" 2>/dev/null || true
sleep 1

echo "Starting HTTP Server (Port ${DASHBOARD_PORT}) in background..."
nohup ./${VENV}/bin/python3 scripts/scaleout_api.py \
  --host 0.0.0.0 \
  --port "$DASHBOARD_PORT" \
  --repo-root . \
  > "$DASHBOARD_LOG" 2>&1 &
DASHBOARD_PID=$!

echo "Waiting for server to initialize..."
MAX_RETRIES=10
COUNT=0
while [ $COUNT -lt $MAX_RETRIES ]; do
    if curl -s "http://localhost:${DASHBOARD_PORT}/api/health" > /dev/null 2>&1; then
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
