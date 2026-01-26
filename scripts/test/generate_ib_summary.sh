#!/bin/bash
local_results_dir=$1
playname=$2
datetime=$3
search_pattern=${4:-$datetime}

OUTPUT_FILE="${local_results_dir}/summary.${datetime}.txt"

echo "=== InfiniBand Benchmark Results Summary ===" > "$OUTPUT_FILE"
echo "Timestamp: ${datetime}" >> "$OUTPUT_FILE"
echo "" >> "$OUTPUT_FILE"
echo "-----------------------------------------------------------------------------------------------------------------" >> "$OUTPUT_FILE"
printf "%-20s | %-20s | %-13s | %-10s | %-12s | %s\n" "SOURCE" "DESTINATION" "TEST RESULT" "TYPE" "METRIC" "VALUE" >> "$OUTPUT_FILE"
echo "-----------------------------------------------------------------------------------------------------------------" >> "$OUTPUT_FILE"

# Process Bandwidth Results
FIND_PATTERN="${playname}-bw-*.${search_pattern}.json"
[[ "$search_pattern" == "*" ]] && FIND_PATTERN="${playname}-bw-*.json"

find "${local_results_dir}" -name "$FIND_PATTERN" | sort | while read -r file; do
  if [ -f "$file" ]; then
    # We only process client files to avoid duplicates (client initiates connection)
    if [[ "$file" == *"-client-"* ]]; then
        # Parse Filename
        basename=$(basename "$file")
        # Format: playname-bw-client-SOURCE-peer-DEST.TIMESTAMP.json
        # Prefix to remove: ${playname}-bw-client-
        temp="${basename#"${playname}-bw-client-"}"

        # SOURCE is everything before -peer-
        source_host="${temp%%-peer-*}"

        # Remainder: DEST.TIMESTAMP.json
        # Remove -peer- from start
        temp2="${temp#*-peer-}"

        # DEST is everything before the last known suffix pattern
        # The suffix is .TIMESTAMP.json.
        # We strip .json then strip the extension (timestamp)

        temp3="${temp2%.json}" # Remove .json
        dest_host="${temp3%.*}" # Remove .TIMESTAMP

        # Extract Value
        BW=$(jq -r '.results.BW_average' "$file" 2>/dev/null)

        if [[ -n "$BW" && "$BW" != "null" ]]; then
             printf "%-20s | %-20s | %-13s | %-10s | %-12s | %s Gb/sec\n" "$source_host" "$dest_host" "✅ PASS" "Bandwidth" "BW_average" "$BW" >> "$OUTPUT_FILE"
        else
             printf "%-20s | %-20s | %-13s | %-10s | %-12s | %s\n" "$source_host" "$dest_host" "❌ FAIL" "Bandwidth" "BW_average" "Error/Missing" >> "$OUTPUT_FILE"
        fi
    fi
  fi
done

# Process Latency Results
FIND_PATTERN_LAT="${playname}-lat-*.${search_pattern}.json"
[[ "$search_pattern" == "*" ]] && FIND_PATTERN_LAT="${playname}-lat-*.json"

find "${local_results_dir}" -name "$FIND_PATTERN_LAT" | sort | while read -r file; do
  if [ -f "$file" ]; then
     if [[ "$file" == *"-client-"* ]]; then
        # Parse Filename
        basename=$(basename "$file")
        # Format: playname-lat-client-SOURCE-peer-DEST.TIMESTAMP.json
        temp="${basename#"${playname}-lat-client-"}"

        source_host="${temp%%-peer-*}"
        temp2="${temp#*-peer-}"

        temp3="${temp2%.json}"
        dest_host="${temp3%.*}"

        LAT=$(jq -r '.results.t_avg' "$file" 2>/dev/null)

        if [[ -n "$LAT" && "$LAT" != "null" ]]; then
           printf "%-20s | %-20s | %-13s | %-10s | %-12s | %s usec\n" "$source_host" "$dest_host" "✅ PASS" "Latency" "t_avg" "$LAT" >> "$OUTPUT_FILE"
        else
           printf "%-20s | %-20s | %-13s | %-10s | %-12s | %s\n" "$source_host" "$dest_host" "❌ FAIL" "Latency" "t_avg" "Error/Missing" >> "$OUTPUT_FILE"
        fi
     fi
  fi
done

echo "-----------------------------------------------------------------------------------------------------------------" >> "$OUTPUT_FILE"
# Print the content to stdout so the caller can see it
cat "$OUTPUT_FILE"
