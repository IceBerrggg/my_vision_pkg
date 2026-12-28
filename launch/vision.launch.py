"""Launch both inference nodes and, by default, a synthetic image source."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    package = 'my_vision_pkg'
    default_config = os.path.join(get_package_share_directory(package), 'config', 'vision.yaml')

    def node(name, **kwargs):
        return Node(
            package=package, executable=name, name=name, output='screen',
            parameters=[LaunchConfiguration('config_file')], **kwargs,
        )

    return LaunchDescription([
        DeclareLaunchArgument('config_file', default_value=default_config),
        DeclareLaunchArgument('use_mock_camera', default_value='true'),
        node('door_state_node'),
        node('fire_sign_node'),
        node('mock_image_publisher', condition=IfCondition(LaunchConfiguration('use_mock_camera'))),
    ])
