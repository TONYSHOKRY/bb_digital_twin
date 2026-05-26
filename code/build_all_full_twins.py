import json

json_path = "/home/ashokry/Bureau/ADdy/bb_digital_twin/data/trial3_task_snapshots.json"
output_path = "/home/ashokry/Bureau/ADdy/bb_digital_twin/data/trial3_all_full_24bb_twins.json"


MEASURED_NODE_MAP = {
    "FEED": 1,
    "BB3": 3,
    "BB6": 6,
    "BB9": 9,
    "BB12": 12,
    "BB15": 15,
    "BB18": 18,
    "BB21": 21,
    "BB24": 24,
}


def cluster_of(block_id: int) -> str:
    return "Cluster1" if 1 <= block_id <= 12 else "Cluster2"


def neighbors_of(block_id: int, total_blocks: int = 24):
    neighbors = []
    if block_id > 1:
        neighbors.append(f"BB{block_id - 1}")
    if block_id < total_blocks:
        neighbors.append(f"BB{block_id + 1}")
    return neighbors


def linear_interpolate(x, x1, y1, x2, y2):
    if x2 == x1:
        return y1
    return y1 + (y2 - y1) * ((x - x1) / (x2 - x1))


def build_base_24bb_twin(snapshot):
    twin = {
        "system_id": "BB_line_24_trial3",
        "topology": "line",
        "number_of_blocks": 24,
        "power_supply_block": "BB1",
        "phase_label": snapshot["phase_label"],
        "cluster1_command": snapshot["cluster1_command"],
        "cluster2_command": snapshot["cluster2_command"],
        "total_current_A": snapshot["total_current_A"],
        "feed_to_last_mean_drop_V": snapshot["feed_to_last_mean_drop_V"],
        "feed_to_last_min_drop_V": snapshot["feed_to_last_min_drop_V"],
        "health_status": snapshot["health_status"],
        "blocks": []
    }

    measured_nodes = snapshot["measured_nodes"]

    for block_id in range(1, 25):
        block_name = f"BB{block_id}"
        block_command = (
            snapshot["cluster1_command"] if block_id <= 12
            else snapshot["cluster2_command"]
        )

        block_entry = {
            "block_id": block_name,
            "position": block_id,
            "cluster": cluster_of(block_id),
            "neighbors": neighbors_of(block_id),
            "observed": False,
            "inferred": False,
            "command": block_command,
            "voltage_mean_V": None,
            "voltage_min_V": None,
            "voltage_max_V": None,
            "voltage_span_V": None,
            "state": "Active" if "steady" in snapshot["phase_label"] else "Unknown",
        }

        for measured_name, mapped_block_id in MEASURED_NODE_MAP.items():
            if block_id == mapped_block_id and measured_name in measured_nodes:
                block_entry["observed"] = True
                block_entry["voltage_mean_V"] = measured_nodes[measured_name]["mean"]
                block_entry["voltage_min_V"] = measured_nodes[measured_name]["min"]
                block_entry["voltage_max_V"] = measured_nodes[measured_name]["max"]
                block_entry["voltage_span_V"] = measured_nodes[measured_name]["span"]

        twin["blocks"].append(block_entry)

    return twin


def interpolate_unobserved_blocks(twin):
    measured_positions = [
        block["position"] for block in twin["blocks"] if block["observed"]
    ]

    for i in range(len(measured_positions) - 1):
        left_pos = measured_positions[i]
        right_pos = measured_positions[i + 1]

        left_block = twin["blocks"][left_pos - 1]
        right_block = twin["blocks"][right_pos - 1]

        for pos in range(left_pos + 1, right_pos):
            block = twin["blocks"][pos - 1]

            if not block["observed"]:
                block["inferred"] = True
                block["voltage_mean_V"] = linear_interpolate(
                    pos, left_pos, left_block["voltage_mean_V"],
                    right_pos, right_block["voltage_mean_V"]
                )
                block["voltage_min_V"] = linear_interpolate(
                    pos, left_pos, left_block["voltage_min_V"],
                    right_pos, right_block["voltage_min_V"]
                )
                block["voltage_max_V"] = linear_interpolate(
                    pos, left_pos, left_block["voltage_max_V"],
                    right_pos, right_block["voltage_max_V"]
                )
                block["voltage_span_V"] = block["voltage_max_V"] - block["voltage_min_V"]

    return twin


with open(json_path, "r", encoding="utf-8") as f:
    snapshots = json.load(f)

all_twins = []

for snapshot in snapshots:
    full_twin = build_base_24bb_twin(snapshot)
    full_twin = interpolate_unobserved_blocks(full_twin)
    all_twins.append(full_twin)

with open(output_path, "w", encoding="utf-8") as f:
    json.dump(all_twins, f, indent=2)

print("Saved all full inferred twins to:")
print(output_path)
print("Total twin states:", len(all_twins))
print("First phase:", all_twins[0]["phase_label"])
print("Last phase:", all_twins[-1]["phase_label"])