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
    ln -s config/local-inventory.ini inventory.ini
    ln -s config/local-inventory.ini config/inventory.ini
fi

echo "Inventory generated at config/inventory.ini"

echo "========================================"
echo "Checking Installation"
ansible --version
python3 -V

echo "Environment setup completed."
