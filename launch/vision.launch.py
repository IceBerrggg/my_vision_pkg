"""Launch both inference nodes and, by default, a synthetic image source."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('use_mock_camera', default_value='true'),
        DeclareLaunchArgument('config_file', default_value='',
                              description='Override vision.yaml (mock) or trained.yaml (camera)'),
        OpaqueFunction(function=_nodes),
    ])


def _nodes(context):
    package = 'my_vision_pkg'
    mock = IfCondition(LaunchConfiguration('use_mock_camera')).evaluate(context)
    filename = 'vision.yaml' if mock else 'trained.yaml'
    config = LaunchConfiguration('config_file').perform(context) or os.path.join(
        get_package_share_directory(package), 'config', filename)

    def node(name):
        return Node(
            package=package, executable=name, name=name, output='screen',
            parameters=[config],
        )

    nodes = [node('door_state_node'), node('fire_sign_node')]
    if mock:
        nodes.append(node('mock_image_publisher'))
    return nodes
