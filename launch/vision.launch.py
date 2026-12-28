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
        DeclareLaunchArgument('camera_index', default_value='',
                              description='Optional OpenCV USB camera number, e.g. 0'),
        DeclareLaunchArgument('image_topic', default_value='',
                              description='Override the YAML input topic for all nodes'),
        DeclareLaunchArgument('config_file', default_value='',
                              description='Override vision.yaml (mock) or trained.yaml (camera)'),
        DeclareLaunchArgument('use_icons', default_value='auto'),
        OpaqueFunction(function=_nodes),
    ])


def _nodes(context):
    package = 'my_vision_pkg'
    mock = IfCondition(LaunchConfiguration('use_mock_camera')).evaluate(context)
    camera = LaunchConfiguration('camera_index').perform(context)
    topic = LaunchConfiguration('image_topic').perform(context)
    if camera and (mock or not camera.isdecimal()):
        raise ValueError('Use use_mock_camera:=false with a non-negative camera_index')
    filename = 'vision.yaml' if mock else 'trained.yaml'
    config = LaunchConfiguration('config_file').perform(context) or os.path.join(
        get_package_share_directory(package), 'config', filename)

    def node(name, **overrides):
        if topic:
            overrides['image_topic'] = topic
        if not mock and name in ('door_state_node', 'fire_sign_node'):
            overrides['allow_mock'] = False
        return Node(
            package=package, executable=name, name=name, output='screen',
            parameters=[config, overrides] if overrides else [config],
        )

    nodes = [node('door_state_node'), node('fire_sign_node')]
    icons = LaunchConfiguration('use_icons').perform(context)
    if (not mock if icons == 'auto' else IfCondition(LaunchConfiguration('use_icons')).evaluate(context)):
        nodes.append(node('icon_node'))
    if mock:
        nodes.append(node('mock_image_publisher'))
    elif camera:
        nodes.append(node('usb_camera', camera_index=int(camera)))
    return nodes
