#!/bin/bash
# Generate benchmark_ib summary with SUMMARY STATISTICS, results matrix, and detail log links (like benchmark_rccl).
# Usage: generate_ib_summary.sh <local_results_dir> <playname> <datetime>

local_results_dir="${1:?}"
playname="${2:-benchmark_ib}"
datetime="${3:?}"
search_pattern="${4:-$datetime}"

SUMMARY_LOG="${local_results_dir}/benchmark_ib_summary.${datetime}.log"
TMP_BW="/tmp/ib_summary_bw.$$"
TMP_LAT="/tmp/ib_summary_lat.$$"
: > "$TMP_BW"
: > "$TMP_LAT"

total=0
pass=0
fail=0

# Process Bandwidth Results (client JSONs only)
FIND_PATTERN="${playname}-bw-*.${search_pattern}.json"
[[ "$search_pattern" == "*" ]] && FIND_PATTERN="${playname}-bw-*.json"
while IFS= read -r file; do
  [[ -f "$file" ]] || continue
  [[ "$file" == *"-client-"* ]] || continue
  basename=$(basename "$file")
  temp="${basename#"${playname}-bw-client-"}"
  source_host="${temp%%-peer-*}"
  temp2="${temp#*-peer-}"
  temp3="${temp2%.json}"
  dest_host="${temp3%.*}"
  [[ "$dest_host" == *-nic* ]] && dest_host="${dest_host%-nic*}"
  # Use datetime from this file's name when aggregating (search_pattern=*) so log links are correct
  file_dt="${basename%.json}"
  file_dt="${file_dt##*.}"
  [[ -z "$file_dt" || "$file_dt" == "$basename" ]] && file_dt="$datetime"
  if [[ "$basename" == *-nic*.json ]]; then
    nic_part="${basename#*-nic}"
    nic_idx="${nic_part%%.*}"
    log_path="${file%/*}/${playname}-bw-${source_host}-nic${nic_idx}.${file_dt}.log"
  else
    log_path="${file%/*}/${playname}-bw-${source_host}.${file_dt}.log"
  fi
  BW=$(jq -r '.results.BW_average' "$file" 2>/dev/null)
  if [[ -n "$BW" && "$BW" != "null" ]]; then
    echo "PASS|$source_host|$dest_host|Bandwidth|BW_average|$BW Gb/sec|$log_path|$file_dt" >> "$TMP_BW"
    (( pass++ )) || true
  else
    echo "FAIL|$source_host|$dest_host|Bandwidth|BW_average|Error/Missing|$log_path|$file_dt" >> "$TMP_BW"
    (( fail++ )) || true
  fi
  (( total++ )) || true
done < <(find "${local_results_dir}" -name "$FIND_PATTERN" 2>/dev/null | sort)

# Process Latency Results (client JSONs only)
FIND_PATTERN_LAT="${playname}-lat-*.${search_pattern}.json"
[[ "$search_pattern" == "*" ]] && FIND_PATTERN_LAT="${playname}-lat-*.json"
while IFS= read -r file; do
  [[ -f "$file" ]] || continue
  [[ "$file" == *"-client-"* ]] || continue
  basename=$(basename "$file")
  temp="${basename#"${playname}-lat-client-"}"
  source_host="${temp%%-peer-*}"
  temp2="${temp#*-peer-}"
  temp3="${temp2%.json}"
  dest_host="${temp3%.*}"
  [[ "$dest_host" == *-nic* ]] && dest_host="${dest_host%-nic*}"
  file_dt="${basename%.json}"
  file_dt="${file_dt##*.}"
  [[ -z "$file_dt" || "$file_dt" == "$basename" ]] && file_dt="$datetime"
  if [[ "$basename" == *-nic*.json ]]; then
    nic_part="${basename#*-nic}"
    nic_idx="${nic_part%%.*}"
    log_path="${file%/*}/${playname}-lat-${source_host}-nic${nic_idx}.${file_dt}.log"
  else
    log_path="${file%/*}/${playname}-lat-${source_host}.${file_dt}.log"
  fi
  LAT=$(jq -r '.results.t_avg' "$file" 2>/dev/null)
  if [[ -n "$LAT" && "$LAT" != "null" ]]; then
    echo "PASS|$source_host|$dest_host|Latency|t_avg|$LAT usec|$log_path|$file_dt" >> "$TMP_LAT"
    (( pass++ )) || true
  else
    echo "FAIL|$source_host|$dest_host|Latency|t_avg|Error/Missing|$log_path|$file_dt" >> "$TMP_LAT"
    (( fail++ )) || true
  fi
  (( total++ )) || true
done < <(find "${local_results_dir}" -name "$FIND_PATTERN_LAT" 2>/dev/null | sort)

# Write summary: header and SUMMARY STATISTICS at top
{
  echo "========== InfiniBand Benchmark Summary (${datetime}) =========="
  echo ""
  echo "---------- SUMMARY STATISTICS ----------"
  echo "  Total tests:  $total"
  echo "  ✅ Pass:      $pass"
  echo "  ❌ Fail:      $fail"
  echo "  ⚠️  Warn/Skip: 0"
  echo ""
  echo "---------- RESULTS MATRIX ----------"
  printf "  %-18s | %-18s | %-20s | %-10s | %-10s | %-12s | %s\n" "SOURCE" "DESTINATION" "DATETIME" "Status" "TYPE" "METRIC" "VALUE"
  printf "  %-18s-+-%-18s-+-%-20s-+-%-10s-+-%-10s-+-%-12s-+------------\n" "------------------" "------------------" "--------------------" "----------" "----------" "------------" "------------"
} > "$SUMMARY_LOG"

# Append matrix rows (bw then lat); optional 8th field is file_dt (datetime)
while IFS='|' read -r status source_host dest_host typ metric value log_path file_dt; do
  [[ -z "$status" ]] && continue
  [[ -z "$file_dt" ]] && file_dt="$datetime"
  if [[ "$status" == "PASS" ]]; then icon="✅ PASS"; else icon="❌ FAIL"; fi
  printf "  %-18s | %-18s | %-20s | %-10s | %-10s | %-12s | %s\n" "$source_host" "$dest_host" "$file_dt" "$icon" "$typ" "$metric" "$value" >> "$SUMMARY_LOG"
done < <(cat "$TMP_BW" "$TMP_LAT" 2>/dev/null)

{
  echo ""
  echo "---------- DETAIL LOGS (for deeper dive) ----------"
} >> "$SUMMARY_LOG"
while IFS='|' read -r status source_host dest_host typ _ value log_path file_dt; do
  [[ -z "$status" ]] && continue
  if [[ "$status" == "PASS" ]]; then icon="✅"; else icon="❌"; fi
  echo "  $icon $source_host -> $dest_host ($typ): $log_path" >> "$SUMMARY_LOG"
done < <(cat "$TMP_BW" "$TMP_LAT" 2>/dev/null)

rm -f "$TMP_BW" "$TMP_LAT"

echo "Summary written to $SUMMARY_LOG"
cat "$SUMMARY_LOG"
