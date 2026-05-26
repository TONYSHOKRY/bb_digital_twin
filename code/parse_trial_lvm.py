def parse_lvm_file(filepath):
    """
    Parse a LabVIEW .lvm file and keep:
    - original file line number
    - sample_index
    - numeric voltage values
    """

    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()

    lines = [line.rstrip("\n") for line in lines]

    # Find the last header end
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