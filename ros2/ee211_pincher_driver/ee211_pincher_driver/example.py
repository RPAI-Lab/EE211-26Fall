"""Publish one explicit Pincher goal and report the latest joint state."""

import argparse
import sys
import time

import rclpy
from interbotix_xs_msgs.msg import JointGroupCommand, JointSingleCommand
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.utilities import remove_ros_args
from sensor_msgs.msg import JointState

from .calibration import ARM_NAMES, JOINT_STATE_NAMES, MAX_GRIPPER_STROKE_M


class ArmController(Node):
    def __init__(self):
        super().__init__('pincher_example', namespace='/phantomx_pincher')
        self.single_pub = self.create_publisher(JointSingleCommand, 'commands/joint_single', 10)
        self.group_pub = self.create_publisher(JointGroupCommand, 'commands/joint_group', 10)
        self.create_subscription(JointState, '/joint_states', self._on_joint_states, 10)
        self.positions = None

    def _on_joint_states(self, message):
        positions = dict(zip(message.name, message.position))
        if all(name in positions for name in JOINT_STATE_NAMES):
            self.positions = positions

    def send(self, command):
        publisher = self.group_pub if isinstance(command, JointGroupCommand) else self.single_pub
        deadline = time.monotonic() + 5.0
        while publisher.get_subscription_count() == 0:
            if time.monotonic() >= deadline:
                self.get_logger().error(f'No subscriber on {publisher.topic_name}; check that the '
                                        'driver is running, explicitly armed, and on this ROS graph.')
                return 1
            rclpy.spin_once(self, timeout_sec=0.1)
        publisher.publish(command)
        if not publisher.wait_for_all_acked(Duration(seconds=2.0)):
            self.get_logger().error('ROS delivery was not acknowledged; command outcome is unknown.')
            return 1
        self.get_logger().info('Goal published once; ROS delivery does not confirm motion.')
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
        if self.positions is None:
            self.get_logger().warning('No complete Pincher joint state received.')
        else:
            angles = ', '.join(f'{name}={self.positions[name]:.3f}' for name in ARM_NAMES)
            fingers = ', '.join(f'{name}={self.positions[name]:.4f}' for name in JOINT_STATE_NAMES[-2:])
            self.get_logger().info(f'Latest measured state: {angles} rad; {fingers} m per jaw')
        return 0


def _message_float(arg):
    try:
        value = float(arg)
    except ValueError as error:
        raise argparse.ArgumentTypeError('expected a finite float32') from error
    max_float32 = float.fromhex('0x1.fffffep+127')
    if not -max_float32 <= value <= max_float32:
        raise argparse.ArgumentTypeError('expected a finite float32')
    return value


def _goal(argv):
    parser = argparse.ArgumentParser(description='Send one explicit goal to an already armed Pincher.')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--arm', nargs=4, type=_message_float,
                       metavar=('WAIST', 'SHOULDER', 'ELBOW', 'WRIST'), help='arm goal in radians')
    group.add_argument('--single', nargs=2, metavar=('JOINT', 'RADIANS'),
                       help=f'one arm goal: {", ".join(ARM_NAMES)}')
    group.add_argument('--gripper', metavar='METRES', type=_message_float, help='stroke of one jaw')
    args = parser.parse_args(argv)
    if args.arm is not None:
        return JointGroupCommand(name='arm', cmd=args.arm)
    if args.single is not None:
        joint, raw_angle = args.single
        if joint not in ARM_NAMES:
            parser.error(f'--single joint must be one of {", ".join(ARM_NAMES)}')
        try:
            angle = _message_float(raw_angle)
        except argparse.ArgumentTypeError as error:
            parser.error(f'--single: {error}')
        return JointSingleCommand(name=joint, cmd=angle)
    if not 0.0 <= args.gripper <= MAX_GRIPPER_STROKE_M:
        parser.error('--gripper must be between 0 and 0.015 m per jaw, subject to calibration')
    return JointSingleCommand(name='gripper', cmd=args.gripper)


def main(args=None):
    argv = sys.argv if args is None else [sys.argv[0], *args]
    command = _goal(remove_ros_args(args=argv)[1:])
    rclpy.init(args=args)
    node = ArmController()
    try:
        return node.send(command)
    except (ExternalShutdownException, KeyboardInterrupt):
        return 130
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
