from twin_model import CommandEvent, BlinkyBlockTwin, SystemTwin


# Create 4 BB twins
bb1 = BlinkyBlockTwin(block_id="BB1", position=1, neighbors=["BB2"])
bb2 = BlinkyBlockTwin(block_id="BB2", position=2, neighbors=["BB1", "BB3"])
bb3 = BlinkyBlockTwin(block_id="BB3", position=3, neighbors=["BB2", "BB4"])
bb4 = BlinkyBlockTwin(block_id="BB4", position=4, neighbors=["BB3"])

# Create system twin
system = SystemTwin(
    system_id="BB_line_4",
    topology="line",
    number_of_blocks=4,
    power_supply_block="BB1",
    blocks=[bb1, bb2, bb3, bb4]
)

# Create command event
command = CommandEvent(
    timestamp=0.0,
    command_name="LED_RGB_100_0_0",
    target_blocks=["BB1", "BB2", "BB3", "BB4"],
    current_estimated_per_block_A=0.062
)

# Apply command
system.apply_command(command)

# Simulated measured voltages
voltages = {
    "BB1": 3.25,
    "BB2": 3.22,
    "BB3": 3.19,
    "BB4": 3.15,
}

timestamp = 1.0

for block in system.blocks:
    block.update_voltage(voltages[block.block_id], timestamp)

system.update_total_power()

# Print results
print("System status:", system.global_status)
print("Global command:", system.global_command)
print("Total current estimated (A):", system.total_current_estimated_A)
print("Total power estimated (W):", round(system.total_power_estimated_W, 4))
print()

for block in system.blocks:
    print(block.block_id)
    print("  State:", block.state)
    print("  Voltage (V):", block.voltage_measured_V)
    print("  Current estimated (A):", block.current_estimated_A)
    print("  Power estimated (W):", round(block.power_estimated_W, 4))
    print()