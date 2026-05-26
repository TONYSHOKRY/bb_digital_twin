from parse_trial_lvm import parse_lvm_file
from parse_phase_intervals import parse_phase_intervals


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


# ---- FILEPATHS ----
lvm_path = "/home/ashokry/Documents/Blinky-blocks/Datasets/09-03-2026V_lvm/09_03_26/test_Trial3.lvm"
phase_path = "/home/ashokry/Documents/Blinky-blocks/Datasets/09-03-2026V_lvm/09_03_26/phase intervalsT3"

# ---- LOAD DATA ----
columns, rows = parse_lvm_file(lvm_path)
intervals = parse_phase_intervals(phase_path)

# Voltage columns only
voltage_columns = [c for c in columns if c.startswith("Voltage_")]

# Keep only steady phases
steady_intervals = [item for item in intervals if "steady" in item["label"]]

print("Total steady intervals:", len(steady_intervals))
print()

for interval in steady_intervals[:5]:   # test first 5
    selected_rows = filter_rows_by_interval(
        rows,
        interval["start_line"],
        interval["end_line"]
    )

    stats = compute_voltage_stats(selected_rows, voltage_columns)

    print(interval["label"])
    print("  start_line:", interval["start_line"])
    print("  end_line:", interval["end_line"])
    print("  selected_rows:", len(selected_rows))

    if stats is not None:
        for col in voltage_columns:
            print(
                f"  {col}: "
                f"mean={stats[col]['mean']:.6f}, "
                f"min={stats[col]['min']:.6f}, "
                f"max={stats[col]['max']:.6f}, "
                f"span={stats[col]['span']:.6f}"
            )
    else:
        print("  No rows found")

    print()