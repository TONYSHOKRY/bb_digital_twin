import csv
import json

json_path = "/home/ashokry/Bureau/ADdy/bb_digital_twin/data/trial3_task_snapshots.json"
csv_path = "/home/ashokry/Bureau/ADdy/bb_digital_twin/data/trial3_task_summary.csv"

with open(json_path, "r", encoding="utf-8") as f:
    snapshots = json.load(f)

rows = []

for snap in snapshots:
    measured = snap["measured_nodes"]

    last_key = "BB24" if "BB24" in measured else "BB22"

    row = {
        "phase_label": snap["phase_label"],
        "cluster1_command": snap["cluster1_command"],
        "cluster2_command": snap["cluster2_command"],
        "total_current_A": snap["total_current_A"],
        "health_status": snap["health_status"],
        "feed_to_last_mean_drop_V": snap["feed_to_last_mean_drop_V"],
        "feed_to_last_min_drop_V": snap["feed_to_last_min_drop_V"],

        "FEED_mean": measured["FEED"]["mean"],
        "FEED_min": measured["FEED"]["min"],

        "BB3_mean": measured["BB3"]["mean"],
        "BB3_min": measured["BB3"]["min"],

        "BB6_mean": measured["BB6"]["mean"],
        "BB6_min": measured["BB6"]["min"],

        "BB9_mean": measured["BB9"]["mean"],
        "BB9_min": measured["BB9"]["min"],

        "BB12_mean": measured["BB12"]["mean"],
        "BB12_min": measured["BB12"]["min"],

        "BB15_mean": measured["BB15"]["mean"],
        "BB15_min": measured["BB15"]["min"],

        "BB18_mean": measured["BB18"]["mean"],
        "BB18_min": measured["BB18"]["min"],

        "BB21_mean": measured["BB21"]["mean"],
        "BB21_min": measured["BB21"]["min"],

        f"{last_key}_mean": measured[last_key]["mean"],
        f"{last_key}_min": measured[last_key]["min"],
    }

    rows.append(row)

fieldnames = list(rows[0].keys())

with open(csv_path, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

print("Saved CSV summary to:")
print(csv_path)
print("Total rows:", len(rows))