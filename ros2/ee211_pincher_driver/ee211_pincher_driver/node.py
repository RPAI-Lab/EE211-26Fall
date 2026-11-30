"""ROS 2 entry point for the EE211 Pincher hardware."""

import rclpy
from interbotix_xs_msgs.msg import JointGroupCommand, JointSingleCommand
from rcl_interfaces.msg import ParameterDescriptor
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_srvs.srv import SetBool

from .calibration import JOINT_STATE_NAMES, CalibrationError, CommandError, load_calibration
from .hardware import DynamixelBus, HardwareError, MotionGateError, PincherHardware


class PincherNode(Node):
    def __init__(self):
        super().__init__('pincher_driver', namespace='/phantomx_pincher')
        self._hardware = None
        self._command_subscriptions = []

    def connect(self):
        startup_only = ParameterDescriptor(read_only=True)
        path = self.declare_parameter('config_path', '', startup_only).value
        allow_motion = self.declare_parameter('allow_motion', False, startup_only).value
        calibration = load_calibration(path)
        bus = DynamixelBus(calibration)
        self._hardware = PincherHardware(calibration, bus, allow_motion)
        bus.open()
        verified = self._hardware.verify()
        self._feedback_pub = self.create_publisher(JointState, '/joint_states', 10)
        self.create_service(SetBool, 'set_torque', self._on_torque)
        self.create_timer(0.1, self._publish_feedback, clock=Clock(clock_type=ClockType.STEADY_TIME))
        self.get_logger().info(f'AX-12 model 12 and position mode verified on {calibration.device} '
                               f'at {calibration.baudrate} baud: ' + '; '.join(verified))
        if allow_motion:
            self.get_logger().warning('Driver is disarmed; no writes until set_torque(true). '
                                      'Support the arm and keep clear before enabling torque.')
        else:
            self.get_logger().info('Read-only mode: no torque or goal writes, including at shutdown.')

    def _on_torque(self, request, response):
        try:
            if request.data:
                if self._hardware.arm():
                    # Only receive volatile commands after arming, not queued commands from before it.
                    self._command_subscriptions = [
                        self.create_subscription(JointSingleCommand, 'commands/joint_single',
                                                 self._on_single, 1),
                        self.create_subscription(JointGroupCommand, 'commands/joint_group',
                                                 self._on_group, 1),
                    ]
                    response.message = 'Torque enabled at measured position; accepting new commands.'
                    self.get_logger().warning(response.message)
                else:
                    response.message = 'Driver is already armed.'
            else:
                self._drop_command_subscriptions()
                if self._hardware.disarm():
                    response.message = 'Driver disarmed; torque-off confirmed.'
                    self.get_logger().info(response.message)
                else:
                    response.message = 'Driver is disarmed; no torque writes made.'
            response.success = True
        except (HardwareError, MotionGateError) as error:
            response.success = False
            response.message = str(error)
            self.get_logger().error(response.message)
        return response

    def _drop_command_subscriptions(self):
        for subscription in self._command_subscriptions:
            self.destroy_subscription(subscription)
        self._command_subscriptions.clear()

    def _on_single(self, message):
        self._command(self._hardware.command_single, message.name, message.cmd)

    def _on_group(self, message):
        self._command(self._hardware.command_group, message.name, message.cmd)

    def _command(self, callback, name, command):
        try:
            callback(name, command)
        except (CommandError, MotionGateError) as error:
            self.get_logger().warning(f'Command rejected: {error}', throttle_duration_sec=1.0)
        except HardwareError as error:
            self._drop_command_subscriptions()
            self.get_logger().error(str(error))

    def _publish_feedback(self):
        was_armed = self._hardware.armed
        try:
            positions = self._hardware.positions()
        except HardwareError as error:
            if was_armed:
                self._drop_command_subscriptions()
                self.get_logger().error(str(error))
            else:
                self.get_logger().warning(f'No complete joint state: {error}', throttle_duration_sec=2.0)
            return
        msg = JointState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.name = list(JOINT_STATE_NAMES)
        msg.position = positions
        self._feedback_pub.publish(msg)

    def disconnect(self):
        if self._hardware is not None:
            self._hardware.close()


def main(args=None):
    rclpy.init(args=args)
    node = PincherNode()
    executor = SingleThreadedExecutor()
    result = 0
    try:
        node.connect()
        executor.add_node(node)
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    except (CalibrationError, HardwareError, ImportError) as error:
        node.get_logger().fatal(str(error))
        result = 1
    finally:
        executor.shutdown()
        try:
            node.disconnect()
        except HardwareError as error:
            node.get_logger().fatal(str(error))
            result = 1
        finally:
            node.destroy_node()
            rclpy.try_shutdown()
    return result
