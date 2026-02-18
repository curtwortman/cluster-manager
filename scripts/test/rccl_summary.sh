#!/bin/bash
# Generate benchmark_rccl summary with SUMMARY STATISTICS, results matrix, and detail log links.
# Usage: rccl_summary.sh <results_dir> <datetime> <remote_details_dir> <summary_details_path> <min_bw> <crit_size> <scale_sizes> <num_nodes> <collective> [pass_criteria_label]
#   results_dir          - where rcclperf/ lives and where summary log will be written
#   datetime             - run id (YYYYMMDD_HHMMSS, same as benchmark_ib)
#   remote_details_dir   - where to copy detail logs on the host running this script
#   summary_details_path - path to show in summary for detail logs (e.g. local path after fetch)
#   min_bw               - PASS threshold (busBW >= min_bw GB/s at crit_size)
#   crit_size            - message size in bytes for PASS (e.g. 268435456 = 256MB)
#   scale_sizes          - space-separated scale list (e.g. "1 2 4 8 16")
#   num_nodes            - number of benchmark nodes
#   collective           - collective name (e.g. all_reduce)
#   pass_criteria_label  - optional label (default "256MB")

set -e

results_dir="${1:?}"
datetime="${2:?}"
remote_details_dir="${3:?}"
summary_details_path="${4:?}"
min_bw="${5:?}"
crit_size="${6:?}"
scale_sizes="${7:?}"
num_nodes="${8:?}"
collective="${9:?}"
pass_criteria_label="${10:-256MB}"

LOG_DIR="${results_dir}/rcclperf"
SUMMARY_LOG="${results_dir}/benchmark_rccl_summary.${datetime}.log"
TMP="/tmp/rccl_scale_results.$$"
: > "$TMP"

total=0
pass=0
fail=0
warn_count=0
mkdir -p "$remote_details_dir"

for n in $scale_sizes; do
  for start in $(seq 0 $(( num_nodes - n ))); do
    np=$(( n * 8 ))
    JSON_F="${LOG_DIR}/rccl-test-${collective}-np${np}.n${n}_s${start}.${datetime}.json"
    LOG_F="${LOG_DIR}/rccl-test-${collective}-np${np}.n${n}_s${start}.${datetime}.log"
    DETAIL_LOG="${remote_details_dir}/benchmark_rccl_details.n${n}_s${start}.${datetime}.log"
    DETAIL_JSON="${remote_details_dir}/rccl-test-${collective}-np${np}.n${n}_s${start}.${datetime}.json"

    [[ -f "$LOG_F" ]] && cp "$LOG_F" "$DETAIL_LOG"
    [[ -f "$JSON_F" ]] && cp "$JSON_F" "$DETAIL_JSON"

    if [[ -f "$JSON_F" ]]; then
      BUS_BW=$(jq -r --argjson sz "$crit_size" '[.[] | select(.size==$sz) | .busBw] | max // empty' "$JSON_F" 2>/dev/null || true)
      if [[ -n "$BUS_BW" ]]; then
        BUS_BW_INT=${BUS_BW%%.*}
        if [[ "${BUS_BW_INT:-0}" -ge "$min_bw" ]]; then
          echo "$n $start PASS $BUS_BW" >> "$TMP"
          (( pass++ )) || true
        else
          echo "$n $start FAIL $BUS_BW" >> "$TMP"
          (( fail++ )) || true
        fi
      else
        echo "$n $start WARN -" >> "$TMP"
        (( warn_count++ )) || true
      fi
    else
      echo "$n $start WARN -" >> "$TMP"
      (( warn_count++ )) || true
    fi
    (( total++ )) || true
  done
done

# Generated timestamp: YYYYMMDD_HHMMSS -> YYYY-MM-DD HH:MM:SS
gen_ts="${datetime:0:4}-${datetime:4:2}-${datetime:6:2} ${datetime:9:2}:${datetime:11:2}:${datetime:13:2}"

{
  echo "===================================================================================================="
  echo "RCCL BENCHMARK REPORT"
  echo "Generated: ${gen_ts}"
  echo "Run ID: ${datetime}"
  echo "===================================================================================================="
  echo ""
  echo "SUMMARY STATISTICS:"
  echo "----------------------------------------"
  echo "Total tests:  $total"
  echo "  ✅ PASS:    $pass"
  echo "  ❌ FAIL:    $fail"
  echo "  ⚠️ WARN:    $warn_count"
  echo ""
  echo "(PASS = ${pass_criteria_label} busBW >= $min_bw GB/s)"
  echo ""
  echo "RESULTS MATRIX:"
  echo "----------------------------------------"
  printf "%-8s | %-16s | %-16s | Detail Log\n" "STATUS" "Scale (start)" "${pass_criteria_label} busBW"
  printf "%-8s-+-%-16s-+-%-16s-+----------\n" "--------" "----------------" "----------------"
} > "$SUMMARY_LOG"

while read -r n start status busbw; do
  if [[ "$status" == "PASS" ]]; then icon="✅ PASS"; elif [[ "$status" == "FAIL" ]]; then icon="❌ FAIL"; else icon="⚠️ WARN"; fi
  detail_path="${summary_details_path}/benchmark_rccl_details.n${n}_s${start}.${datetime}.log"
  printf "%-10s | %-18s | %-14s | %s\n" "$icon" "${n}_s${start}" "$busbw" "$detail_path" >> "$SUMMARY_LOG"
done < "$TMP"

{
  echo ""
  echo "DETAIL LOGS:"
  echo "----------------------------------------"
} >> "$SUMMARY_LOG"
while read -r n start status busbw; do
  if [[ "$status" == "PASS" ]]; then icon="✅"; elif [[ "$status" == "FAIL" ]]; then icon="❌"; else icon="⚠️"; fi
  echo "$icon n=$n s=$start (nodes ${start}-$(( start + n - 1 ))): ${summary_details_path}/benchmark_rccl_details.n${n}_s${start}.${datetime}.log" >> "$SUMMARY_LOG"
done < "$TMP"

rm -f "$TMP"

echo "Summary written to $SUMMARY_LOG"
cat "$SUMMARY_LOG"
