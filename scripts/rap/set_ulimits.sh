#!/bin/bash
# Set system ulimits for optimal RDMA performance

cat <<EOF | tee /etc/security/limits.d/99-rdmalimits.conf > /dev/null
*               soft    memlock         unlimited
*               hard    memlock         unlimited
*               soft    nofile          1048576
*               hard    nofile          1048576
root            soft    memlock         unlimited
root            hard    memlock         unlimited
root            soft    nofile          1048576
root            hard    nofile          1048576
EOF

echo "System limits configured in /etc/security/limits.d/99-rdmalimits.conf"
