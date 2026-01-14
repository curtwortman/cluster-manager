#!/bin/bash
set -e

echo "=== RDMA Client Debug Script ==="

# List RDMA devices
echo "--- Available RDMA devices:"
ibv_devinfo

# Determine RDMA capable interfaces/IPs
echo "--- RDMA-capable interfaces:"
for dev in $(ls /sys/class/infiniband/ 2>/dev/null); do
    echo "Device: $dev"
    echo "Interface(s):"
    ls /sys/class/infiniband/$dev/device/net
done

# Show IP address table for client
echo "--- IP address info:"
ip -br addr show

echo "--- Checking for relevant udev rules:"
udev_rules_dirs=("/etc/udev/rules.d/" "/lib/udev/rules.d/" "/run/udev/rules.d/")
found_rule=0

for dir in "${udev_rules_dirs[@]}"; do
    echo "--- Checking $dir for RDMA/infiniband rules:"
    grep -i -H -E 'rdma|infiniband|mlx|net' "$dir"/*.rules 2>/dev/null && found_rule=1
done

if [ "$found_rule" -eq 0 ]; then
    echo "No explicit udev rules for RDMA/Infiniband found in standard directories."
else
    echo "RDMA/Infiniband udev rule(s) detected in rules files."
fi

# Kernel dev rules (udev)
echo "--- Kernel udev rules for RDMA devices:"
udevadm info --query=all --path=/sys/class/infiniband/$(ls /sys/class/infiniband | head -n1)

echo "--- Testing normal network connectivity:"
# Substitute with your RDMA NIC server IP address
RDMA_IP="10.101.8.101"
ping -c 3 $RDMA_IP

echo "--- Starting rping client mode:"
rping -c -a $RDMA_IP

