from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


PACKAGE = 'ee211_pincher_description'


def generate_launch_description():
    share = Path(get_package_share_directory(PACKAGE))
    config = share / 'config'
    description = (share / 'urdf' / 'ee211_phantomx_assembly.urdf').read_text(encoding='utf-8')
    description = description.replace('filename="meshes/', f'filename="package://{PACKAGE}/meshes/')
    joint_states_topic = LaunchConfiguration('joint_states_topic')
    remappings = [('joint_states', joint_states_topic)]

    return LaunchDescription([
        DeclareLaunchArgument(
            'use_gui', default_value='true',
            description='Publish manual visualization joint states. Set false for an external publisher.',
        ),
        DeclareLaunchArgument('use_rviz', default_value='true', description='Open RViz.'),
        DeclareLaunchArgument(
            'joint_states_topic', default_value='joint_states',
            description='JointState topic read by robot_state_publisher (written by the GUI only if enabled).',
        ),
        Node(
            package='robot_state_publisher', executable='robot_state_publisher',
            parameters=[{'robot_description': ParameterValue(description, value_type=str)}],
            remappings=remappings,
            output='screen',
        ),
        Node(
            package='joint_state_publisher_gui', executable='joint_state_publisher_gui',
            condition=IfCondition(LaunchConfiguration('use_gui')),
            parameters=[{
                'zeros.right_finger': 0.0,
                'zeros.wheel_drop_left_joint': 0.0,
                'zeros.wheel_drop_right_joint': 0.0,
            }],
            remappings=remappings,
            output='screen',
        ),
        Node(
            package='rviz2', executable='rviz2',
            condition=IfCondition(LaunchConfiguration('use_rviz')),
            arguments=['-d', str(config / 'display.rviz')],
            output='screen',
        ),
    ])
