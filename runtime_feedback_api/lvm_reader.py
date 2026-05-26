"""
lvm_reader.py
Minimal reader for LabVIEW .lvm files.

Assumptions:
- The file starts with metadata/header lines.
- The numeric data section is tab- or whitespace-separated.
- The first numeric column is the timestamp; remaining columns are channels.
- A line is considered "data" if it has at least 2 tokens that all parse as floats.
- Channel indices are 1-based for the user (channel 1 = first voltage column),
  matching the LabVIEW convention. Index 0 is reserved for the timestamp.
"""

from __future__ import annotations

import os
import time
from typing import Iterator, List, Optional, Tuple


def _try_parse_row(line: str) -> Optional[List[float]]:
    """Return parsed floats if the whole line is numeric, else None."""
    line = line.strip()
    if not line:
        return None
    # LabVIEW .lvm typically uses tabs; fall back to any whitespace.
    tokens = line.split("\t") if "\t" in line else line.split()
    if len(tokens) < 2:
        return None
    try:
        # LabVIEW may use comma as decimal separator depending on locale.
        values = [float(t.replace(",", ".")) for t in tokens]
    except ValueError:
        return None
    return values


def parse_last_row(lvm_path: str) -> Optional[Tuple[float, List[float]]]:
    """
    Read the file and return the last valid numeric row.
    Returns (timestamp, [channel_values]) or None if no numeric row was found.
    """
    if not os.path.isfile(lvm_path):
        raise FileNotFoundError(f".lvm file not found: {lvm_path}")

    last_row: Optional[List[float]] = None
    with open(lvm_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            row = _try_parse_row(line)
            if row is not None:
                last_row = row

    if last_row is None:
        return None

    timestamp = last_row[0]
    channels = last_row[1:]
    return timestamp, channels


def select_channels(
    channels: List[float],
    selected_indices: List[int],
) -> List[Tuple[int, float]]:
    """
    Select channels by 1-based index.
    Returns a list of (channel_index, voltage_value) pairs.
    Indices outside the available range are skipped with a warning print.
    """
    result: List[Tuple[int, float]] = []
    for idx in selected_indices:
        # idx is 1-based and refers to the i-th voltage column (after timestamp).
        position = idx - 1
        if position < 0 or position >= len(channels):
            print(f"[lvm_reader] WARNING: channel {idx} out of range "
                  f"(only {len(channels)} channels available); skipping.")
            continue
        result.append((idx, channels[position]))
    return result


def iter_all_rows(
    lvm_path: str,
) -> Iterator[Tuple[float, List[float]]]:
    """
    Yield every (timestamp, channels) tuple from an offline .lvm file.
    Header/metadata lines are skipped exactly like parse_last_row.
    Does NOT block waiting for new data; stops at EOF.
    """
    if not os.path.isfile(lvm_path):
        raise FileNotFoundError(f".lvm file not found: {lvm_path}")
    with open(lvm_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            row = _try_parse_row(line)
            if row is not None:
                yield row[0], row[1:]


def tail_rows(
    lvm_path: str,
    sleep_seconds: float = 0.5,
) -> Iterator[Tuple[float, List[float]]]:
    """
    Generator that yields new (timestamp, channels) tuples as they appear.
    Starts from the current end of file and watches for appended lines.
    """
    if not os.path.isfile(lvm_path):
        raise FileNotFoundError(f".lvm file not found: {lvm_path}")

    with open(lvm_path, "r", encoding="utf-8", errors="replace") as f:
        # Jump to end so we only see new data.
        f.seek(0, os.SEEK_END)
        buffer = ""
        while True:
            chunk = f.read()
            if not chunk:
                time.sleep(sleep_seconds)
                continue
            buffer += chunk
            # Process complete lines only.
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                row = _try_parse_row(line)
                if row is not None:
                    yield row[0], row[1:]
