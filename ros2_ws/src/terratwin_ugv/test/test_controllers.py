"""The controller config, ros2_control block and Xacro geometry must agree."""
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
import xacro
import yaml

PACKAGE = Path(__file__).resolve().parent.parent
XACRO_FILE = PACKAGE / 'urdf' / 'terratwin_ugv.urdf.xacro'
CONTROLLERS_FILE = PACKAGE / 'config' / 'ugv_controllers.yaml'
WHEELS = ['front_left', 'front_right', 'rear_left', 'rear_right']


@pytest.fixture(scope='module')
def robot():
    return ET.fromstring(xacro.process_file(str(XACRO_FILE)).toxml())


@pytest.fixture(scope='module')
def params():
    return yaml.safe_load(CONTROLLERS_FILE.read_text())


@pytest.fixture(scope='module')
def positions(robot):
    result = {}
    for joint in robot.findall('joint'):
        origin = joint.find('origin')
        xyz = [float(v) for v in (origin.get('xyz') if origin is not None else '0 0 0').split()]
        result[joint.find('child').get('link')] = xyz
    return result


def test_ros2_control_declares_four_velocity_wheels(robot):
    control = robot.find('ros2_control')
    assert control is not None
    assert control.find('hardware/plugin').text == 'gz_ros2_control/GazeboSimSystem'
    names = [joint.get('name') for joint in control.findall('joint')]
    assert names == [f'{wheel}_wheel_joint' for wheel in WHEELS]
    urdf_joints = {j.get('name'): j for j in robot.findall('joint')}
    for joint in control.findall('joint'):
        assert urdf_joints[joint.get('name')].get('type') == 'continuous'
        assert [c.get('name') for c in joint.findall('command_interface')] == ['velocity']
        assert {s.get('name') for s in joint.findall('state_interface')} \
            == {'position', 'velocity'}


def test_gazebo_plugin_points_at_controller_config(robot):
    plugins = [p for g in robot.findall('gazebo') for p in g.findall('plugin')
               if p.get('filename') == 'libgz_ros2_control-system.so']
    assert len(plugins) == 1
    plugin = plugins[0]
    assert plugin.get('filename') == 'libgz_ros2_control-system.so'
    assert plugin.get('name') == 'gz_ros2_control::GazeboSimROS2ControlPlugin'
    assert plugin.find('parameters').text.strip().endswith('config/ugv_controllers.yaml')
    assert plugin.find('ros/namespace').text == '/ugv'


def test_controller_node_names_use_the_plugin_namespace(params):
    assert set(params) == {'/ugv/controller_manager', '/ugv/diff_drive_controller'}


def test_controller_manager_registers_both_controllers(params):
    manager = params['/ugv/controller_manager']['ros__parameters']
    assert manager['joint_state_broadcaster']['type'] == \
        'joint_state_broadcaster/JointStateBroadcaster'
    assert manager['diff_drive_controller']['type'] == 'diff_drive_controller/DiffDriveController'
    assert manager['use_sim_time'] is True


def test_diff_drive_uses_the_real_wheel_joints(params):
    drive = params['/ugv/diff_drive_controller']['ros__parameters']
    assert drive['left_wheel_names'] == ['front_left_wheel_joint', 'rear_left_wheel_joint']
    assert drive['right_wheel_names'] == ['front_right_wheel_joint', 'rear_right_wheel_joint']


def test_diff_drive_geometry_matches_the_model(robot, params, positions):
    drive = params['/ugv/diff_drive_controller']['ros__parameters']
    links = {link.get('name'): link for link in robot.findall('link')}
    radius = float(links['front_left_wheel_link']
                   .find('collision/geometry/cylinder').get('radius'))
    track = positions['front_left_wheel_link'][1] - positions['front_right_wheel_link'][1]
    assert math.isclose(drive['wheel_radius'], radius, rel_tol=1e-9)
    assert math.isclose(drive['wheel_separation'], track, rel_tol=1e-9)


def test_frames_match_the_urdf_and_prefix_convention(robot, params):
    drive = params['/ugv/diff_drive_controller']['ros__parameters']
    link_names = {link.get('name') for link in robot.findall('link')}
    assert drive['base_frame_id'] in link_names
    assert drive['tf_frame_prefix'] == 'ugv'
    assert drive['odom_frame_id'] == 'odom'
    assert drive['use_sim_time'] is True


def test_speed_limits_are_set_and_conservative(params):
    drive = params['/ugv/diff_drive_controller']['ros__parameters']
    assert drive['linear.x.has_velocity_limits'] is True
    assert 0 < drive['linear.x.max_velocity'] <= 1.0
    assert drive['linear.x.min_velocity'] == -drive['linear.x.max_velocity']
    assert 0 < drive['angular.z.max_velocity'] <= 2.0
    assert drive['cmd_vel_timeout'] > 0
