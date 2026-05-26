"""
packet_encoder.py
Encodes a list of (measured_bb_id, voltage_in_volts) into a runtime
feedback packet.

IMPORTANT: each per-entry id byte is the PHYSICAL BB id (1..N), not a
DAQ/.lvm column index. The DAQ/column -> BB id mapping is done by the
caller (see selected_measurements in config.json); this encoder only
sees the resolved BB id.

Packet layout:
  Byte 0     : start byte (default 0xAA)
  Byte 1     : message type (e.g. 0x01 = voltage feedback)
  Byte 2     : destination id (e.g. 0x01 = BB1, the entry block)
  Byte 3     : sequence number (0..255)
  Byte 4     : N = number of measured (BB id, voltage) entries
  For each entry:
    1 byte   : measured BB id  (physical, e.g. 1, 5, 6, ...)
    2 bytes  : voltage in millivolts, unsigned big-endian
  Last byte  : checksum = sum(all previous bytes) mod 256

Hardware-validated examples (confirmed against the physical 6-BB
ensemble via blinkyApploaderCLI -t -H <hex> -q):

  Empty packet, sequence 0          ->  "AA01010000AC"
  Empty packet, sequence 1          ->  "AA01010100AD"
  BB1 = 5000 mV,            seq 1   ->  "AA010101010113884A"
  BB1 = 4500 mV,            seq 2   ->  "AA0101020101119455"

Three-measurement example (BB1, BB5, BB6 — note the BB ids are NOT
consecutive DAQ columns; Python resolves the column->BB mapping
before encoding):

  BB1 = 5079 mV, BB5 = 4700 mV, BB6 = 5030 mV, seq 0
    bytes:   AA 01 01 00 03  01 13 D7  05 12 5C  06 13 A6  <checksum>
"""

from __future__ import annotations

from typing import Iterable, List, Tuple


def _clip(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value))


def encode_packet(
    channels: Iterable[Tuple[int, float]],
    sequence_number: int,
    start_byte: int = 0xAA,
    message_type: int = 0x01,
    destination_id: int = 0x01,
    voltage_scale: float = 1000.0,
    voltage_clip_min_mv: int = 0,
    voltage_clip_max_mv: int = 0xFFFF,
) -> bytes:
    """
    Build a packet from (measured_bb_id, voltage_in_volts) pairs.

    The `channels` iterable is kept for source compatibility, but each
    element is interpreted as (measured_bb_id, voltage_v), where
    measured_bb_id is the PHYSICAL BB id (1..N), not a DAQ column.
    voltage_scale converts volts to the integer unit sent on the wire
    (1000 = millivolts).
    """
    measurement_list: List[Tuple[int, float]] = list(channels)
    n = len(measurement_list)
    if n > 0xFF:
        raise ValueError(f"Too many measurements: {n} (max 255).")

    payload = bytearray()
    payload.append(start_byte & 0xFF)
    payload.append(message_type & 0xFF)
    payload.append(destination_id & 0xFF)
    payload.append(sequence_number & 0xFF)
    payload.append(n & 0xFF)

    for measured_bb_id, voltage_v in measurement_list:
        if measured_bb_id < 0 or measured_bb_id > 0xFF:
            raise ValueError(
                f"measured_bb_id {measured_bb_id} out of byte range."
            )
        mv = int(round(voltage_v * voltage_scale))
        mv = _clip(mv, voltage_clip_min_mv, voltage_clip_max_mv)
        payload.append(measured_bb_id & 0xFF)
        payload.append((mv >> 8) & 0xFF)
        payload.append(mv & 0xFF)

    checksum = sum(payload) & 0xFF
    payload.append(checksum)
    return bytes(payload)


def to_hex_string(packet: bytes, with_spaces: bool = False) -> str:
    """Return the packet as a hex string."""
    hex_pairs = [f"{b:02X}" for b in packet]
    return " ".join(hex_pairs) if with_spaces else "".join(hex_pairs)


def verify_checksum(packet: bytes) -> bool:
    """Return True if the last byte equals sum(previous bytes) mod 256."""
    if len(packet) < 2:
        return False
    expected = sum(packet[:-1]) & 0xFF
    return expected == packet[-1]


def next_sequence(current: int) -> int:
    """Increment sequence number modulo 256."""
    return (current + 1) & 0xFF
