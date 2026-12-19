"""Every simulated sensor topic must be bridged to ROS with the right message types."""
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
import xacro
import yaml

PACKAGE = Path(__file__).resolve().parent.parent
UGV_XACRO = PACKAGE.parent / 'terratwin_ugv' / 'urdf' / 'terratwin_ugv.urdf.xacro'

TYPES = {  # Gazebo sensor type -> (ROS type, Gazebo type)
    'gpu_lidar': ('sensor_msgs/msg/LaserScan', 'gz.msgs.LaserScan'),
    'imu': ('sensor_msgs/msg/Imu', 'gz.msgs.IMU'),
    'navsat': ('sensor_msgs/msg/NavSatFix', 'gz.msgs.NavSat'),
    'camera': ('sensor_msgs/msg/Image', 'gz.msgs.Image'),
}


def bridge(name):
    entries = yaml.safe_load((PACKAGE / 'config' / name).read_text())
    return {entry['ros_topic_name']: entry for entry in entries}


def sensor_topics(**mappings):
    robot = ET.fromstring(xacro.process_file(str(UGV_XACRO), mappings=mappings).toxml())
    return {sensor.find('topic').text: sensor.get('type')
            for gazebo in robot.findall('gazebo') for sensor in gazebo.findall('sensor')}


def test_every_sensor_has_a_matching_bridge_entry():
    entries = bridge('ugv_bridge.yaml')
    for topic, sensor_type in sensor_topics().items():
        assert topic in entries, f'{topic} is not bridged'
        ros_type, gz_type = TYPES[sensor_type]
        assert entries[topic]['ros_type_name'] == ros_type
        assert entries[topic]['gz_type_name'] == gz_type
        assert entries[topic]['gz_topic_name'] == topic
        assert entries[topic]['direction'] == 'GZ_TO_ROS'


def test_camera_topics_are_bridged_by_the_camera_config():
    entries = bridge('ugv_camera_bridge.yaml')
    camera_only = set(sensor_topics(camera='true')) - set(sensor_topics())
    assert camera_only == {'/ugv/camera/image_raw'}
    image = entries['/ugv/camera/image_raw']
    assert (image['ros_type_name'], image['gz_type_name']) == TYPES['camera']
    info = entries['/ugv/camera/camera_info']
    assert info['ros_type_name'] == 'sensor_msgs/msg/CameraInfo'
    assert info['gz_type_name'] == 'gz.msgs.CameraInfo'


def test_camera_topics_are_not_in_the_always_on_bridge():
    assert not [t for t in bridge('ugv_bridge.yaml') if 'camera' in t]


def test_ground_truth_and_clock_are_bridged_one_way():
    entries = bridge('ugv_bridge.yaml')
    assert entries['/ugv/ground_truth/odom']['ros_type_name'] == 'nav_msgs/msg/Odometry'
    assert entries['/ugv/ground_truth/odom']['gz_type_name'] == 'gz.msgs.Odometry'
    assert entries['/clock']['direction'] == 'GZ_TO_ROS'
    assert '/ugv/odom' not in entries, 'odometry comes from the controller, not Gazebo'


def test_bridge_never_sends_commands_into_gazebo():
    for name in ('ugv_bridge.yaml', 'ugv_camera_bridge.yaml'):
        assert {e['direction'] for e in bridge(name).values()} == {'GZ_TO_ROS'}


@pytest.mark.parametrize('name', ['ugv_bridge.yaml', 'ugv_camera_bridge.yaml'])
def test_entries_have_all_required_fields(name):
    for entry in bridge(name).values():
        assert set(entry) == {'ros_topic_name', 'gz_topic_name', 'ros_type_name',
                              'gz_type_name', 'direction'}
