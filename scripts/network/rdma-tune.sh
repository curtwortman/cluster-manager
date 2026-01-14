#!/bin/bash
# rdma-tune-allnic.sh -- Configure system for max RDMA/RoCE/UltraEthernet performance (Broadcom, Mellanox, AMD Pollara)

set -e
echo "## Universal RDMA/AI NIC Performance Tuning Script"

# 1. Core settings: CPU governor and hugepages
echo '-> Setting CPU governor to performance for all CPUs ...'
for gov in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
  echo performance > $gov 2>/dev/null || true
done

NUM_HUGEPAGES=${NUM_HUGEPAGES:-512}
echo "-> Configuring hugepages: $NUM_HUGEPAGES"
echo $NUM_HUGEPAGES > /proc/sys/vm/nr_hugepages

# 2. Kernel/net sysctl tuning (applies to all vendors)
echo '-> Applying high-performance sysctl options...'
sysctl -w net.core.rmem_max=536870912
sysctl -w net.core.wmem_max=536870912
sysctl -w net.core.netdev_max_backlog=250000
sysctl -w net.ipv4.tcp_rmem="4096 87380 536870912"
sysctl -w net.ipv4.tcp_wmem="4096 87380 536870912"
sysctl -w vm.swappiness=1

# 4. Set NIC ring buffer sizes and IRQ affinity
for iface in /sys/class/net/*; do
  IF=$(basename "$iface")
  if [[ "$IF" =~ ^(ib|mlx) ]]; then
    echo "-> Configuring Mellanox NIC interface $IF ring buffers..."
    ethtool -G "$IF" rx 8192 tx 8192 || true

    # Set IRQ affinity to NUMA node of NIC to reduce cross-socket overhead
    echo "-> Setting IRQ affinity for $IF ..."
    NUMA_NODE=$(cat /sys/class/net/"$IF"/device/numa_node)
    if [[ "$NUMA_NODE" -ge 0 ]]; then
      irq_list=$(grep "$IF" /proc/interrupts | cut -d: -f1 | tr -d ' ')
      for irq in $irq_list; do
        echo $((1 << $NUMA_NODE)) > /proc/irq/$irq/smp_affinity_list || true
      done
    fi

    # Disable Receive Side Scaling (RSS) / offloading settings for latency sensitive tests if needed:
    # ethtool -C "$IF" rx-usecs 0 rx-frames 1 tx-usecs 0 tx-frames 1
  fi
done

# 5. Set MTU to jumbo frames
for iface in /sys/class/net/*; do
  IF=$(basename "$iface")
  if [[ "$IF" =~ ^(ib|mlx) ]]; then
    echo "-> Setting MTU to 9000 on $IF"
    ip link set "$IF" mtu 9000
  fi
done


# 6. NIC vendor detection and optimization
for iface in /sys/class/net/*; do
  IF=$(basename "$iface")
  DRIVER=$(ethtool -i "$IF" 2>/dev/null | grep -i driver | awk '{print $2}')

  # Mellanox ConnectX optimization
  if [[ "$DRIVER" =~ mlx ]]; then
    echo "-> Mellanox detected ($IF/$DRIVER): Applying ConnectX tuning..."
    ethtool -G "$IF" rx 8192 tx 8192 || true
    ethtool -K "$IF" gro on || true
    ethtool -K "$IF" lro on || true
    ip link set "$IF" mtu 9000 || true
    # Recommended IRQ affinity
    NUMA_NODE=$(cat /sys/class/net/"$IF"/device/numa_node)
    if [[ "$NUMA_NODE" -ge 0 ]]; then
      irq_list=$(grep "$IF" /proc/interrupts | cut -d: -f1 | tr -d ' ')
      for irq in $irq_list; do
        echo $((1 << $NUMA_NODE)) > /proc/irq/$irq/smp_affinity_list 2>/dev/null || true
      done
    fi
    # If mlxconfig present, apply advanced settings
    if command -v mlxconfig >/dev/null 2>&1; then
      echo "-> Applying mlxconfig tuning for $dev_name ..."
      mlxconfig -d "$dev_name" set ADVANCED_PCI_SETTINGS=1 || true

      # Example setting for MAX_ACC_OUT_READ depending on NIC:
      mlxconfig -d "$dev_name" set MAX_ACC_OUT_READ=44 || true

      # Enable PCI_WR_ORDERING and CQE_COMPRESSION for efficiency:
      mlxconfig -d "$IF" set PCI_WR_ORDERING=1 || true
      mlxconfig -d "$IF" set CQE_COMPRESSION=1 || true
    fi

    echo "-> Apply ConnectX-7 400GbE PCIe Gen5 specific settings on $IF"

    # Set MTU jumbo frame
    ip link set "$IF" mtu 9000 || true

    # Set RX/TX queue sizes to 4096 (as per testpmd recommended)
    ethtool -G "$IF" rx 4096 tx 4096 || true

    # Turn off flow control to reduce latency
    ethtool -A "$IF" rx off tx off || true

    # Enable CQE compression aggressively using mlxconfig
    dev_name=$(basename $(readlink -f /sys/class/net/$IF/device))
    if command -v mlxconfig >/dev/null 2>&1; then
      echo "-> Setting CQE_COMPRESSION=1 for $dev_name"
      mlxconfig -d "$dev_name" set CQE_COMPRESSION=1 || true

      echo "-> Enable PCIe relaxed ordering via mlxconfig"
      mlxconfig -d "$dev_name" set ADVANCED_PCI_SETTINGS=1 || true
      mlxconfig -d "$dev_name" set PCI_WR_ORDERING=1 || true
      mlxconfig -d "$dev_name" set MAX_ACC_OUT_READ=44 || true
    fi

    # Stop irqbalance and set IRQ affinity away from NUMA node with CPU affinity mask
    systemctl stop irqbalance 2>/dev/null || service irqbalance stop 2>/dev/null || true
    NUMA_NODE=$(cat /sys/class/net/"$IF"/device/numa_node)
    if [[ "$NUMA_NODE" -ge 0 ]]; then
      irq_list=$(grep "$IF" /proc/interrupts | cut -d: -f1 | tr -d ' ')
      for irq in $irq_list; do
        # Example: Set IRQ affinity to CPUs far from NIC NUMA node; this mask needs adjusting per system
        echo 0xFFFFFF0 > /proc/irq/$irq/smp_affinity_list || true
      done
    fi

    # Disable Linux realtime throttling for steady CPU scheduling
    echo -1 > /proc/sys/kernel/sched_rt_runtime_us || true

    echo "-> IMPORTANT! Please add to bootloader:"
    echo "   isolcpus=0-39 nohz_full=0-39 rcu_nocbs=0-39 intel_iommu=on iommu=pt"
    echo "   default_hugepagesz=1G hugepagesz=1G hugepages=80 intel_idle.max_cstate=0"
    echo "   processor.max_cstate=0 intel_pstate=disable rcu_nocb_poll audit=0"


  # Broadcom Thor2 (bnxt_en) optimization
  elif [[ "$DRIVER" == "bnxt_en" ]]; then
    echo "-> Broadcom Thor2 detected ($IF): Applying Thor2 tuning..."
    ethtool -G "$IF" rx 8192 tx 8192 || true
    ethtool -K "$IF" gro on || true
    ethtool -K "$IF" lro on || true
    ip link set "$IF" mtu 9000 || true
    NUMA_NODE=$(cat /sys/class/net/"$IF"/device/numa_node)
    if [[ "$NUMA_NODE" -ge 0 ]]; then
      irq_list=$(grep "$IF" /proc/interrupts | cut -d: -f1 | tr -d ' ')
      for irq in $irq_list; do
        echo $((1 << $NUMA_NODE)) > /proc/irq/$irq/smp_affinity_list 2>/dev/null || true
      done
    fi
    # Advanced: if NICCLI present
    if command -v niccli > /dev/null 2>&1; then
      echo "-> Use NICCLI to set advanced performance modes on Broadcom Thor2."
      # niccli set -d <PCI_ID> profile throughput
    fi

    # Additional Broadcom Thor2 NIC tuning from DPDK 24.11 Performance Report
    echo "-> Applying Broadcom Thor2-specific advanced DPDK tuning..."

    # Increase Rx/Tx queue descriptors for high throughput
    ethtool -G "$IF" rx 2048 tx 2048 || true

    # Use high core counts based on report recommendations typically 8-16 cores for multiple queue pairs
    echo "-> Ensure your DPDK test uses multiple cores (e.g., 8+) matching NIC queue pairs"

    # Apply NICCLI to set PCIe relaxed ordering and link training for max stability/performance
    if command -v niccli > /dev/null 2>&1; then
      PCI_ID=$(basename $(readlink -f /sys/class/net/$IF/device))
      echo "-> Setting relaxed PCIe ordering and advanced PHY training on device $PCI_ID"
      niccli -d "$PCI_ID" nvm -setoption pcie_relaxed_ordering -value 0x1 || true
      niccli -d "$PCI_ID" nvm -setoption link_training -value 0x1 || true
    fi

    # Set Recommended Boot parameters (users must verify and apply)
    echo "-> Recommended kernel cmdline boot params:"
    echo "   isolcpus=<cores>, nohz_full=<cores>, rcu_nocbs=<cores> - for isolating cores used by DPDK"
    echo "   default_hugepagesz=1G hugepagesz=1G hugepages=64"
    echo "   iommu=pt intel_iommu=on iommu=pt processor.max_cstate=0 intel_idle.max_cstate=0 processor.max_cstate=0 intel_pstate=disable"
    echo "   audit=0 nosoftlockup nosched_rt_runtime"

    # Recommendation: Multithreading with core pinning in DPDK through chrt/numactl for best CPU affinity

    # Increase rx/tx queue depths as per workload profile
    echo "-> Recommended Rx/Tx descriptors for testpmd:"
    echo "   rxq=2 txq=2 rxd=2048 txd=2048 burst=64"

    # For low latency, disable coalescing (test carefully)
    # ethtool -C "$IF" rx-usecs 0 rx-frames 1 tx-usecs 0 tx-frames 1

    # Jumbo Frames 9000 MTU already set earlier

    # Run multi-queue, multi-core RX/TX DPDK applications for line rate

    echo "-> Broadcom Thor2 tuning additions applied."

  # AMD Pollara optimization (pollara, pensando, or custom driver name)
  elif [[ "$DRIVER" =~ pollara|pensando ]]; then
    echo "-> AMD Pollara NIC detected ($IF/$DRIVER): Applying AI NIC tuning..."
    ethtool -G "$IF" rx 8192 tx 8192 || true
    ethtool -K "$IF" gro on || true
    ip link set "$IF" mtu 9000 || true
    NUMA_NODE=$(cat /sys/class/net/"$IF"/device/numa_node)
    if [[ "$NUMA_NODE" -ge 0 ]]; then
      irq_list=$(grep "$IF" /proc/interrupts | cut -d: -f1 | tr -d ' ')
      for irq in $irq_list; do
        echo $((1 << $NUMA_NODE)) > /proc/irq/$irq/smp_affinity_list 2>/dev/null || true
      done
    fi
    # Advanced offload config (if Pollara mgmt tool available)
    if command -v pollara_ctl > /dev/null 2>&1; then
      echo "-> Pollara specific optimization available with pollara_ctl tool."
      # pollara_ctl set <PCI_ID> <options>
    fi

  else
    echo "-> NIC $IF has unknown or generic driver ($DRIVER), skipping NIC-specific tuning."
  fi
done

# 7. Best practice reminders for all vendors
echo "-> Check/Set BIOS/UEFI/Firmware settings:"
echo "   - Disable all CPU C-states, enable TurboBoost, set PCIe Gen4/Gen5 x16."
echo "   - Ensure NUMA/affinity for NIC, assure IOMMU passthrough (iommu=pt) and nohz=off at boot for latency workloads."
echo "   - Enable Jumbo Frames with MTU 9000 in switch and endpoint."
echo "   - For RoCE/UltraEthernet: tune switches for PFC and ECN for congestion control."
echo "   - Disable CPU C-states, enable TurboBoost if stable."
echo "   - Ensure PCIe link at max speed and width (Gen4 x16 etc)."
echo "   - Disable Hyperthreading/SMT if measurements show high jitter."
echo "   - Enable NUMA and affinity for devices."


# 8. Summary
echo "## Summary:"
lscpu | grep -e MHz -e NUMA
cat /proc/sys/vm/nr_hugepages
cpupower frequency-info | grep governor
for IF in $(ls /sys/class/net/ | grep -E '^ib|mlx|^en|^pollara'); do
  ethtool -g "$IF" | grep -E 'RX:|TX:'
  ethtool -i "$IF" | grep driver
done

echo "-> Tuning complete for NICs. Reboot if boot param changed."

