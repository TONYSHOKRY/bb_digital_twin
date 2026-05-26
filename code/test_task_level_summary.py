from parse_trial_lvm import parse_lvm_file
from parse_phase_intervals import parse_phase_intervals
from experiment_config import TRIAL_CONFIGS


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
            v_mean = sum(values) / len(values)
            v_min = min(values)
            v_max = max(values)
            v_span = v_max - v_min

            stats[col] = {
                "mean": v_mean,
                "min": v_min,
                "max": v_max,
                "span": v_span,
            }
        else:
            stats[col] = {
                "mean": None,
                "min": None,
                "max": None,
                "span": None,
            }

    return stats


# ---- SETTINGS ----
trial_name = "trial3"
lvm_path = "/home/ashokry/Documents/Blinky-blocks/Datasets/09-03-2026V_lvm/09_03_26/test_Trial3.lvm"
phase_path = "/home/ashokry/Documents/Blinky-blocks/Datasets/09-03-2026V_lvm/09_03_26/phase intervalsT3"

# ---- LOAD CONFIG ----
voltage_map = TRIAL_CONFIGS[trial_name]["voltage_map"]

# ---- LOAD FILES ----
columns, rows = parse_lvm_file(lvm_path)
intervals = parse_phase_intervals(phase_path)

voltage_columns = [c for c in columns if c.startswith("Voltage_")]
steady_intervals = [item for item in intervals if "steady" in item["label"]]

# ---- PROCESS ----
for interval in steady_intervals[:5]:
    selected_rows = filter_rows_by_interval(
        rows,
        interval["start_line"],
        interval["end_line"]
    )

    stats = compute_voltage_stats(selected_rows, voltage_columns)

    print("=" * 60)
    print(interval["label"])
    print("Rows selected:", len(selected_rows))

    if stats is None:
        print("No data")
        continue

    for voltage_col in voltage_columns:
        block_name = voltage_map.get(voltage_col, voltage_col)
        print(
            f"{block_name}: "
            f"mean={stats[voltage_col]['mean']:.6f}, "
            f"min={stats[voltage_col]['min']:.6f}, "
            f"max={stats[voltage_col]['max']:.6f}, "
            f"span={stats[voltage_col]['span']:.6f}"
        )