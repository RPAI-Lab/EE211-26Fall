# EE211 PhantomX Pincher driver (ROS 2 Humble)

This is a direct ROBOTIS Dynamixel SDK **Protocol 1.0** driver for a PhantomX Pincher with five AX-12A actuators. It uses the old PX100 demo's ROS message types, not its X-Series wire protocol, PX100 configuration, or pressure/speed gripper behavior. It does not simulate hardware or change EEPROM settings.

## Install

Put `ee211_pincher_driver` under `src/` in a ROS 2 Humble workspace. Source Humble and install the ROS SDK and its Python serial dependency. If `interbotix_xs_msgs` is not already available from a sourced underlay, obtain just the messages from Interbotix's Humble branch; you do not need to run an Interbotix driver.

```bash
source /opt/ros/humble/setup.bash
sudo apt install ros-humble-dynamixel-sdk python3-serial python3-yaml python3-colcon-common-extensions
# From the root of your workspace; skip the clone if the messages are already available.
git clone --depth 1 --branch humble --sparse https://github.com/Interbotix/interbotix_ros_core.git src/interbotix_ros_core
git -C src/interbotix_ros_core sparse-checkout set interbotix_ros_xseries/interbotix_xs_msgs
rosdep install --from-paths src --ignore-src --rosdistro humble -y
colcon build --packages-up-to ee211_pincher_driver
source install/setup.bash
```

If your SDK build supplies only the C++ library (`python3 -c 'import dynamixel_sdk'` fails after sourcing), install the official Python `dynamixel-sdk` distribution for the Python interpreter that runs ROS. Use the ROS messages from the Humble branch, not ROS 1 messages. The driver publishes `/joint_states` directly; no description package is needed to operate it.

## Connect and calibrate before commanding

With power off, connect the actual actuator chain to a USB adapter that supports **half-duplex Dynamixel TTL** (e.g. ROBOTIS U2D2 on its TTL connector, not RS-485), and supply suitable external actuator power with the required common ground. The adapter alone may not supply motor power. Follow the [AX-12A wiring and power requirements](https://docs.robotis.com/docs/dxl/model_reference/ax_series/ax-12a/), make the device accessible to your user (commonly the `dialout` group), and give the driver sole use of that port and bus. Isolate this arm from other actuators. Support it against gravity and keep people and objects clear; know how to cut actuator power independently of ROS.

Copy the installed template and fill it using hardware commissioning data (e.g. read the registers with an appropriate ROBOTIS utility while motion is disabled). Check the physical actuator labels and identify each motor on this particular arm; the register model number 12 identifies the AX-12 family and does not distinguish AX-12A from its predecessors. No port, baud rate, actuator ID, joint offset, or endpoint in this download is guessed.

```bash
cp "$(ros2 pkg prefix --share ee211_pincher_driver)/config/calibration.template.yaml" "$HOME/pincher-calibration.yaml"
```

The raw YAML is not a ROS parameter file. Set `serial.device` to the adapter's absolute path (prefer `/dev/serial/by-id/…`) and its actual `baudrate`. For each arm joint provide its unique `id`, the `zero_tick` that is ROS/URDF angle zero, and `direction` (`+1` if rising ticks increase the ROS angle, `-1` otherwise). Each actuator needs commissioned `min_tick` and `max_tick` within its firmware limits and a nonzero `moving_speed` register value, selected for safe commissioning (unit about 0.111 rpm; zero would mean no speed control). Do not copy factory travel to the mechanical bounds without checking them. The driver assumes the arm actuator output is the associated joint angle and uses 300°/1023 per tick.

For the gripper, give at least two `stroke_calibration` pairs of `stroke_m` and motor `tick`, starting at a measured 0 m reference and ending at a verified opening no greater than 0.015 m **per jaw**. The ticks, all inside its mechanical window, must consistently rise or fall, defining zero and direction. Interior knots model nonlinear linkage travel by piecewise linear interpolation; a full symmetric gap change is twice the single-jaw stroke. These are position limits, not force control, collision checking, or a safe grasp guarantee.

## Run and use

Start with no motor writes, even on shutdown. The `config_path` and `allow_motion` parameters are startup-only. Set Status Return Level 1 or 2 for read-only feedback; moving requires 2 for acknowledged writes. Startup checks five model-number and CW/CCW angle-limit registers and rejects any calibrated window not contained in firmware joint mode. It will not set a new ID, mode, baud, or hardware angle limit.

```bash
ros2 launch ee211_pincher_driver bringup.launch.py config_path:="$HOME/pincher-calibration.yaml"
# Equivalent:
ros2 run ee211_pincher_driver pincher_driver --ros-args -p config_path:="$HOME/pincher-calibration.yaml"
# In a separately sourced terminal:
ros2 topic echo /joint_states
```

Only after checking feedback and safety, stop the read-only driver and restart with `allow_motion:=true`. The flag alone sends no writes. Support the arm so it cannot shift, and use `set_torque` to authorize motion explicitly. The driver requires all five torque registers to be off and all positions within calibrated bounds, programs the commissioned speeds and each measured present tick as the hold goal, and then enables torque. It does not home, but torque-on can still cause movement as the mechanism takes up load or shifts. The two command subscriptions are created **only while armed**, with volatile, latest-sample QoS. Anyone on the ROS graph can publish or call the service; use an isolated lab graph.

```bash
ros2 launch ee211_pincher_driver bringup.launch.py config_path:="$HOME/pincher-calibration.yaml" allow_motion:=true
# In another terminal, after physical checks:
ros2 service call /phantomx_pincher/set_torque std_srvs/srv/SetBool '{data: true}'
```

| Topic | Type | Data |
| --- | --- | --- |
| `/phantomx_pincher/commands/joint_group` | `interbotix_xs_msgs/msg/JointGroupCommand` | `name: arm`; `cmd`: exactly four radians in order `waist`, `shoulder`, `elbow`, `wrist_angle`. |
| `/phantomx_pincher/commands/joint_single` | `interbotix_xs_msgs/msg/JointSingleCommand` | An arm joint name and radians, or `name: gripper` and metres of single-jaw stroke. |
| `/joint_states` | `sensor_msgs/msg/JointState` | Four arm angles followed by equal, positive-outward `left_finger` and `right_finger` strokes; no separate virtual `gripper` joint. Positions only; no inferred velocity or effort. |

The example uses the same two publishers and feedback subscriber. It does not enable torque or issue a default goal, waits for a matching subscription, and sends exactly one message. Set the shell variables below to goals you have checked against this arm's actual calibration before running an example; do not assume zero is safe.

```bash
ros2 run ee211_pincher_driver pincher_example --help
ros2 run ee211_pincher_driver pincher_example --arm "$WAIST_RAD" "$SHOULDER_RAD" "$ELBOW_RAD" "$WRIST_RAD"
ros2 run ee211_pincher_driver pincher_example --single elbow "$ELBOW_RAD"
ros2 run ee211_pincher_driver pincher_example --gripper "$STROKE_M"
```

A command is rejected before any write if its name, length, finiteness, or commissioned range is wrong. Goals are quantized to the nearest tick, never clamped; choose values inside calibrated endpoints to avoid float32 rounding across a limit. Arm goals use one Sync Write followed by individual goal readback; this is not an atomic guarantee against communication failure or proof that the physical arm reached the goal. The driver publishes a complete sample only when all five reads succeed and lie within calibration, and logs the offending joint and raw tick or error otherwise.

Support the arm **before** disarming or stopping the process; it can drop on torque release. Once armed, a target is held until superseded or disarmed; there is no command-stream watchdog. A detected feedback or command I/O failure blocks new commands and attempts torque-off. `set_torque(false)` or orderly shutdown attempts and checks torque-off on the actuators this driver attempted to enable; an unplugged bus, crash, or forced process kill may leave torque on. If torque-off cannot be confirmed, use the independent power cut when safe to do so.

```bash
ros2 service call /phantomx_pincher/set_torque std_srvs/srv/SetBool '{data: false}'
```

## Verification without hardware

The ROS-independent `load_calibration()` and conversion classes can be called directly. `PincherHardware(calibration, bus, allow_motion)` accepts a bus implementing `read`, `write`, `write_arm_goals`, and `close`; `DynamixelBus(calibration, sdk=...)` accepts the SDK module boundary. A serial Protocol 1.0 fixture can exercise the released SDK, write gating, and ROS paths using an explicit test-only calibration, but cannot establish real actuator identity, wiring, signs, mechanical travel, or safe poses. Those require on-arm commissioning.
