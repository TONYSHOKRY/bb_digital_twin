import json
import re


def load_scenario_config(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_lvm_file(filepath):
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()

    lines = [line.rstrip("\n") for line in lines]

    end_indices = [i for i, line in enumerate(lines) if "***End_of_Header***" in line]
    if not end_indices:
        raise ValueError("No ***End_of_Header*** found in file.")

    data_start_idx = end_indices[-1] + 1

    while data_start_idx < len(lines) and not lines[data_start_idx].strip():
        data_start_idx += 1

    if data_start_idx >= len(lines):
        raise ValueError("No column header line found after header.")

    columns = [col.strip() for col in lines[data_start_idx].split("\t")]
    row_start_idx = data_start_idx + 1

    data_rows = []
    sample_index = 0

    for i in range(row_start_idx, len(lines)):
        line = lines[i]

        if not line.strip():
            continue

        parts = line.split("\t")

        if len(parts) < len(columns):
            parts += [""] * (len(columns) - len(parts))

        row_dict = {}
        valid_row = True

        for col, value in zip(columns, parts):
            value = value.strip()

            if col.lower() == "comment":
                row_dict[col] = value
                continue

            if col == "X_Value":
                if value == "":
                    row_dict[col] = None
                else:
                    value = value.replace(",", ".")
                    try:
                        row_dict[col] = float(value)
                    except ValueError:
                        valid_row = False
                        break
                continue

            value = value.replace(",", ".")
            try:
                row_dict[col] = float(value)
            except ValueError:
                valid_row = False
                break

        if valid_row:
            row_dict["sample_index"] = sample_index
            row_dict["original_line_number"] = i + 1
            data_rows.append(row_dict)
            sample_index += 1

    return columns, data_rows


def parse_phase_intervals(filepath):
    intervals = []
    pattern = re.compile(r"^(.*?):\s*lines\s+(\d+)\s*→\s*(\d+)\s*$")

    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line:
                continue

            match = pattern.match(line)
            if match:
                label = match.group(1).strip()
                start_line = int(match.group(2))
                end_line = int(match.group(3))

                intervals.append({
                    "label": label,
                    "start_line": start_line,
                    "end_line": end_line
                })

    return intervals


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
                "span": max(values) - min(values)
            }
        else:
            stats[col] = {
                "mean": None,
                "min": None,
                "max": None,
                "span": None
            }

    return stats


def map_voltage_stats_to_blocks(stats, measured_nodes_map):
    mapped = {}

    for voltage_col, block_name in measured_nodes_map.items():
        if voltage_col in stats:
            mapped[block_name] = stats[voltage_col]

    return mapped


scenario_path = "/home/ashokry/Bureau/ADdy/bb_digital_twin/data/scenario_config_trial3.json"

scenario = load_scenario_config(scenario_path)

print("Scenario loaded successfully.")
print("System ID:", scenario["system_id"])
print("Topology:", scenario["topology"])
print("Number of blocks:", scenario["number_of_blocks"])
print()

lvm_path = scenario["data_sources"]["lvm_file"]
phase_path = scenario["data_sources"]["phase_file"]
measured_nodes_map = scenario["measured_nodes"]

columns, rows = parse_lvm_file(lvm_path)
intervals = parse_phase_intervals(phase_path)

voltage_columns = [c for c in columns if c.startswith("Voltage_")]
steady_intervals = [item for item in intervals if "steady" in item["label"]]

print("LVM parsed successfully.")
print("Total parsed rows:", len(rows))
print("Total steady intervals:", len(steady_intervals))
print()

for interval in steady_intervals[:5]:
    selected_rows = filter_rows_by_interval(
        rows,
        interval["start_line"],
        interval["end_line"]
    )

    stats = compute_voltage_stats(selected_rows, voltage_columns)
    mapped_stats = map_voltage_stats_to_blocks(stats, measured_nodes_map)

    print("=" * 60)
    print("Phase:", interval["label"])
    print("Rows selected:", len(selected_rows))

    for block_name, values in mapped_stats.items():
        print(
            f"{block_name}: "
            f"mean={values['mean']:.6f}, "
            f"min={values['min']:.6f}, "
            f"max={values['max']:.6f}, "
            f"span={values['span']:.6f}"
        )