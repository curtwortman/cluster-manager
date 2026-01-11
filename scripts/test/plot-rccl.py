import os
import json
import matplotlib.pyplot as plt
from collections import defaultdict
import argparse

def main(json_dir, inplace=0):
    # Dictionary to hold data for each collective
    collective_data = defaultdict(list)

    # Read all JSON files
    for filename in os.listdir(json_dir):
        if filename.endswith(".json"):
            filepath = os.path.join(json_dir, filename)
            with open(filepath, 'r') as f:
                data = json.load(f)
                # If data is a list, process each item
                if isinstance(data, list):
                    for item in data:
                        collective = item.get("name", "unknown")
                        rank = item.get("rank", 0)
                        sizes = [entry["size"] for entry in item.get("bw", []) if entry.get("size", 0) >= inplace]
                        bandwidths = [entry["busBw"] for entry in item.get("bw", []) if entry.get("size", 0) >= inplace]
                        collective_data[collective].append((rank, sizes, bandwidths))
                # If data is a dictionary, process it directly
                elif isinstance(data, dict):
                    collective = data.get("name", "unknown")
                    rank = data.get("rank", 0)
                    sizes = [entry["size"] for entry in data.get("bw", []) if entry.get("size", 0) >= inplace]
                    bandwidths = [entry["busBw"] for entry in data.get("bw", []) if entry.get("size", 0) >= inplace]
                    collective_data[collective].append((rank, sizes, bandwidths))

    # Plot for each collective
    for collective, ranks_data in collective_data.items():
        plt.figure(figsize=(10, 6))
        for rank, sizes, bandwidths in ranks_data:
            plt.plot(sizes, bandwidths, label=f"Rank {rank}")
        plt.title(f"{collective} Bandwidth vs Message Size (busBw)")
        plt.xlabel("Message Size (bytes)")
        plt.ylabel("Bandwidth (GB/s)")
        plt.legend()
        plt.grid(True)
        plt.savefig(f"{collective}_bandwidth_plot.png")
        plt.close()

    print("Plots saved for each collective.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Plot RCCL benchmark results.")
    parser.add_argument("--json_dir", type=str, default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../results/rcclperf'), help="Directory containing JSON files.")
    parser.add_argument("--inplace", type=int, default=0, help="Minimum message size to include in plot (default 0).")
    args = parser.parse_args()
    main(args.json_dir, args.inplace)

