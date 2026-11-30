"""ROBOTIS SDK transport and motion policy for five AX-12A actuators."""

from .calibration import ARM_NAMES, MAX_TICK, Calibration, CommandError, Motor

MODEL_NUMBER = 0
AX12A_MODEL = 12
CW_LIMIT = 6
CCW_LIMIT = 8
STATUS_RETURN_LEVEL = 16
TORQUE_ENABLE = 24
GOAL_POSITION = 30
MOVING_SPEED = 32
PRESENT_POSITION = 36


class HardwareError(RuntimeError):
    """The transport, actuator state, or commissioning assumptions failed."""


class MotionGateError(RuntimeError):
    """The driver cannot authorize motion in its current state."""


class DynamixelBus:
    def __init__(self, calibration: Calibration, sdk=None):
        if sdk is None:
            import dynamixel_sdk as sdk
        self._device = calibration.device
        self._baudrate = calibration.baudrate
        self._port = sdk.PortHandler(self._device)
        self._packet = sdk.PacketHandler(1.0)
        self._group = sdk.GroupSyncWrite(self._port, self._packet, GOAL_POSITION, 2)
        self._comm_success = sdk.COMM_SUCCESS

    def _io(self, operation, handler, *args):
        try:
            return handler(*args)
        except OSError as error:
            # The SDK can leave its transaction flag set after a serial exception.
            self._port.is_using = False
            raise HardwareError(f'{operation} on {self._device}: {error}') from error

    def open(self):
        # SDK setBaudRate opens the port directly; openPort would open first at 1 Mbaud.
        if not self._io('open serial port', self._port.setBaudRate, self._baudrate):
            raise HardwareError(f'{self._device}: SDK rejected baud rate {self._baudrate}')

    def close(self):
        if self._port.is_open:
            self._io('close serial port', self._port.closePort)

    def _check(self, operation, result, error=0):
        if result != self._comm_success:
            raise HardwareError(f'{operation}: {self._packet.getTxRxResult(result)} ({result})')
        if error:
            raise HardwareError(f'{operation}: {self._packet.getRxPacketError(error)} (0x{error:02x})')

    def read(self, motor: Motor, address: int, size: int) -> int:
        operation = f'{motor.name} ID {motor.id}: read register {address}'
        handler = self._packet.read1ByteTxRx if size == 1 else self._packet.read2ByteTxRx
        value, result, error = self._io(operation, handler, self._port, motor.id, address)
        self._check(operation, result, error)
        return value

    def write(self, motor: Motor, address: int, size: int, value: int):
        operation = f'{motor.name} ID {motor.id}: write {value} to register {address}'
        handler = self._packet.write1ByteTxRx if size == 1 else self._packet.write2ByteTxRx
        result, error = self._io(operation, handler, self._port, motor.id, address, value)
        self._check(operation, result, error)

    def write_arm_goals(self, goals: list[tuple[Motor, int]]):
        try:
            for motor, tick in goals:
                if not self._group.addParam(motor.id, [tick & 0xff, tick >> 8]):
                    raise HardwareError(f'could not build Sync Write for {motor.name} ID {motor.id}')
            operation = 'arm goal Sync Write'
            result = self._io(operation, self._group.txPacket)
            self._check(operation, result)
        finally:
            self._group.clearParam()


class PincherHardware:
    """The single executor owns this object and its bus; no callback may run concurrently."""

    def __init__(self, calibration: Calibration, bus: DynamixelBus, allow_motion: bool = False):
        self.calibration = calibration
        self.bus = bus
        self.allow_motion = allow_motion
        self._motors = (*(axis.motor for axis in calibration.arm), calibration.gripper.motor)
        self._axis_by_name = dict(zip(ARM_NAMES, calibration.arm))
        self._armed = False
        # A missing acknowledgement does not imply the write was not applied.
        self._torque_attempted: set[int] = set()

    @property
    def armed(self) -> bool:
        return self._armed

    def verify(self, *, require_write_ack=False) -> list[str]:
        report = []
        for motor in self._motors:
            label = f'{motor.name} ID {motor.id}'
            model = self.bus.read(motor, MODEL_NUMBER, 2)
            if model != AX12A_MODEL:
                raise HardwareError(f'{label}: model {model}, expected AX-12-family model 12')
            cw = self.bus.read(motor, CW_LIMIT, 2)
            ccw = self.bus.read(motor, CCW_LIMIT, 2)
            # (0,0) is wheel mode; (0,1023) is the factory joint-mode range.
            if not 0 <= cw < ccw <= MAX_TICK:
                raise HardwareError(f'{label}: not in position mode (CW/CCW = {cw}/{ccw})')
            if not cw <= motor.min_tick < motor.max_tick <= ccw:
                raise HardwareError(f'{label}: calibrated ticks [{motor.min_tick}, {motor.max_tick}] '
                                    f'are not contained in firmware limits [{cw}, {ccw}]')
            status = self.bus.read(motor, STATUS_RETURN_LEVEL, 1)
            if status not in (1, 2) or (require_write_ack and status != 2):
                required = '2 for acknowledged writes' if require_write_ack else '1 or 2 for readback'
                raise HardwareError(f'{label}: Status Return Level {status}; requires {required}')
            if not require_write_ack:
                report.append(f'{label}, firmware ticks [{cw}, {ccw}], return level {status}')
        return report

    def _read_ticks(self) -> list[int]:
        ticks = []
        for motor in self._motors:
            tick = self.bus.read(motor, PRESENT_POSITION, 2)
            if not motor.contains(tick):
                raise HardwareError(f'{motor.name} ID {motor.id}: present tick {tick} is outside '
                                    f'[{motor.min_tick}, {motor.max_tick}]')
            ticks.append(tick)
        if not self.calibration.gripper.contains(ticks[-1]):
            raise HardwareError(f'gripper ID {self.calibration.gripper.motor.id}: present tick '
                                f'{ticks[-1]} is outside the calibrated stroke mapping')
        return ticks

    def _write_and_verify(self, motor, address, size, value):
        self.bus.write(motor, address, size, value)
        self._verify_readback(motor, address, size, value)

    def _verify_readback(self, motor, address, size, value):
        actual = self.bus.read(motor, address, size)
        if actual != value:
            raise HardwareError(f'{motor.name} ID {motor.id}: register {address} read back '
                                f'{actual}, expected {value}')

    def arm(self) -> bool:
        if not self.allow_motion:
            raise MotionGateError('read-only startup: restart with allow_motion:=true to authorize writes')
        if self._armed:
            return False
        if self._torque_attempted:
            raise MotionGateError('torque-off not confirmed; support the arm and resolve the fault before arming')
        self.verify(require_write_ack=True)
        for motor in self._motors:
            if self.bus.read(motor, TORQUE_ENABLE, 1) != 0:
                raise MotionGateError(f'{motor.name} ID {motor.id}: torque is already on; not taking over')
        ticks = self._read_ticks()
        for motor, tick in zip(self._motors, ticks):
            self._write_and_verify(motor, MOVING_SPEED, 2, motor.moving_speed)
            self._write_and_verify(motor, GOAL_POSITION, 2, tick)
        try:
            for motor in self._motors:
                self._torque_attempted.add(motor.id)
                self._write_and_verify(motor, TORQUE_ENABLE, 1, 1)
        except HardwareError as error:
            raise self._stop_after_fault(error) from error
        self._armed = True
        return True

    def disarm(self) -> bool:
        self._armed = False
        attempted = bool(self._torque_attempted)
        errors = []
        for motor in self._motors:
            if motor.id not in self._torque_attempted:
                continue
            try:
                self._write_and_verify(motor, TORQUE_ENABLE, 1, 0)
            except HardwareError as error:
                errors.append(str(error))
            else:
                self._torque_attempted.remove(motor.id)
        if errors:
            raise HardwareError('motion blocked, but torque-off could not be confirmed; support the arm '
                                'and cut power if unsafe: ' + '; '.join(errors))
        return attempted

    def close(self):
        try:
            self.disarm()
        finally:
            self.bus.close()

    def _stop_after_fault(self, error: HardwareError) -> HardwareError:
        try:
            self.disarm()
        except HardwareError as stop_error:
            return HardwareError(f'{error}; {stop_error}')
        return HardwareError(f'{error}; driver disarmed and torque-off confirmed for its actuators')

    def positions(self) -> list[float]:
        try:
            if self._armed:
                for motor in self._motors:
                    self._verify_readback(motor, TORQUE_ENABLE, 1, 1)
            ticks = self._read_ticks()
        except HardwareError as error:
            if self._armed:
                raise self._stop_after_fault(error) from error
            raise
        angles = [axis.radians_at(tick) for axis, tick in zip(self.calibration.arm, ticks)]
        stroke = self.calibration.gripper.stroke_at(ticks[-1])
        return [*angles, stroke, stroke]

    def _require_armed(self):
        if not self._armed:
            raise MotionGateError('commands are blocked until the torque service arms the driver')

    def command_single(self, name: str, value: float):
        if name == 'gripper':
            joint = self.calibration.gripper
        else:
            joint = self._axis_by_name.get(name)
            if joint is None:
                raise CommandError(f'unknown single joint {name!r}; use one arm joint or gripper')
        tick = joint.goal_tick(value)
        self._require_armed()
        try:
            self.bus.write(joint.motor, GOAL_POSITION, 2, tick)
        except HardwareError as error:
            raise self._stop_after_fault(error) from error

    def command_group(self, name: str, values):
        if name != 'arm':
            raise CommandError(f'unknown joint group {name!r}; only arm is supported')
        if len(values) != len(ARM_NAMES):
            raise CommandError(f'arm requires {len(ARM_NAMES)} goals in order: {", ".join(ARM_NAMES)}')
        goals = [(axis.motor, axis.goal_tick(angle)) for axis, angle in zip(self.calibration.arm, values)]
        self._require_armed()
        try:
            self.bus.write_arm_goals(goals)
            # Protocol 1.0 Sync Write has no individual status replies.
            for motor, tick in goals:
                self._verify_readback(motor, GOAL_POSITION, 2, tick)
        except HardwareError as error:
            raise self._stop_after_fault(error) from error
