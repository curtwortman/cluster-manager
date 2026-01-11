#!/bin/bash
set -e

RULES_FILE="/etc/udev/rules.d/99-rdma-persistent-names.rules"
echo "Creating persistent RDMA udev rules in $RULES_FILE..."

# Collect RDMA interface names from 'rdma link show'
RDMA_INTERFACES=$(rdma link show | awk '{print $2}' | cut -d/ -f1 | sort -u)

if [ -z "$RDMA_INTERFACES" ]; then
  echo "No RDMA interfaces found"
  exit 1
fi

echo "Interfaces found: $RDMA_INTERFACES"

# Clear or create the rules file
sudo bash -c "echo '# Persistent RDMA device naming rules' > $RULES_FILE"

index=0
for iface in $RDMA_INTERFACES; do
  # Resolve PCIe BDF by finding the absolute sysfs device path of the interface
  PCI_DEVICE_PATH=$(readlink -f /sys/class/infiniband/$iface/device)
  # Extract basename as PCI BDF (format: xxxx:xx:xx.x)
  PCI_BDF=$(basename "$PCI_DEVICE_PATH")

  if [ -z "$PCI_BDF" ]; then
    echo "Could not determine PCI BDF for RDMA interface $iface, skipping..."
    continue
  fi

  dev_name="tw-eth$index"
  echo "Adding rule: PCI BDF $PCI_BDF -> $dev_name"
  sudo bash -c "echo 'SUBSYSTEM==\"infiniband\", ACTION==\"add\", KERNELS==\"$PCI_BDF\", NAME=\"$dev_name\"' >> $RULES_FILE"
  index=$((index + 1))
done

echo "Reloading udev rules..."
sudo udevadm control --reload

echo "Triggering udev to apply new rules..."
for bdf in $(ls /sys/class/infiniband/); do
  PCI_DEVICE_PATH=$(readlink -f /sys/class/infiniband/$bdf/device)
  PCI_BDF=$(basename "$PCI_DEVICE_PATH")
  sudo udevadm trigger --subsystem-match=infiniband --attr-match=PCI_SLOT_NAME="$PCI_BDF"
done

echo "Done applying persistent naming rules. Verify with:"
echo "  ip link show tw-eth0"
echo "  ip link show tw-eth$((index - 1))"
echo "  ls -l /sys/class/infiniband/"

exit 0


