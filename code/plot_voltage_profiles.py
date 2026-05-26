import json
import matplotlib.pyplot as plt

json_path = "/home/ashokry/Bureau/ADdy/bb_digital_twin/data/trial3_task_snapshots.json"

with open(json_path, "r", encoding="utf-8") as f:
    snapshots = json.load(f)

selected_phases = [
    "Idle0 steady",
    "Task0 steady",
    "Task1 steady",
    "Task2 steady",
]

node_order = ["FEED", "BB3", "BB6", "BB9", "BB12", "BB15", "BB18", "BB21", "BB24"]

phase_to_snapshot = {snap["phase_label"]: snap for snap in snapshots}

for phase in selected_phases:
    if phase not in phase_to_snapshot:
        continue

    snap = phase_to_snapshot[phase]
    y_values = [snap["measured_nodes"][node]["mean"] for node in node_order]

    plt.plot(node_order, y_values, marker="o", label=phase)

plt.xlabel("Measured nodes")
plt.ylabel("Mean voltage (V)")
plt.title("Voltage profile along the BB line for selected steady phases")
plt.legend()
plt.xticks(rotation=45)
plt.tight_layout()

output_path = "/home/ashokry/Bureau/ADdy/bb_digital_twin/figures/trial3_voltage_profiles.png"
plt.savefig(output_path, dpi=300)
plt.show()

print("Saved figure to:")
print(output_path)