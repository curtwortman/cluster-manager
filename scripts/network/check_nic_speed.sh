#!/bin/bash

for i in tw-eth0 tw-eth1 tw-eth2 tw-eth3 tw-eth4 tw-eth5 tw-eth6 tw-eth7; do
  echo "=== $i ==="
  ethtool $i | egrep 'Speed:|Duplex:|Link detected'
  ethtool -m $i 2>/dev/null | egrep 'Vendor|Identifier|Connector|Length|Media'   # optic check
done

