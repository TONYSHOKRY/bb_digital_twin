"""
main.py
CLI entry point for the runtime feedback channel API.

Modes:
  once         - read latest row from .lvm, encode packet, print dry-run command
  tail         - follow the .lvm file and emit packets as new rows arrive
  sampled-file - offline replay of a large .lvm file, every Nth row,
                 capped at max_packets, rate-limited
  encode-test  - encode hardcoded sample packets and verify checksums
  send-test    - send (or dry-run) a fixed test packet through apploader
"""

from __future__ import annotations

import argparse
import json
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import lvm_reader
import packet_encoder
import sender


# Validated empty smoke-test packet (channelCount = 0, sequence = 0).
# Hardware-confirmed to turn BB1 green on first send.
# Layout: AA 01 01 00 00 AC  (6 bytes, 12 hex chars).
FIXED_TEST_PACKET_HEX = "AA01010000AC"


def load_config(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _resolve_lvm_path(config: Dict[str, Any], config_path: str) -> str:
    """Resolve lvm_file_path relative to the config file location."""
    raw = config["lvm_file_path"]
    if os.path.isabs(raw):
        return raw
    base = os.path.dirname(os.path.abspath(config_path))
    return os.path.normpath(os.path.join(base, raw))


def _encode_from_channels(
    selected: List[Tuple[int, float]],
    sequence_number: int,
    config: Dict[str, Any],
) -> bytes:
    pkt_cfg = config.get("packet", {})
    return packet_encoder.encode_packet(
        channels=selected,
        sequence_number=sequence_number,
        start_byte=pkt_cfg.get("start_byte", 0xAA),
        message_type=pkt_cfg.get("message_type", 0x01),
        destination_id=pkt_cfg.get("destination_id", 0x01),
        voltage_scale=config.get("voltage_scale", 1000.0),
        voltage_clip_min_mv=config.get("voltage_clip_min_mv", 0),
        voltage_clip_max_mv=config.get("voltage_clip_max_mv", 0xFFFF),
    )


def _resolve_selected_measurements(
    row_voltages: List[float],
    config: Dict[str, Any],
) -> List[Tuple[int, float, int]]:
    """
    Apply the column_index -> bb_id mapping from config.

    Returns a list of (measured_bb_id, voltage_v, column_index) tuples,
    in the same order as `selected_measurements` in the config. Entries
    whose column_index is out of range in the current .lvm row are
    skipped with a warning. The PHYSICAL BB id (bb_id) is what goes into
    the packet — column_index is for diagnostics only.
    """
    spec = config.get("selected_measurements", [])
    if not spec:
        # Empty selection: legal — produces an empty smoke-test packet.
        return []

    out: List[Tuple[int, float, int]] = []
    for entry in spec:
        bb_id  = int(entry["bb_id"])
        col_ix = int(entry["column_index"])  # 1-based, refers to i-th voltage column
        position = col_ix - 1
        if position < 0 or position >= len(row_voltages):
            print(f"[main] WARNING: column_index {col_ix} (bb_id {bb_id}) "
                  f"out of range; only {len(row_voltages)} voltage column(s) "
                  f"available; skipping.")
            continue
        voltage_v = float(row_voltages[position])
        out.append((bb_id, voltage_v, col_ix))
    return out


def _print_measurement_lines(
    resolved: List[Tuple[int, float, int]],
    config: Dict[str, Any],
) -> None:
    scale = float(config.get("voltage_scale", 1000.0))
    for bb_id, voltage_v, col_ix in resolved:
        mv = int(round(voltage_v * scale))
        print(f"[main] LVM column {col_ix} -> BB {bb_id} -> "
              f"voltage {voltage_v:.4f} V -> {mv} mV")


def _print_packet_report(
    timestamp: float,
    resolved: List[Tuple[int, float, int]],
    packet: bytes,
    config: Dict[str, Any],
) -> None:
    hex_compact = packet_encoder.to_hex_string(packet, with_spaces=False)
    hex_spaced  = packet_encoder.to_hex_string(packet, with_spaces=True)
    print(f"[main] timestamp        = {timestamp}")
    _print_measurement_lines(resolved, config)
    print(f"[main] packet (hex)     = {hex_spaced}")
    print(f"[main] packet (compact) = {hex_compact}")
    print(f"[main] checksum ok      = {packet_encoder.verify_checksum(packet)}")
    print(f"[main] command          = {sender.build_command(hex_compact, config)}")


def _resolved_to_encoder_pairs(
    resolved: List[Tuple[int, float, int]],
) -> List[Tuple[int, float]]:
    """Strip the column_index — encoder only needs (bb_id, voltage_v)."""
    return [(bb_id, voltage_v) for bb_id, voltage_v, _ in resolved]


def mode_once(config: Dict[str, Any], config_path: str) -> int:
    lvm_path = _resolve_lvm_path(config, config_path)
    result = lvm_reader.parse_last_row(lvm_path)
    if result is None:
        print(f"[main] no numeric rows found in {lvm_path}")
        return 1

    timestamp, row_voltages = result
    resolved = _resolve_selected_measurements(row_voltages, config)
    if not resolved:
        print("[main] no valid measurements selected; aborting.")
        return 1

    seq_start = config.get("packet", {}).get("sequence_number_start", 0)
    packet = _encode_from_channels(_resolved_to_encoder_pairs(resolved),
                                   seq_start, config)
    _print_packet_report(timestamp, resolved, packet, config)
    return 0


def mode_tail(config: Dict[str, Any], config_path: str) -> int:
    lvm_path = _resolve_lvm_path(config, config_path)
    sleep_seconds = float(config.get("tail_sleep_seconds", 0.5))
    min_interval = float(config.get("min_send_interval_seconds", 0.5))
    sequence_number = config.get("packet", {}).get("sequence_number_start", 0)

    print(f"[main] tailing {lvm_path} (Ctrl-C to stop)")
    last_send_time = 0.0
    try:
        for timestamp, row_voltages in lvm_reader.tail_rows(lvm_path, sleep_seconds):
            resolved = _resolve_selected_measurements(row_voltages, config)
            if not resolved:
                continue

            now = time.monotonic()
            if now - last_send_time < min_interval:
                # Rate-limit: skip this row to honor min_send_interval_seconds.
                continue

            packet = _encode_from_channels(_resolved_to_encoder_pairs(resolved),
                                           sequence_number, config)
            _print_packet_report(timestamp, resolved, packet, config)

            hex_compact = packet_encoder.to_hex_string(packet, with_spaces=False)
            sender.send_packet(hex_compact, config)

            sequence_number = packet_encoder.next_sequence(sequence_number)
            last_send_time = now
    except KeyboardInterrupt:
        print("\n[main] stopped by user.")
    return 0


def mode_sampled_file(config: Dict[str, Any], config_path: str) -> int:
    """
    Offline sampled replay for large .lvm files. Phase-aware gating:

    Skip phase (precedence: start_time_seconds, then start_row):
      - start_time_seconds (float|null): skip rows with ts < this value.
      - start_row          (int):        skip rows with index < this.

    Selection gate (precedence: send_every_seconds_in_file, then row count):
      - send_every_seconds_in_file (float|null): accept a row when its
            .lvm timestamp is >= last_accepted_ts + this value.
      - send_every_n_rows         (int):        accept every Nth row.

    Caps:
      - max_packets                (int): stop after this many packets
                                          (0 = unlimited).
      - min_send_interval_seconds  (float): wall-clock minimum between
                                            real sends.

    Dry-run unless send_enabled=true.
    """
    lvm_path        = _resolve_lvm_path(config, config_path)
    start_row       = int(config.get("start_row", 0) or 0)
    start_time      = config.get("start_time_seconds")
    start_time      = float(start_time) if start_time is not None else None
    send_every_row  = max(1, int(config.get("send_every_n_rows", 1)))
    send_every_sec  = config.get("send_every_seconds_in_file")
    send_every_sec  = float(send_every_sec) if send_every_sec is not None else None
    max_packets     = int(config.get("max_packets", 0) or 0)
    min_interval    = float(config.get("min_send_interval_seconds", 0.0))
    sequence_number = config.get("packet", {}).get("sequence_number_start", 0)
    send_enabled    = bool(config.get("send_enabled", False))

    skip_desc = (f"start_time>={start_time}s" if start_time is not None
                 else (f"start_row>={start_row}" if start_row > 0 else "no-skip"))
    gate_desc = (f"every {send_every_sec}s of file-time"
                 if send_every_sec is not None
                 else f"every {send_every_row} rows")
    print(f"[sampled] file={lvm_path}")
    print(f"[sampled] skip={skip_desc}  gate={gate_desc}  "
          f"max_packets={max_packets or '∞'}  "
          f"min_interval={min_interval}s  send_enabled={send_enabled}")

    packets_emitted   = 0
    last_send_mono    = 0.0
    rows_seen         = 0
    last_accepted_ts: Optional[float] = None
    row_count_for_gate = 0  # only used when row-count gate is active

    for row_index, (timestamp, row_voltages) in enumerate(
            lvm_reader.iter_all_rows(lvm_path)):
        rows_seen = row_index + 1

        # ---- Skip phase ------------------------------------------------
        if start_time is not None:
            if timestamp < start_time:
                continue
        elif row_index < start_row:
            continue

        # ---- Selection gate -------------------------------------------
        if send_every_sec is not None:
            if (last_accepted_ts is not None
                    and (timestamp - last_accepted_ts) < send_every_sec):
                continue
        else:
            if (row_count_for_gate % send_every_row) != 0:
                row_count_for_gate += 1
                continue
            row_count_for_gate += 1

        resolved = _resolve_selected_measurements(row_voltages, config)
        if not resolved:
            continue

        # ---- Wall-clock rate limit ------------------------------------
        now = time.monotonic()
        wait = min_interval - (now - last_send_mono)
        if wait > 0:
            time.sleep(wait)

        packet = _encode_from_channels(_resolved_to_encoder_pairs(resolved),
                                       sequence_number, config)
        hex_compact = packet_encoder.to_hex_string(packet, with_spaces=False)

        print(f"[sampled] pkt={packets_emitted + 1} row={row_index} "
              f"ts={timestamp} seq={sequence_number}")
        _print_measurement_lines(resolved, config)
        print(f"[sampled] hex={hex_compact}")
        print(f"[sampled] cmd={sender.build_command(hex_compact, config)}")
        sender.send_packet(hex_compact, config)
        print(f"[sampled] -> {'SENT' if send_enabled else 'DRY-RUN'}")

        last_accepted_ts = timestamp
        sequence_number  = packet_encoder.next_sequence(sequence_number)
        packets_emitted += 1
        last_send_mono   = time.monotonic()

        if max_packets > 0 and packets_emitted >= max_packets:
            break

    print(f"[sampled] done. rows_scanned={rows_seen} packets={packets_emitted}")
    return 0


def mode_encode_test(config: Dict[str, Any]) -> int:
    """
    Verify the encoder against the hardware-validated test vectors.
    Each line below was confirmed on physical BB1 via
    `blinkyApploaderCLI -t -H <hex>`.
    """
    # (label, [(measured_bb_id, voltage_V), ...], sequence, expected_hex)
    # The 1-byte id is the PHYSICAL BB id, not a DAQ column index.
    vectors = [
        ("empty,                    seq=0", [], 0,  "AA01010000AC"),
        ("empty,                    seq=1", [], 1,  "AA01010100AD"),
        ("BB1=5000mV,               seq=1", [(1, 5.000)], 1, "AA010101010113884A"),
        ("BB1=4500mV,               seq=2", [(1, 4.500)], 2, "AA0101020101119455"),
        ("BB1=5079, BB5=4700, BB6=5030, seq=0",
            [(1, 5.079), (5, 4.700), (6, 5.030)], 0,
            "AA010100030113D705125C0613A6CC"),
    ]

    all_ok = True
    for label, channels, seq, expected_hex in vectors:
        packet = _encode_from_channels(channels, seq, config)
        actual_hex = packet_encoder.to_hex_string(packet, with_spaces=False)
        ok = (actual_hex == expected_hex) and packet_encoder.verify_checksum(packet)
        status = "OK " if ok else "FAIL"
        print(f"[encode-test] [{status}] {label}: {actual_hex}"
              + ("" if ok else f"  (expected {expected_hex})"))
        if not ok:
            all_ok = False

    # Also encode the original two-channel example for visual inspection.
    sample: List[Tuple[int, float]] = [(1, 5.079), (3, 5.030)]
    seq_example = config.get("packet", {}).get("sequence_number_start", 0)
    packet = _encode_from_channels(sample, seq_example, config)
    print(f"[encode-test] example {sample} seq={seq_example} -> "
          f"{packet_encoder.to_hex_string(packet, with_spaces=True)}")

    return 0 if all_ok else 1


def mode_send_test(config: Dict[str, Any]) -> int:
    print(f"[send-test] fixed packet = {FIXED_TEST_PACKET_HEX}")
    return sender.send_packet(FIXED_TEST_PACKET_HEX, config)


def main() -> int:
    parser = argparse.ArgumentParser(description="Runtime feedback channel API")
    parser.add_argument("--config", required=True, help="Path to config.json")
    parser.add_argument(
        "--mode",
        required=True,
        choices=["once", "tail", "sampled-file", "encode-test", "send-test"],
    )
    args = parser.parse_args()

    config = load_config(args.config)

    if args.mode == "once":
        return mode_once(config, args.config)
    if args.mode == "tail":
        return mode_tail(config, args.config)
    if args.mode == "sampled-file":
        return mode_sampled_file(config, args.config)
    if args.mode == "encode-test":
        return mode_encode_test(config)
    if args.mode == "send-test":
        return mode_send_test(config)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
