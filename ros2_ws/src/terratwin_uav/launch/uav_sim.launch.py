"""ROS side of the simulation. Gazebo, PX4 and the DDS agent are started by run_sim.sh."""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node


def generate_launch_description():
    params = PathJoinSubstitution([os.path.join(get_package_share_directory('terratwin_uav'), 'config'),
                                   LaunchConfiguration('params')])
    nodes = [Node(package='terratwin_uav', executable=n, parameters=[params], output='screen')
             for n in ('mission_node', 'dock_sim', 'detector')]
    bridge = Node(package='ros_gz_bridge', executable='parameter_bridge', output='screen',
                  arguments=['/kultiva/camera@sensor_msgs/msg/Image[gz.msgs.Image'])
    return LaunchDescription([DeclareLaunchArgument('params', default_value='demo.yaml'), bridge] + nodes)
