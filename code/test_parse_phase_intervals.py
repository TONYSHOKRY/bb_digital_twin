from parse_phase_intervals import parse_phase_intervals

filepath = "/home/ashokry/Documents/Blinky-blocks/Datasets/09-03-2026V_lvm/09_03_26/phase intervalsT3"

intervals = parse_phase_intervals(filepath)

print("Total intervals parsed:", len(intervals))

for item in intervals[:10]:
    print(item)