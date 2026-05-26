"""
sender.py
Safe wrapper around the apploader Bash command.

Default behavior is dry-run: the command is printed but NOT executed.
Real execution is only attempted when config["send_enabled"] is True.

TODO (future, do not implement yet):
- Wait for an ACK(seq) from BB1 before sending the next packet.
- Retry / timeout policy on missing ACK.
"""

from __future__ import annotations

import shlex
import subprocess
from typing import Any, Dict


def build_command(hex_packet: str, config: Dict[str, Any]) -> str:
    """Format the apploader command template from config."""
    template = config.get(
        "apploader_command_template",
        "blinkyApploaderCLI -t -H {hex_packet}",
    )
    return template.format(hex_packet=hex_packet)


def send_packet(hex_packet: str, config: Dict[str, Any]) -> int:
    """
    Send (or dry-run) a hex packet using the configured Bash command.
    Returns the subprocess return code, or 0 in dry-run mode.
    """
    command = build_command(hex_packet, config)
    send_enabled = bool(config.get("send_enabled", False))

    print(f"[sender] hex packet = {hex_packet}")
    print(f"[sender] command    = {command}")
    if not send_enabled:
        print("[sender] mode       = DRY-RUN (send_enabled=false)")
        return 0

    print("[sender] mode       = SEND")
    try:
        # shell=False is safer; we split the command ourselves.
        args = shlex.split(command)
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.stdout:
            print(f"[sender] stdout: {result.stdout.strip()}")
        if result.stderr:
            print(f"[sender] stderr: {result.stderr.strip()}")
        if result.returncode != 0:
            print(f"[sender] WARNING: apploader exited with code {result.returncode}")
        return result.returncode
    except FileNotFoundError:
        print("[sender] ERROR: apploader binary not found in PATH.")
        return 127
    except Exception as exc:  # noqa: BLE001
        print(f"[sender] ERROR: {exc}")
        return 1
