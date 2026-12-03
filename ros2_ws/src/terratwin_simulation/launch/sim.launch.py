"""Start Gazebo with the field world, spawn the UGV and bring up its controllers."""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, RegisterEventHandler
from launch.conditions import IfCondition
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare

CONTROLLER_MANAGER = '/ugv/controller_manager'


def spawner(controller, extra_args=()):
    return Node(
        package='controller_manager',
        executable='spawner',
        arguments=[
            controller,
            '--controller-manager', CONTROLLER_MANAGER,
            '--controller-manager-timeout', '60',
            *extra_args,
        ],
        output='screen',
    )


def generate_launch_description():
    sim_share = FindPackageShare('terratwin_simulation')
    ugv_share = FindPackageShare('terratwin_ugv')

    world = LaunchConfiguration('world')
    gz_extra_args = LaunchConfiguration('gz_extra_args')

    robot_description = ParameterValue(
        Command([
            'xacro ', PathJoinSubstitution([ugv_share, 'urdf', 'terratwin_ugv.urdf.xacro']),
            ' sensors:=', LaunchConfiguration('sensors'),
            ' camera:=', LaunchConfiguration('camera'),
        ]),
        value_type=str)

    gz_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution([FindPackageShare('ros_gz_sim'), 'launch', 'gz_sim.launch.py'])),
        launch_arguments={'gz_args': ['-r ', gz_extra_args, ' ', world]}.items(),
    )

    robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        namespace='ugv',
        output='screen',
        parameters=[{
            'robot_description': robot_description,
            'frame_prefix': 'ugv/',
            'use_sim_time': True,
        }],
    )

    spawn_ugv = Node(
        package='ros_gz_sim',
        executable='create',
        arguments=[
            '-name', 'ugv',
            '-topic', '/ugv/robot_description',
            '-x', LaunchConfiguration('x'),
            '-y', LaunchConfiguration('y'),
            '-z', LaunchConfiguration('z'),
            '-Y', LaunchConfiguration('yaw'),
        ],
        output='screen',
    )

    bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        parameters=[{
            'config_file': PathJoinSubstitution([sim_share, 'config', 'ugv_bridge.yaml']),
            'use_sim_time': True,
        }],
        output='screen',
    )

    camera_bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        name='camera_bridge',
        parameters=[{
            'config_file': PathJoinSubstitution([sim_share, 'config', 'ugv_camera_bridge.yaml']),
            'use_sim_time': True,
        }],
        output='screen',
        condition=IfCondition(LaunchConfiguration('camera')),
    )

    joint_state_broadcaster = spawner('joint_state_broadcaster')
    # The controller publishes under its own name; expose the interfaces on /ugv/cmd_vel and /ugv/odom.
    diff_drive_controller = spawner('diff_drive_controller', [
        '--controller-ros-args',
        '-r /ugv/diff_drive_controller/cmd_vel:=/ugv/cmd_vel '
        '-r /ugv/diff_drive_controller/odom:=/ugv/odom',
    ])

    return LaunchDescription([
        DeclareLaunchArgument(
            'world', default_value=PathJoinSubstitution(
                [sim_share, 'worlds', 'terratwin_field.sdf']),
            description='SDF world to load.'),
        DeclareLaunchArgument(
            'gz_extra_args', default_value='',
            description="Extra gz sim flags, e.g. '-s' for headless (server only)."),
        DeclareLaunchArgument(
            'sensors', default_value='true',
            description='Add the LiDAR, IMU and GNSS sensors (true/false).'),
        DeclareLaunchArgument(
            'camera', default_value='false',
            description='Add the front camera and bridge it (true/false); rendering is costly.'),
        DeclareLaunchArgument('x', default_value='-5.0', description='Spawn x (m).'),
        DeclareLaunchArgument('y', default_value='0.0', description='Spawn y (m).'),
        DeclareLaunchArgument('z', default_value='0.1', description='Spawn z (m).'),
        DeclareLaunchArgument('yaw', default_value='0.0', description='Spawn yaw (rad).'),

        gz_sim,
        robot_state_publisher,
        bridge,
        camera_bridge,
        spawn_ugv,
        # Start controllers only after the robot exists in Gazebo, one after the other.
        RegisterEventHandler(OnProcessExit(
            target_action=spawn_ugv, on_exit=[joint_state_broadcaster])),
        RegisterEventHandler(OnProcessExit(
            target_action=joint_state_broadcaster, on_exit=[diff_drive_controller])),
    ])
