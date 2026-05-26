import re


def parse_phase_intervals(filepath):
    """
    Parse a phase interval text file like:

    Idle0 steady: lines 23 → 11444
    Task0 steady: lines 11469 → 23444
    NoLED1 steady: lines 23469 → 24444
    ...

    Returns a list of dictionaries:
    [
        {
            "label": "Task0 steady",
            "start_line": 11469,
            "end_line": 23444
        },
        ...
    ]
    """

    intervals = []

    # Regex for lines like:
    # Task0 steady: lines 11469 → 23444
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