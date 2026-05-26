import json
from parse_trial_lvm import parse_lvm_file
from parse_phase_intervals import parse_phase_intervals
from experiment_config import TRIAL_CONFIGS

TASK_COMMANDS = {
    "Idle0 steady": {
        "cluster1_command": "CMD_No_LED",
        "cluster2_command": "CMD_No_LED",
        "total_current_A": 0.552
    },
    "Task0 steady": {
        "cluster1_command": "CMD_LED_RED_HIGH",
        "cluster2_command": "CMD_LED_RED_HIGH",
        "total_current_A": 1.512
    },
    "NoLED1 steady": {
        "cluster1_command": "CMD_No_LED",
        "cluster2_command": "CMD_No_LED",
        "total_current_A": 0.552
    },
    "Task1 steady": {
        "cluster1_command": "CMD_LED_BLUE_HIGH",
        "cluster2_command": "CMD_LED_BLUE_HIGH",
        "total_current_A": 1.536
    },
    "NoLED2 steady": {
        "cluster1_command": "CMD_No_LED",
        "cluster2_command": "CMD_No_LED",
        "total_current_A": 0.552
    },
    "Task2 steady": {
        "cluster1_command": "CMD_LED_PURPLE_HIGH",
        "cluster2_command": "CMD_LED_PURPLE_HIGH",
        "total_current_A": 2.184
    },
    "NoLED3 steady": {
        "cluster1_command": "CMD_No_LED",
        "cluster2_command": "CMD_No_LED",
        "total_current_A": 0.552
    },
    "Task3 steady": {
        "cluster1_command": "CMD_LED_WHITE_HIGH",
        "cluster2_command": "CMD_LED_RED_HIGH",
        "total_current_A": 2.796
    },
    "NoLED4 steady": {
        "cluster1_command": "CMD_No_LED",
        "cluster2_command": "CMD_No_LED",
        "total_current_A": 0.552
    },
    "Task4 steady": {
        "cluster1_command": "CMD_LED_RED_HIGH",
        "cluster2_command": "CMD_LED_WHITE_HIGH",
        "total_current_A": 2.796
    },
    "NoLED5 steady": {
        "cluster1_command": "CMD_No_LED",
        "cluster2_command": "CMD_No_LED",
        "total_current_A": 0.552
    },
    "Task5 steady": {
        "cluster1_command": "CMD_LED_BLUE_HIGH",
        "cluster2_command": "CMD_LED_WHITE_MED",
        "total_current_A": 2.160
    },
    "NoLED6 steady": {
        "cluster1_command": "CMD_No_LED",
        "cluster2_command": "CMD_No_LED",
        "total_current_A": 0.552
    },
    "Task6 steady": {
        "cluster1_command": "CMD_LED_WHITE_MED",
        "cluster2_command": "CMD_LED_RED_HIGH",
        "total_current_A": 2.148
    },
    "NoLED7 steady": {
        "cluster1_command": "CMD_No_LED",
        "cluster2_command": "CMD_No_LED",
        "total_current_A": 0.552
    },
    "Task7 steady": {
        "cluster1_command": "CMD_LED_WHITE_MED",
        "cluster2_command": "CMD_LED_BLUE_MED",
        "total_current_A": 1.920
    },
    "Final_NoLED steady": {
        "cluster1_command": "CMD_No_LED",
        "cluster2_command": "CMD_No_LED",
        "total_current_A": 0.552
    },
}


def filter_rows_by_interval(rows, start_line, end_line):
    return [
        row for row in rows
        if start_line <= row["original_line_number"] <= end_line
    ]


def compute_voltage_stats(rows, voltage_columns):
    if not rows:
        return None

    stats = {}

    for col in voltage_columns:
        values = [row[col] for row in rows if row[col] is not None]

        if values:
            stats[col] = {
                "mean": sum(values) / len(values),
                "min": min(values),
                "max": max(values),
                "span": max(values) - min(values),
            }
        else:
            stats[col] = {
                "mean": None,
                "min": None,
                "max": None,
                "span": None,
            }

    return stats


def build_task_snapshot(interval, stats, voltage_map):
    label = interval["label"]

    mapped_stats = {}
    for voltage_col, block_name in voltage_map.items():
        if voltage_col in stats:
            mapped_stats[block_name] = stats[voltage_col]

    feed_mean = mapped_stats["FEED"]["mean"]
    last_key = "BB24" if "BB24" in mapped_stats else "BB22"
    last_mean = mapped_stats[last_key]["mean"]
    drop_mean = feed_mean - last_mean

    feed_min = mapped_stats["FEED"]["min"]
    last_min = mapped_stats[last_key]["min"]
    drop_min = feed_min - last_min

    command_info = TASK_COMMANDS.get(label, {
        "cluster1_command": "UNKNOWN",
        "cluster2_command": "UNKNOWN",
        "total_current_A": None
    })

    if last_min < 4.35:
        health_status = "Warning"
    else:
        health_status = "Normal"

    return {
        "phase_label": label,
        "start_line": interval["start_line"],
        "end_line": interval["end_line"],
        "cluster1_command": command_info["cluster1_command"],
        "cluster2_command": command_info["cluster2_command"],
        "total_current_A": command_info["total_current_A"],
        "measured_nodes": mapped_stats,
        "feed_to_last_mean_drop_V": drop_mean,
        "feed_to_last_min_drop_V": drop_min,
        "health_status": health_status,
    }


trial_name = "trial3"
lvm_path = "/home/ashokry/Documents/Blinky-blocks/Datasets/09-03-2026V_lvm/09_03_26/test_Trial3.lvm"
phase_path = "/home/ashokry/Documents/Blinky-blocks/Datasets/09-03-2026V_lvm/09_03_26/phase intervalsT3"
output_path = "/home/ashokry/Bureau/ADdy/bb_digital_twin/data/trial3_task_snapshots.json"

voltage_map = TRIAL_CONFIGS[trial_name]["voltage_map"]

columns, rows = parse_lvm_file(lvm_path)
intervals = parse_phase_intervals(phase_path)

voltage_columns = [c for c in columns if c.startswith("Voltage_")]
steady_intervals = [item for item in intervals if "steady" in item["label"]]

snapshots = []

for interval in steady_intervals:
    selected_rows = filter_rows_by_interval(
        rows,
        interval["start_line"],
        interval["end_line"]
    )

    stats = compute_voltage_stats(selected_rows, voltage_columns)
    snapshot = build_task_snapshot(interval, stats, voltage_map)
    snapshots.append(snapshot)

with open(output_path, "w", encoding="utf-8") as f:
    json.dump(snapshots, f, indent=2)

print(f"Saved {len(snapshots)} snapshots to:")
print(output_path)