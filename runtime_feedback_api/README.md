# Runtime Feedback Channel — Milestone 1

This is the first interface/API layer that connects the LabVIEW measurement
pipeline of the Blinky Blocks (BB) system to a runtime actuation command sent
to BB1 (the entry / super-leader block).

The pipeline is:

```
BB physical system
   -> selected voltage/current measurements
   -> DAQ
   -> LabVIEW   --(.lvm stream)-->   Python interface/API (this project)
                                       -> parse timestamp + selected channels
                                       -> encode hex packet
                                       -> Bash + blinkyApploaderCLI -t -H <HEX_PACKET>
                                       -> BB1 (entry / super-leader)
                                       -> later: forward to leaders/clusters
```

The goal of this milestone is to **prove we can produce valid hex packets
from real .lvm voltage data and (optionally) hand them to apploader**. No
adaptation algorithm, no ACK, no GUI, no database.

## What is implemented

- `lvm_reader.py` — minimal LabVIEW `.lvm` parser
  - skips header/metadata lines,
  - returns `(timestamp, [channel_values])`,
  - supports both a one-shot "read last row" mode and a tail/follow mode.
- `packet_encoder.py` — explicit binary packet format with checksum.
- `sender.py` — safe `blinkyApploaderCLI -t -H ...` wrapper (dry-run by default).
- `main.py` — CLI with four modes: `once`, `tail`, `encode-test`, `send-test`.
- `config.json` — all tunable knobs in one place.
- Sequence numbers increment mod 256 so BB1 can later distinguish new packets
  from repeats.
- Rate limiting in `tail` mode via `min_send_interval_seconds`.

## What is NOT implemented yet

- No ACK from BB1 (`ACK(seq)`) and no handshake/retry logic.
- No leader forwarding on the BB side (lives in the BB application, not here).
- No full adaptation algorithm (the brain of the digital twin).
- No sound/pitch adaptation.
- No automatic control loop yet.
- No current measurements (only voltages are encoded in this first packet
  format).
- No GUI, no database, no cloud, no ML component.

## Packet format

```
Byte 0      : start byte         = 0xAA
Byte 1      : message type       = 0x01  (voltage feedback)
Byte 2      : destination id     = 0x01  (BB1)
Byte 3      : sequence number    = 0..255
Byte 4      : N                  = number of measured (BB id, voltage) entries
For each entry:
  1 byte    : measured BB id     (PHYSICAL BB id, NOT a DAQ/.lvm column)
  2 bytes   : voltage in mV, unsigned big-endian
Last byte   : checksum           = sum(all previous bytes) mod 256
```

Example — channel 1 = 5.079 V, channel 3 = 5.030 V, sequence = 0:

```
AA 01 01 00 02   01 13 D7   03 13 A6   <CHECKSUM>
```

`5079` decimal = `0x13D7`, `5030` decimal = `0x13A6`.

## Offline sampled replay for large .lvm files

`sampled-file` mode is for `.lvm` files with tens of thousands of rows:
we don't want to send every row. Three knobs in `config.json` shape it:

- `send_every_n_rows` — take only every Nth row (e.g. 500).
- `max_packets` — stop after this many packets (0 = unlimited, still
  rate-limited).
- `min_send_interval_seconds` — minimum wait between **real** sends
  (the dry-run also honours it so the cadence in logs is realistic).

`send_enabled=false` (default) prints `hex` + `cmd` per packet, marks
each line `DRY-RUN`, and never spawns `blinkyApploaderCLI`. Flip to
`true` to execute the command for each emitted packet.

Run with:

```
python3 main.py --config config.json --mode sampled-file
```

`once`, `tail`, `encode-test`, `send-test` keep working unchanged.

## Leader acknowledgment

When a leader processes a new valid voltage packet, the firmware
briefly overrides its LED (non-blocking timestamp overlay; no
`sleep_msec` in any callback):

- **Green** — packet processed by leader; no adaptation triggered.
- **Orange** — packet processed by leader; cluster adaptation/divisor
  triggered (at least one measured BB in this leader's cluster is
  below `DT_VOLTAGE_LOW_THRESHOLD_MV`, default 4800 mV).

Orange wins over green when both are active. On the 6-BB / 2-cluster
setup: BB1 ack = cluster 1 status, BB4 ack = cluster 2 status.

## Sequence rule

Each packet carries a sequence byte. The firmware:

- **ignores** a packet whose sequence matches the previous accepted one;
- **processes** a packet with a new sequence value.

Python's modes auto-increment the sequence number per emitted packet.

## DAQ/LVM channel mapping vs BB ID

**TL;DR:** the DAQ/LVM column index is a measurement-source index. The 1-byte id that prefixes each `(id, voltage)` entry in the packet is the **physical BB id** — the block whose voltage is being reported. The two are independent: the PC performs the column-to-BB mapping; the STM32 looks the BB id up in the existing cluster/leader structure of the original algorithm.

### Why this matters

A DAQ board might wire channels to BBs arbitrarily. For example:

| LVM/DAQ column | physical BB measured |
|---|---|
| 1 | BB1 |
| 2 | BB5 |
| 3 | BB6 |

Sending `column_index = 2` as the packet id would tell the firmware "this is BB2", which is wrong — BB2 isn't even measured here. The packet must carry the **measured BB id** (5), not the DAQ column index (2).

### What does the mapping where

- **Python** owns the column → BB-id mapping, via `selected_measurements` in [config.json](bb_digital_twin/runtime_feedback_api/config.json):
  ```json
  "selected_measurements": [
    {"bb_id": 1, "column_index": 1, "label": "DAQ channel 1 measures BB1"},
    {"bb_id": 5, "column_index": 2, "label": "DAQ channel 2 measures BB5"},
    {"bb_id": 6, "column_index": 3, "label": "DAQ channel 3 measures BB6"}
  ]
  ```
  `column_index` is 1-based and refers to the i-th **voltage** column of the .lvm file (i.e. the column after the timestamp). `bb_id` is what the encoder writes into the packet.

- **STM32** owns the BB-id → cluster mapping, using **only** the existing `CLUSTER_SIZE[]` walk that the original `find_cluster_and_index()` already uses. The DT layer queries it via a tiny parameterised wrapper `dt_bb_id_to_cluster(uint8_t bb_id)` in `Src/user_code.c` — no new mapping is invented; the helper walks the same array with a runtime argument instead of `myId`.

### Packet entries are not required to cover every BB

The packet carries only the BBs you actually measure. The structure is

```
AA  01  01  <seq>  N   <bb_id_1>  <mv_hi_1>  <mv_lo_1>   ...   <bb_id_N>  <mv_hi_N>  <mv_lo_N>   <chk>
```

If you only have three DAQ channels measuring BB1, BB5, BB6, you encode N=3 entries and that's it.

### Example end-to-end

LVM row:

```
LVM column 1 -> BB1 = 5.079 V
LVM column 2 -> BB5 = 4.700 V
LVM column 3 -> BB6 = 5.030 V
```

Python encodes (sequence 0):

```
AA 01 01 00 03   01 13 D7   05 12 5C   06 13 A6   CC
                 BB1=5079    BB5=4700   BB6=5030   checksum
```

Compact: `AA010100030113D705125C0613A6CC`. Sent with:

```
blinkyApploaderCLI -t -H AA010100030113D705125C0613A6CC -q
```

On the STM32 side, every BB receives the packet (via the DT relay). Each BB iterates the entries:

- `BB1`: `dt_bb_id_to_cluster(1)` returns 0 (cluster 1). 5079 mV ≥ 4800 → no trigger from this entry.
- `BB5`: `dt_bb_id_to_cluster(5)` returns 1 (cluster 2). 4700 mV < 4800 → cluster 2 will react on its own BBs.
- `BB6`: `dt_bb_id_to_cluster(6)` returns 1 (cluster 2). 5030 mV ≥ 4800.

Result: cluster 2 (BB4, BB5, BB6) reduces intensity through the existing `mic_clap_count` / `get_divisor()` / `execute_command_with_divisor()` chain. Cluster 1 (BB1, BB2, BB3) is unaffected. **No `cluster_packet_t` (`A2`) traffic is emitted by the DT path**; each BB updates its own `mic_clap_count` locally because the same voltage data has already been delivered to every BB by the DT relay.

### What if the measured BB id is unknown to this firmware?

`dt_bb_id_to_cluster()` returns `-1` for any BB id that isn't covered by `CLUSTER_SIZE[]`. The DT poll silently skips such entries — they are not errors, they are just measurements for BBs that aren't part of this physical run. This makes the system tolerant to running a packet generated against a 12-BB layout on a smaller 6-BB ensemble.

### Boundaries (unchanged)

- Python performs **no adaptation decision**. It only injects measurements.
- The original microphone/majority algorithm still owns leader broadcasting (`broadcast_divisor_update` etc.); DT does not call it.
- The packet format is unchanged at the byte level — only the documentation/naming of the id byte was clarified.
- `DT_MAX_CHANNELS` on the STM32 is now `12`, large enough for one entry per BB in the present ensemble.


## Experimental findings from physical BB test

The reception path was validated end-to-end on the physical BB1 hardware.
The following points are not theoretical — they are what actually works:

### Why `-t` is required

Plain `blinkyApploaderCLI -H <HEX>` does **not** reliably reach the running
user application. The host prints nothing and the BB does not react.

The reason (confirmed by inspecting the CLI binary and `bb-library`):
`-H` is delivered via `layer3::send_packet(payload, L3_NORMAL, bb_task*,
with_ack)`, which requires a non-null `bb_task*` target. That task is what
`-t` creates when it builds the spanning tree and prints
`Blinky block accepted me with BB count: N`. Without `-t`, the L3 task
queue is empty and the packet is never put on the wire.

The validated runtime command is therefore:

```
blinkyApploaderCLI -t -H <HEX_PACKET>
```

### Why `AA0101000000AC` was wrong

Earlier attempts used the hex string `AA0101000000AC`. That string is
**14 characters = 7 bytes**, not 6 as intended. Decoded:

```
[0]=AA [1]=01 [2]=01 [3]=00 [4]=00 [5]=00 [6]=AC
```

The parser at BB1 reads `N = data[4] = 0`, computes the expected length as
`5 + 0·3 + 1 = 6`, and looks for the checksum at `data[5]` — which is `0x00`
instead of the computed `0xAC`. Result: `DT_PARSE_BAD_CHECKSUM` and a red
LED. The extra `00` in the middle of `000000` was the entire bug.

### Correct empty smoke-test packet

```
AA 01 01 00 00 AC   ->   "AA01010000AC"   (12 hex chars, 6 bytes)
```

Field by field:

| Byte | Value | Meaning |
|---|---|---|
| 0 | `AA` | start byte |
| 1 | `01` | message type (voltage feedback) |
| 2 | `01` | destination id (BB1) |
| 3 | `00` | sequence number |
| 4 | `00` | channel count `N` |
| 5 | `AC` | checksum = `AA+01+01+00+00 = AC` |

### BB1 color-code interpretation

| Color | Meaning |
|---|---|
| Blue (one-shot at boot) | Modified DT firmware is running. |
| Green | Valid new packet (new sequence number). |
| Cyan / baby blue | Valid packet with a sequence number already seen. |
| Orange | Valid packet, but at least one voltage < 4800 mV. |
| Red | Invalid packet: bad checksum, length, destination, message type, … |
| Purple | The packet reached `process_standard_packet` but contained no `0xAA`. |

### Validated runtime path

```
PC: blinkyApploaderCLI -t -H <HEX_PACKET>
      |
      v
BB1 (entry block, running application):
  Src/user_code.c::process_standard_packet(L3_packet *packet)
      |
      v
  Src/dt_feedback_test.c::DT_FeedbackTest_TryHandleBuffer(packet_content, 228)
      |
      v
  Strict parse: start byte, msg type, dest, N, length, checksum
      |
      v
  DT_HandleFeedbackPacket: sequence-number dedup + voltage threshold
      |
      v
  LED: green / cyan / orange / red (latched, painted by BBloop)
```

### Validated manual test commands

| Intent | Hex | Command |
|---|---|---|
| Empty packet, seq 0 | `AA01010000AC` | `blinkyApploaderCLI -t -H AA01010000AC` |
| Empty packet, seq 1 | `AA01010100AD` | `blinkyApploaderCLI -t -H AA01010100AD` |
| ch1 = 5000 mV, seq 1 | `AA010101010113884A` | `blinkyApploaderCLI -t -H AA010101010113884A` |
| ch1 = 4500 mV, seq 2 | `AA0101020101119455` | `blinkyApploaderCLI -t -H AA0101020101119455` |

The 4500 mV case is expected to produce **orange** on BB1 because the
voltage is below the 4800 mV threshold. All other rows are expected to be
**green** on first send and **cyan** on a repeat.

### Reproducing the four-vector check with the Python tool

`encode-test` mode validates the encoder against these exact hardware
vectors. It should print four `[OK ]` lines:

```
python main.py --config config.json --mode encode-test
```

## Next milestone

The next step builds directly on the validated channel above:

1. Read one row from an offline `.lvm` file via `lvm_reader.parse_last_row`.
2. Encode the selected voltage channels via `packet_encoder.encode_packet`.
3. Send the resulting hex with `blinkyApploaderCLI -t -H <HEX_PACKET>`
   (`send_enabled: true` in `config.json`).
4. Observe BB1 reacting based on the decoded voltage values:
   - all voltages ≥ 4800 mV → green,
   - at least one voltage < 4800 mV → orange,
   - repeat of the same sequence number → cyan.

After that is reliable:

- Switch to `tail` mode to stream live `.lvm` rows.
- Honor `min_send_interval_seconds` for rate-limited sending.
- Then, and only then, layer a simple adaptation rule on top
  (no ACK / no leader forwarding / no full controller in this milestone).

## How to run

All commands assume you are inside the `runtime_feedback_api/` folder.

### 1. Offline encode test (no .lvm, no BB)

```
python main.py --config config.json --mode encode-test
```

Encodes the documented example (5.079 V and 5.030 V), prints the hex packet,
and verifies that the checksum is consistent.

### 2. One-shot read from a real .lvm file

Edit `config.json` and set `lvm_file_path` to your LabVIEW file. Then:

```
python main.py --config config.json --mode once
```

You will see the parsed timestamp, selected voltages, the encoded hex packet,
and the apploader command that **would** have been executed.

### 3. Tail mode (near real-time streaming)

```
python main.py --config config.json --mode tail
```

The script watches the `.lvm` file for new rows and emits a packet for each.
The `min_send_interval_seconds` value rate-limits the output so you don't
flood BB1.

### 4. Enable real sending to BB1

By default, `send_enabled` is `false` and everything is a dry-run. To actually
push the packet through `blinkyApploaderCLI`:

1. Make sure `blinkyApploaderCLI` is in your `PATH` and the BB system is
   connected (default install location: `/usr/bin/blinkyApploaderCLI`).
2. In `config.json` set:
   ```
   "send_enabled": true,
   "apploader_command_template": "blinkyApploaderCLI -t -H {hex_packet}"
   ```
   The `-t` flag is **required**: it builds the spanning tree and registers
   the L3 target task, otherwise `-H` has no target and silently drops the
   packet. See the experimental-findings section below.
3. Run a fixed-packet smoke test first:
   ```
   python main.py --config config.json --mode send-test
   ```
   This sends the validated empty smoke-test packet `AA01010000AC`, which
   was confirmed to turn BB1 green.
4. Then try `--mode once` and finally `--mode tail`.

## What must be implemented on the BB side

The Python side cannot prove the digital-twin loop is closed by itself.
On the BB application running on BB1, the following must exist (this
project does **not** implement them):

- Receive a hex packet sent via `blinkyApploaderCLI -t -H` **while the
  application is running** (not only at flash time).
- Detect the start byte `0xAA`.
- Verify the checksum (last byte = sum of previous bytes mod 256).
- Read `message_type`, `destination_id`, and `sequence_number`.
- Decode `N` entries — each entry = measured BB id (1 byte) + voltage_mV (2 bytes big-endian). The id is the PHYSICAL BB id, not a DAQ column index.
- Compare the sequence number with the previously stored one to ignore
  repeated packets and to detect new ones.
- (Later) acknowledge the packet back to the interface as `ACK(seq)`.
- (Later) forward the decoded measurement / decision through the spanning
  tree to leaders A / B / C and their children.

## Files

| File                | Purpose                                              |
|---------------------|------------------------------------------------------|
| `config.json`       | All paths, channels, packet fields, send toggle.     |
| `lvm_reader.py`     | Parse and tail LabVIEW `.lvm` files.                 |
| `packet_encoder.py` | Build hex packets with checksum.                     |
| `sender.py`         | Dry-run or execute `blinkyApploaderCLI -t -H ...`.   |
| `main.py`           | CLI with `once`, `tail`, `encode-test`, `send-test`. |
