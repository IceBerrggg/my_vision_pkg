"""Start RealSense color and the three CPU nodes. Driver is optional for replay."""
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription, OpaqueFunction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from pathlib import Path


def include(package, file, args):
    path = Path(get_package_share_directory(package)) / 'launch' / file
    return GroupAction(forwarding=False, actions=[IncludeLaunchDescription(
        PythonLaunchDescriptionSource(str(path)), launch_arguments=args.items())])


def start(context):
    actions = []
    if IfCondition(LaunchConfiguration('start_driver')).evaluate(context):
        actions.append(include('realsense2_camera', 'rs_launch.py', {
            'camera_namespace': 'camera', 'camera_name': 'camera',
            'device_type': 'd435', 'enable_color': 'true', 'enable_depth': 'false',
            'rgb_camera.color_profile': LaunchConfiguration('color_profile').perform(context)}))
    actions.append(include('my_vision_pkg', 'vision.launch.py', {
        'image_topic': LaunchConfiguration('image_topic').perform(context),
        'use_mock_camera': 'false', 'use_icons': LaunchConfiguration('use_icons').perform(context),
        'config_file': LaunchConfiguration('config_file').perform(context)}))
    return actions


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('start_driver', default_value='true'),
        DeclareLaunchArgument('color_profile', default_value='640x480x30'),
        DeclareLaunchArgument('image_topic', default_value='/camera/camera/color/image_raw'),
        DeclareLaunchArgument('use_icons', default_value='true'),
        DeclareLaunchArgument('config_file', default_value=''),
        OpaqueFunction(function=start),
    ])
