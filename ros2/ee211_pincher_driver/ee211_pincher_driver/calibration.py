"""Calibration schema and tick/ROS unit conversions, independent of ROS and serial."""

from dataclasses import dataclass
from itertools import pairwise
from math import isfinite, radians
from pathlib import Path

import yaml

ARM_NAMES = ('waist', 'shoulder', 'elbow', 'wrist_angle')
JOINT_STATE_NAMES = (*ARM_NAMES, 'left_finger', 'right_finger')
MAX_TICK = 1023
RADIANS_PER_TICK = radians(300.0) / MAX_TICK
MAX_GRIPPER_STROKE_M = 0.015


class CalibrationError(ValueError):
    """Calibration is missing, ambiguous, or invalid."""


class CommandError(ValueError):
    """A command does not match the API or commissioned limits."""


@dataclass(frozen=True)
class Motor:
    name: str
    id: int
    min_tick: int
    max_tick: int
    moving_speed: int

    def contains(self, tick: int) -> bool:
        return self.min_tick <= tick <= self.max_tick


@dataclass(frozen=True)
class Axis:
    motor: Motor
    direction: int
    zero_tick: int

    def radians_at(self, tick: int) -> float:
        return self.direction * (tick - self.zero_tick) * RADIANS_PER_TICK

    def goal_tick(self, angle: float) -> int:
        first = self.radians_at(self.motor.min_tick)
        last = self.radians_at(self.motor.max_tick)
        low, high = min(first, last), max(first, last)
        if not isfinite(angle) or not low <= angle <= high:
            raise CommandError(f'{self.motor.name}: {angle!r} rad is outside [{low:.6f}, {high:.6f}] rad')
        return round(self.zero_tick + self.direction * angle / RADIANS_PER_TICK)


@dataclass(frozen=True)
class Gripper:
    motor: Motor
    # Ordered by increasing stroke; tick order determines direction.
    knots: tuple[tuple[float, int], ...]

    def goal_tick(self, stroke: float) -> int:
        max_stroke = self.knots[-1][0]
        if not isfinite(stroke) or not 0.0 <= stroke <= max_stroke:
            raise CommandError(f'gripper: {stroke!r} m is outside [0, {max_stroke:g}] m per jaw')
        for (start, first), (end, last) in pairwise(self.knots):
            if stroke <= end:
                return round(first + (last - first) * (stroke - start) / (end - start))
        raise AssertionError('Validated stroke must lie in a calibration segment')

    def contains(self, tick: int) -> bool:
        first, last = self.knots[0][1], self.knots[-1][1]
        return min(first, last) <= tick <= max(first, last)

    def stroke_at(self, tick: int) -> float:
        if not self.contains(tick):
            raise ValueError(f'gripper: present tick {tick} is outside the calibrated stroke mapping')
        for (start, first), (end, last) in pairwise(self.knots):
            if min(first, last) <= tick <= max(first, last):
                fraction = (tick - first) / (last - first)
                return start + fraction * (end - start)
        raise AssertionError('Validated tick must lie in a calibration segment')


@dataclass(frozen=True)
class Calibration:
    device: str
    baudrate: int
    arm: tuple[Axis, ...]
    gripper: Gripper


class _CalibrationLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise CalibrationError(f'invalid or duplicate YAML key {key!r} at {key_node.start_mark}')
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def _keys(value, expected, name):
    if not isinstance(value, dict):
        raise CalibrationError(f'{name}: expected a mapping')
    missing = set(expected).difference(value)
    extra = set(value).difference(expected)
    if missing or extra:
        raise CalibrationError(f'{name}: missing keys {sorted(missing)}, unexpected keys {sorted(extra)}')


def _integer(value, low, high, name):
    # Reject YAML booleans, which are int subclasses in Python.
    if type(value) is not int or not low <= value <= high:
        raise CalibrationError(f'{name}: enter an integer in [{low}, {high}]')
    return value


_MOTOR_KEYS = ('id', 'min_tick', 'max_tick', 'moving_speed')


def _motor(name, raw):
    motor = Motor(
        name=name,
        id=_integer(raw['id'], 0, 253, f'{name}.id'),
        min_tick=_integer(raw['min_tick'], 0, MAX_TICK, f'{name}.min_tick'),
        max_tick=_integer(raw['max_tick'], 0, MAX_TICK, f'{name}.max_tick'),
        moving_speed=_integer(raw['moving_speed'], 1, MAX_TICK, f'{name}.moving_speed'),
    )
    if motor.min_tick >= motor.max_tick:
        raise CalibrationError(f'{name}: min_tick must be less than max_tick')
    return motor


def _axis(name, raw):
    _keys(raw, (*_MOTOR_KEYS, 'direction', 'zero_tick'), name)
    direction = raw['direction']
    if type(direction) is not int or direction not in (-1, 1):
        raise CalibrationError(f'{name}.direction: enter +1 or -1')
    return Axis(_motor(name, raw), direction,
                _integer(raw['zero_tick'], 0, MAX_TICK, f'{name}.zero_tick'))


def _gripper(raw):
    _keys(raw, (*_MOTOR_KEYS, 'stroke_calibration'), 'gripper')
    motor = _motor('gripper', raw)
    entries = raw['stroke_calibration']
    if not isinstance(entries, list) or len(entries) < 2:
        raise CalibrationError('gripper.stroke_calibration: enter at least two measured points')
    knots = []
    for index, point in enumerate(entries):
        name = f'gripper.stroke_calibration[{index}]'
        _keys(point, ('stroke_m', 'tick'), name)
        stroke = point['stroke_m']
        if type(stroke) not in (int, float) or not 0.0 <= stroke <= MAX_GRIPPER_STROKE_M:
            raise CalibrationError(f'{name}.stroke_m: enter a finite length in [0, 0.015] m')
        tick = _integer(point['tick'], motor.min_tick, motor.max_tick, f'{name}.tick')
        knots.append((float(stroke), tick))
    if knots[0][0] != 0.0:
        raise CalibrationError('gripper.stroke_calibration: the first stroke must be 0 m')
    direction = 1 if knots[-1][1] > knots[0][1] else -1
    for (start, first), (end, last) in pairwise(knots):
        if start >= end or direction * (last - first) <= 0:
            raise CalibrationError(
                'gripper.stroke_calibration: strokes must increase; ticks must be strictly monotonic')
    return Gripper(motor, tuple(knots))


def load_calibration(path: str) -> Calibration:
    if not path:
        raise CalibrationError('set config_path to a commissioned calibration YAML')
    try:
        with Path(path).expanduser().open(encoding='utf-8') as stream:
            raw = yaml.load(stream, Loader=_CalibrationLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise CalibrationError(f'cannot load calibration {path!r}: {error}') from error
    _keys(raw, ('serial', 'joints', 'gripper'), 'calibration')
    serial = raw['serial']
    _keys(serial, ('device', 'baudrate'), 'serial')
    device = serial['device']
    if not isinstance(device, str) or not Path(device).is_absolute():
        raise CalibrationError('serial.device: enter the absolute path of the TTL serial adapter')
    baudrate = _integer(serial['baudrate'], 1, 1_000_000, 'serial.baudrate')
    _keys(raw['joints'], ARM_NAMES, 'joints')
    arm = tuple(_axis(name, raw['joints'][name]) for name in ARM_NAMES)
    gripper = _gripper(raw['gripper'])
    if len({*(axis.motor.id for axis in arm), gripper.motor.id}) != len(arm) + 1:
        raise CalibrationError('all five actuator IDs must be distinct')
    return Calibration(device, baudrate, arm, gripper)
