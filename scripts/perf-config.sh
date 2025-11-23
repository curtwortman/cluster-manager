#!/bin/bash
set -e
echo "Applying performance optimizations without reboot..."

# Disable numa balancing
echo 0 | sudo tee /proc/sys/kernel/numa_balancing

# Set CPU frequency governor to performance for all CPUs
echo "Setting CPU frequency governor to performance..."
for cpu in /sys/devices/system/cpu/cpu[0-9]*; do
  echo performance | sudo tee "$cpu/cpufreq/scaling_governor" > /dev/null
done

# Also set performance governor using cpupower for all policies
sudo cpupower frequency-set -r -g performance

# Enable CPU turbo boost
echo "Enable CPU turbo boost..."
echo 1 | sudo tee /sys/devices/system/cpu/cpufreq/boost > /dev/null || true

# Disable NMI watchdog
echo "Disabling NMI watchdog..."
echo 0 | sudo tee /proc/sys/kernel/nmi_watchdog > /dev/null

# PCIe ASPM disable (best effort)
echo "Disabling PCIe ASPM..."
for domain in /sys/bus/pci/devices/*; do
  sudo setpci -s "$(basename $domain)" CAP_EXP+10.l=0x0 > /dev/null || true
done

# Transparent Hugepage control - disable then enable sequence with sleeps
echo "Setting Transparent Hugepages to never..."
echo never | sudo tee /sys/kernel/mm/transparent_hugepage/enabled; sleep 1
echo never | sudo tee /sys/kernel/mm/transparent_hugepage/defrag; sleep 1
echo "Setting Transparent Hugepages to always..."
echo always | sudo tee /sys/kernel/mm/transparent_hugepage/enabled; sleep 1
echo always | sudo tee /sys/kernel/mm/transparent_hugepage/defrag; sleep 1

# Number of 2 MB hugepages to allocate (adjust size to workload and RAM, here 8GB example)
NR=4096  # 4096 * 2MB = 8GB

# Show current hugepage size
grep Hugepagesize /proc/meminfo

# Allocate hugepages
echo "$NR" | sudo tee /proc/sys/vm/nr_hugepages

# Confirm allocation
grep HugePages /proc/meminfo

# Mount hugetlbfs for application use if needed
sudo mkdir -p /mnt/huge
sudo mount -t hugetlbfs nodev /mnt/huge

echo "2MB hugepages allocated for AMD EPYC Turin."

# Recommended File Descriptor limits
# Recommended File Descriptor limits
SOFT_NOFILE=1048576
HARD_NOFILE=1048576

# Recommended memlock limits (in KB). Unlimited is -1
SOFT_MEMLOCK=unlimited
HARD_MEMLOCK=unlimited

echo "Setting ulimits for NIC/GPU performance tuning..."

# Set nofile limits
ulimit -Sn $SOFT_NOFILE
#ulimit -Hn $HARD_NOFILE

# Set memlock limits
ulimit -Sl $SOFT_MEMLOCK
ulimit -Hl $HARD_MEMLOCK

echo "Current limits:"
ulimit -a

# Trigger memory compaction and drop caches
echo "Compacting memory and dropping caches..."
echo 1 | sudo tee /proc/sys/vm/compact_memory; sleep 1
echo 3 | sudo tee /proc/sys/vm/drop_caches; sleep 1

# IRQ affinity tuning (all CPUs except cpu0)
CPUS=$(seq 1 $(($(nproc) - 1)) | tr '\n' ',' | sed 's/,$//')
echo "Setting IRQ affinity..."
for irq in /proc/irq/*; do
    irq_num=$(basename "$irq")
    if [[ "$irq_num" =~ ^[0-9]+$ ]]; then
        if [ -w "$irq/smp_affinity_list" ]; then
            echo "$CPUS" > "$irq/smp_affinity_list" || true
        fi
    fi
done

echo "Performance tuning applied (runtime, no reboot). Some settings still require reboot/grub."

