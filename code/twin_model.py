from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class CommandEvent:
    timestamp: Optional[float]
    command_name: str
    target_blocks: List[str]
    current_estimated_per_block_A: float


@dataclass
class BlinkyBlockTwin:
    block_id: str
    position: int
    neighbors: List[str]
    state: str = "Idle"
    command: Optional[str] = None
    timestamp: Optional[float] = None
    voltage_measured_V: Optional[float] = None
    current_estimated_A: Optional[float] = None
    power_estimated_W: Optional[float] = None
    health_status: str = "Normal"

    def apply_command(self, command: CommandEvent) -> None:
        if self.block_id in command.target_blocks:
            self.command = command.command_name
            self.current_estimated_A = command.current_estimated_per_block_A
            self.state = "Commanded"
            self.timestamp = command.timestamp

    def update_voltage(self, voltage: float, timestamp: float) -> None:
        self.voltage_measured_V = voltage
        self.timestamp = timestamp

        if self.command is not None and self.current_estimated_A is not None:
            self.power_estimated_W = voltage * self.current_estimated_A
            self.state = "Active"

    def finish(self, timestamp: float) -> None:
        self.state = "Finish"
        self.timestamp = timestamp


@dataclass
class SystemTwin:
    system_id: str
    topology: str
    number_of_blocks: int
    power_supply_block: str
    global_command: Optional[str] = None
    timestamp: Optional[float] = None
    total_current_estimated_A: float = 0.0
    total_power_estimated_W: float = 0.0
    global_status: str = "Idle"
    blocks: List[BlinkyBlockTwin] = field(default_factory=list)

    def apply_command(self, command: CommandEvent) -> None:
        self.global_command = command.command_name
        self.timestamp = command.timestamp
        self.total_current_estimated_A = (
            len(command.target_blocks) * command.current_estimated_per_block_A
        )
        self.global_status = "Commanded"

        for block in self.blocks:
            block.apply_command(command)

    def update_total_power(self) -> None:
        total = 0.0
        any_active = False

        for block in self.blocks:
            if block.power_estimated_W is not None:
                total += block.power_estimated_W
            if block.state == "Active":
                any_active = True

        self.total_power_estimated_W = total

        if any_active:
            self.global_status = "Active"

    def finish(self, timestamp: float) -> None:
        self.timestamp = timestamp
        self.global_status = "Finish"
        for block in self.blocks:
            block.finish(timestamp)