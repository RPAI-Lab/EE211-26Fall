# EE211 legacy chassis + PhantomX Pincher (ROS 2 Humble)

This description package contains the same assembly as the course's interactive viewer: the legacy TurtleBot4 chassis, sensors and pan-tilt assembly, with its PX100 subtree replaced by the PhantomX Pincher. All referenced meshes are included. The supplier CAD is only a reference for the gripper fit; no supplier STL is needed or included.

## Display in RViz

Put `ee211_pincher_description/` in the `src/` directory of a separate Humble workspace. From the workspace root:

```bash
source /opt/ros/humble/setup.bash
rosdep install --from-paths src/ee211_pincher_description --ignore-src -r -y --rosdistro humble
colcon build --packages-select ee211_pincher_description
source install/setup.bash
ros2 launch ee211_pincher_description display.launch.py
```

RViz and the joint slider window open by default. All-zero joint coordinates define the course viewer’s **Reset to CAD pose** assembly. The GUI’s **Center** button returns to those coordinates, within slider precision. The GUI publishes visualization state only; it does not send hardware commands. `use_rviz:=false` runs without RViz. For standalone URDF viewers, import the `urdf/` and `meshes/` contents with `meshes/` beside `ee211_phantomx_assembly.urdf`; the course viewer folder already has this layout.

## Joint coordinates and external state

`waist`, `shoulder`, `elbow` and `wrist_angle` are revolute joints measured in radians **relative to the fitted pose**. The original reference angles for the fitted shoulder, elbow and wrist are 16.1355°, −134.2185° and 28.0831°. `right_finger` is the commanded joint in the model: `0` m is the CAD-aligned open pose and `−0.015` m moves each jaw inward by 15 mm. `left_finger` mimics `right_finger` using the mirrored local axis. `ee_gripper_link` lies midway between the nominal inner contact faces.

For an external state source, disable the GUI and select the incoming topic. Publish all movable joints you want displayed, including the chassis joints if needed. For example, to display the fitted pose of the whole model:

```bash
ros2 launch ee211_pincher_description display.launch.py use_gui:=false joint_states_topic:=/preview/joint_states
# In another terminal with the same workspace sourced:
ros2 topic pub --rate 10 /preview/joint_states sensor_msgs/msg/JointState \
  '{header: auto, name: [wheel_drop_left_joint, left_wheel_joint, wheel_drop_right_joint, right_wheel_joint, pan_tilt_yaw_joint, pan_tilt_pitch_joint, waist, shoulder, elbow, wrist_angle, right_finger], position: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}'
```

Do not feed hardware readings directly into the preview coordinates: convert the joint zeroes, directions and units using the actual hardware calibration. This package does not provide an arm collision model, validation of mounting clearance, or hardware limits.

## Sources

The chassis model comes from the EE211 `Robot_Workspace_SRC/src.tar.xz` workspace, with the [iRobot Create 3 description](https://github.com/iRobotEducation/create3_sim/tree/7d7a4f69a503d4eef22f13aeb8755c86955b8cc5/irobot_create_common/irobot_create_description). Arm meshes are metre-scale STL conversions from [Viejony/phantomx_pincher](https://github.com/Viejony/phantomx_pincher/tree/bce5580/phantomx_description). Match the packaged URDF and mesh contents to the course viewer’s `assembly/` when updating this model. Upstream assets retain their own terms; the PhantomX repository does not declare a mesh license. Verify redistribution rights before publishing.
