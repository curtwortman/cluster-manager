#!/bin/bash
# check_numa_health.sh
# Description: Checks NUMA locality for the main training process.
# Usage: ./check_numa_health.sh
# Result:
#   - PASS if local memory access > 95%
#   - WARN if local memory access 95-99.5%
#   - FAIL if local memory access < 95% (NPS4 may be required)

# 1. Identify valid python/torch training process
MAIN_PID=$(pgrep -f "torch|python.*train" | head -1)

if [ -z "$MAIN_PID" ]; then
    echo "SKIP: No training workload (python/torch) detected."
    # Try to find *any* python process consuming significant CPU as fallback?
    # For now, just exit as the snippet suggested.
    exit 0
fi

echo "Analyze PID: $MAIN_PID"

# 2. Get NUMA stats
# sudo numastat -p $MAIN_PID -n gives per-node breakdown in MB
# We sum local vs remote
stats=$(sudo numastat -p $MAIN_PID -n | awk '/Local_Node/{local=$3; type="Local"} /Other_Node/{remote=$3; type="Remote"} END{total=local+remote; if(total==0) total=1; print local, remote, total}')

read local remote total <<< "$stats"

local_pct=$(awk "BEGIN {printf \"%.2f\", ($local / $total) * 100}")
remote_pct=$(awk "BEGIN {printf \"%.2f\", ($remote / $total) * 100}")

echo "Local_Node: ${local} MB (${local_pct}%)"
echo "Other_Node: ${remote} MB (${remote_pct}%)"

# 3. Decision Matrix
# >99.5% Local -> Excellent (NPS1 Likely Fine)
# 95-99.5% Local -> Good (Monitor)
# <95% Local -> Poor (Consider NPS4)

if (( $(echo "$local_pct > 99.5" | bc -l) )); then
    echo "Verdict: ✅ NPS Healthy - Local access optimal (>99.5%). NPS4 likely unnecessary."
elif (( $(echo "$local_pct > 95.0" | bc -l) )); then
    echo "Verdict: ⚠️ Acceptable - Local access good (95-99.5%). Monitor for jitter."
else
    echo "Verdict: ❌ Poor Locality - Local access < 95%. Consider switching BIOS to NPS4."
fi
