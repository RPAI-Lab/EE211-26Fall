from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('config_path', description='Path to the commissioned calibration YAML.'),
        DeclareLaunchArgument(
            'allow_motion', default_value='false',
            description='Permit the separate set_torque service to arm the driver.',
        ),
        Node(
            package='ee211_pincher_driver',
            executable='pincher_driver',
            namespace='phantomx_pincher',
            output='screen',
            parameters=[{
                'config_path': ParameterValue(LaunchConfiguration('config_path'), value_type=str),
                'allow_motion': ParameterValue(LaunchConfiguration('allow_motion'), value_type=bool),
            }],
        ),
    ])
