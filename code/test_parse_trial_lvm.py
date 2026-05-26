from parse_trial_lvm import parse_lvm_file

filepath = "/home/ashokry/Documents/Blinky-blocks/Datasets/09-03-2026V_lvm/09_03_26/test_Trial3.lvm"

columns, rows = parse_lvm_file(filepath)

print("Columns:")
for c in columns:
    print(" ", c)

print("\nTotal parsed rows:", len(rows))

if len(rows) > 0:
    print("\nFirst row:")
    print(rows[0])

if len(rows) > 1:
    print("\nSecond row:")
    print(rows[1])