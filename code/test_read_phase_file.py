filepath = "/home/ashokry/Documents/Blinky-blocks/Datasets/09-03-2026V_lvm/09_03_26/phase intervalsT3"

with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
    for i, line in enumerate(f):
        print(repr(line))
        if i >= 30:
            break